"""QQOfficialLookup 插件入口：只读旁路采集 union_openid、WebUI 请求分发与定时刷盘维护。"""

import datetime
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

try:
    from OlivOS import scheduleAPI
except Exception:
    scheduleAPI = None

from . import avatar_verify, lookup_index, union_store, webui_bridge

NAMESPACE = 'QQOfficialLookup'

_log = logging.getLogger(NAMESPACE)
_guard = threading.RLock()
_runtime = None
_webui_pool = None
_sync_webui_dispatch = False


def _get_webui_pool():
    global _webui_pool
    with _guard:
        if _webui_pool is None:
            _webui_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='QQOfficialLookup-webui')
        return _webui_pool


# 仅读内存状态、内置帮助文档或仅启动后台线程的极轻量事件，毫秒级同步回包避免轮询刷屏。
_FAST_SYNC_EVENTS = frozenset({
    'QQOfficialLookup_RefreshStatus',
    'QQOfficialLookup_RefreshIndex',
    'QQOfficialLookup_GetHelp',
})


def _shutdown_webui_pool():
    global _webui_pool
    with _guard:
        pool = _webui_pool
        _webui_pool = None
    if pool is not None:
        pool.shutdown(wait=False, cancel_futures=False)


def _schedule_interval(**kwargs):
    if scheduleAPI is not None and hasattr(scheduleAPI, 'interval'):
        return scheduleAPI.interval(**kwargs)
    return lambda fn: fn


def _schedule_cron(**kwargs):
    if scheduleAPI is not None and hasattr(scheduleAPI, 'cron'):
        return scheduleAPI.cron(**kwargs)
    return lambda fn: fn


def _get_runtime():
    global _runtime
    with _guard:
        if _runtime is None:
            u_store = union_store.UnionStore()
            idx_mgr = lookup_index.LookupIndexManager(union_db=u_store)
            verifier = avatar_verify.AvatarVerifier()
            bridge = webui_bridge.LookupBridge(u_store, idx_mgr, verifier)
            _runtime = (u_store, idx_mgr, bridge)
        return _runtime


def _set_runtime_for_test(u_store, idx_mgr, bridge, *, sync_webui=True):
    global _runtime, _sync_webui_dispatch
    with _guard:
        _runtime = (u_store, idx_mgr, bridge)
        _sync_webui_dispatch = bool(sync_webui)


def _run_webui_request(plugin_event, Proc, request_id, event_name, payload):
    try:
        bridge = _get_runtime()[2]
        response = bridge.handle(Proc, event_name, payload)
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


def _is_qqguildv2(plugin_event):
    platform = getattr(plugin_event, 'platform', None)
    bot_info = getattr(plugin_event, 'bot_info', None)
    return (
        isinstance(platform, dict)
        and platform.get('sdk') == 'qqGuildv2_link'
        and bot_info is not None
        and bool(getattr(bot_info, 'hash', None))
    )


def _raw_event_data(plugin_event):
    extend = getattr(getattr(plugin_event, 'data', None), 'extend', None)
    if isinstance(extend, dict) and isinstance(extend.get('qq_event_data'), dict):
        return extend['qq_event_data']
    packet = getattr(getattr(getattr(plugin_event, 'sdk_event', None), 'payload', None), 'data', None)
    raw = getattr(packet, 'd', None)
    return raw if isinstance(raw, dict) else {}


def _parse_ts(value):
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str) and value.strip():
        try:
            return int(datetime.datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp())
        except ValueError:
            pass
    return int(time.time())


def _capture_bot(u_store, bot_info):
    bh = getattr(bot_info, 'hash', None)
    aid = getattr(bot_info, 'id', None)
    if bh and aid:
        u_store.record_bot(str(bh), str(aid), source='event')


def _capture_from_message(plugin_event):
    """纯旁路采集：提取 author 与 mentions 中的 union_openid 写入内存缓冲，绝不回复消息。"""
    if not _is_qqguildv2(plugin_event):
        return
    u_store = _get_runtime()[0]
    _capture_bot(u_store, plugin_event.bot_info)
    bot_hash = str(plugin_event.bot_info.hash)
    raw = _raw_event_data(plugin_event)
    seen_at = _parse_ts(raw.get('timestamp'))
    sender = getattr(plugin_event.data, 'sender', None) or {}
    fallback_nick = sender.get('nickname') or sender.get('name') or ''

    author = raw.get('author')
    if isinstance(author, dict):
        openid = author.get('member_openid') or author.get('user_openid') or author.get('id')
        union_openid = author.get('union_openid')
        nick = author.get('username') or fallback_nick
        if openid and union_openid:
            u_store.record_union(bot_hash, openid, union_openid, nickname=nick, source='message', seen_at=seen_at)

    mentions = raw.get('mentions')
    if isinstance(mentions, list):
        for item in mentions:
            if not isinstance(item, dict):
                continue
            openid = item.get('member_openid') or item.get('user_openid') or item.get('id')
            union_openid = item.get('union_openid')
            nick = item.get('username') or item.get('nick') or ''
            if openid and union_openid:
                u_store.record_union(bot_hash, openid, union_openid, nickname=nick, source='mention', seen_at=seen_at)


def _capture_from_member_event(plugin_event):
    if not _is_qqguildv2(plugin_event):
        return
    u_store = _get_runtime()[0]
    _capture_bot(u_store, plugin_event.bot_info)
    bot_hash = str(plugin_event.bot_info.hash)
    raw = _raw_event_data(plugin_event)
    openid = raw.get('member_openid') or getattr(plugin_event.data, 'user_id', None)
    union_openid = raw.get('union_openid')
    if openid and union_openid:
        u_store.record_union(
            bot_hash,
            openid,
            union_openid,
            nickname=raw.get('username') or '',
            source='member_event',
            seen_at=_parse_ts(raw.get('timestamp')),
        )


def _register_online_bots(Proc):
    u_store = _get_runtime()[0]
    bot_dict = getattr(Proc, 'Proc_data', {}).get('bot_info_dict', {}) if Proc is not None else {}
    if not isinstance(bot_dict, dict):
        return
    for bot_hash, info in bot_dict.items():
        platform = getattr(info, 'platform', None)
        if isinstance(platform, dict) and platform.get('sdk') == 'qqGuildv2_link':
            aid = getattr(info, 'id', None)
            if aid:
                u_store.record_bot(str(bot_hash), str(aid), source='init')


class Event:
    """OlivOS 标准插件事件入口（仅 WebUI 交互 + 旁路留档 + scheduleAPI 维护）。"""

    def init(plugin_event, Proc):
        _get_runtime()

    def init_after(plugin_event, Proc):
        try:
            _register_online_bots(Proc)
            _get_runtime()[0].flush()
        except Exception as exc:
            if Proc is not None:
                Proc.log(3, f'{NAMESPACE}: 初始化登记官 Bot 失败: {exc}')

    def group_message(plugin_event, Proc):
        try:
            _capture_from_message(plugin_event)
        except Exception:
            _log.exception('群消息旁路采集失败')

    def private_message(plugin_event, Proc):
        try:
            _capture_from_message(plugin_event)
        except Exception:
            _log.exception('私聊消息旁路采集失败')

    def group_member_increase(plugin_event, Proc):
        try:
            _capture_from_member_event(plugin_event)
        except Exception:
            _log.exception('入群成员旁路采集失败')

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
        # 仅读内存状态/启动后台线程的极轻量事件同步回包（<1ms），其余一律进独立线程池，
        # 绝不卡住 OlivOS 插件主循环与定时任务分发。
        if _sync_webui_dispatch or event_name in _FAST_SYNC_EVENTS:
            _run_webui_request(plugin_event, Proc, request_id, event_name, payload)
            return
        # 关键：在交给后台线程前必须先 set_block(True) 截断后续插件循环，
        # 否则 OlivOS pluginAPI.run_plugin 会继续把 plugin_event.plugin_info['namespace']
        # 覆写成下一个插件名，导致后台线程调用 send('webui', ...) 时校验失败被静默丢弃！
        set_block = getattr(plugin_event, 'set_block', None)
        if callable(set_block):
            set_block(True)
        try:
            _get_webui_pool().submit(_run_webui_request, plugin_event, Proc, request_id, event_name, payload)
        except RuntimeError:
            _run_webui_request(plugin_event, Proc, request_id, event_name, payload)

    def save(plugin_event, Proc):
        _shutdown_webui_pool()
        with _guard:
            rt = _runtime
        if rt is not None:
            try:
                rt[1].close(wait_sec=2.0)
            except Exception as exc:
                if Proc is not None:
                    Proc.log(3, f'{NAMESPACE}: 停止后台索引线程失败: {exc}')
        try:
            _get_runtime()[0].flush(force=True)
        except Exception as exc:
            if Proc is not None:
                Proc.log(3, f'{NAMESPACE}: 保存刷盘失败: {exc}')

    @staticmethod
    @_schedule_interval(id='flush_union_store', minutes=5)
    def scheduled_flush(Proc):
        try:
            _register_online_bots(Proc)
            _get_runtime()[0].flush()
        except Exception as exc:
            if Proc is not None:
                Proc.log(3, f'{NAMESPACE}: 定时刷盘失败: {exc}')

    @staticmethod
    @_schedule_cron(id='daily_prune_union', hour=3, minute=30)
    def scheduled_prune(Proc):
        try:
            _get_runtime()[0].prune()
        except Exception as exc:
            if Proc is not None:
                Proc.log(3, f'{NAMESPACE}: 定时清理过期映射失败: {exc}')
