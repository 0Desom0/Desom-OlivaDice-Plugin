"""OlivaDiceLogger 3.0.54 全字段解析、CQ 码渲染、多日志合并排序与 status_<uuid>.json 统计读取。"""

from __future__ import annotations

import copy
import datetime
import json
import operator
import os
import re
import sys
import uuid as uuid_lib
from contextlib import nullcontext
from pathlib import Path
from typing import Any

UUID_RE = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')
CQ_TAG_RE = re.compile(r'\[CQ:([a-zA-Z0-9_-]+)(?:,([^\]]*))?\]')
LOG_CONTROL_CMD_RE = re.compile(r'^[.。!！]?\s*log(?:\s+|$)', re.IGNORECASE)
LOG_CONTROL_RECEIPT_RE = re.compile(
    r'^(?:开始记录|继续记录|暂停记录|结束记录|已强制停止|战报结束消息|日志已上传|临时日志|日志续接成功)'
)
OOC_LINE_RE = re.compile(r'^\s*(?:（[^（）]*）|\([^()]*\)|（[^）]+|\([^)]+)\s*$')

# 标准 .trpglog / QQ 导出聊天记录发言头匹配
# 1) 昵称(ID) 2026-01-18 14:08:35 / 昵称(ID) 2026/1/18 14:08:35 / 昵称<ID> ...
TRPGLOG_HEADER_FULL_RE = re.compile(
    r'^(.+?)(?:\(([^()\r\n]{1,96})\)|<([^<>\r\n]{1,96})>)\s+'
    r'(\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?)\s*$'
)
# 2) 昵称(ID) 14:08:35（仅时间无日期）
TRPGLOG_HEADER_TIME_ONLY_RE = re.compile(
    r'^(.+?)(?:\(([^()\r\n]{1,96})\)|<([^<>\r\n]{1,96})>)\s+(\d{1,2}:\d{2}:\d{2})\s*$'
)
# 3) 昵称(数字/虚拟/账号ID) 无时间戳（严格约束 ID 形态，避免误判正文中的括号动作）
TRPGLOG_HEADER_NO_TIME_RE = re.compile(
    r'^(.+?)\((-?\d+|(?=[A-Za-z0-9_.:-]*\d)[A-Za-z0-9_.:-]{4,96}|[A-Za-z0-9_.-]+VIRTUALID)\)\s*$'
)
# 4) 无 ID 仅昵称 + 完整日期时间
TRPGLOG_HEADER_NAME_TIME_RE = re.compile(
    r'^([^\s].{0,60}?)\s+(\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{1,2}:\d{2}:\d{2})\s*$'
)


def parse_log_filename(filename: str) -> tuple[str, str, str]:
    """解析日志文件名，兼容带下划线的日志名（如 log_<uuid>_个人活动34_归墟.olivadicelog）与旧版无日志名格式。"""
    base = os.path.basename(filename)
    ext = ''
    stem = base
    for known_ext in ('_temp.trpglog', '.olivadicelog', '.trpglog', '.txt', '.md', '.doc', '.html', '.mht'):
        if base.lower().endswith(known_ext):
            ext = known_ext
            stem = base[: -len(known_ext)]
            break
    else:
        stem, ext = os.path.splitext(base)

    if stem.startswith('log_'):
        rest = stem[4:]
        if '_' in rest:
            maybe_uuid, maybe_name = rest.split('_', 1)
            if UUID_RE.match(maybe_uuid):
                return maybe_uuid, maybe_name or 'default', ext
        elif UUID_RE.match(rest):
            return rest, 'default', ext

    return '', stem or 'untitled', ext


def format_duration(seconds: float | int) -> str:
    sec = int(max(0, seconds or 0))
    if sec <= 0:
        return '0s'
    hours = sec // 3600
    minutes = (sec % 3600) // 60
    rem = sec % 60
    parts: list[str] = []
    if hours > 0:
        parts.append(f'{hours}h')
    if minutes > 0:
        parts.append(f'{minutes}m')
    if rem > 0:
        parts.append(f'{rem}s')
    return ''.join(parts) or '0s'


def format_timestamp(ts: float | int | None, fmt: str = '%Y-%m-%d %H:%M:%S') -> str:
    if ts is None:
        return ''
    try:
        val = float(ts)
        if val <= 0:
            return ''
        return datetime.datetime.fromtimestamp(val).strftime(fmt)
    except (TypeError, ValueError, OSError, OverflowError):
        return ''


def _find_logger_io_lock(file_path: Path):
    """若同进程已加载 OlivaDiceLogger，优先复用其 get_logger_io_lock（3.0.55+）或 gLoggerIOLockMap 锁。"""
    mod = sys.modules.get('OlivaDiceLogger')
    logger_mod = getattr(mod, 'logger', None) if mod is not None else None
    getter = getattr(logger_mod, 'get_logger_io_lock', None)
    if callable(getter):
        try:
            return getter(str(file_path))
        except Exception:
            pass
    lock_map = getattr(logger_mod, 'gLoggerIOLockMap', None)
    if not isinstance(lock_map, dict) or not lock_map:
        return nullcontext()
    try:
        target_norm = os.path.normcase(os.path.abspath(str(file_path)))
    except OSError:
        return nullcontext()
    for key, lock in list(lock_map.items()):
        try:
            if os.path.normcase(os.path.abspath(str(key))) == target_norm:
                return lock
        except OSError:
            continue
    return nullcontext()


def safe_read_olivadicelog_bytes(file_path: Path) -> bytes:
    """配合 OlivaDiceLogger 的每文件 IO 锁做极短快照读取，避免读到写半截的源文件。"""
    with _find_logger_io_lock(file_path):
        return file_path.read_bytes()


def unescape_cq_param(value: str) -> str:
    return (
        value.replace('&#44;', ',')
        .replace('&#91;', '[')
        .replace('&#93;', ']')
        .replace('&amp;', '&')
    )


def _parse_cq_params(param_str: str | None) -> dict[str, str]:
    if not param_str:
        return {}
    params: dict[str, str] = {}
    for item in param_str.split(','):
        if '=' not in item:
            continue
        k, v = item.split('=', 1)
        params[k.strip()] = unescape_cq_param(v.strip())
    return params


def render_cq_message(
    message: str,
    *,
    mode: str = 'smart',
    is_markdown: bool = False,
    name_map: dict[str, str] | None = None,
) -> str:
    """按配置策略转换消息内的 CQ 码并还原转义字符。"""
    if not isinstance(message, str) or not message:
        return ''
    if mode == 'raw':
        return message
    if '[CQ:' not in message and '&' not in message:
        return message

    lookup = name_map or {}

    def _replace(match: re.Match[str]) -> str:
        cq_type = match.group(1).lower()
        params = _parse_cq_params(match.group(2))
        if mode == 'strip':
            return ''
        if cq_type == 'image':
            url = params.get('url') or ''
            fname = params.get('file') or ''
            if mode == 'smart' and is_markdown and (url.startswith('http://') or url.startswith('https://')):
                alt = fname or '图片'
                return f'![{alt}]({url})'
            if mode == 'smart' and fname:
                return f'[图片: {fname}]'
            return '[图片]'
        if cq_type == 'file':
            fname = params.get('file') or params.get('name') or ''
            return f'[文件: {fname}]' if (mode == 'smart' and fname) else '[文件]'
        if cq_type == 'at':
            qq = params.get('qq') or params.get('id') or ''
            if qq.lower() == 'all':
                return '@全体成员'
            if mode == 'smart':
                nick = params.get('name') or lookup.get(qq) or qq
                return f'@{nick}' if nick else '@成员'
            return f'@{qq}' if qq else '@成员'
        if cq_type in ('face', 'mface'):
            summary = params.get('summary') or ''
            if mode == 'smart' and summary:
                return summary if summary.startswith('[') else f'[{summary}]'
            return '[表情]'
        if cq_type in ('record', 'voice', 'audio'):
            return '[语音]'
        if cq_type == 'video':
            return '[视频]'
        if cq_type == 'reply':
            return '' if mode == 'smart' else '[引用消息]'
        if cq_type == 'forward':
            return '[合并转发]'
        if cq_type in ('json', 'xml'):
            return '[卡片消息]'
        return f'[{cq_type}]'

    rendered = CQ_TAG_RE.sub(_replace, message)
    # 还原非 CQ 码中的基础转义（仅在消息中不存在未解析 CQ 码时）
    if mode != 'raw':
        rendered = (
            rendered.replace('&#91;', '[')
            .replace('&#93;', ']')
            .replace('&#44;', ',')
            .replace('&amp;', '&')
        )
    return rendered


def is_ooc_message(message: str) -> bool:
    """判断整条消息是否为场外括号发言（忽略空行）。"""
    lines = [line.strip() for line in message.splitlines() if line.strip()]
    if not lines:
        return False
    return all(bool(OOC_LINE_RE.match(line)) for line in lines)


def is_log_control_entry(entry: dict[str, Any]) -> bool:
    msg = (entry.get('message') or '').strip()
    if not msg:
        return False
    entry_type = entry.get('type') or 'recv'
    if entry_type == 'recv':
        return bool(LOG_CONTROL_CMD_RE.match(msg))
    return bool(LOG_CONTROL_RECEIPT_RE.match(msg))


def _coerce_timestamp(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if raw > 0 else None
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return None
        try:
            val = float(s)
            return val if val > 0 else None
        except ValueError:
            return None
    return None


def _parse_olivadicelog_lines(
    raw_lines: list[Any],
    *,
    filename: str = '',
    uuid_hint: str = '',
    log_name_hint: str = '',
    source_path: str = '',
) -> dict[str, Any]:
    """统一核心解析循环：同时支持 bytes 行与 str 行，减少大日志解码与临时字符串分配开销。"""
    parsed_uuid, parsed_name, _ = parse_log_filename(filename) if filename else ('', '', '')
    log_uuid = uuid_hint or parsed_uuid
    log_name = log_name_hint or parsed_name or 'untitled'

    entries: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    recorded_duration: float = 0.0
    first_time: float | None = None
    last_time: float | None = None
    deleted_count = 0
    group_ids: list[str] = []
    host_ids: list[str] = []
    group_set: set[str] = set()
    host_set: set[str] = set()
    speakers: dict[str, dict[str, Any]] = {}
    has_virtual_id = False
    has_private_reply = False
    loads = json.loads

    for line_num, raw_line in enumerate(raw_lines, start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = loads(line)
        except ValueError as exc:
            preview = line[:80].decode('utf-8', errors='replace') if isinstance(line, bytes) else line[:80]
            warnings.append({'line': line_num, 'reason': f'JSON 解析失败: {exc}', 'preview': preview})
            continue
        if not isinstance(obj, dict):
            preview = line[:80].decode('utf-8', errors='replace') if isinstance(line, bytes) else line[:80]
            warnings.append({'line': line_num, 'reason': '记录不是 JSON 对象', 'preview': preview})
            continue
        if not obj:
            continue

        rec_type = obj.get('type')
        if rec_type == 'log_total_duration':
            try:
                dur = float(obj.get('total_time', 0) or 0)
                if dur > recorded_duration:
                    recorded_duration = dur
            except (TypeError, ValueError):
                pass
            continue

        raw_t = obj.get('time')
        if type(raw_t) is int or type(raw_t) is float:
            ts: float | None = float(raw_t) if raw_t > 0 else None
        else:
            ts = _coerce_timestamp(raw_t)

        deleted = obj.get('deleted') is True
        if deleted:
            deleted_count += 1

        dect = obj.get('dect')
        if not isinstance(dect, dict):
            dect = {}
        sender = obj.get('sender')
        if not isinstance(sender, dict):
            sender = {}

        sender_id_raw = sender.get('id')
        if sender_id_raw is None:
            sender_id = ''
        elif type(sender_id_raw) is str:
            sender_id = sender_id_raw
        else:
            sender_id = str(sender_id_raw)

        sname_raw = sender.get('name', 'N/A')
        sender_name = sname_raw if type(sname_raw) is str else str(sname_raw)
        id_type_raw = sender.get('id_type')
        id_type = id_type_raw if type(id_type_raw) is str else (str(id_type_raw) if id_type_raw else '')
        source_id_raw = sender.get('source_id')
        source_id = (
            '' if source_id_raw is None else (source_id_raw if type(source_id_raw) is str else str(source_id_raw))
        )
        is_virtual = id_type == 'forward_virtual' or sender_id.endswith('VIRTUALID')
        if is_virtual:
            has_virtual_id = True

        entry_type = rec_type if type(rec_type) is str and rec_type else (str(rec_type) if rec_type else 'recv')
        if entry_type == 'reply_private':
            has_private_reply = True

        dect_host_raw = dect.get('host_id')
        dect_host = (
            '' if dect_host_raw is None else (dect_host_raw if type(dect_host_raw) is str else str(dect_host_raw))
        )
        dect_group_raw = dect.get('group_id')
        dect_group = (
            '' if dect_group_raw is None else (dect_group_raw if type(dect_group_raw) is str else str(dect_group_raw))
        )
        dect_user_raw = dect.get('user_id')
        dect_user = (
            '' if dect_user_raw is None else (dect_user_raw if type(dect_user_raw) is str else str(dect_user_raw))
        )

        msg_id_raw = obj.get('message_id')
        msg_id = '' if msg_id_raw is None else (msg_id_raw if type(msg_id_raw) is str else str(msg_id_raw))
        msg_ref_raw = obj.get('message_ref_idx')
        msg_ref_idx = '' if msg_ref_raw is None else (msg_ref_raw if type(msg_ref_raw) is str else str(msg_ref_raw))
        msg_raw = obj.get('message')
        message = '' if msg_raw is None else (msg_raw if type(msg_raw) is str else str(msg_raw))

        if dect_group and dect_group not in group_set:
            group_set.add(dect_group)
            group_ids.append(dect_group)
        if dect_host and dect_host not in host_set:
            host_set.add(dect_host)
            host_ids.append(dect_host)

        if ts is not None:
            if first_time is None or ts < first_time:
                first_time = ts
            if last_time is None or ts > last_time:
                last_time = ts

        is_bot = entry_type in ('reply', 'reply_private', 'send_group')
        spk_key = sender_id or f'name:{sender_name}'
        spk = speakers.get(spk_key)
        if spk is None:
            spk = {
                'key': spk_key,
                'id': sender_id,
                'name': sender_name,
                'names': [sender_name],
                'is_bot': is_bot,
                'is_virtual': is_virtual,
                'source_id': source_id,
                'count': 0,
                'color': '',
            }
            speakers[spk_key] = spk
        if not deleted:
            spk['count'] += 1
        if sender_name and sender_name not in spk['names']:
            spk['names'].append(sender_name)
        if is_bot:
            spk['is_bot'] = True

        entries.append(
            {
                'line_num': line_num,
                'time': ts,
                'type': entry_type,
                'message_id': msg_id,
                'message_ref_idx': msg_ref_idx,
                'deleted': deleted,
                'dect': {
                    'host_id': dect_host or None,
                    'group_id': dect_group or None,
                    'user_id': dect_user or None,
                },
                'sender': {
                    'id': sender_id,
                    'name': sender_name,
                    'id_type': id_type,
                    'source_id': source_id,
                    'is_virtual': is_virtual,
                },
                'is_bot': is_bot,
                'message': message,
                'color': '',
                'raw': obj,
            }
        )

    effective_duration = recorded_duration
    if effective_duration <= 0 and first_time is not None and last_time is not None and last_time >= first_time:
        effective_duration = last_time - first_time

    return {
        'source_kind': 'olivadicelog',
        'source_path': source_path,
        'filename': filename,
        'uuid': log_uuid,
        'log_name': log_name,
        'duration_sec': effective_duration,
        'recorded_duration_sec': recorded_duration,
        'first_time': first_time,
        'last_time': last_time,
        'total_entries': len(entries),
        'active_entries': len(entries) - deleted_count,
        'deleted_count': deleted_count,
        'group_ids': group_ids,
        'host_ids': host_ids,
        'has_virtual_id': has_virtual_id,
        'has_private_reply': has_private_reply,
        'speakers': list(speakers.values()),
        'entries': entries,
        'warnings': warnings,
        'stats': None,
    }


def parse_olivadicelog_bytes(
    raw_bytes: bytes,
    *,
    filename: str = '',
    uuid_hint: str = '',
    log_name_hint: str = '',
    source_path: str = '',
) -> dict[str, Any]:
    """直接按字节行解析 .olivadicelog，免去整文件 UTF-8 拷贝以加速大文件打开。"""
    return _parse_olivadicelog_lines(
        raw_bytes.splitlines(),
        filename=filename,
        uuid_hint=uuid_hint,
        log_name_hint=log_name_hint,
        source_path=source_path,
    )


def parse_olivadicelog_text(
    text: str,
    *,
    filename: str = '',
    uuid_hint: str = '',
    log_name_hint: str = '',
    source_path: str = '',
) -> dict[str, Any]:
    """解析 JSONL 格式 .olivadicelog 文本为统一结构化模型，兼容 3.0.54 全部字段与历史格式。"""
    return _parse_olivadicelog_lines(
        text.splitlines(),
        filename=filename,
        uuid_hint=uuid_hint,
        log_name_hint=log_name_hint,
        source_path=source_path,
    )


def _parse_trpglog_datetime(raw: str) -> float | None:
    s = raw.strip().replace('/', '-').replace('T', ' ')
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.datetime.strptime(s, fmt).timestamp()
        except ValueError:
            continue
    return None


def decode_text_bytes(raw_bytes: bytes) -> str:
    """兼容 UTF-8(含 BOM) 与旧版 GB18030/GBK 文本日志解码。"""
    for enc in ('utf-8-sig', 'utf-8', 'gb18030'):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode('utf-8', errors='replace')


def _match_trpglog_header(line: str) -> tuple[str, str, float | None, str] | None:
    """尝试把单行解析为 .trpglog 发言头，返回 (sender_name, sender_id, timestamp, time_raw)。"""
    m = TRPGLOG_HEADER_FULL_RE.match(line)
    if m:
        name = m.group(1).strip()
        sid = (m.group(2) if m.group(2) is not None else m.group(3) or '').strip()
        time_raw = m.group(4).strip()
        return name or 'N/A', sid, _parse_trpglog_datetime(time_raw), time_raw

    m = TRPGLOG_HEADER_TIME_ONLY_RE.match(line)
    if m:
        name = m.group(1).strip()
        sid = (m.group(2) if m.group(2) is not None else m.group(3) or '').strip()
        time_raw = m.group(4).strip()
        return name or 'N/A', sid, None, time_raw

    m = TRPGLOG_HEADER_NO_TIME_RE.match(line)
    if m:
        name = m.group(1).strip()
        sid = m.group(2).strip()
        return name or 'N/A', sid, None, ''

    m = TRPGLOG_HEADER_NAME_TIME_RE.match(line)
    if m:
        name = m.group(1).strip()
        time_raw = m.group(2).strip()
        return name or 'N/A', '', _parse_trpglog_datetime(time_raw), time_raw

    return None


def parse_trpglog_text(
    text: str,
    *,
    filename: str = '',
    uuid_hint: str = '',
    log_name_hint: str = '',
    source_path: str = '',
) -> dict[str, Any]:
    """解析标准 .trpglog（如 OlivaDiceLogger / QQ 聊天记录文本）为统一结构化日志模型。"""
    parsed_uuid, parsed_name, _ = parse_log_filename(filename) if filename else ('', '', '')
    log_uuid = uuid_hint or parsed_uuid
    log_name = log_name_hint or parsed_name or 'untitled'

    entries: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    speakers: dict[str, dict[str, Any]] = {}
    first_time: float | None = None
    last_time: float | None = None
    has_virtual_id = False

    cur_header: tuple[int, str, str, float | None, str] | None = None
    cur_lines: list[str] = []

    def _flush() -> None:
        nonlocal first_time, last_time, has_virtual_id
        if cur_header is None:
            return
        line_num, sname, sid, ts, time_raw = cur_header
        # 保留消息内部换行，去掉末尾因条目分隔产生的尾部空行
        body_lines = list(cur_lines)
        while body_lines and not body_lines[-1].strip():
            body_lines.pop()
        message = '\n'.join(body_lines).strip('\r\n')
        if not message:
            return

        is_virtual = sid.endswith('VIRTUALID')
        if is_virtual:
            has_virtual_id = True
        if ts is not None:
            if first_time is None or ts < first_time:
                first_time = ts
            if last_time is None or ts > last_time:
                last_time = ts

        spk_key = sid or f'name:{sname}'
        if spk_key not in speakers:
            speakers[spk_key] = {
                'key': spk_key,
                'id': sid,
                'name': sname,
                'names': [sname],
                'is_bot': False,
                'is_virtual': is_virtual,
                'source_id': '',
                'count': 0,
                'color': '',
            }
        spk = speakers[spk_key]
        spk['count'] += 1
        if sname and sname not in spk['names']:
            spk['names'].append(sname)

        entries.append(
            {
                'line_num': line_num,
                'time': ts,
                'time_raw': time_raw,
                'type': 'recv',
                'message_id': '',
                'message_ref_idx': '',
                'deleted': False,
                'dect': {'host_id': None, 'group_id': None, 'user_id': sid or None},
                'sender': {
                    'id': sid,
                    'name': sname,
                    'id_type': 'forward_virtual' if is_virtual else '',
                    'source_id': '',
                    'is_virtual': is_virtual,
                },
                'is_bot': False,
                'message': message,
                'color': '',
                'raw': None,
            }
        )

    for line_num, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.rstrip('\r')
        hdr = _match_trpglog_header(stripped) if stripped.strip() else None
        if hdr is not None:
            _flush()
            cur_header = (line_num, hdr[0], hdr[1], hdr[2], hdr[3])
            cur_lines = []
        elif cur_header is not None:
            cur_lines.append(stripped)
        elif stripped.strip():
            # 文件开头尚未匹配到发言头前的孤立非空行记入告警
            if len(warnings) < 50:
                warnings.append({'line': line_num, 'reason': '未匹配到发言头，已跳过', 'preview': stripped[:80]})

    _flush()

    if not entries:
        raise ValueError('未能从该 .trpglog 文件中识别到任何聊天记录（请确认为标准 昵称(ID) 时间 换行正文 格式）')

    duration_sec = 0.0
    if first_time is not None and last_time is not None and last_time >= first_time:
        duration_sec = last_time - first_time

    return {
        'source_kind': 'trpglog',
        'source_path': source_path,
        'filename': filename,
        'uuid': log_uuid,
        'log_name': log_name,
        'duration_sec': duration_sec,
        'recorded_duration_sec': duration_sec,
        'first_time': first_time,
        'last_time': last_time,
        'total_entries': len(entries),
        'active_entries': len(entries),
        'deleted_count': 0,
        'group_ids': [],
        'host_ids': [],
        'has_virtual_id': has_virtual_id,
        'has_private_reply': False,
        'speakers': list(speakers.values()),
        'entries': entries,
        'warnings': warnings,
        'stats': None,
    }


def _read_live_memory_status(log_uuid: str) -> dict[str, Any] | None:
    """尝试只读获取运行中 OlivaDiceCore 内存里的 logStatus[log_uuid]（不修改 Core 状态）。"""
    if not log_uuid:
        return None
    core_mod = sys.modules.get('OlivaDiceCore')
    user_cfg = getattr(core_mod, 'userConfig', None) if core_mod is not None else None
    data = getattr(user_cfg, 'dictUserConfigData', None)
    if not isinstance(data, dict):
        return None
    best: dict[str, Any] | None = None
    best_total = -1
    try:
        for bot_map in list(data.values()):
            if not isinstance(bot_map, dict):
                continue
            for cfg in list(bot_map.values()):
                if not isinstance(cfg, dict) or cfg.get('userType') != 'group':
                    continue
                note = cfg.get('configNote')
                if not isinstance(note, dict):
                    continue
                log_status = note.get('logStatus')
                if not isinstance(log_status, dict) or log_uuid not in log_status:
                    continue
                candidate = log_status[log_uuid]
                if not isinstance(candidate, dict) or not candidate:
                    continue
                total = _count_status_checks(candidate)
                if total > best_total:
                    best = copy.deepcopy(candidate)
                    best_total = total
    except Exception:
        return None
    return best


def _count_status_checks(status_raw: dict[str, Any]) -> int:
    total = 0
    for udata in status_raw.values():
        if not isinstance(udata, dict):
            continue
        cards = udata.get('人物卡')
        if not isinstance(cards, dict):
            continue
        for cdata in cards.values():
            if not isinstance(cdata, dict):
                continue
            for bucket in ('成功', '失败'):
                skills = cdata.get(bucket)
                if isinstance(skills, dict):
                    total += sum(int(v) for v in skills.values() if isinstance(v, (int, float)))
    return total


def normalize_status_data(
    status_raw: dict[str, Any] | None,
    speaker_name_map: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """将 status_<uuid>.json 规范化为便于前端与导出引擎展示的统计汇总。"""
    if not isinstance(status_raw, dict) or not status_raw:
        return None
    name_map = speaker_name_map or {}
    rows: list[dict[str, Any]] = []
    total_success = 0
    total_fail = 0

    for user_hash, udata in status_raw.items():
        if not isinstance(udata, dict):
            continue
        uid = str(udata.get('id') or '')
        uname = name_map.get(uid) or uid or str(user_hash)[:8]
        cards = udata.get('人物卡')
        if not isinstance(cards, dict):
            continue
        for pc_name, cdata in cards.items():
            if not isinstance(cdata, dict):
                continue
            succ_map = {
                str(k): int(v)
                for k, v in (cdata.get('成功') or {}).items()
                if isinstance(v, (int, float)) and int(v) > 0
            }
            fail_map = {
                str(k): int(v)
                for k, v in (cdata.get('失败') or {}).items()
                if isinstance(v, (int, float)) and int(v) > 0
            }
            succ_cnt = sum(succ_map.values())
            fail_cnt = sum(fail_map.values())
            total = succ_cnt + fail_cnt
            if total <= 0:
                continue
            rate = round(succ_cnt * 100.0 / total, 1)
            total_success += succ_cnt
            total_fail += fail_cnt
            rows.append(
                {
                    'user_id': uid,
                    'user_name': uname,
                    'pc_name': str(pc_name),
                    'success_count': succ_cnt,
                    'fail_count': fail_cnt,
                    'total_count': total,
                    'success_rate': rate,
                    'success_skills': succ_map,
                    'fail_skills': fail_map,
                }
            )

    if not rows:
        return None
    grand_total = total_success + total_fail
    return {
        'rows': rows,
        'total_success': total_success,
        'total_fail': total_fail,
        'total_checks': grand_total,
        'success_rate': round(total_success * 100.0 / grand_total, 1) if grand_total else 0.0,
        'raw': status_raw,
    }


def load_status_for_log(
    log_dir: Path | None,
    log_uuid: str,
    *,
    include_live_memory: bool = True,
    speaker_name_map: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    if not log_uuid:
        return None
    disk_raw: dict[str, Any] | None = None
    if log_dir is not None:
        status_file = log_dir / f'status_{log_uuid}.json'
        if status_file.is_file():
            try:
                loaded = json.loads(status_file.read_text(encoding='utf-8'))
                if isinstance(loaded, dict) and loaded:
                    disk_raw = loaded
            except (OSError, ValueError):
                disk_raw = None

    mem_raw = _read_live_memory_status(log_uuid) if include_live_memory else None
    chosen = disk_raw
    if mem_raw is not None:
        if disk_raw is None or _count_status_checks(mem_raw) >= _count_status_checks(disk_raw):
            chosen = mem_raw
    return normalize_status_data(chosen, speaker_name_map=speaker_name_map)


def merge_status_raw(raw_list: list[dict[str, Any]]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        for uhash, udata in item.items():
            if not isinstance(udata, dict):
                continue
            target_u = merged.setdefault(uhash, {'id': str(udata.get('id') or ''), '人物卡': {}})
            cards = udata.get('人物卡')
            if not isinstance(cards, dict):
                continue
            for pc_name, cdata in cards.items():
                if not isinstance(cdata, dict):
                    continue
                target_c = target_u['人物卡'].setdefault(pc_name, {'成功': {}, '失败': {}})
                for bucket in ('成功', '失败'):
                    skills = cdata.get(bucket)
                    if not isinstance(skills, dict):
                        continue
                    for skill, cnt in skills.items():
                        if isinstance(cnt, (int, float)):
                            target_c[bucket][skill] = target_c[bucket].get(skill, 0) + int(cnt)
    return merged


def reorder_reply_pairs(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """修正同 message_id 下 reply 偶发排在触发 recv 之前的顺序（差距 <= 3 秒），短路径适配 50w+ 条日志。"""
    n = len(entries)
    if n < 2:
        return list(entries)
    result = list(entries)
    i = 0
    limit = n - 1
    while i < limit:
        curr = result[i]
        ctype = curr.get('type')
        if ctype == 'reply' or ctype == 'reply_private':
            nxt = result[i + 1]
            if nxt.get('type') == 'recv':
                mid_a = curr.get('message_id')
                if mid_a and mid_a == nxt.get('message_id'):
                    ta = curr.get('time')
                    tb = nxt.get('time')
                    if ta is None or tb is None or abs(tb - ta) <= 3.0:
                        result[i], result[i + 1] = nxt, curr
                        i += 2
                        continue
        i += 1
    return result


def merge_parsed_logs(
    parsed_logs: list[dict[str, Any]],
    *,
    dedupe: bool = True,
    reorder_pairs: bool = True,
    merged_name: str = '',
    merge_mode: str = 'chronological',
) -> dict[str, Any]:
    """合并多份已解析日志：支持线性时间合并（chronological）与按队列顺序拼接合并（append），零深拷贝适配 7w+ 条日志。"""
    if not parsed_logs:
        raise ValueError('至少需要选择 1 份日志进行合并')

    mode = 'append' if str(merge_mode or '').strip().lower() == 'append' else 'chronological'
    warnings: list[dict[str, Any]] = []
    total_duration = 0.0
    status_raws: list[dict[str, Any]] = []
    group_ids: list[str] = []
    host_ids: list[str] = []
    group_set: set[str] = set()
    host_set: set[str] = set()

    ordered_entries: list[dict[str, Any]] = []
    tagged: list[tuple[float, int, int, int, dict[str, Any]]] = []

    for src_idx, plog in enumerate(parsed_logs):
        total_duration += float(plog.get('duration_sec') or 0)
        warnings.extend(plog.get('warnings') or [])
        if isinstance(plog.get('stats'), dict) and isinstance(plog['stats'].get('raw'), dict):
            status_raws.append(plog['stats']['raw'])
        for gid in plog.get('group_ids') or []:
            if gid not in group_set:
                group_set.add(gid)
                group_ids.append(gid)
        for hid in plog.get('host_ids') or []:
            if hid not in host_set:
                host_set.add(hid)
                host_ids.append(hid)

        src_entries = plog.get('entries') or []
        if mode == 'append':
            ordered_entries.extend(src_entries)
        else:
            # 线性时间模式：若某条缺失时间戳，顺延前一条已知时间戳，避免整条飞到文末
            carry_ts = float(plog['first_time']) if plog.get('first_time') is not None else float('inf')
            for entry_idx, entry in enumerate(src_entries):
                ts = entry.get('time')
                if ts is not None:
                    sort_ts = float(ts)
                    carry_ts = sort_ts
                else:
                    sort_ts = carry_ts
                type_rank = 0 if entry.get('type') == 'recv' else 1
                tagged.append((sort_ts, type_rank, src_idx, entry_idx, entry))

    if mode == 'chronological':
        tagged.sort(key=operator.itemgetter(0, 1, 2, 3))
        ordered_entries = [item[4] for item in tagged]

    total_before_dedupe = len(ordered_entries)
    if dedupe:
        merged_entries: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str, str, str]] = set()
        for entry in ordered_entries:
            mid = entry.get('message_id') or ''
            if mid:
                dedupe_key = (
                    mid,
                    str(entry.get('type') or ''),
                    str(entry.get('sender', {}).get('id') or ''),
                    str(entry.get('message') or ''),
                )
                if dedupe_key in seen_keys:
                    continue
                seen_keys.add(dedupe_key)
            merged_entries.append(entry)
    else:
        merged_entries = ordered_entries

    if reorder_pairs:
        merged_entries = reorder_reply_pairs(merged_entries)

    # 重算合并后的时间边界、发言人与删除数：无去重剔除时直接 O(K*S) 聚合各源元数据，适配 50w+ 条日志极速合并
    first_time: float | None = None
    last_time: float | None = None
    deleted_count = 0
    speakers: dict[str, dict[str, Any]] = {}
    has_virtual_id = False
    has_private_reply = False

    if len(merged_entries) == total_before_dedupe:
        for plog in parsed_logs:
            p_first = plog.get('first_time')
            p_last = plog.get('last_time')
            if p_first is not None and (first_time is None or p_first < first_time):
                first_time = p_first
            if p_last is not None and (last_time is None or p_last > last_time):
                last_time = p_last
            deleted_count += int(plog.get('deleted_count') or 0)
            if plog.get('has_virtual_id'):
                has_virtual_id = True
            if plog.get('has_private_reply'):
                has_private_reply = True
            for pspk in plog.get('speakers') or []:
                spk_key = str(pspk.get('key') or pspk.get('id') or f"name:{pspk.get('name') or 'N/A'}")
                if spk_key not in speakers:
                    speakers[spk_key] = {
                        'key': spk_key,
                        'id': str(pspk.get('id') or ''),
                        'name': str(pspk.get('name') or 'N/A'),
                        'names': list(pspk.get('names') or [str(pspk.get('name') or 'N/A')]),
                        'is_bot': bool(pspk.get('is_bot')),
                        'is_virtual': bool(pspk.get('is_virtual')),
                        'source_id': str(pspk.get('source_id') or ''),
                        'count': int(pspk.get('count') or 0),
                        'color': str(pspk.get('color') or ''),
                    }
                else:
                    dst_spk = speakers[spk_key]
                    dst_spk['count'] += int(pspk.get('count') or 0)
                    for nm in pspk.get('names') or []:
                        if nm and nm not in dst_spk['names']:
                            dst_spk['names'].append(nm)
                    if pspk.get('is_bot'):
                        dst_spk['is_bot'] = True
                    if not dst_spk['color'] and pspk.get('color'):
                        dst_spk['color'] = str(pspk['color'])
    else:
        for entry in merged_entries:
            ts = entry.get('time')
            if ts is not None:
                if first_time is None or ts < first_time:
                    first_time = ts
                if last_time is None or ts > last_time:
                    last_time = ts
            if entry.get('deleted'):
                deleted_count += 1
            sender = entry.get('sender') or {}
            sid = str(sender.get('id') or '')
            sname = str(sender.get('name') or 'N/A')
            is_virtual = bool(sender.get('is_virtual'))
            if is_virtual:
                has_virtual_id = True
            if entry.get('type') == 'reply_private':
                has_private_reply = True
            is_bot = bool(entry.get('is_bot'))
            spk_key = sid or f'name:{sname}'
            if spk_key not in speakers:
                speakers[spk_key] = {
                    'key': spk_key,
                    'id': sid,
                    'name': sname,
                    'names': [sname],
                    'is_bot': is_bot,
                    'is_virtual': is_virtual,
                    'source_id': str(sender.get('source_id') or ''),
                    'count': 0,
                    'color': str(entry.get('color') or ''),
                }
            spk = speakers[spk_key]
            if not entry.get('deleted'):
                spk['count'] += 1
            if sname and sname not in spk['names']:
                spk['names'].append(sname)
            if is_bot:
                spk['is_bot'] = True

    default_name = merged_name.strip() if merged_name else f"{parsed_logs[0].get('log_name', 'merged')}_merged"
    new_uuid = str(uuid_lib.uuid4())
    name_map = {s['id']: s['name'] for s in speakers.values() if s['id']}
    merged_stats = (
        normalize_status_data(merge_status_raw(status_raws), speaker_name_map=name_map) if status_raws else None
    )

    return {
        'source_kind': 'merged',
        'merge_mode': mode,
        'source_path': '',
        'filename': f'log_{new_uuid}_{default_name}.olivadicelog',
        'uuid': new_uuid,
        'log_name': default_name,
        'duration_sec': total_duration,
        'recorded_duration_sec': total_duration,
        'first_time': first_time,
        'last_time': last_time,
        'total_entries': len(merged_entries),
        'active_entries': len(merged_entries) - deleted_count,
        'deleted_count': deleted_count,
        'group_ids': group_ids,
        'host_ids': host_ids,
        'has_virtual_id': has_virtual_id,
        'has_private_reply': has_private_reply,
        'speakers': list(speakers.values()),
        'entries': merged_entries,
        'warnings': warnings,
        'stats': merged_stats,
        'merged_from': [
            {'uuid': p.get('uuid', ''), 'log_name': p.get('log_name', ''), 'filename': p.get('filename', '')}
            for p in parsed_logs
        ],
    }


def serialize_olivadicelog(parsed_log: dict[str, Any]) -> bytes:
    """将结构化日志（如合并结果）重新序列化为标准 OlivaDiceLogger 3.0.54 JSONL 字节流。"""
    lines: list[str] = [
        json.dumps({'type': 'log_total_duration', 'total_time': parsed_log.get('duration_sec', 0)}, ensure_ascii=False)
    ]
    for entry in parsed_log.get('entries') or []:
        raw = entry.get('raw')
        if isinstance(raw, dict) and raw:
            lines.append(json.dumps(raw, ensure_ascii=False))
            continue
        sender = entry.get('sender') or {}
        sender_obj: dict[str, Any] = {'id': sender.get('id', -1), 'name': sender.get('name', 'N/A')}
        if sender.get('id_type'):
            sender_obj['id_type'] = sender['id_type']
        if sender.get('source_id'):
            sender_obj['source_id'] = sender['source_id']
        obj = {
            'time': int(entry['time']) if entry.get('time') is not None else 0,
            'type': entry.get('type', 'recv'),
            'message_id': entry.get('message_id') or None,
            'message_ref_idx': entry.get('message_ref_idx') or None,
            'deleted': bool(entry.get('deleted', False)),
            'dect': entry.get('dect') or {'host_id': None, 'group_id': None, 'user_id': None},
            'sender': sender_obj,
            'message': entry.get('message', ''),
        }
        lines.append(json.dumps(obj, ensure_ascii=False))
    return ('\n'.join(lines) + '\n').encode('utf-8')
