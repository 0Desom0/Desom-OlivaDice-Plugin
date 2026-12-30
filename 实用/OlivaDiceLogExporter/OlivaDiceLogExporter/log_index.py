"""多数据源日志扫描、SQLite 持久化增量缓存、渐进秒开索引与自由粒度时间（秒·天·月·年）检索。"""

from __future__ import annotations

import calendar
import datetime
import json
import os
import re
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import config_store, log_parser

DEFAULT_LIVE_LOG_DIR = Path('./plugin/data/OlivaDice/unity/logger')
DEFAULT_INDEX_CACHE_DB = config_store.DEFAULT_DATA_DIR / 'index_cache.sqlite3'

# 目录快照短缓存（秒）：正常翻页/筛选/排序免重复系统调用；点击刷新或写盘后自动失效
DIR_SNAPSHOT_TTL_SEC = 3.0
# SQLite 索引条目版本号：v2 起全量保留全部发言人姓名（不再截断前 12 位）
INDEX_SCHEMA_VERSION = 2
# 当单次冷扫描未命中缓存文件超过阈值时，先对最新若干份做首尾 8KB 秒开摘要，其余用 stat 占位并后台异步补全
PROVISIONAL_FILE_THRESHOLD = 24
PROVISIONAL_BYTES_THRESHOLD = 6 * 1024 * 1024
PROVISIONAL_QUICK_SEEK_LIMIT = 80
QUICK_SEEK_BYTES = 8192

# 匹配精确到年、月、日、时、分、秒的时间表达式
TIME_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ('second', re.compile(r'^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})[ T](\d{1,2}):(\d{1,2}):(\d{1,2})$')),
    ('minute', re.compile(r'^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})[ T](\d{1,2}):(\d{1,2})$')),
    ('hour', re.compile(r'^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})[ T](\d{1,2})$')),
    ('day', re.compile(r'^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$')),
    ('month', re.compile(r'^(\d{4})[-/.](\d{1,2})$')),
    ('year', re.compile(r'^(\d{4})$')),
]
RANGE_SPLIT_RE = re.compile(r'\s*(?:~|～|\s+to\s+|\s+到\s+|\s+至\s+)\s*', re.IGNORECASE)

# 字节级快速扫描正则（只在 "message": 之前的元信息前缀中匹配，跳过巨型正文以提速冷扫描）
_RE_TIME_B = re.compile(rb'"time"\s*:\s*(\d+(?:\.\d+)?)')
_RE_GRP_B = re.compile(rb'"group_id"\s*:\s*(?:"([^"]*)"|(\d+))')
_RE_HOST_B = re.compile(rb'"host_id"\s*:\s*(?:"([^"]*)"|(\d+))')
_RE_SENDER_B = re.compile(rb'"sender"\s*:\s*\{([^}]{1,400})\}')
_RE_SID_B = re.compile(rb'"id"\s*:\s*(?:"([^"]*)"|(-?\d+))')
_RE_SNAME_B = re.compile(rb'"name"\s*:\s*"((?:[^"\\]|\\.)*)"')


def resolve_live_log_dir() -> Path:
    """自动探测当前运行的 OlivaDiceLogger / OlivaDiceCore 实时日志目录，未加载时回退默认路径。"""
    logger_mod = sys.modules.get('OlivaDiceLogger')
    logger_data = getattr(logger_mod, 'data', None) if logger_mod is not None else None
    data_path = getattr(logger_data, 'dataPath', None)
    log_sub = getattr(logger_data, 'dataLogPath', None)
    if isinstance(data_path, str) and data_path and isinstance(log_sub, str) and log_sub:
        return Path(data_path + log_sub)

    core_mod = sys.modules.get('OlivaDiceCore')
    core_data = getattr(core_mod, 'data', None) if core_mod is not None else None
    root = getattr(core_data, 'dataDirRoot', None)
    if isinstance(root, str) and root:
        return Path(root) / 'unity' / 'logger'

    return DEFAULT_LIVE_LOG_DIR


def parse_time_bound(text: str) -> tuple[float, float, str]:
    """将任意精度时间字符串（年/月/日/时/分/秒或 Unix 时间戳）展开为本地时区闭区间 [start_ts, end_ts]。"""
    raw = (text or '').strip()
    if not raw:
        raise ValueError('时间表达式不能为空')

    if re.match(r'^\d{10}(?:\.\d+)?$', raw):
        ts = float(raw)
        return ts, ts, log_parser.format_timestamp(ts)
    if re.match(r'^\d{13}$', raw):
        ts = float(raw) / 1000.0
        return ts, ts, log_parser.format_timestamp(ts)

    for granularity, pattern in TIME_PATTERNS:
        m = pattern.match(raw)
        if not m:
            continue
        nums = [int(x) for x in m.groups()]
        try:
            if granularity == 'year':
                y = nums[0]
                start_dt = datetime.datetime(y, 1, 1, 0, 0, 0)
                end_dt = datetime.datetime(y, 12, 31, 23, 59, 59)
            elif granularity == 'month':
                y, mo = nums
                last_day = calendar.monthrange(y, mo)[1]
                start_dt = datetime.datetime(y, mo, 1, 0, 0, 0)
                end_dt = datetime.datetime(y, mo, last_day, 23, 59, 59)
            elif granularity == 'day':
                y, mo, d = nums
                start_dt = datetime.datetime(y, mo, d, 0, 0, 0)
                end_dt = datetime.datetime(y, mo, d, 23, 59, 59)
            elif granularity == 'hour':
                y, mo, d, h = nums
                start_dt = datetime.datetime(y, mo, d, h, 0, 0)
                end_dt = datetime.datetime(y, mo, d, h, 59, 59)
            elif granularity == 'minute':
                y, mo, d, h, mi = nums
                start_dt = datetime.datetime(y, mo, d, h, mi, 0)
                end_dt = datetime.datetime(y, mo, d, h, mi, 59)
            else:
                y, mo, d, h, mi, s = nums
                start_dt = datetime.datetime(y, mo, d, h, mi, s)
                end_dt = start_dt
        except ValueError as exc:
            raise ValueError(f'时间值不合法（{raw}）：{exc}') from None
        return start_dt.timestamp(), end_dt.timestamp(), raw

    raise ValueError(
        f'无法识别的时间格式：{raw}。支持如 2026、2026-01、2026-01-18、2026-01-18 14:30 或 2026-01-18 14:30:25'
    )


def parse_flexible_time_range(
    start_text: str = '',
    end_text: str = '',
    range_text: str = '',
) -> tuple[float | None, float | None]:
    """解析单框区间（如 '2026-01 ~ 2026-03' / '2026-01-18'）或双框起止时间，返回 (start_ts, end_ts)。"""
    s_txt = (start_text or '').strip()
    e_txt = (end_text or '').strip()
    r_txt = (range_text or '').strip()

    if r_txt and not s_txt and not e_txt:
        parts = RANGE_SPLIT_RE.split(r_txt, maxsplit=1)
        if len(parts) == 2:
            s_txt, e_txt = parts[0].strip(), parts[1].strip()
        else:
            start_ts, end_ts, _ = parse_time_bound(r_txt)
            return start_ts, end_ts

    start_ts: float | None = None
    end_ts: float | None = None
    if s_txt:
        start_ts, _, _ = parse_time_bound(s_txt)
    if e_txt:
        _, end_ts, _ = parse_time_bound(e_txt)
    if start_ts is not None and end_ts is not None and start_ts > end_ts:
        raise ValueError('开始时间不能晚于结束时间')
    return start_ts, end_ts


def _extract_regex_str(match: re.Match[bytes] | None) -> str:
    """安全提取正则双分支（引号字符串/数字）匹配值，避免空字符串 group(1)=b'' 回退到 None 导致崩溃。"""
    if match is None:
        return ''
    raw = match.group(1)
    if raw is None:
        raw = match.group(2)
    if not raw:
        return ''
    return raw.decode('utf-8', 'replace')


def _stat_only_entry(
    file_path: Path,
    stat_res: os.stat_result,
    *,
    rel_path: str,
    has_trpglog: bool,
    trpglog_size: int,
    has_status: bool,
) -> dict[str, Any]:
    """零文件打开成本的 stat 占位摘要（用于冷启动超百份旧日志的瞬时首屏占位，后台线程随后补全）。"""
    log_uuid, log_name, _ = log_parser.parse_log_filename(file_path.name)
    mtime = float(stat_res.st_mtime)
    return {
        'file_name': file_path.name,
        'rel_path': rel_path,
        'full_path': str(file_path),
        'uuid': log_uuid,
        'log_name': log_name,
        'file_size': stat_res.st_size,
        'mtime': mtime,
        'total_lines': 0,
        'active_lines': 0,
        'deleted_lines': 0,
        'bad_lines': 0,
        'duration_sec': 0.0,
        'duration_text': '0s',
        'first_time': None,
        'last_time': None,
        'first_time_text': '',
        'last_time_text': log_parser.format_timestamp(mtime),
        'group_ids': [],
        'host_ids': [],
        'speaker_count': 0,
        'speaker_names': [],
        'has_trpglog': has_trpglog,
        'trpglog_size': trpglog_size,
        'has_status': has_status,
        'has_virtual_id': False,
        'has_private_reply': False,
        'provisional': True,
    }


def _quick_head_tail_entry(
    file_path: Path,
    stat_res: os.stat_result,
    *,
    rel_path: str,
    has_trpglog: bool,
    trpglog_size: int,
    has_status: bool,
) -> dict[str, Any]:
    """仅读取文件首尾各 8KB 构建毫秒级临时摘要（用于首次冷启动最新日志秒开首屏）。"""
    log_uuid, log_name, _ = log_parser.parse_log_filename(file_path.name)
    first_time: float | None = None
    last_time: float | None = None
    recorded_duration = 0.0
    groups: set[str] = set()
    hosts: set[str] = set()
    sample_chunks: list[bytes] = []

    try:
        with open(file_path, 'rb') as f:
            head = f.read(QUICK_SEEK_BYTES)
            sample_chunks.append(head)
            if stat_res.st_size > QUICK_SEEK_BYTES:
                f.seek(max(0, stat_res.st_size - QUICK_SEEK_BYTES))
                tail = f.read(QUICK_SEEK_BYTES)
                sample_chunks.append(tail)
    except OSError:
        sample_chunks = []

    for chunk in sample_chunks:
        for bline in chunk.splitlines():
            b = bline.strip()
            if not b or b[0] != 123 or b[-1] != 125:
                continue
            if b'"log_total_duration"' in b:
                try:
                    obj = json.loads(b)
                    if isinstance(obj, dict) and obj.get('type') == 'log_total_duration':
                        d = float(obj.get('total_time', 0) or 0)
                        if d > recorded_duration:
                            recorded_duration = d
                        continue
                except (ValueError, TypeError):
                    continue
            mpos = b.find(b'"message":')
            scan_end = mpos if mpos > 0 else min(len(b), 512)
            mt = _RE_TIME_B.search(b, 0, min(scan_end, 220))
            if mt:
                ts = float(mt.group(1))
                if ts > 0:
                    if first_time is None or ts < first_time:
                        first_time = ts
                    if last_time is None or ts > last_time:
                        last_time = ts
            gval = _extract_regex_str(_RE_GRP_B.search(b, 0, scan_end))
            if gval:
                groups.add(gval)
            hval = _extract_regex_str(_RE_HOST_B.search(b, 0, scan_end))
            if hval:
                hosts.add(hval)

    effective_duration = recorded_duration
    if effective_duration <= 0 and first_time is not None and last_time is not None and last_time >= first_time:
        effective_duration = last_time - first_time

    return {
        'file_name': file_path.name,
        'rel_path': rel_path,
        'full_path': str(file_path),
        'uuid': log_uuid,
        'log_name': log_name,
        'file_size': stat_res.st_size,
        'mtime': float(stat_res.st_mtime),
        'total_lines': 0,
        'active_lines': 0,
        'deleted_lines': 0,
        'bad_lines': 0,
        'duration_sec': effective_duration,
        'duration_text': log_parser.format_duration(effective_duration),
        'first_time': first_time,
        'last_time': last_time,
        'first_time_text': log_parser.format_timestamp(first_time),
        'last_time_text': log_parser.format_timestamp(last_time),
        'group_ids': sorted(groups),
        'host_ids': sorted(hosts),
        'speaker_count': 0,
        'speaker_names': [],
        'has_trpglog': has_trpglog,
        'trpglog_size': trpglog_size,
        'has_status': has_status,
        'has_virtual_id': False,
        'has_private_reply': False,
        'provisional': True,
    }


def _scan_single_olivadicelog(
    file_path: Path,
    stat_res: os.stat_result,
    *,
    has_trpglog: bool | None = None,
    trpglog_size: int | None = None,
    has_status: bool | None = None,
) -> dict[str, Any]:
    """高性能扫描单份 .olivadicelog 提取索引摘要（零拷贝前缀定位 + 重复 sender/dect 字节片去重缓存）。"""
    log_uuid, log_name, _ = log_parser.parse_log_filename(file_path.name)
    recorded_duration = 0.0
    first_time: float | None = None
    last_time: float | None = None
    total_lines = 0
    deleted_lines = 0
    bad_lines = 0
    groups: set[str] = set()
    hosts: set[str] = set()
    speakers: dict[str, str] = {}
    seen_dect_raw: set[bytes] = set()
    seen_sender_raw: set[bytes] = set()

    raw_bytes = log_parser.safe_read_olivadicelog_bytes(file_path)
    has_virtual_id = b'VIRTUALID' in raw_bytes or b'forward_virtual' in raw_bytes
    has_private_reply = False
    maybe_private = b'"reply_private"' in raw_bytes
    maybe_deleted = b'"deleted"' in raw_bytes and b'true' in raw_bytes
    maybe_duration = b'"log_total_duration"' in raw_bytes
    loads = json.loads

    for raw_line in raw_bytes.splitlines():
        b = raw_line.strip()
        if not b or b == b'{}':
            continue
        if b[0] != 123 or b[-1] != 125:
            bad_lines += 1
            continue

        if maybe_duration and b'"log_total_duration"' in b:
            try:
                obj = loads(b)
                if isinstance(obj, dict) and obj.get('type') == 'log_total_duration':
                    dur = float(obj.get('total_time', 0) or 0)
                    if dur > recorded_duration:
                        recorded_duration = dur
                    continue
            except (ValueError, TypeError):
                bad_lines += 1
                continue

        mpos = b.find(b'"message":')
        if mpos <= 0:
            # 非标准字段排列或异常对象时回退精确 JSON 解析，确保 bad_lines 与字段 100% 准确
            try:
                obj = loads(b)
            except ValueError:
                bad_lines += 1
                continue
            if not isinstance(obj, dict) or not obj:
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
            total_lines += 1
            if obj.get('deleted') is True:
                deleted_lines += 1
            if rec_type == 'reply_private':
                has_private_reply = True
            ts = log_parser._coerce_timestamp(obj.get('time'))
            if ts is not None:
                if first_time is None or ts < first_time:
                    first_time = ts
                if last_time is None or ts > last_time:
                    last_time = ts
            dect = obj.get('dect')
            if isinstance(dect, dict):
                if dect.get('group_id') is not None:
                    gval = str(dect['group_id'])
                    if gval:
                        groups.add(gval)
                if dect.get('host_id') is not None:
                    hval = str(dect['host_id'])
                    if hval:
                        hosts.add(hval)
            sender = obj.get('sender')
            if isinstance(sender, dict):
                sid = '' if sender.get('id') is None else str(sender['id'])
                sname = str(sender.get('name', 'N/A'))
                if sid or sname:
                    speakers[sid or f'name:{sname}'] = sname
            continue

        total_lines += 1
        if maybe_deleted:
            if b.find(b'"deleted": false', 0, mpos) != -1 or b.find(b'"deleted":false', 0, mpos) != -1:
                pass
            elif b.find(b'"deleted": true', 0, mpos) != -1 or b.find(b'"deleted":true', 0, mpos) != -1:
                deleted_lines += 1
            elif b.find(b'"deleted"', 0, mpos) != -1 or b.find(b'"deleted"', mpos) != -1:
                try:
                    if loads(b).get('deleted') is True:
                        deleted_lines += 1
                except ValueError:
                    pass
        if maybe_private and not has_private_reply and b.find(b'"reply_private"', 0, mpos) != -1:
            has_private_reply = True

        # 时间戳快路径：标准格式首字段即为 {"time": 1785172770, ...}，免正则提取
        ts_val: float | None = None
        if len(b) >= 20 and b.startswith(b'{"time": ') and b[19] == 44 and b[9:19].isdigit():
            ts_val = float(int(b[9:19]))
        else:
            mt = _RE_TIME_B.search(b, 0, mpos)
            if mt:
                cand = float(mt.group(1))
                if cand > 0:
                    ts_val = cand
        if ts_val is not None:
            if first_time is None or ts_val < first_time:
                first_time = ts_val
            if last_time is None or ts_val > last_time:
                last_time = ts_val

        # dect 去重快路径：单份日志仅有少数独立 (group_id, host_id, user_id) 字节片段，99.9% 行 O(1) 跳过
        dpos = b.find(b'"dect": {', 0, mpos)
        if dpos != -1:
            dstart = dpos + 8
            dend = b.find(b'}', dstart, mpos)
            if dend != -1:
                db = b[dstart : dend + 1]
                if db not in seen_dect_raw:
                    seen_dect_raw.add(db)
                    try:
                        dobj = loads(db)
                        if isinstance(dobj, dict):
                            if dobj.get('group_id') is not None:
                                gval = str(dobj['group_id'])
                                if gval:
                                    groups.add(gval)
                            if dobj.get('host_id') is not None:
                                hval = str(dobj['host_id'])
                                if hval:
                                    hosts.add(hval)
                    except ValueError:
                        gval = _extract_regex_str(_RE_GRP_B.search(b, dstart, mpos))
                        if gval:
                            groups.add(gval)
                        hval = _extract_regex_str(_RE_HOST_B.search(b, dstart, mpos))
                        if hval:
                            hosts.add(hval)
        else:
            if len(groups) < 8:
                gval = _extract_regex_str(_RE_GRP_B.search(b, 0, mpos))
                if gval:
                    groups.add(gval)
            if len(hosts) < 8:
                hval = _extract_regex_str(_RE_HOST_B.search(b, 0, mpos))
                if hval:
                    hosts.add(hval)

        # sender 去重快路径：同样对完全相同的 sender 字节片 O(1) 跳过，新角色用精确 json.loads 解析
        spos = b.find(b'"sender": {', 0, mpos)
        s_off = 10
        if spos == -1:
            spos = b.find(b'"sender":{', 0, mpos)
            s_off = 9
        if spos != -1:
            sstart = spos + s_off
            send_end = b.rfind(b'}', sstart, mpos)
            if send_end != -1:
                sb = b[sstart : send_end + 1]
                if sb not in seen_sender_raw:
                    seen_sender_raw.add(sb)
                    sobj: Any = None
                    try:
                        sobj = loads(sb)
                    except ValueError:
                        try:
                            full_obj = loads(b)
                            if isinstance(full_obj, dict):
                                sobj = full_obj.get('sender')
                        except ValueError:
                            sobj = None
                    if isinstance(sobj, dict):
                        sid = '' if sobj.get('id') is None else str(sobj['id'])
                        sname = str(sobj.get('name', 'N/A'))
                        if sid or sname:
                            speakers[sid or f'name:{sname}'] = sname
        else:
            ms = _RE_SENDER_B.search(b, 0, mpos)
            if ms:
                sb = ms.group(1)
                if sb not in seen_sender_raw:
                    seen_sender_raw.add(sb)
                    sid = _extract_regex_str(_RE_SID_B.search(sb))
                    mnm = _RE_SNAME_B.search(sb)
                    if mnm:
                        raw_nm = mnm.group(1)
                        if b'\\' in raw_nm:
                            try:
                                sname = loads(b'"' + raw_nm + b'"')
                            except ValueError:
                                sname = raw_nm.decode('utf-8', 'replace')
                        else:
                            sname = raw_nm.decode('utf-8', 'replace')
                    else:
                        sname = 'N/A'
                    if sid or sname:
                        speakers[sid or f'name:{sname}'] = sname

    effective_duration = recorded_duration
    if effective_duration <= 0 and first_time is not None and last_time is not None and last_time >= first_time:
        effective_duration = last_time - first_time

    fallback_mtime = float(stat_res.st_mtime)
    if has_trpglog is None or trpglog_size is None:
        trpg_path = file_path.with_suffix('.trpglog')
        has_trpglog = trpg_path.is_file()
        trpglog_size = trpg_path.stat().st_size if has_trpglog else 0
    if has_status is None:
        status_path = file_path.parent / f'status_{log_uuid}.json' if log_uuid else None
        has_status = bool(status_path and status_path.is_file())

    return {
        'file_name': file_path.name,
        'rel_path': file_path.name,
        'full_path': str(file_path),
        'uuid': log_uuid,
        'log_name': log_name,
        'file_size': stat_res.st_size,
        'mtime': fallback_mtime,
        'total_lines': total_lines,
        'active_lines': total_lines - deleted_lines,
        'deleted_lines': deleted_lines,
        'bad_lines': bad_lines,
        'duration_sec': effective_duration,
        'duration_text': log_parser.format_duration(effective_duration),
        'first_time': first_time,
        'last_time': last_time,
        'first_time_text': log_parser.format_timestamp(first_time),
        'last_time_text': log_parser.format_timestamp(last_time),
        'group_ids': sorted(groups),
        'host_ids': sorted(hosts),
        'speaker_count': len(speakers),
        'speaker_names': list(dict.fromkeys(speakers.values())),
        'index_version': INDEX_SCHEMA_VERSION,
        'has_trpglog': bool(has_trpglog),
        'trpglog_size': int(trpglog_size or 0),
        'has_status': bool(has_status),
        'has_virtual_id': has_virtual_id,
        'has_private_reply': has_private_reply,
        'provisional': False,
    }


def _collect_dir_entries(root_resolved: Path) -> list[tuple[Path, str, os.stat_result, bool, int, bool]]:
    """单遍递归 os.scandir 收集全部 .olivadicelog 及其伴生 .trpglog / status_*.json 状态。"""
    results: list[tuple[Path, str, os.stat_result, bool, int, bool]] = []
    stack: list[tuple[Path, str]] = [(root_resolved, '')]

    while stack:
        cur_dir, rel_prefix = stack.pop()
        oliva_entries: list[tuple[str, Path, os.stat_result]] = []
        trpg_sizes: dict[str, int] = {}
        status_uuids: set[str] = set()
        subdirs: list[tuple[Path, str]] = []

        try:
            with os.scandir(cur_dir) as it:
                for de in it:
                    name = de.name
                    if name.startswith('.'):
                        continue
                    try:
                        if de.is_dir(follow_symlinks=False):
                            sub_rel = f'{rel_prefix}/{name}' if rel_prefix else name
                            subdirs.append((Path(de.path), sub_rel))
                            continue
                        if not de.is_file(follow_symlinks=False):
                            continue
                    except OSError:
                        continue

                    nl = name.lower()
                    if nl.endswith('.olivadicelog'):
                        try:
                            oliva_entries.append((name, Path(de.path), de.stat(follow_symlinks=False)))
                        except OSError:
                            continue
                    elif nl.endswith('.trpglog'):
                        try:
                            trpg_sizes[nl[:-8]] = de.stat(follow_symlinks=False).st_size
                        except OSError:
                            trpg_sizes[nl[:-8]] = 0
                    elif nl.startswith('status_') and nl.endswith('.json'):
                        status_uuids.add(nl[7:-5])
        except OSError:
            continue

        for name, fpath, st in oliva_entries:
            stem_lower = name[:-13].lower()
            has_trpg = stem_lower in trpg_sizes
            trpg_sz = trpg_sizes.get(stem_lower, 0)
            uid, _, _ = log_parser.parse_log_filename(name)
            has_stat = bool(uid and uid.lower() in status_uuids)
            rel_path = f'{rel_prefix}/{name}' if rel_prefix else name
            results.append((fpath, rel_path, st, has_trpg, trpg_sz, has_stat))

        stack.extend(subdirs)

    return results


class _PersistentIndexDB:
    """线程安全的轻量 SQLite 持久化索引库，避免重启或重载插件后重复解析上千份历史日志。"""

    def __init__(self, db_path: Path | None):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        self._closed = False

    def _ensure_conn(self) -> sqlite3.Connection | None:
        if self._closed or self.db_path is None:
            return None
        if self._conn is not None:
            return self._conn
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=10.0)
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('PRAGMA synchronous=NORMAL')
            conn.execute(
                'CREATE TABLE IF NOT EXISTS file_index ('
                'norm_path TEXT PRIMARY KEY, '
                'mtime_ns INTEGER NOT NULL, '
                'size INTEGER NOT NULL, '
                'payload TEXT NOT NULL'
                ')'
            )
            conn.commit()
            self._conn = conn
            return conn
        except (OSError, sqlite3.Error):
            return None

    def load_all(self) -> dict[str, tuple[int, int, dict[str, Any]]]:
        with self._lock:
            conn = self._ensure_conn()
            if conn is None:
                return {}
            out: dict[str, tuple[int, int, dict[str, Any]]] = {}
            try:
                for norm_path, mtime_ns, size, payload in conn.execute(
                    'SELECT norm_path, mtime_ns, size, payload FROM file_index'
                ):
                    try:
                        data = json.loads(payload)
                        if isinstance(data, dict):
                            if int(data.get('index_version', 1) or 1) < INDEX_SCHEMA_VERSION and (
                                int(data.get('speaker_count', 0) or 0) > len(data.get('speaker_names') or [])
                                or int(data.get('speaker_count', 0) or 0) >= 20
                            ):
                                continue
                            out[str(norm_path)] = (int(mtime_ns), int(size), data)
                    except (ValueError, TypeError):
                        continue
            except sqlite3.Error:
                return {}
            return out

    def upsert_many(self, rows: list[tuple[str, int, int, dict[str, Any]]]) -> None:
        if not rows:
            return
        with self._lock:
            conn = self._ensure_conn()
            if conn is None:
                return
            try:
                encoded = [
                    (norm_path, mtime_ns, size, json.dumps(entry, ensure_ascii=False, separators=(',', ':')))
                    for norm_path, mtime_ns, size, entry in rows
                ]
                conn.executemany(
                    'INSERT OR REPLACE INTO file_index (norm_path, mtime_ns, size, payload) VALUES (?, ?, ?, ?)',
                    encoded,
                )
                conn.commit()
            except sqlite3.Error:
                pass

    def delete_many(self, keys: list[str]) -> None:
        if not keys:
            return
        with self._lock:
            conn = self._ensure_conn()
            if conn is None:
                return
            try:
                conn.executemany('DELETE FROM file_index WHERE norm_path = ?', [(k,) for k in keys])
                conn.commit()
            except sqlite3.Error:
                pass

    def clear(self) -> None:
        with self._lock:
            conn = self._ensure_conn()
            if conn is None:
                return
            try:
                conn.execute('DELETE FROM file_index')
                conn.commit()
            except sqlite3.Error:
                pass

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._conn is not None:
                try:
                    self._conn.close()
                except sqlite3.Error:
                    pass
                self._conn = None


class LogIndexManager:
    """带 SQLite 持久化 + 内存快照 + 后台渐进补全的多数据源日志索引器。"""

    def __init__(self, cache_db_path: Path | str | None = None):
        self._lock = threading.RLock()
        self._cache: dict[str, tuple[int, int, dict[str, Any]]] = {}
        self._provisional_cache: dict[str, tuple[int, int, dict[str, Any]]] = {}
        self._dir_snapshots: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._db = _PersistentIndexDB(Path(cache_db_path) if cache_db_path is not None else None)
        self._db_loaded = False
        self._bg_lock = threading.Lock()
        self._bg_jobs: dict[str, dict[str, Any]] = {}
        self._bg_threads: list[threading.Thread] = []
        self._closed = False

    def _ensure_db_loaded(self) -> None:
        with self._lock:
            if self._db_loaded:
                return
            self._db_loaded = True
            loaded = self._db.load_all()
            if loaded:
                self._cache.update(loaded)

    def invalidate(self, *, clear_disk: bool = False) -> None:
        with self._lock:
            self._dir_snapshots.clear()
            self._provisional_cache.clear()
            if clear_disk:
                self._cache.clear()
                self._db.clear()

    def invalidate_dir_snapshot(self, directory: Path | None = None) -> None:
        with self._lock:
            if directory is None:
                self._dir_snapshots.clear()
            else:
                try:
                    key = os.path.normcase(str(directory.resolve()))
                except OSError:
                    key = os.path.normcase(str(directory))
                self._dir_snapshots.pop(key, None)

    def close(self, wait_sec: float = 2.0) -> None:
        self._closed = True
        with self._bg_lock:
            threads = [t for t in self._bg_threads if t.is_alive()]
        if threads and wait_sec > 0:
            deadline = time.monotonic() + wait_sec
            for t in threads:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    break
                t.join(timeout=rem)
        self._db.close()

    def get_indexing_status(self, directory: Path) -> dict[str, Any]:
        try:
            dir_key = os.path.normcase(str(directory.resolve()))
        except OSError:
            dir_key = os.path.normcase(str(directory))
        with self._bg_lock:
            job = self._bg_jobs.get(dir_key)
            if job and job.get('active'):
                return {
                    'active': True,
                    'done': int(job.get('done', 0)),
                    'total': int(job.get('total', 0)),
                }
        return {'active': False, 'done': 0, 'total': 0}

    def warm_directory_async(self, directory: Path) -> None:
        """插件启动后静默预热索引，不阻塞主线程或首次 WebUI 打开。"""
        if self._closed or not directory.is_dir():
            return
        try:
            root_resolved = directory.resolve()
        except OSError:
            return
        dir_key = os.path.normcase(str(root_resolved))
        with self._bg_lock:
            cur = self._bg_jobs.get(dir_key)
            if cur and cur.get('active'):
                return
            self._bg_jobs[dir_key] = {'active': True, 'done': 0, 'total': 0}

        def _worker() -> None:
            try:
                self._ensure_db_loaded()
                collected = _collect_dir_entries(root_resolved)
                pending: list[tuple[Path, str, os.stat_result, bool, int, bool]] = []
                with self._lock:
                    for row in collected:
                        fpath, _, st, _, _, _ = row
                        ck = os.path.normcase(str(fpath))
                        cached = self._cache.get(ck)
                        if cached is None or cached[0] != st.st_mtime_ns or cached[1] != st.st_size:
                            pending.append(row)
                pending.sort(key=lambda r: r[2].st_mtime, reverse=True)
                with self._bg_lock:
                    self._bg_jobs[dir_key]['total'] = len(pending)
                if pending:
                    self._run_full_scan_batch(root_resolved, dir_key, pending)
            finally:
                with self._bg_lock:
                    self._bg_jobs[dir_key]['active'] = False
                self.invalidate_dir_snapshot(root_resolved)

        th = threading.Thread(target=_worker, name='OlivaDiceLogExporter-IndexWarm', daemon=True)
        with self._bg_lock:
            self._bg_threads = [t for t in self._bg_threads if t.is_alive()]
            self._bg_threads.append(th)
        th.start()

    def _start_bg_scan(
        self,
        root_resolved: Path,
        pending: list[tuple[Path, str, os.stat_result, bool, int, bool]],
    ) -> None:
        if self._closed or not pending:
            return
        dir_key = os.path.normcase(str(root_resolved))
        with self._bg_lock:
            cur = self._bg_jobs.get(dir_key)
            if cur and cur.get('active'):
                return
            self._bg_jobs[dir_key] = {'active': True, 'done': 0, 'total': len(pending)}

        def _worker() -> None:
            try:
                self._run_full_scan_batch(root_resolved, dir_key, pending)
            finally:
                with self._bg_lock:
                    self._bg_jobs[dir_key]['active'] = False
                self.invalidate_dir_snapshot(root_resolved)

        th = threading.Thread(target=_worker, name='OlivaDiceLogExporter-IndexFill', daemon=True)
        with self._bg_lock:
            self._bg_threads = [t for t in self._bg_threads if t.is_alive()]
            self._bg_threads.append(th)
        th.start()

    def _run_full_scan_batch(
        self,
        root_resolved: Path,
        dir_key: str,
        pending: list[tuple[Path, str, os.stat_result, bool, int, bool]],
    ) -> None:
        db_batch: list[tuple[str, int, int, dict[str, Any]]] = []
        done = 0
        for fpath, rel_path, st, has_trpg, trpg_sz, has_stat in pending:
            if self._closed:
                break
            try:
                entry = _scan_single_olivadicelog(
                    fpath,
                    st,
                    has_trpglog=has_trpg,
                    trpglog_size=trpg_sz,
                    has_status=has_stat,
                )
            except Exception:
                done += 1
                continue
            entry['rel_path'] = rel_path
            ck = os.path.normcase(str(fpath))
            with self._lock:
                self._cache[ck] = (st.st_mtime_ns, st.st_size, dict(entry))
                self._provisional_cache.pop(ck, None)
            db_batch.append((ck, st.st_mtime_ns, st.st_size, entry))
            done += 1
            if done % 25 == 0:
                with self._bg_lock:
                    if dir_key in self._bg_jobs:
                        self._bg_jobs[dir_key]['done'] = done
            if len(db_batch) >= 80:
                if not self._closed:
                    self._db.upsert_many(db_batch)
                db_batch.clear()
                self.invalidate_dir_snapshot(root_resolved)
        if db_batch and not self._closed:
            self._db.upsert_many(db_batch)
        with self._bg_lock:
            if dir_key in self._bg_jobs:
                self._bg_jobs[dir_key]['done'] = done

    def scan_directory(
        self,
        directory: Path,
        *,
        force_refresh: bool = False,
        allow_provisional: bool = True,
    ) -> list[dict[str, Any]]:
        if not directory.is_dir():
            return []

        self._ensure_db_loaded()
        root_resolved = directory.resolve()
        dir_key = os.path.normcase(str(root_resolved))
        now = time.monotonic()

        if not force_refresh:
            with self._lock:
                snap = self._dir_snapshots.get(dir_key)
                if snap is not None and (now - snap[0]) <= DIR_SNAPSHOT_TTL_SEC:
                    return snap[1]

        # force_refresh 仅强制重新扫盘识别增删改文件，绝不丢弃 (mtime_ns, size) 未变的历史缓存
        collected = _collect_dir_entries(root_resolved)
        items: list[dict[str, Any]] = []
        active_keys: set[str] = set()
        uncached: list[tuple[Path, str, os.stat_result, bool, int, bool]] = []

        with self._lock:
            for row in collected:
                fpath, rel_path, st, has_trpg, trpg_sz, has_stat = row
                ck = os.path.normcase(str(fpath))
                active_keys.add(ck)
                cached = self._cache.get(ck)
                if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
                    entry = dict(cached[2])
                    entry['rel_path'] = rel_path
                    entry['has_trpglog'] = has_trpg
                    entry['trpglog_size'] = trpg_sz
                    entry['has_status'] = has_stat
                    items.append(entry)
                else:
                    uncached.append(row)

        if uncached:
            uncached_bytes = sum(r[2].st_size for r in uncached)
            use_provisional = (
                allow_provisional
                and (len(uncached) > PROVISIONAL_FILE_THRESHOLD or uncached_bytes > PROVISIONAL_BYTES_THRESHOLD)
            )
            if use_provisional:
                # 首次大目录冷启动：仅对最新若干份做首尾 8KB 秒开摘要，其余零 I/O 占位并后台按最新优先补全落 SQLite
                uncached_sorted = sorted(uncached, key=lambda r: r[2].st_mtime, reverse=True)
                for idx_pos, (fpath, rel_path, st, has_trpg, trpg_sz, has_stat) in enumerate(uncached_sorted):
                    ck = os.path.normcase(str(fpath))
                    with self._lock:
                        pc = self._provisional_cache.get(ck)
                    if pc is not None and pc[0] == st.st_mtime_ns and pc[1] == st.st_size:
                        entry = dict(pc[2])
                        entry['rel_path'] = rel_path
                        entry['has_trpglog'] = has_trpg
                        entry['trpglog_size'] = trpg_sz
                        entry['has_status'] = has_stat
                        items.append(entry)
                        continue
                    if idx_pos < PROVISIONAL_QUICK_SEEK_LIMIT:
                        entry = _quick_head_tail_entry(
                            fpath,
                            st,
                            rel_path=rel_path,
                            has_trpglog=has_trpg,
                            trpglog_size=trpg_sz,
                            has_status=has_stat,
                        )
                        with self._lock:
                            self._provisional_cache[ck] = (st.st_mtime_ns, st.st_size, dict(entry))
                        items.append(entry)
                    else:
                        items.append(
                            _stat_only_entry(
                                fpath,
                                st,
                                rel_path=rel_path,
                                has_trpglog=has_trpg,
                                trpglog_size=trpg_sz,
                                has_status=has_stat,
                            )
                        )
                self._start_bg_scan(root_resolved, uncached_sorted)
            else:
                db_upserts: list[tuple[str, int, int, dict[str, Any]]] = []
                for fpath, rel_path, st, has_trpg, trpg_sz, has_stat in uncached:
                    try:
                        entry = _scan_single_olivadicelog(
                            fpath,
                            st,
                            has_trpglog=has_trpg,
                            trpglog_size=trpg_sz,
                            has_status=has_stat,
                        )
                    except OSError:
                        continue
                    entry['rel_path'] = rel_path
                    ck = os.path.normcase(str(fpath))
                    with self._lock:
                        self._cache[ck] = (st.st_mtime_ns, st.st_size, dict(entry))
                    db_upserts.append((ck, st.st_mtime_ns, st.st_size, entry))
                    items.append(entry)
                if db_upserts:
                    self._db.upsert_many(db_upserts)

        # 清理该目录下已删除文件的旧缓存
        dir_prefix = dir_key + os.sep
        removed_keys: list[str] = []
        with self._lock:
            for k in list(self._cache.keys()):
                if k.startswith(dir_prefix) and k not in active_keys:
                    self._cache.pop(k, None)
                    removed_keys.append(k)
            self._dir_snapshots[dir_key] = (time.monotonic(), items)
        if removed_keys:
            self._db.delete_many(removed_keys)

        return items

    def resolve_log_file(self, directory: Path, rel_path: str) -> Path:
        """安全解析相对路径，防止路径穿越。"""
        if not isinstance(rel_path, str) or not rel_path.strip():
            raise ValueError('日志路径不能为空')
        clean_rel = rel_path.replace('\\', '/').strip('/')
        if '..' in clean_rel.split('/'):
            raise ValueError('日志路径非法')
        root = directory.resolve()
        candidate = (root / clean_rel).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            raise ValueError('日志路径超出数据源目录范围') from None
        if not candidate.is_file() or not candidate.name.lower().endswith('.olivadicelog'):
            raise FileNotFoundError(f'日志文件不存在：{rel_path}')
        return candidate

    def search(
        self,
        directory: Path,
        *,
        uuid_query: str = '',
        name_query: str = '',
        group_query: str = '',
        time_start: str = '',
        time_end: str = '',
        time_range: str = '',
        has_trpglog: str = 'all',
        has_status: str = 'all',
        sort_by: str = 'last_time',
        sort_order: str = 'desc',
        page: int = 1,
        page_size: int = 50,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        all_items = self.scan_directory(directory, force_refresh=force_refresh)

        q_start, q_end = parse_flexible_time_range(time_start, time_end, time_range)
        uid_q = (uuid_query or '').strip().lower()
        if uid_q.startswith('log_'):
            uid_q = uid_q[4:]
        name_tokens = [tok.lower() for tok in (name_query or '').strip().split() if tok.strip()]
        grp_q = (group_query or '').strip().lower()

        filtered: list[dict[str, Any]] = []
        for item in all_items:
            if uid_q and uid_q not in (item['uuid'] or '').lower():
                continue
            if name_tokens:
                haystack = f"{item['log_name']} {item['file_name']} {' '.join(item['speaker_names'])}".lower()
                if not all(tok in haystack for tok in name_tokens):
                    continue
            if grp_q:
                grp_hay = ' '.join(item['group_ids'] + item['host_ids']).lower()
                if grp_q not in grp_hay:
                    continue
            if has_trpglog == 'yes' and not item['has_trpglog']:
                continue
            if has_trpglog == 'no' and item['has_trpglog']:
                continue
            if has_status == 'yes' and not item['has_status']:
                continue
            if has_status == 'no' and item['has_status']:
                continue
            if q_start is not None or q_end is not None:
                lo = item['first_time'] if item['first_time'] is not None else item['mtime']
                hi = item['last_time'] if item['last_time'] is not None else item['mtime']
                if q_start is not None and hi < q_start:
                    continue
                if q_end is not None and lo > q_end:
                    continue
            filtered.append(item)

        reverse = (sort_order or 'desc').lower() != 'asc'
        if sort_by == 'first_time':
            filtered.sort(key=lambda x: x['first_time'] or x['mtime'], reverse=reverse)
        elif sort_by == 'active_lines':
            filtered.sort(key=lambda x: x['active_lines'], reverse=reverse)
        elif sort_by == 'duration_sec':
            filtered.sort(key=lambda x: x['duration_sec'], reverse=reverse)
        elif sort_by == 'log_name':
            filtered.sort(key=lambda x: x['log_name'].lower(), reverse=reverse)
        else:
            filtered.sort(key=lambda x: x['last_time'] or x['mtime'], reverse=reverse)

        total = len(filtered)
        page_size = max(1, min(200, int(page_size or 50)))
        total_pages = max(1, (total + page_size - 1) // page_size)
        page = max(1, min(total_pages, int(page or 1)))
        start_idx = (page - 1) * page_size
        page_items = filtered[start_idx : start_idx + page_size]

        return {
            'items': page_items,
            'total': total,
            'all_count': len(all_items),
            'all_messages': sum(x['active_lines'] for x in all_items),
            'all_trpglog': sum(1 for x in all_items if x['has_trpglog']),
            'all_status': sum(1 for x in all_items if x['has_status']),
            'page': page,
            'page_size': page_size,
            'total_pages': total_pages,
            'indexing': self.get_indexing_status(directory),
            'parsed_time_range': {
                'start': q_start,
                'end': q_end,
                'start_text': log_parser.format_timestamp(q_start),
                'end_text': log_parser.format_timestamp(q_end),
            },
        }
