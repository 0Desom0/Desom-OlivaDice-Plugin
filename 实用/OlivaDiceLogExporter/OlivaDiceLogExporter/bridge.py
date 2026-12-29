"""WebUI 请求桥接与 512 KiB 分块上传/下载会话管理器（兼容新旧 OlivOS 1 MiB / 100 MiB 限制）。"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import secrets
import threading
import time
import uuid as uuid_lib
from collections import OrderedDict
from pathlib import Path
from typing import Any

from . import config_store, doc_converter, exporter, log_index, log_parser, uploader

APP_FILE = Path(__file__).with_name('app.json')
try:
    APP_VERSION = json.loads(APP_FILE.read_text(encoding='utf-8')).get('version', '1.0.0')
except (OSError, ValueError):
    APP_VERSION = '1.0.0'

# OPK 会在 init 与 init_after 之间删除 plugin/tmp/<namespace>，模块导入期即读入内存。
HELP_FILE = Path(__file__).with_name('help.md')
try:
    HELP_MARKDOWN = HELP_FILE.read_text(encoding='utf-8')
except OSError:
    HELP_MARKDOWN = '# 青果日志导出器使用帮助\n\n未能读取内置帮助文档 `help.md`。'

CHUNK_BYTES = 512 * 1024
MAX_TRANSFER_BYTES = 100 * 1024 * 1024
TRANSFER_TTL_SEC = 10 * 60
MAX_ACTIVE_TRANSFERS = 12
MAX_PARSED_CACHE_ITEMS = 6
MAX_PARSED_CACHE_ENTRIES = 650_000
MAX_PREVIEW_CACHE_ITEMS = 4
PREVIEW_CACHE_TTL_SEC = 10 * 60

EVENT_REQUEST = 'OlivaDiceLogExporter_Request'
EVENT_UPLOAD_START = 'OlivaDiceLogExporter_UploadStart'
EVENT_UPLOAD_CHUNK = 'OlivaDiceLogExporter_UploadChunk'
EVENT_UPLOAD_FINISH = 'OlivaDiceLogExporter_UploadFinish'
EVENT_DOWNLOAD_CHUNK = 'OlivaDiceLogExporter_DownloadChunk'
EVENT_TRANSFER_CANCEL = 'OlivaDiceLogExporter_TransferCancel'


class ExporterBridge:
    """WebUI 事件分发器，隔离会话传输状态并调度索引、解析、导出、DOC 转换与多端上传。"""

    def __init__(
        self,
        store: config_store.ConfigStore,
        index_mgr: log_index.LogIndexManager,
        *,
        live_dir_resolver=None,
        http_request=None,
    ):
        self.store = store
        self.index_mgr = index_mgr
        self._live_dir_resolver = live_dir_resolver or log_index.resolve_live_log_dir
        self._http_request = http_request
        self._lock = threading.RLock()
        self._transfers: dict[str, dict[str, Any]] = {}
        self._uploaded_files: dict[str, dict[str, Any]] = {}
        self._parsed_cache: OrderedDict[tuple[str, int, int], dict[str, Any]] = OrderedDict()
        self._preview_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def clear_transfers(self) -> None:
        with self._lock:
            self._transfers.clear()
            self._uploaded_files.clear()
            self._parsed_cache.clear()
            self._preview_cache.clear()

    def _session(self, context: dict[str, Any] | None) -> str:
        sess = context.get('session') if isinstance(context, dict) else None
        if not isinstance(sess, str) or not sess:
            return 'default'
        return sess

    def _cleanup_expired(self) -> None:
        now = time.monotonic()
        for tid, st in list(self._transfers.items()):
            if now - st['updated'] > TRANSFER_TTL_SEC:
                self._transfers.pop(tid, None)
        for fid, st in list(self._uploaded_files.items()):
            if now - st['updated'] > TRANSFER_TTL_SEC * 3:
                self._uploaded_files.pop(fid, None)
        for pkey, st in list(self._preview_cache.items()):
            if now - st['updated'] > PREVIEW_CACHE_TTL_SEC:
                self._preview_cache.pop(pkey, None)

    def _create_download_transfer(
        self, session: str, content: bytes, filename: str, mime: str
    ) -> dict[str, Any]:
        if len(content) > MAX_TRANSFER_BYTES:
            raise ValueError('导出文件超过 100 MiB 上限')
        with self._lock:
            self._cleanup_expired()
            if len(self._transfers) >= MAX_ACTIVE_TRANSFERS:
                # 淘汰最旧传输
                oldest = min(self._transfers.items(), key=lambda kv: kv[1]['updated'])[0]
                self._transfers.pop(oldest, None)
            tid = secrets.token_hex(16)
            self._transfers[tid] = {
                'mode': 'download',
                'session': session,
                'updated': time.monotonic(),
                'data': content,
                'filename': filename,
                'mime': mime,
            }
        return {
            'transfer_id': tid,
            'size': len(content),
            'chunk_bytes': CHUNK_BYTES,
            'filename': filename,
            'mime': mime,
        }

    def list_sources(self) -> list[dict[str, Any]]:
        live_dir = Path(self._live_dir_resolver())
        sources = [
            {
                'id': 'live',
                'name': '运行中日志目录（默认）',
                'is_live': True,
                'path': str(live_dir),
                'exists': live_dir.is_dir(),
            }
        ]
        cfg = self.store.load()
        for ext in cfg.get('extra_sources') or []:
            p = Path(ext['path'])
            sources.append(
                {
                    'id': ext['id'],
                    'name': ext['name'],
                    'is_live': False,
                    'path': str(p),
                    'exists': p.is_dir(),
                }
            )
        return sources

    def _resolve_source(self, source_id: str | None) -> dict[str, Any]:
        sid = str(source_id or 'live').strip() or 'live'
        for src in self.list_sources():
            if src['id'] == sid:
                return src
        raise ValueError(f'数据源不存在：{sid}')

    def _load_parsed_from_source(self, source_id: str, rel_path: str) -> tuple[dict[str, Any], Path, str]:
        src = self._resolve_source(source_id)
        log_dir = Path(src['path'])
        file_path = self.index_mgr.resolve_log_file(log_dir, rel_path)
        st = file_path.stat()
        cache_key = (str(file_path), st.st_mtime_ns, st.st_size)

        with self._lock:
            cached = self._parsed_cache.get(cache_key)
            if cached is not None:
                self._parsed_cache.move_to_end(cache_key)
                parsed = cached
            else:
                parsed = None

        if parsed is None:
            raw = log_parser.safe_read_olivadicelog_bytes(file_path)
            if file_path.suffix.lower() == '.trpglog':
                parsed = log_parser.parse_trpglog_text(
                    log_parser.decode_text_bytes(raw),
                    filename=file_path.name,
                    source_path=str(file_path),
                )
            else:
                parsed = log_parser.parse_olivadicelog_bytes(
                    raw,
                    filename=file_path.name,
                    source_path=str(file_path),
                )
            with self._lock:
                self._parsed_cache[cache_key] = parsed
                self._parsed_cache.move_to_end(cache_key)
                total_entries = sum(int(p.get('total_entries') or 0) for p in self._parsed_cache.values())
                while len(self._parsed_cache) > 1 and (
                    len(self._parsed_cache) > MAX_PARSED_CACHE_ITEMS or total_entries > MAX_PARSED_CACHE_ENTRIES
                ):
                    _, evicted = self._parsed_cache.popitem(last=False)
                    total_entries -= int(evicted.get('total_entries') or 0)

        name_map = {s['id']: s['name'] for s in parsed.get('speakers') or [] if s.get('id')}
        parsed['stats'] = log_parser.load_status_for_log(
            file_path.parent,
            parsed.get('uuid') or '',
            include_live_memory=bool(src['is_live']),
            speaker_name_map=name_map,
        )
        sig = f'src:{source_id}:{rel_path}:{st.st_mtime_ns}:{st.st_size}'
        return parsed, file_path, sig

    def _load_uploaded_item(self, session: str, file_id: str) -> dict[str, Any]:
        with self._lock:
            self._cleanup_expired()
            item = self._uploaded_files.get(file_id)
            if item is None or item.get('session') != session:
                raise ValueError('上传的临时文件已过期，请重新选择文件')
            item['updated'] = time.monotonic()
            return item

    def _normalize_target_items(self, data: dict[str, Any]) -> list[dict[str, str]]:
        """统一规范化目标列表：支持跨数据源混合队列 items，同时完全兼容旧版 rel_paths / uploaded_ids 参数。"""
        raw_items = data.get('items')
        if isinstance(raw_items, list) and raw_items:
            normalized: list[dict[str, str]] = []
            for it in raw_items:
                if not isinstance(it, dict):
                    continue
                kind = str(it.get('kind') or '').strip().lower()
                if kind == 'uploaded' or (not kind and it.get('file_id')):
                    fid = str(it.get('file_id') or '').strip()
                    if fid:
                        normalized.append({'kind': 'uploaded', 'file_id': fid})
                else:
                    rp = str(it.get('rel_path') or '').strip()
                    sid = str(it.get('source_id') or data.get('source_id') or 'live').strip() or 'live'
                    if rp:
                        normalized.append({'kind': 'source', 'source_id': sid, 'rel_path': rp})
            if normalized:
                return normalized

        result: list[dict[str, str]] = []
        source_id = str(data.get('source_id') or 'live').strip() or 'live'
        rel_paths = data.get('rel_paths')
        if isinstance(rel_paths, list):
            for rp in rel_paths:
                rp_str = str(rp or '').strip()
                if rp_str:
                    result.append({'kind': 'source', 'source_id': source_id, 'rel_path': rp_str})
        elif data.get('rel_path'):
            rp_str = str(data.get('rel_path') or '').strip()
            if rp_str:
                result.append({'kind': 'source', 'source_id': source_id, 'rel_path': rp_str})

        uploaded_ids = data.get('uploaded_ids')
        if isinstance(uploaded_ids, list):
            for fid in uploaded_ids:
                fid_str = str(fid or '').strip()
                if fid_str:
                    result.append({'kind': 'uploaded', 'file_id': fid_str})
        return result

    def _resolve_parsed_target(
        self, session: str, data: dict[str, Any]
    ) -> tuple[dict[str, Any], Path | None, str]:
        """支持单份日志、跨数据源/本地混合多份队列合并（正常顺序 / 线性时间）的统一加载。"""
        items = self._normalize_target_items(data)
        if not items:
            raise ValueError('请先选择要处理的日志文件')

        dedupe = bool(data.get('merge_dedupe', True))
        merged_name = str(data.get('merged_name') or '').strip()
        merge_mode = 'append' if str(data.get('merge_mode') or '').strip().lower() == 'append' else 'chronological'

        if len(items) == 1:
            one = items[0]
            if one['kind'] == 'uploaded':
                up = self._load_uploaded_item(session, one['file_id'])
                return up['parsed'], None, f"up:{one['file_id']}"
            parsed, file_path, sig = self._load_parsed_from_source(one['source_id'], one['rel_path'])
            return parsed, file_path, sig

        parsed_list: list[dict[str, Any]] = []
        sigs: list[str] = []
        for it in items:
            if it['kind'] == 'uploaded':
                up = self._load_uploaded_item(session, it['file_id'])
                parsed_list.append(up['parsed'])
                sigs.append(f"up:{it['file_id']}")
            else:
                parsed, _, sig = self._load_parsed_from_source(it['source_id'], it['rel_path'])
                parsed_list.append(parsed)
                sigs.append(sig)

        merged = log_parser.merge_parsed_logs(
            parsed_list,
            dedupe=dedupe,
            merged_name=merged_name,
            merge_mode=merge_mode,
        )
        merged_sig = f'merge:{merge_mode}:{int(dedupe)}:{merged_name}:' + '|'.join(sigs)
        return merged, None, merged_sig

    def _summarize_parsed(self, parsed: dict[str, Any]) -> dict[str, Any]:
        stats = parsed.get('stats')
        stats_summary = None
        if isinstance(stats, dict):
            stats_summary = {
                'total_checks': stats['total_checks'],
                'total_success': stats['total_success'],
                'total_fail': stats['total_fail'],
                'success_rate': stats['success_rate'],
                'rows': stats['rows'],
            }
        return {
            'source_kind': parsed.get('source_kind', 'olivadicelog'),
            'filename': parsed.get('filename', ''),
            'uuid': parsed.get('uuid', ''),
            'log_name': parsed.get('log_name', ''),
            'duration_sec': parsed.get('duration_sec', 0),
            'duration_text': log_parser.format_duration(parsed.get('duration_sec') or 0),
            'first_time': parsed.get('first_time'),
            'last_time': parsed.get('last_time'),
            'first_time_text': log_parser.format_timestamp(parsed.get('first_time')),
            'last_time_text': log_parser.format_timestamp(parsed.get('last_time')),
            'total_entries': parsed.get('total_entries', 0),
            'active_entries': parsed.get('active_entries', 0),
            'deleted_count': parsed.get('deleted_count', 0),
            'group_ids': parsed.get('group_ids') or [],
            'host_ids': parsed.get('host_ids') or [],
            'has_virtual_id': bool(parsed.get('has_virtual_id')),
            'has_private_reply': bool(parsed.get('has_private_reply')),
            'speakers': parsed.get('speakers') or [],
            'warnings': (parsed.get('warnings') or [])[:30],
            'warning_count': len(parsed.get('warnings') or []),
            'stats': stats_summary,
            'merged_from': parsed.get('merged_from') or [],
        }

    def dispatch(self, proc: Any, event_name: str, payload: Any, context: dict[str, Any] | None) -> dict[str, Any]:
        data = payload if isinstance(payload, dict) else {}
        session = self._session(context)

        if event_name == EVENT_UPLOAD_START:
            return self._upload_start(session, data)
        if event_name == EVENT_UPLOAD_CHUNK:
            return self._upload_chunk(session, data)
        if event_name == EVENT_UPLOAD_FINISH:
            return self._upload_finish(session, data)
        if event_name == EVENT_DOWNLOAD_CHUNK:
            return self._download_chunk(session, data)
        if event_name == EVENT_TRANSFER_CANCEL:
            return self._transfer_cancel(session, data)
        if event_name == EVENT_REQUEST:
            return self._handle_action(proc, session, data)
        raise ValueError(f'未知的 WebUI 事件：{event_name}')

    def _upload_start(self, session: str, data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get('name') or '').strip()
        size = data.get('size')
        kind = str(data.get('kind') or 'auto').strip().lower()
        if not name or len(name) > 255:
            raise ValueError('文件名无效')
        if isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > MAX_TRANSFER_BYTES:
            raise ValueError('文件大小无效或超过 100 MiB')
        with self._lock:
            self._cleanup_expired()
            if len(self._transfers) >= MAX_ACTIVE_TRANSFERS:
                oldest = min(self._transfers.items(), key=lambda kv: kv[1]['updated'])[0]
                self._transfers.pop(oldest, None)
            tid = secrets.token_hex(16)
            self._transfers[tid] = {
                'mode': 'upload',
                'session': session,
                'updated': time.monotonic(),
                'name': name,
                'size': size,
                'kind': kind,
                'data': bytearray(),
            }
        return {'transfer_id': tid, 'chunk_bytes': CHUNK_BYTES}

    def _upload_chunk(self, session: str, data: dict[str, Any]) -> dict[str, Any]:
        tid = str(data.get('transfer_id') or '')
        offset = data.get('offset')
        encoded = data.get('data')
        with self._lock:
            self._cleanup_expired()
            state = self._transfers.get(tid)
            if state is None or state.get('mode') != 'upload' or state.get('session') != session:
                raise ValueError('上传会话已失效，请重新选择文件')
            state['updated'] = time.monotonic()
            if isinstance(offset, bool) or not isinstance(offset, int) or offset != len(state['data']):
                raise ValueError('上传分块顺序异常')
            if not isinstance(encoded, str) or len(encoded) > (CHUNK_BYTES * 4 // 3 + 32):
                raise ValueError('上传分块内容无效')
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                raise ValueError('上传分块编码无效') from None
            if len(raw) > CHUNK_BYTES or len(state['data']) + len(raw) > state['size']:
                raise ValueError('上传分块大小超出声明长度')
            state['data'].extend(raw)
            return {'transfer_id': tid, 'received': len(state['data'])}

    def _upload_finish(self, session: str, data: dict[str, Any]) -> dict[str, Any]:
        tid = str(data.get('transfer_id') or '')
        with self._lock:
            state = self._transfers.get(tid)
            if state is None or state.get('mode') != 'upload' or state.get('session') != session:
                raise ValueError('上传会话已失效，请重新选择文件')
            if len(state['data']) != state['size']:
                raise ValueError('文件分块尚未上传完整')
            self._transfers.pop(tid, None)

        raw_bytes = bytes(state['data'])
        fname = state['name']
        kind = state['kind']
        lower_name = fname.lower()
        if kind == 'doc' or (kind == 'auto' and lower_name.endswith(('.doc', '.docx', '.html', '.htm', '.mht'))):
            parsed = doc_converter.parse_logrender_doc_bytes(raw_bytes, filename=fname)
        elif kind == 'trpglog' or lower_name.endswith('.trpglog'):
            parsed = log_parser.parse_trpglog_text(log_parser.decode_text_bytes(raw_bytes), filename=fname)
        else:
            decoded = log_parser.decode_text_bytes(raw_bytes)
            first_non_empty = ''
            for ln in decoded.splitlines():
                if ln.strip():
                    first_non_empty = ln.strip()
                    break
            if first_non_empty.startswith('{'):
                parsed = log_parser.parse_olivadicelog_text(decoded, filename=fname)
            else:
                parsed = log_parser.parse_trpglog_text(decoded, filename=fname)

        file_id = secrets.token_hex(12)
        with self._lock:
            self._cleanup_expired()
            if len(self._uploaded_files) >= 32:
                oldest = min(self._uploaded_files.items(), key=lambda kv: kv[1]['updated'])[0]
                self._uploaded_files.pop(oldest, None)
            self._uploaded_files[file_id] = {
                'session': session,
                'updated': time.monotonic(),
                'name': fname,
                'parsed': parsed,
            }

        return {'file_id': file_id, 'summary': self._summarize_parsed(parsed)}

    def _download_chunk(self, session: str, data: dict[str, Any]) -> dict[str, Any]:
        tid = str(data.get('transfer_id') or '')
        offset = data.get('offset')
        with self._lock:
            self._cleanup_expired()
            state = self._transfers.get(tid)
            if state is None or state.get('mode') != 'download' or state.get('session') != session:
                raise ValueError('下载会话已失效，请重新导出')
            state['updated'] = time.monotonic()
            total = len(state['data'])
            if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= total:
                raise ValueError('下载偏移量无效')
            chunk = state['data'][offset : offset + CHUNK_BYTES]
            done = offset + len(chunk) >= total
            if done:
                self._transfers.pop(tid, None)
        return {
            'transfer_id': tid,
            'offset': offset,
            'data': base64.b64encode(chunk).decode('ascii'),
            'done': done,
        }

    def _transfer_cancel(self, session: str, data: dict[str, Any]) -> dict[str, Any]:
        tid = str(data.get('transfer_id') or '')
        with self._lock:
            state = self._transfers.get(tid)
            if state is not None and state.get('session') == session:
                self._transfers.pop(tid, None)
        return {'cancelled': True}

    def _handle_action(self, proc: Any, session: str, data: dict[str, Any]) -> dict[str, Any]:
        action = str(data.get('action') or '').strip()

        if action == 'bootstrap':
            cfg = self.store.load()
            sources = self.list_sources()
            resp: dict[str, Any] = {
                'version': APP_VERSION,
                'sources': sources,
                'config': cfg,
                'default_palette': list(config_store.DEFAULT_PALETTE),
            }
            if data.get('include_initial_search'):
                live_src = sources[0]
                resp['initial_search'] = self.index_mgr.search(
                    Path(live_src['path']),
                    page=1,
                    page_size=int(data.get('page_size') or 30),
                    force_refresh=False,
                )
            return resp

        if action == 'get_help':
            return {'version': APP_VERSION, 'markdown': HELP_MARKDOWN}

        if action == 'search_logs':
            src = self._resolve_source(data.get('source_id'))
            return self.index_mgr.search(
                Path(src['path']),
                uuid_query=str(data.get('uuid_query') or ''),
                name_query=str(data.get('name_query') or ''),
                group_query=str(data.get('group_query') or ''),
                time_start=str(data.get('time_start') or ''),
                time_end=str(data.get('time_end') or ''),
                time_range=str(data.get('time_range') or ''),
                has_trpglog=str(data.get('has_trpglog') or 'all'),
                has_status=str(data.get('has_status') or 'all'),
                sort_by=str(data.get('sort_by') or 'last_time'),
                sort_order=str(data.get('sort_order') or 'desc'),
                page=int(data.get('page') or 1),
                page_size=int(data.get('page_size') or 50),
                force_refresh=bool(data.get('force_refresh', False)),
            )

        if action == 'inspect_log':
            parsed, _, _ = self._resolve_parsed_target(session, data)
            return {'summary': self._summarize_parsed(parsed)}

        if action == 'preview_export':
            options = config_store.normalize_export_options(data.get('options') or self.store.load()['export_defaults'])
            time_slice = log_index.parse_flexible_time_range(
                str(data.get('slice_start') or ''),
                str(data.get('slice_end') or ''),
                str(data.get('slice_range') or ''),
            )
            overrides = data.get('speaker_overrides') if isinstance(data.get('speaker_overrides'), dict) else {}
            page = max(1, int(data.get('page') or 1))
            page_size = max(10, min(1000, int(data.get('page_size') or data.get('preview_limit') or 100)))
            include_summary = bool(data.get('include_summary', True))
            force_rebuild = bool(data.get('force_refresh', False))

            # 先计算目标签名（避免 50w+ 条日志翻页时重复 merge 与 build_export_plan）
            items = self._normalize_target_items(data)
            if not items:
                raise ValueError('请先选择要处理的日志文件')
            merge_mode = 'append' if str(data.get('merge_mode') or '').strip().lower() == 'append' else 'chronological'
            merge_dedupe = bool(data.get('merge_dedupe', True))
            merged_name = str(data.get('merged_name') or '').strip()

            target_sig_parts: list[str] = []
            for it in items:
                if it['kind'] == 'uploaded':
                    self._load_uploaded_item(session, it['file_id'])
                    target_sig_parts.append(f"up:{it['file_id']}")
                else:
                    src = self._resolve_source(it['source_id'])
                    fp = self.index_mgr.resolve_log_file(Path(src['path']), it['rel_path'])
                    st = fp.stat()
                    target_sig_parts.append(f"src:{it['source_id']}:{it['rel_path']}:{st.st_mtime_ns}:{st.st_size}")

            cache_key_raw = json.dumps(
                {
                    'session': session,
                    'targets': target_sig_parts,
                    'merge_mode': merge_mode,
                    'merge_dedupe': merge_dedupe,
                    'merged_name': merged_name,
                    'options': options,
                    'time_slice': time_slice,
                    'overrides': overrides,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
            cache_key = hashlib.sha256(cache_key_raw.encode('utf-8')).hexdigest()

            entry_cached = None
            if not force_rebuild:
                with self._lock:
                    self._cleanup_expired()
                    entry_cached = self._preview_cache.get(cache_key)
                    if entry_cached is not None:
                        entry_cached['updated'] = time.monotonic()
                        self._preview_cache.move_to_end(cache_key)

            if entry_cached is None:
                parsed, _, _ = self._resolve_parsed_target(session, data)
                plan = exporter.build_export_plan(
                    parsed,
                    options,
                    time_slice=time_slice,
                    speaker_overrides=overrides,
                )
                summary = self._summarize_parsed(parsed)
                entry_cached = {
                    'updated': time.monotonic(),
                    'parsed': parsed,
                    'plan': plan,
                    'summary': summary,
                }
                with self._lock:
                    self._preview_cache[cache_key] = entry_cached
                    self._preview_cache.move_to_end(cache_key)
                    while len(self._preview_cache) > MAX_PREVIEW_CACHE_ITEMS:
                        self._preview_cache.popitem(last=False)

            text, fname, meta = exporter.render_export_page(
                entry_cached['plan'],
                page=page,
                page_size=page_size,
            )
            resp: dict[str, Any] = {
                'filename': fname,
                'preview': text,
                'meta': meta,
            }
            if include_summary:
                resp['summary'] = entry_cached['summary']
            return resp

        if action == 'download_export':
            parsed, src_path, _ = self._resolve_parsed_target(session, data)
            options = config_store.normalize_export_options(data.get('options') or self.store.load()['export_defaults'])
            time_slice = log_index.parse_flexible_time_range(
                str(data.get('slice_start') or ''),
                str(data.get('slice_end') or ''),
                str(data.get('slice_range') or ''),
            )
            overrides = data.get('speaker_overrides') if isinstance(data.get('speaker_overrides'), dict) else {}

            notice = ''
            written = False
            # 生成标准 .trpglog 且无时间切片、对应真实源日志文件时，按用户约定直接原子落盘覆盖
            if (
                options['format'] == 'trpglog'
                and src_path is not None
                and src_path.suffix.lower() == '.olivadicelog'
                and time_slice == (None, None)
            ):
                trpg_res = exporter.generate_and_write_trpglog_safe(src_path, log_uuid=parsed.get('uuid') or '')
                raw_bytes = trpg_res['bytes']
                written = trpg_res['written']
                notice = trpg_res['notice']
                fname = src_path.with_suffix('.trpglog').name
                meta = trpg_res['meta']
            else:
                text, fname, meta = exporter.export_parsed_log(
                    parsed, options, time_slice=time_slice, speaker_overrides=overrides
                )
                raw_bytes = text.encode('utf-8')

            mime = 'text/markdown; charset=utf-8' if fname.endswith('.md') else 'text/plain; charset=utf-8'
            transfer = self._create_download_transfer(session, raw_bytes, fname, mime)
            return {'download': transfer, 'meta': meta, 'written': written, 'notice': notice}

        if action == 'download_merged_olivadicelog':
            parsed, _, _ = self._resolve_parsed_target(session, data)
            raw_bytes = log_parser.serialize_olivadicelog(parsed)
            fname = (
                parsed.get('filename')
                or f"log_{parsed.get('uuid')}_{parsed.get('log_name', 'merged')}.olivadicelog"
            )
            transfer = self._create_download_transfer(session, raw_bytes, fname, 'application/x-ndjson; charset=utf-8')
            return {'download': transfer, 'summary': self._summarize_parsed(parsed)}

        if action == 'batch_export_zip':
            target_items = self._normalize_target_items(data)
            options = config_store.normalize_export_options(data.get('options') or self.store.load()['export_defaults'])
            time_slice = log_index.parse_flexible_time_range(
                str(data.get('slice_start') or ''),
                str(data.get('slice_end') or ''),
                str(data.get('slice_range') or ''),
            )
            overrides = data.get('speaker_overrides') if isinstance(data.get('speaker_overrides'), dict) else {}
            files: list[tuple[str, bytes]] = []
            notices: list[str] = []

            for it in target_items:
                if it['kind'] == 'uploaded':
                    up = self._load_uploaded_item(session, it['file_id'])
                    text, fname, _ = exporter.export_parsed_log(
                        up['parsed'], options, time_slice=time_slice, speaker_overrides=overrides
                    )
                    files.append((fname, text.encode('utf-8')))
                else:
                    parsed, src_path, _ = self._load_parsed_from_source(it['source_id'], it['rel_path'])
                    if (
                        options['format'] == 'trpglog'
                        and src_path.suffix.lower() == '.olivadicelog'
                        and time_slice == (None, None)
                    ):
                        trpg_res = exporter.generate_and_write_trpglog_safe(
                            src_path, log_uuid=parsed.get('uuid') or ''
                        )
                        files.append((src_path.with_suffix('.trpglog').name, trpg_res['bytes']))
                        if trpg_res['notice']:
                            notices.append(f"{parsed['log_name']}: {trpg_res['notice']}")
                    else:
                        text, fname, _ = exporter.export_parsed_log(
                            parsed, options, time_slice=time_slice, speaker_overrides=overrides
                        )
                        files.append((fname, text.encode('utf-8')))

            if not files:
                raise ValueError('没有可批量导出的日志文件')
            if len(files) == 1:
                fname, content = files[0]
                mime = 'text/markdown; charset=utf-8' if fname.endswith('.md') else 'text/plain; charset=utf-8'
                transfer = self._create_download_transfer(session, content, fname, mime)
            else:
                zip_bytes = exporter.build_zip_bundle(files)
                zip_name = f"logs_export_{time.strftime('%Y%m%d_%H%M%S')}.zip"
                transfer = self._create_download_transfer(session, zip_bytes, zip_name, 'application/zip')
            return {'download': transfer, 'count': len(files), 'notices': notices}

        if action == 'generate_trpglog':
            source_id = str(data.get('source_id') or 'live')
            rel_path = str(data.get('rel_path') or '')
            src = self._resolve_source(source_id)
            file_path = self.index_mgr.resolve_log_file(Path(src['path']), rel_path)
            uid = log_parser.parse_log_filename(file_path.name)[0]
            res = exporter.generate_and_write_trpglog_safe(file_path, log_uuid=uid)
            if res['written']:
                self.index_mgr.invalidate_dir_snapshot(file_path.parent)
            return {
                'trpglog_path': res['trpglog_path'],
                'written': res['written'],
                'reason': res['reason'],
                'notice': res['notice'],
                'size': len(res['bytes']),
                'exported_count': res['meta']['exported_count'],
            }

        if action == 'upload_log':
            parsed, src_path, _ = self._resolve_parsed_target(session, data)
            cfg = self.store.load()
            target_ids = data.get('target_ids')
            all_targets = cfg.get('upload_targets') or []
            if isinstance(target_ids, list) and target_ids:
                id_set = {str(x) for x in target_ids}
                chosen = [t for t in all_targets if t.get('id') in id_set]
            else:
                chosen = [t for t in all_targets if t.get('enabled', True)]
            if not chosen:
                raise ValueError('未选择任何上传目标，请先在「上传与链接」页启用至少一个上传地址')

            custom_log_name = str(data.get('upload_log_name') or '').strip()
            write_notice = ''
            written = False

            if src_path is not None and src_path.suffix.lower() == '.olivadicelog' and not custom_log_name:
                # 磁盘单份原日志：直接防竞态原子生成并覆盖 .trpglog，同时用内存快照上传
                uid = parsed.get('uuid') or log_parser.parse_log_filename(src_path.name)[0]
                trpg_res = exporter.generate_and_write_trpglog_safe(src_path, log_uuid=uid)
                trpg_bytes = trpg_res['bytes']
                written = trpg_res['written']
                if written:
                    self.index_mgr.invalidate_dir_snapshot(src_path.parent)
                write_notice = trpg_res['notice']
                upload_name = src_path.stem
                log_name = parsed.get('log_name') or 'default'
            else:
                # 合并日志、本地拖入日志（含 .trpglog）或改名上传：自动生成/使用新 UUID，不覆写原盘单日志
                trpg_text, _ = exporter.render_trpglog(parsed)
                trpg_bytes = trpg_text.encode('utf-8')
                uid = parsed.get('uuid') or str(uuid_lib.uuid4())
                if custom_log_name and src_path is not None:
                    uid = str(uuid_lib.uuid4())
                log_name = exporter.sanitize_filename(custom_log_name or parsed.get('log_name') or 'merged')
                upload_name = f'log_{uid}_{log_name}'

            upload_res = uploader.upload_to_targets(
                trpg_bytes,
                upload_name=upload_name,
                log_uuid=uid,
                log_name=log_name,
                targets=chosen,
                global_links=cfg.get('global_viewer_links') or [],
                http_request=self._http_request,
            )
            history_entry = {
                'id': secrets.token_hex(8),
                'time': int(time.time()),
                'time_text': time.strftime('%Y-%m-%d %H:%M:%S'),
                'upload_name': upload_name,
                'log_uuid': uid,
                'log_name': log_name,
                'success_count': upload_res['success_count'],
                'fail_count': upload_res['fail_count'],
                'results': upload_res['results'],
            }
            history = self.store.append_upload_history(history_entry)
            return {
                'upload': upload_res,
                'written': written,
                'notice': write_notice,
                'history': history,
            }

        if action == 'save_config':
            patch = data.get('patch')
            if not isinstance(patch, dict):
                raise ValueError('配置参数必须是对象')
            saved = self.store.update(patch)
            if 'extra_sources' in patch:
                self.index_mgr.invalidate()
            return {'config': saved, 'sources': self.list_sources()}

        if action == 'reset_upload_defaults':
            saved = self.store.reset_upload_defaults()
            return {'config': saved}

        if action == 'clear_upload_history':
            self.store.clear_upload_history()
            return {'history': []}

        raise ValueError(f'未知操作：{action}')
