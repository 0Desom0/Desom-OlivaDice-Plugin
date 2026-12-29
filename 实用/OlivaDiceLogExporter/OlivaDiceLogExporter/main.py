"""OlivaDiceLogExporter 插件入口：纯 WebUI 挂载、OPK 资源兜底、线程池分发与 set_block 隔离。"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import bridge, config_store, log_index

NAMESPACE = 'OlivaDiceLogExporter'
_log = logging.getLogger(NAMESPACE)
_guard = threading.RLock()
_runtime: tuple[config_store.ConfigStore, log_index.LogIndexManager, bridge.ExporterBridge] | None = None
_webui_pool: ThreadPoolExecutor | None = None
_sync_webui_dispatch = False

# OPK 在 init 与 init_after 之间会清空 plugin/tmp/<namespace>，模块导入期先将单文件页面读入内存兜底。
_WEBUI_ENTRY = Path(__file__).resolve().parent / 'webui' / 'index.html'
try:
    _WEBUI_DOCUMENT = _WEBUI_ENTRY.read_bytes()
except OSError:
    _WEBUI_DOCUMENT = b''


def _restore_opk_webui(Proc) -> None:
    if not _WEBUI_DOCUMENT or Proc is None:
        return
    plugin = getattr(Proc, 'plugin_models_dict', {}).get(NAMESPACE, {})
    root = plugin.get('webui_root')
    if not isinstance(root, str) or not root:
        return
    entry = Path(root) / 'webui' / 'index.html'
    if entry.is_file():
        return
    try:
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_bytes(_WEBUI_DOCUMENT)
        Proc.log(2, f'{NAMESPACE}: 已恢复 OPK WebUI 页面资源')
    except OSError as exc:
        Proc.log(4, f'{NAMESPACE}: 恢复 OPK WebUI 页面失败: {exc}')


def _get_webui_pool() -> ThreadPoolExecutor:
    global _webui_pool
    with _guard:
        if _webui_pool is None:
            _webui_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix=f'{NAMESPACE}-webui')
        return _webui_pool


def _shutdown_webui_pool() -> None:
    global _webui_pool
    with _guard:
        pool = _webui_pool
        _webui_pool = None
    if pool is not None:
        pool.shutdown(wait=False, cancel_futures=False)


def _get_runtime() -> tuple[config_store.ConfigStore, log_index.LogIndexManager, bridge.ExporterBridge]:
    global _runtime
    with _guard:
        if _runtime is None:
            store = config_store.ConfigStore()
            idx_mgr = log_index.LogIndexManager(cache_db_path=log_index.DEFAULT_INDEX_CACHE_DB)
            br = bridge.ExporterBridge(store, idx_mgr)
            _runtime = (store, idx_mgr, br)
        return _runtime


def _set_runtime_for_test(store, idx_mgr, br, *, sync_webui: bool = True) -> None:
    global _runtime, _sync_webui_dispatch
    with _guard:
        _runtime = (store, idx_mgr, br)
        _sync_webui_dispatch = bool(sync_webui)


def _run_webui_request(plugin_event, Proc, request_id: str, event_name: str, payload, context) -> None:
    try:
        br = _get_runtime()[2]
        result = br.dispatch(Proc, event_name, payload, context)
        response = {'ok': True, 'result': result}
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        response = {'ok': False, 'error': str(exc)}
    except Exception as exc:
        _log.exception('WebUI 请求处理失败')
        if Proc is not None:
            Proc.log(4, f'{NAMESPACE}: WebUI 请求处理失败: {exc}')
        response = {'ok': False, 'error': '处理失败，请查看 OlivOS 日志'}
    try:
        plugin_event.send('webui', request_id, response)
    except Exception:
        _log.exception('WebUI 回包入队失败')


class Event:
    """OlivOS 纯 WebUI 插件事件入口。"""

    def init(plugin_event, Proc):
        _get_runtime()

    def init_after(plugin_event, Proc):
        _restore_opk_webui(Proc)
        try:
            _get_runtime()[1].warm_directory_async(log_index.resolve_live_log_dir())
        except Exception:
            _log.exception('后台预热日志索引失败')
        if Proc is not None:
            Proc.log(2, f'{NAMESPACE}: 已接入 OlivOS WebUI 日志导出管理页面')

    def menu(plugin_event, Proc):
        if getattr(plugin_event.data, 'namespace', None) != NAMESPACE:
            return
        context = getattr(plugin_event.data, 'webui', None)
        if not isinstance(context, dict):
            return
        request_id = context.get('request_id')
        if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
            return
        event_name = getattr(plugin_event.data, 'event', '')
        payload = getattr(plugin_event.data, 'payload', None)

        if _sync_webui_dispatch:
            _run_webui_request(plugin_event, Proc, request_id, event_name, payload, context)
            return

        # 关键：交给后台线程前先 set_block(True)，防止 OlivOS 主循环覆写 plugin_info['namespace']
        # 导致后台线程调用 plugin_event.send('webui', ...) 时校验失败被静默丢弃。
        set_block = getattr(plugin_event, 'set_block', None)
        if callable(set_block):
            set_block(True)
        try:
            _get_webui_pool().submit(_run_webui_request, plugin_event, Proc, request_id, event_name, payload, context)
        except RuntimeError:
            _run_webui_request(plugin_event, Proc, request_id, event_name, payload, context)

    def save(plugin_event, Proc):
        _shutdown_webui_pool()
        with _guard:
            if _runtime is not None:
                _runtime[2].clear_transfers()
                _runtime[1].close()
