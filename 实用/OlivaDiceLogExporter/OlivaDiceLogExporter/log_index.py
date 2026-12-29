"""多数据源日志扫描、元数据缓存与 UUID/日志名/自由粒度时间（秒·天·月·年）检索。"""

from __future__ import annotations

import calendar
import datetime
import json
import os
import re
import sys
import threading
from pathlib import Path
from typing import Any

from . import log_parser

DEFAULT_LIVE_LOG_DIR = Path('./plugin/data/OlivaDice/unity/logger')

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

    # Unix 时间戳（10 位秒或 13 位毫秒）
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


def _scan_single_olivadicelog(file_path: Path, stat_res: os.stat_result) -> dict[str, Any]:
    """快速扫描单份 .olivadicelog 提取索引摘要（不保留完整正文以控制内存）。"""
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
    has_virtual_id = False
    has_private_reply = False

    raw_bytes = log_parser.safe_read_olivadicelog_bytes(file_path)
    text = raw_bytes.decode('utf-8', errors='replace')
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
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
                groups.add(str(dect['group_id']))
            if dect.get('host_id') is not None:
                hosts.add(str(dect['host_id']))

        sender = obj.get('sender')
        if isinstance(sender, dict):
            sid = '' if sender.get('id') is None else str(sender['id'])
            sname = str(sender.get('name', 'N/A'))
            if sender.get('id_type') == 'forward_virtual' or sid.endswith('VIRTUALID'):
                has_virtual_id = True
            if sid or sname:
                speakers[sid or f'name:{sname}'] = sname

    effective_duration = recorded_duration
    if effective_duration <= 0 and first_time is not None and last_time is not None and last_time >= first_time:
        effective_duration = last_time - first_time

    # 若无有效消息时间，兜底文件修改时间供排序与时间搜索使用
    fallback_mtime = float(stat_res.st_mtime)
    trpg_path = file_path.with_suffix('.trpglog')
    status_path = file_path.parent / f'status_{log_uuid}.json' if log_uuid else None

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
        'speaker_names': list(speakers.values())[:12],
        'has_trpglog': trpg_path.is_file(),
        'trpglog_size': trpg_path.stat().st_size if trpg_path.is_file() else 0,
        'has_status': bool(status_path and status_path.is_file()),
        'has_virtual_id': has_virtual_id,
        'has_private_reply': has_private_reply,
    }


class LogIndexManager:
    """带 (path, mtime_ns, size) 增量缓存的多数据源日志索引器。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._cache: dict[str, tuple[int, int, dict[str, Any]]] = {}

    def invalidate(self) -> None:
        with self._lock:
            self._cache.clear()

    def scan_directory(self, directory: Path, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        if not directory.is_dir():
            return []

        items: list[dict[str, Any]] = []
        active_keys: set[str] = set()
        root_resolved = directory.resolve()

        # 支持扫描一层及嵌套子目录（适配按团/成员分类的归档目录），同时跳过隐藏目录
        for dirpath, dirnames, filenames in os.walk(root_resolved):
            dirnames[:] = [d for d in dirnames if not d.startswith('.')]
            for fname in filenames:
                if not fname.lower().endswith('.olivadicelog'):
                    continue
                fpath = Path(dirpath) / fname
                try:
                    st = fpath.stat()
                except OSError:
                    continue
                cache_key = os.path.normcase(str(fpath))
                active_keys.add(cache_key)
                with self._lock:
                    cached = None if force_refresh else self._cache.get(cache_key)
                if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
                    entry = dict(cached[2])
                    # 刷新伴生文件状态（trpglog/status 可能刚生成）
                    trpg = fpath.with_suffix('.trpglog')
                    entry['has_trpglog'] = trpg.is_file()
                    entry['trpglog_size'] = trpg.stat().st_size if trpg.is_file() else 0
                    uid = entry.get('uuid') or ''
                    entry['has_status'] = bool(uid and (fpath.parent / f'status_{uid}.json').is_file())
                else:
                    try:
                        entry = _scan_single_olivadicelog(fpath, st)
                    except OSError:
                        continue
                    try:
                        entry['rel_path'] = fpath.relative_to(root_resolved).as_posix()
                    except ValueError:
                        entry['rel_path'] = fpath.name
                    with self._lock:
                        self._cache[cache_key] = (st.st_mtime_ns, st.st_size, dict(entry))
                items.append(entry)

        # 顺手清理已删除文件的旧缓存
        dir_prefix = os.path.normcase(str(root_resolved)) + os.sep
        with self._lock:
            for k in list(self._cache.keys()):
                if k.startswith(dir_prefix) and k not in active_keys:
                    self._cache.pop(k, None)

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
            'parsed_time_range': {
                'start': q_start,
                'end': q_end,
                'start_text': log_parser.format_timestamp(q_start),
                'end_text': log_parser.format_timestamp(q_end),
            },
        }
