# -*- encoding: utf-8 -*-
"""CelestePlugin 命令解析、选择会话和 Endless 状态编排。"""

import os
import re
import threading
import time
import uuid
import weakref
from typing import Any

from . import config
from . import function
from . import golden
from . import golden_clients
from . import message_custom
from . import render
from . import utils


selection_session_dict: dict[str, dict[str, Any]] = {}
selection_lock = threading.RLock()
_MAX_SELECTION_SESSIONS = 200
_MAX_SELECTION_RESULTS = 500
_warm_state_lock = threading.Lock()
_prewarm_done_event = threading.Event()
prewarm_started = False
golden_warm_started = False

_endless_locks_guard = threading.Lock()
_endless_user_locks: weakref.WeakValueDictionary[str, utils._PathLock] = weakref.WeakValueDictionary()


def _get_endless_user_lock(plugin_event) -> utils._PathLock:
    """按用户哈希串行化无尽挑战状态变更，防止双击按钮并发写覆盖存档。"""
    user_key = utils.get_user_hash_from_event(plugin_event)
    with _endless_locks_guard:
        lock = _endless_user_locks.get(user_key)
        if lock is None:
            lock = utils._PathLock()
            _endless_user_locks[user_key] = lock
        return lock


subcommand_alias_dict = {
    'help': 'help',
    '帮助': 'help',
    'info': 'search',
    'search': 'search',
    'find': 'search',
    '查询': 'search',
    '搜索': 'search',
    'id': 'id',
    '作者': 'author',
    'author': 'author',
    '分类': 'category',
    'category': 'category',
    'cat': 'category',
    '标签': 'tag',
    'tag': 'tag',
    'random': 'random',
    'rand': 'random',
    '随机': 'random',
    'hot': 'hot',
    'popular': 'hot',
    '热门': 'hot',
    '热榜': 'hot',
    'new': 'new',
    'latest': 'new',
    'recent': 'new',
    '新图': 'new',
    'old': 'old',
    'classic': 'old',
    'vintage': 'old',
    '老图': 'old',
    'top': 'hot',
    'cold': 'cold',
    'niche': 'cold',
    'obscure': 'cold',
    '冷门': 'cold',
    'good': 'good',
    'best': 'good',
    '好图': 'good',
    'bad': 'bad',
    'worst': 'bad',
    '小众图': 'bad',
    '小众': 'bad',
    '烂图': 'bad',
    'pools': 'pools',
    'pool': 'pools',
    'explore': 'pools',
    'discover': 'pools',
    '发现': 'pools',
    '图池': 'pools',
    'today': 'today',
    '每日': 'today',
    '今日': 'today',
    'jump': 'jump',
    'page': 'jump',
    '跳页': 'jump',
    '跳转': 'jump',
    'prevpage': 'page_prev',
    '上一页': 'page_prev',
    '上页': 'page_prev',
    'nextpage': 'page_next',
    '下一页': 'page_next',
    '下页': 'page_next',
    'update': 'update',
    'refresh': 'update',
    '刷新': 'update',
    '更新列表': 'update',
    '更新': 'update',
    'endless': 'endless',
    '无尽': 'endless',
    'status': 'plugin_status',
    '状态': 'plugin_status',
    'on': 'plugin_on',
    '开启': 'plugin_on',
    '启用': 'plugin_on',
    'off': 'plugin_off',
    '关闭': 'plugin_off',
    '禁用': 'plugin_off',
}


endless_action_alias_dict = {
    'help': 'help',
    '帮助': 'help',
    'start': 'start',
    '开始': 'start',
    'status': 'status',
    '状态': 'status',
    'continue': 'continue',
    '继续': 'continue',
    '下一图': 'continue',
    'clear': 'clear',
    '通关': 'clear',
    '过关': 'clear',
    'fc': 'full_clear',
    'fullclear': 'full_clear',
    '全收集': 'full_clear',
    '全清': 'full_clear',
    'skip': 'skip',
    '跳过': 'skip',
    'reroll': 'reroll',
    'badmap': 'reroll',
    'bad': 'reroll',
    '坏图': 'reroll',
    '重抽': 'reroll',
    'undo': 'undo',
    '撤销': 'undo',
    'giveup': 'give_up',
    '放弃': 'give_up',
    'detail': 'detail',
    '详情': 'detail',
    'record': 'record',
    '记录': 'record',
    'end': 'end',
    '结束': 'end',
}


def start_prewarm_thread(Proc) -> None:
    """插件加载时检查一次 WEGFan 本地索引：有就只补增量，没有才全量构建。"""
    global prewarm_started
    with _warm_state_lock:
        if prewarm_started:
            return
        prewarm_started = True

    def worker():
        try:
            warm_result = function.warm_index()
            if not warm_result.get('ok'):
                utils.error_log(Proc, f'WEGFan 本地索引不可用：{warm_result.get("error", "未知错误")}')
            elif warm_result.get('error'):
                utils.info_log(
                    Proc,
                    f'WEGFan 本地索引 {warm_result["count"]:,} 条（{warm_result["mode"]}，新增 {warm_result["added"]}），'
                    f'本次增量有问题：{warm_result["error"]}',
                )
            else:
                utils.info_log(
                    Proc,
                    f'WEGFan 本地索引就绪：{warm_result["count"]:,} 条'
                    f'（{warm_result["mode"]}，新增 {warm_result["added"]}）。',
                )
        finally:
            _prewarm_done_event.set()

    threading.Thread(target=worker, name='CelestePluginPrewarm', daemon=True).start()


def handle_init(plugin_event, Proc) -> None:
    utils.reset_stop_event()
    _prewarm_done_event.clear()
    utils.ensure_runtime_storage_by_event(plugin_event)
    start_prewarm_thread(Proc)
    start_golden_warm_thread(Proc)
    utils.info_log(Proc, 'CelestePlugin init 完成。')


def start_golden_warm_thread(Proc) -> None:
    """金榜快照落盘后先把索引建好，与 WEGFan 预热错峰单飞加载，避免启动并发重复读盘。"""
    global golden_warm_started
    with _warm_state_lock:
        if golden_warm_started:
            return
        golden_warm_started = True

    def worker():
        # 等待 WEGFan 预热最多 2 秒（优先读完 12MB 索引），再顺序加载金榜本地快照并触发后台刷新。
        if prewarm_started and not _prewarm_done_event.is_set():
            _prewarm_done_event.wait(2.0)
        if utils.is_stopping():
            return
        try:
            index = golden.get_index()
            utils.info_log(Proc, f'金榜索引就绪：{len(index.entries):,} 条')
        except Exception as exc:
            utils.error_log(Proc, f'金榜索引预热失败：{type(exc).__name__}')
        if utils.is_stopping():
            return
        golden_clients.schedule_refresh()
        # 30 秒后再建一次（可被 save() 立即唤醒退出），把刚刷新回来的数据合并进去。
        if utils.wait_stop_event(30):
            return
        try:
            index = golden.get_index()
            utils.info_log(Proc, f'金榜索引就绪：{len(index.entries):,} 条')
        except Exception as exc:
            utils.error_log(Proc, f'金榜索引预热失败：{type(exc).__name__}')

    threading.Thread(target=worker, name='CelestePluginGoldenWarm', daemon=True).start()


def handle_init_after(plugin_event, Proc) -> None:
    utils.ensure_runtime_storage_by_event(plugin_event)


def handle_private_message(plugin_event, Proc) -> None:
    handle_message(plugin_event, Proc)


def handle_group_message(plugin_event, Proc) -> None:
    handle_message(plugin_event, Proc)


def handle_heartbeat(plugin_event, Proc) -> None:
    clear_expired_selection_sessions()
    function.maybe_schedule_incremental()
    function.maybe_prune_short_caches()
    golden_clients.schedule_refresh()


def handle_save(plugin_event, Proc) -> None:
    """卸载/重载时广播停止信号，清理会话、线程池、HTTP 连接池并重置预热标志。"""
    global prewarm_started, golden_warm_started
    utils.signal_stop_event()
    _prewarm_done_event.set()
    with selection_lock:
        selection_session_dict.clear()
    with _warm_state_lock:
        prewarm_started = False
        golden_warm_started = False
    utils.shutdown_cover_pool()
    function.close_http_session()


def process_button_data(plugin_event, button_data: str, *, bot_config: dict[str, Any] | None = None) -> bool:
    """分发 QQ 回调事件携带的 clst:<action>:<arg>。"""
    button_data = utils.safe_str(button_data).strip()
    if not button_data.startswith('clst:'):
        return False
    if not utils.check_core_group_enable(plugin_event):
        return False
    if utils.is_group_disabled(plugin_event, bot_config=bot_config):
        return False
    parts = button_data.split(':', 2)
    action = parts[1] if len(parts) > 1 else ''
    argument = parts[2] if len(parts) > 2 else ''

    if action == 'cancel':
        with selection_lock:
            selection_session_dict.pop(build_selection_key(plugin_event), None)
        utils.reply_message(plugin_event, '已结束选择。')
        return True
    if action == 'id':
        handle_id(plugin_event, argument)
        return True
    if action == 'cell' or (action == 'gold' and argument.startswith('detail:')):
        golden.detail(plugin_event, 'weg', argument.removeprefix('detail:'), reply_detail)
        return True
    if action == 'hist' and argument.startswith('detail:'):
        source, _, slug = argument.removeprefix('detail:').partition(':')
        if source in ('hisy', 'cnhist') and slug:
            golden.detail(plugin_event, source, slug, reply_detail)
        return True
    if action == 'online' and argument.startswith('pg:'):
        page_text = argument.removeprefix('pg:')
        include_gb = page_text.startswith('all:')
        page_text = page_text.removeprefix('all:')
        page = 'jump' if page_text == 'jump' else golden.number(page_text)
        if page:
            golden.send_online(plugin_event, include_gb, page)
        return True
    if action in ('gold', 'hist') and argument.startswith('pick:'):
        token, _, number = argument.removeprefix('pick:').partition(':')
        session = get_selection_session(plugin_event)
        index = golden.number(number)
        if not session or session.get('golden_token') != token or not index:
            utils.reply_message(plugin_event, '这次选择已经过期，请重新搜索。')
        else:
            select_golden_candidate(plugin_event, session, index - 1)
        return True

    if action == 'help':
        send_help(plugin_event, argument)
        return True
    if action == 'status':
        handle_plugin_switch(plugin_event, 'plugin_status')
        return True
    if action == 'rnd':
        handle_random(plugin_event, argument)
        return True
    if action == 'hot':
        # 1.7.x 的旧卡片里是 clst:hot:N，继续保持可用。
        handle_pool(plugin_event, 'hot', argument)
        return True
    if action == 'pool':
        pool_key, _, pool_count = argument.partition(':')
        handle_pool(plugin_event, pool_key, pool_count)
        return True
    if action == 'pools':
        handle_pools(plugin_event)
        return True
    if action == 'today':
        handle_today(plugin_event)
        return True
    if action == 'en':
        handle_endless(plugin_event, argument)
        return True
    if action == 'end':
        with selection_lock:
            selection_session_dict.pop(build_selection_key(plugin_event), None)
        utils.reply_message(plugin_event, '已结束本次 Celeste Mod 选择。')
        return True
    if action == 'pg':
        session = get_selection_session(plugin_event)
        if not session:
            utils.reply_message(plugin_event, '这次选择已经过期，请重新搜索。')
            return True
        reply_hint = ''
        with selection_lock:
            page_size = max(1, int(session.get('page_size', 8)))
            page_count = max(1, (len(session.get('results', [])) + page_size - 1) // page_size)
            current_page = min(max(0, int(session.get('page_index', 0))), page_count - 1)
            if argument == 'next':
                if current_page >= page_count - 1:
                    reply_hint = '已经是最后一页了。'
                else:
                    session['page_index'] = current_page + 1
                    session['updated_at'] = time.time()
            elif argument == 'prev':
                if current_page <= 0:
                    reply_hint = '已经是第一页了。'
                else:
                    session['page_index'] = current_page - 1
                    session['updated_at'] = time.time()
            elif argument == 'jump':
                session['await_page'] = True
                session['updated_at'] = time.time()
                reply_hint = f'请输入页码 1 至 {page_count}。'
        if reply_hint:
            utils.reply_message(plugin_event, reply_hint)
            return True
        send_selection_page(plugin_event, session)
        return True
    if action == 'sel':
        try:
            index = int(argument)
        except Exception:
            return True
        error_text = ''
        selected_item = None
        with selection_lock:
            _clear_expired_selection_sessions_locked(time.time())
            session_key = build_selection_key(plugin_event)
            session = selection_session_dict.get(session_key)
            if not session:
                error_text = '这次选择已经过期，请重新搜索。'
            elif session.get('golden_mode'):
                error_text = '这个序号已经失效，请重新选择。'
            else:
                results = session.get('results', [])
                if index < 0 or index >= len(results):
                    error_text = '这个序号已经失效，请重新搜索。'
                else:
                    selected_item = results[index]
                    selection_session_dict.pop(session_key, None)
        if error_text:
            utils.reply_message(plugin_event, error_text)
            return True
        if selected_item is not None:
            reply_detail(plugin_event, selected_item)
        return True
    return False


@utils.log_exception('handle_button_click')
def handle_button_click(plugin_event, Proc) -> None:
    """QQ 官方机器人按钮回调入口。"""
    data = getattr(plugin_event, 'data', None)
    button_data = utils.safe_str(getattr(data, 'button_data', ''))
    if not button_data.startswith('clst:'):
        return
    if not utils.load_global_config().get('global_enable_switch', True):
        return
    raw_bot_hash = utils.get_bot_hash_from_event(plugin_event)
    bot_config = utils.load_bot_config(raw_bot_hash)
    if not bot_config.get('bot_enable_switch', True):
        return
    process_button_data(plugin_event, button_data, bot_config=bot_config)


def build_selection_key(plugin_event) -> str:
    linked_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
    user_id = utils.get_sender_id_from_event(plugin_event)
    group_id = utils.get_group_id_from_event(plugin_event)
    host_id = utils.get_host_id_from_event(plugin_event)
    if group_id:
        return f'{linked_hash}|group|{host_id}|{group_id}|{user_id}'
    return f'{linked_hash}|private|{user_id}'


def _clear_expired_selection_sessions_locked(current_time: float) -> None:
    """在持有 selection_lock 时清理已过期选择会话。"""
    expired_keys = []
    for session_key, session in selection_session_dict.items():
        timeout_seconds = float(session.get('timeout_seconds', 300))
        if current_time - float(session.get('updated_at', 0)) > timeout_seconds:
            expired_keys.append(session_key)
    for session_key in expired_keys:
        selection_session_dict.pop(session_key, None)


def clear_expired_selection_sessions() -> None:
    current_time = time.time()
    with selection_lock:
        _clear_expired_selection_sessions_locked(current_time)


def save_selection_session(
    plugin_event,
    results: list[dict[str, Any]],
    total_count: int,
    title: str,
    partial: bool = False,
    notice: str = '',
) -> dict[str, Any]:
    global_config = utils.load_global_config()
    now = time.time()
    capped_results = list(results[:_MAX_SELECTION_RESULTS])
    session = {
        'results': capped_results,
        'total_count': total_count,
        'title': title,
        'partial': partial,
        'notice': notice,
        'page_index': 0,
        'page_size': max(1, int(global_config.get('result_page_size', 8))),
        'timeout_seconds': max(30, int(global_config.get('selection_timeout_seconds', 300))),
        'updated_at': now,
    }
    session_key = build_selection_key(plugin_event)
    with selection_lock:
        _clear_expired_selection_sessions_locked(now)
        selection_session_dict[session_key] = session
        if len(selection_session_dict) > _MAX_SELECTION_SESSIONS:
            overflow = len(selection_session_dict) - _MAX_SELECTION_SESSIONS
            stale_keys = sorted(
                selection_session_dict,
                key=lambda key: float((selection_session_dict.get(key) or {}).get('updated_at', 0) or 0),
            )[:overflow]
            for stale_key in stale_keys:
                if stale_key != session_key:
                    selection_session_dict.pop(stale_key, None)
    return session


def get_selection_session(plugin_event) -> dict[str, Any] | None:
    now = time.time()
    with selection_lock:
        _clear_expired_selection_sessions_locked(now)
        return selection_session_dict.get(build_selection_key(plugin_event))


def render_selection_page(session: dict[str, Any]) -> str:
    with selection_lock:
        session['updated_at'] = time.time()
        results = list(session.get('results', []))
        page_size = max(1, int(session.get('page_size', 8)))
        page_count = max(1, (len(results) + page_size - 1) // page_size)
        page_index = min(max(0, int(session.get('page_index', 0))), page_count - 1)
        session['page_index'] = page_index
        title = session.get('title', 'Celeste Mod 搜索')
        total_count = session.get('total_count', len(results))
        partial = bool(session.get('partial'))
        notice = session.get('notice', '')
    start_index = page_index * page_size
    page_items = results[start_index : start_index + page_size]

    lines = [
        f'【{title}】',
        f'第 {page_index + 1}/{page_count} 页，共匹配 {total_count} 项',
    ]
    if partial:
        lines.append('提示：WEGFan 不提供自由标签，本次按子分类、标题与简介关键词匹配，结果可能不完整。')
    if notice:
        lines.append(f'提示：{notice}')
    for offset, item in enumerate(page_items):
        lines.append(function.format_list_item(item, start_index + offset + 1))
    lines.append('直接发送本页序号查看详情；发送“下一页”“上一页”“跳页3”翻页，或发送“结束”退出选择。')
    return '\n'.join(lines)


def reply_detail_data(
    plugin_event,
    detail: dict[str, Any],
    compact: bool = False,
    *,
    heading: str = '',
    show_random: bool = False,
    show_endless: bool = False,
    show_today: bool = False,
    show_pool: str = '',
) -> None:
    """用已拿到的详情直接发页面：优先 Markdown + 按钮，失败才回退纯文本。"""
    if utils.can_send_markdown(plugin_event):
        text, keyboard, images = render.render_detail(
            detail,
            compact=compact,
            heading=heading,
            show_random=show_random,
            show_endless=show_endless,
            show_today=show_today,
            show_pool=show_pool,
        )
        if utils.reply_markdown(plugin_event, text, keyboard, images=images):
            return
    utils.reply_long_text(
        plugin_event,
        function.format_detail(detail, compact=compact, heading=heading),
    )


def reply_detail(
    plugin_event, item: dict[str, Any], compact: bool = False, *, show_random: bool = False, show_endless: bool = False
) -> None:
    detail_result = function.hydrate_item(item)
    if not detail_result.get('ok'):
        utils.reply_message(plugin_event, f'获取 Mod 详情失败：{detail_result.get("error", "未知错误")}')
        return
    reply_detail_data(
        plugin_event,
        detail_result['data'],
        compact,
        show_random=show_random,
        show_endless=show_endless,
    )


def send_help(plugin_event, topic: str = '') -> None:
    """帮助首页只列分类；`帮助 查询` 或点按钮再看某一类的完整命令。"""
    topic_key = render.resolve_help_topic(topic)
    if utils.can_send_markdown(plugin_event):
        if topic_key:
            pools = function.build_all_pools() if topic_key == 'pools' else None
            text, keyboard = render.render_help_topic(topic_key, pools)
        else:
            text, keyboard = render.render_help()
        if utils.reply_markdown(plugin_event, text, keyboard):
            return
    if topic_key:
        utils.reply_message(plugin_event, message_custom.help_topic_text(topic_key))
    else:
        utils.reply_message(plugin_event, message_custom.help_text)


def send_selection_page(plugin_event, session: dict[str, Any]) -> None:
    with selection_lock:
        session['updated_at'] = time.time()
        golden_mode = session.get('golden_mode')
        title = utils.safe_str(session.get('title'), 'Celeste Mod 搜索')
        results = list(session.get('results', []))
        page_index = int(session.get('page_index', 0))
        page_size = max(1, int(session.get('page_size', 8)))
        total_count = int(session.get('total_count', len(results)))
        notice = utils.safe_str(session.get('notice'))
    if golden_mode:
        send_golden_selection_page(plugin_event, session)
        return
    if utils.can_send_markdown(plugin_event):
        text, keyboard = render.render_list(
            title,
            results,
            page_index,
            page_size,
            total_count,
            notice,
        )
        if utils.reply_markdown(plugin_event, text, keyboard):
            return
    utils.reply_long_text(plugin_event, render_selection_page(session))


def send_endless_state(plugin_event, state: dict[str, Any], notice: str = '') -> None:
    if utils.can_send_markdown(plugin_event):
        text, keyboard, images = render.render_endless(state, notice)
        if utils.reply_markdown(plugin_event, text, keyboard, images=images):
            return
    utils.reply_long_text(plugin_event, function.format_endless_state(state, notice))


def reply_search_result(
    plugin_event,
    search_result: dict[str, Any],
    title: str,
) -> None:
    if not search_result.get('ok'):
        utils.reply_message(plugin_event, f'查询失败：{search_result.get("error", "未知错误")}')
        return
    results = search_result.get('results', [])
    if not results:
        utils.reply_message(plugin_event, '没有找到符合条件的 Celeste Mod。')
        return
    if len(results) == 1:
        if search_result.get('partial'):
            utils.reply_message(plugin_event, '提示：WEGFan 不提供自由标签，本次按子分类、标题与简介关键词匹配。')
        if search_result.get('notice'):
            utils.reply_message(plugin_event, f'提示：{search_result["notice"]}')
        reply_detail(plugin_event, results[0])
        return
    session = save_selection_session(
        plugin_event,
        results,
        int(search_result.get('count', len(results))),
        title,
        partial=bool(search_result.get('partial', False)),
        notice=utils.safe_str(search_result.get('notice', '')),
    )
    send_selection_page(plugin_event, session)


def send_golden_candidates(plugin_event, mode, entries):
    items = [{'name': entry.name, 'author': entry.author, 'campaign': entry.campaign, 'entry': entry}
             for entry in entries]
    session = save_selection_session(plugin_event, items, len(items), '匹配到多张地图')
    with selection_lock:
        session.update(golden_mode=mode, golden_token=uuid.uuid4().hex[:12], page_size=5)
    send_selection_page(plugin_event, session)


def send_golden_selection_page(plugin_event, session):
    lines = ['匹配到多张地图，请回复序号选择：']
    buttons = []
    action = 'gold' if session['golden_mode'] == 'gb' else 'hist'
    token = session['golden_token']
    for index, item in enumerate(session['results'], 1):
        entry = item['entry']
        campaign = item.get('campaign') or getattr(entry, 'campaign', '')
        pack = f'图包：{campaign}' if campaign else ''
        metadata = '｜'.join(filter(None, (pack, entry.author or '作者未知', entry.year)))
        lines.append(f'{index}. {entry.name}｜{metadata}')
        buttons.append(render.button(f'选 {index}', f'clst:{action}:pick:{token}:{index}', callback=True))
    if utils.can_send_markdown(plugin_event):
        body = '\n'.join(render._golden_text(line, True) for line in lines)
        rows = [buttons[idx:idx + 5] for idx in range(0, len(buttons), 5)]
        rows.append([render.button('结束', 'clst:cancel', callback=True)])
        keyboard = render.keyboard(rows, per_row=5)
        if utils.reply_markdown(plugin_event, body, keyboard):
            return
    utils.reply_long_text(
        plugin_event,
        '\n'.join(render._golden_text(line, False) for line in lines) + '\n回复「结束」取消这次选择。',
    )


def select_golden_candidate(plugin_event, session, index):
    with selection_lock:
        key = build_selection_key(plugin_event)
        if selection_session_dict.get(key) is not session:
            return
        entry = session['results'][index]['entry'] if 0 <= index < len(session['results']) else None
        if entry is not None:
            selection_session_dict.pop(key, None)
    if entry is None:
        utils.reply_message(plugin_event, f'请输入序号 1 至 {len(session["results"])}。')
        return
    golden.reply_for_entry(plugin_event, session['golden_mode'], entry)


def handle_selection_input(plugin_event, message_text: str) -> bool:
    session = get_selection_session(plugin_event)
    if session is None:
        return False
    if session.get('golden_mode') and (choice := golden.number(utils.safe_str(message_text).strip())) is not None:
        select_golden_candidate(plugin_event, session, choice - 1)
        return True
    text = utils.safe_str(message_text).strip().lower()
    if text in ['取消', 'cancel', 'end', '结束']:
        with selection_lock:
            selection_session_dict.pop(build_selection_key(plugin_event), None)
        utils.reply_message(plugin_event, '已结束本次 Celeste Mod 选择。')
        return True

    action_kind = ''
    reply_hint = ''
    selected_item = None
    with selection_lock:
        page_size = max(1, int(session.get('page_size', 8)))
        results = session.get('results', [])
        page_count = max(1, (len(results) + page_size - 1) // page_size)
        if session.get('await_page') and text.isdigit():
            session.pop('await_page', None)
            page_number = int(text)
            if page_number < 1 or page_number > page_count:
                session['await_page'] = True
                reply_hint = f'页码范围为 1 至 {page_count}，请重新发送页码。'
            else:
                session['page_index'] = page_number - 1
                session['updated_at'] = time.time()
                action_kind = 'page'
        elif text in ['下一页', '下页', 'next', 'down']:
            session['page_index'] = min(page_count - 1, int(session.get('page_index', 0)) + 1)
            session['updated_at'] = time.time()
            action_kind = 'page'
        elif text in ['上一页', '上页', 'prev', 'previous', 'up']:
            session['page_index'] = max(0, int(session.get('page_index', 0)) - 1)
            session['updated_at'] = time.time()
            action_kind = 'page'
        else:
            page_match = re.fullmatch(r'(?:跳页|第|page)\s*(\d+)\s*(?:页)?', text)
            if page_match:
                page_number = int(page_match.group(1))
                if page_number < 1 or page_number > page_count:
                    reply_hint = f'页码范围为 1 至 {page_count}。'
                else:
                    session['page_index'] = page_number - 1
                    session['updated_at'] = time.time()
                    action_kind = 'page'
            elif text.isdigit():
                session['updated_at'] = time.time()
                selected_index = int(text) - 1
                page_index = int(session.get('page_index', 0))
                current_start = page_index * page_size
                current_end = min(len(results), current_start + page_size)
                if selected_index < current_start or selected_index >= current_end:
                    reply_hint = f'请输入本页序号 {current_start + 1} 至 {current_end}。'
                else:
                    selected_item = results[selected_index]
                    selection_session_dict.pop(build_selection_key(plugin_event), None)
                    action_kind = 'select'
            else:
                return False

    if reply_hint:
        utils.reply_message(plugin_event, reply_hint)
        return True
    if action_kind == 'page':
        send_selection_page(plugin_event, session)
        return True
    if action_kind == 'select' and selected_item is not None:
        reply_detail(plugin_event, selected_item)
        return True
    return False


# 英文池名同时是常见英文单词，`.clst old times` 应该当标题搜索而不是「老图池 + 参数 times」。
english_pool_alias_set = {
    'new',
    'latest',
    'recent',
    'old',
    'classic',
    'vintage',
    'hot',
    'popular',
    'top',
    'cold',
    'niche',
    'obscure',
    'good',
    'best',
    'bad',
    'worst',
}


def looks_like_english_pool_search(command_argument: str, pool_argument: str) -> bool:
    """英文池名后面跟的不是纯数字时，按标题搜索处理。"""
    tokens = utils.safe_str(command_argument).split(None, 1)
    first = tokens[0].lower() if tokens else ''
    if first not in english_pool_alias_set:
        return False
    tail = utils.safe_str(pool_argument).strip()
    return bool(tail) and not tail.isdigit()


def parse_subcommand(command_argument: str) -> tuple[str, str]:
    command_info = utils.parse_command(
        command_argument,
        allow_no_prefix=True,
        command_name=list(subcommand_alias_dict.keys()),
    )
    if not command_info.get('is_command'):
        return '', command_argument.strip()
    canonical_name = subcommand_alias_dict.get(command_info['command_name'], '')
    return canonical_name, command_info.get('command_argument', '')


def handle_id(plugin_event, argument: str) -> None:
    matched = re.fullmatch(r'(?:(Mod|Tool|Wip)\s*[:#]?\s*)?(\d+)', argument.strip(), flags=re.I)
    if not matched:
        utils.reply_message(plugin_event, '用法：.clst id 424541，或 .clst id Tool:6924')
        return
    item_type = matched.group(1) or 'Mod'
    item_type = item_type[:1].upper() + item_type[1:].lower()
    result = function.get_item_by_id(int(matched.group(2)), item_type)
    if not result.get('ok'):
        utils.reply_message(plugin_event, f'精确查询失败：{result.get("error", "未知错误")}')
        return
    # 精确查询跟详情页一样走 Markdown + 下载/链接按钮，不再退回纯文本。
    reply_detail_data(plugin_event, result['data'])


def parse_count_argument(argument: str, label: str = '随机') -> tuple[bool, int, str]:
    text = utils.safe_str(argument).strip()
    if not text:
        return True, 1, ''
    matched = re.fullmatch(r'(\d+)', text)
    if not matched:
        return False, 0, f'{label}数量应为整数，例如 .clst {label} 5'
    count = int(matched.group(1))
    max_count = int(utils.load_global_config().get('random_max_count', 10))
    if count < 1 or count > max_count:
        return False, 0, f'{label}数量范围为 1 至 {max_count}。'
    return True, count, ''


def parse_random_count(argument: str) -> tuple[bool, int, str]:
    return parse_count_argument(argument, '随机')


def handle_page_turn(plugin_event, direction: int) -> None:
    """处理 .clst 上一页 / .clst 下一页（按钮指令型点击后就是这两条命令）。"""
    session = get_selection_session(plugin_event)
    if not session:
        utils.reply_message(plugin_event, '当前没有可翻页的列表，请先搜索。')
        return
    reply_hint = ''
    with selection_lock:
        page_size = max(1, int(session.get('page_size', 8)))
        page_count = max(1, (len(session.get('results', [])) + page_size - 1) // page_size)
        current_page = min(max(0, int(session.get('page_index', 0))), page_count - 1)
        target_page = current_page + (1 if direction > 0 else -1)
        if target_page < 0:
            reply_hint = '已经是第一页了。'
        elif target_page > page_count - 1:
            reply_hint = '已经是最后一页了。'
        else:
            session['page_index'] = target_page
            session.pop('await_page', None)
            session['updated_at'] = time.time()
    if reply_hint:
        utils.reply_message(plugin_event, reply_hint)
        return
    send_selection_page(plugin_event, session)


def handle_jump(plugin_event, argument: str) -> None:
    """处理 .clst 跳页 / .clst 跳转 [页码]。"""
    session = get_selection_session(plugin_event)
    if not session:
        utils.reply_message(plugin_event, '当前没有可翻页的列表，请先搜索。')
        return
    text = utils.safe_str(argument).strip()
    reply_hint = ''
    with selection_lock:
        page_size = max(1, int(session.get('page_size', 8)))
        page_count = max(1, (len(session.get('results', [])) + page_size - 1) // page_size)
        if not text:
            session['await_page'] = True
            session['updated_at'] = time.time()
            reply_hint = f'请输入页码 1 至 {page_count}。'
        elif not text.isdigit():
            reply_hint = f'页码应为 1 至 {page_count} 的数字。'
        else:
            page_number = int(text)
            if page_number < 1 or page_number > page_count:
                reply_hint = f'页码范围为 1 至 {page_count}。'
            else:
                session['page_index'] = page_number - 1
                session.pop('await_page', None)
                session['updated_at'] = time.time()
    if reply_hint:
        utils.reply_message(plugin_event, reply_hint)
        return
    send_selection_page(plugin_event, session)


def handle_random(plugin_event, argument: str) -> None:
    valid, count, error = parse_random_count(argument)
    if not valid:
        utils.reply_message(plugin_event, error)
        return
    random_result = function.random_mods(count)
    if not random_result.get('ok'):
        utils.reply_message(plugin_event, f'随机失败：{random_result.get("error", "未知错误")}')
        return
    results = random_result.get('results', [])
    if count == 1 and results:
        # 单图仍展示完整简介，并带继续随机的回调。
        reply_detail(plugin_event, results[0], show_random=True)
        return
    if utils.can_send_markdown(plugin_event):
        text, keyboard, images = render.render_random_summary(results)
        if utils.reply_markdown(plugin_event, text, keyboard, images=images):
            return
    detail_texts = []
    for index, item in enumerate(results, start=1):
        heading = f'【随机 {index}/{count}】'
        detail_texts.append(function.format_detail(item, compact=True, heading=heading))
    if not detail_texts:
        utils.reply_message(plugin_event, '随机到了候选条目，但详情暂时无法获取。')
        return
    utils.reply_long_text(plugin_event, '\n\n──────────\n\n'.join(detail_texts))


def handle_pools(plugin_event) -> None:
    """发现页：六个挑图池的口径与池内张数，按钮点一下直接抽一张。"""
    pools = function.build_all_pools()
    if not any(int(pool.get('pool_size', 0) or 0) for pool in pools):
        utils.reply_message(plugin_event, '所有池子现在都是空的，可能是本地索引还没建好，稍后再试。')
        return
    if utils.can_send_markdown(plugin_event):
        text, keyboard = render.render_pool_home(pools)
        if utils.reply_markdown(plugin_event, text, keyboard):
            return
    lines = ['【挑图池】']
    for pool in pools:
        lines.append(
            f"{pool.get('label', '池子')} · {pool.get('rule', '')} · "
            f"池内 {int(pool.get('pool_size', 0) or 0):,} 张"
        )
    lines.append('发送 .clst 新图 / 老图 / 热门 / 冷门 / 好图 / 小众图 [张数] 抽取。')
    utils.reply_long_text(plugin_event, '\n'.join(lines))


def handle_pool(plugin_event, key: str, argument: str) -> None:
    """按池子抽图：单张走详情页，多张走概要页；页面结构与随机一致。"""
    pool_key = utils.safe_str(key).strip().lower()
    meta = function.POOL_META.get(pool_key)
    if not meta:
        utils.reply_message(plugin_event, '没有这个池子，发 .clst 发现 看看都有哪些。')
        return
    label = meta[1]
    valid, count, error = parse_count_argument(argument, label)
    if not valid:
        utils.reply_message(plugin_event, error)
        return
    pool_result = function.pool_mods(pool_key, count)
    if not pool_result.get('ok'):
        utils.reply_message(plugin_event, f"{meta[0]}抽不出来：{pool_result.get('error', '未知错误')}")
        return
    results = pool_result.get('results', [])
    heading = utils.safe_str(pool_result.get('heading'))
    notices = []
    if len(results) < count:
        notices.append(f'池里只有 {int(pool_result.get("pool_size", 0) or 0)} 张，这次全给你了。')
    if pool_key == 'bad':
        notices.append('喜欢数只是参考，很多冷门神图根本没人点喜欢。')
    notice = ' '.join(notices)
    if count == 1 and results:
        reply_detail_data(plugin_event, results[0], heading=heading, show_pool=pool_key)
        return
    if utils.can_send_markdown(plugin_event):
        text, keyboard, images = render.render_pool_summary(results, heading, pool_key, notice)
        if utils.reply_markdown(plugin_event, text, keyboard, images=images):
            return
    detail_texts = []
    for index, item in enumerate(results, start=1):
        heading_text = f'【{label} {index}/{len(results)}】'
        detail_texts.append(function.format_detail(item, compact=True, heading=heading_text))
    if not detail_texts:
        utils.reply_message(plugin_event, '池里抽到了候选条目，但详情暂时无法获取。')
        return
    utils.reply_long_text(plugin_event, '\n\n──────────\n\n'.join(detail_texts))


def get_today_file_path(plugin_event) -> str:
    """每日推荐按人隔离：跟随群链，同一个人跨群共享当日结果。"""
    return os.path.join(utils.get_personal_storage_dir(plugin_event), 'today.json')


def handle_today(plugin_event) -> None:
    today_date = function.get_hong_kong_date()
    cache_path = get_today_file_path(plugin_event)
    cached = utils.read_json_file(cache_path, {})
    cached_detail = cached.get('detail', {})
    if not isinstance(cached_detail, dict):
        cached_detail = {}
    if (
        cached.get('date') == today_date
        and cached.get('source') == 'wegfan_random'
        and cached_detail
    ):
        detail = cached_detail
    else:
        daily_result = function.get_daily_mod(today_date)
        if not daily_result.get('ok'):
            utils.reply_message(plugin_event, f'今日 Mod 获取失败：{daily_result.get("error", "未知错误")}')
            return
        detail = daily_result['data']
        utils.save_json_file(
            cache_path,
            {'date': today_date, 'source': 'wegfan_random', 'detail': detail},
        )
    heading = f'{today_date} 今日 Mod'
    if utils.can_send_markdown(plugin_event):
        text, keyboard, images = render.render_detail(detail, heading=heading, show_today=True)
        if utils.reply_markdown(plugin_event, text, keyboard, images=images):
            return
    utils.reply_long_text(plugin_event, function.format_detail(detail, heading=f'【{heading}】'))


def handle_refresh(plugin_event) -> None:
    """骰主手动重建 WEGFan 本地索引。"""
    if not utils.is_sender_core_master(plugin_event):
        utils.reply_message(plugin_event, '仅 OlivaDiceCore 骰主可以手动更新 Mod 列表。')
        return
    utils.reply_message(plugin_event, '正在重建 WEGFan 本地索引，约需一两分钟，请稍候……')
    refresh_result = function.refresh_community_data()
    if not refresh_result.get('ok'):
        utils.reply_message(plugin_event, f'WEGFan 索引更新失败：{refresh_result.get("error", "未知错误")}')
        return
    fresh_text_dict = {True: '沿用旧索引', False: '已重新抓取'}
    utils.reply_message(
        plugin_event,
        'WEGFan 本地索引更新完成：\n'
        f'索引条目 {refresh_result["database_count"]:,} 条（{fresh_text_dict[refresh_result["database_from_cache"]]}）'
    )


def get_endless_file_path(plugin_event) -> str:
    return os.path.join(utils.get_personal_storage_dir(plugin_event), 'endless.json')


def get_endless_record_file_path(plugin_event) -> str:
    return os.path.join(utils.get_personal_storage_dir(plugin_event), 'endless_record.json')


def load_endless_state(plugin_event) -> dict[str, Any]:
    return utils.read_json_file(get_endless_file_path(plugin_event), {})


def save_endless_state(plugin_event, state: dict[str, Any]) -> bool:
    return utils.save_json_file(get_endless_file_path(plugin_event), state, compact=True)


def load_endless_record(plugin_event) -> dict[str, Any]:
    return function.normalize_endless_record(
        utils.read_json_file(get_endless_record_file_path(plugin_event), {})
    )


def save_endless_record(plugin_event, record: dict[str, Any]) -> bool:
    return utils.save_json_file(
        get_endless_record_file_path(plugin_event),
        function.normalize_endless_record(record),
    )


def persist_endless_state(plugin_event, state: dict[str, Any]) -> bool:
    if save_endless_state(plugin_event, state):
        return True
    utils.reply_message(plugin_event, '无尽挑战状态保存失败，本次操作未确认，请检查磁盘权限或空间。')
    return False


def record_endless_score(plugin_event, state: dict[str, Any], result: str) -> bool:
    """把本局分数写入跨群共享的个人战绩，并在状态中标记防重。"""
    if state.get('score_recorded'):
        return True
    if not utils.safe_str(state.get('run_id', '')).strip():
        state['run_id'] = uuid.uuid4().hex
    state['finished_at'] = int(time.time())
    try:
        record = function.add_endless_score_record(load_endless_record(plugin_event), state, result)
    except ValueError as exception_object:
        utils.reply_message(plugin_event, f'无尽战绩生成失败：{exception_object}')
        return False
    if not save_endless_record(plugin_event, record):
        utils.reply_message(plugin_event, '无尽战绩保存失败，本次结束操作未确认，请检查磁盘权限或空间。')
        return False
    state['score_recorded'] = True
    state['record_result'] = result
    return True


def remove_recorded_endless_score(plugin_event, state: dict[str, Any]) -> bool:
    """撤销已结束状态时同步撤销个人战绩。"""
    if not state.get('score_recorded'):
        return True
    record = function.remove_endless_score_record(
        load_endless_record(plugin_event),
        utils.safe_str(state.get('run_id', '')),
    )
    if save_endless_record(plugin_event, record):
        return True
    utils.reply_message(plugin_event, '撤销个人无尽战绩失败，本次撤销未执行。')
    return False


def delete_endless_state(plugin_event) -> None:
    try:
        os.remove(get_endless_file_path(plugin_event))
    except FileNotFoundError:
        pass
    except Exception:
        pass


def parse_endless_action(argument: str) -> tuple[str, str]:
    command_info = utils.parse_command(
        argument,
        allow_no_prefix=True,
        command_name=list(endless_action_alias_dict.keys()),
    )
    if not command_info.get('is_command'):
        return '', argument.strip()
    return (
        endless_action_alias_dict.get(command_info['command_name'], ''),
        command_info.get('command_argument', ''),
    )


def handle_plugin_switch(plugin_event, action: str) -> None:
    """处理当前群的 CelestePlugin 独立开关。"""
    if not utils.get_group_switch_key(plugin_event):
        return
    currently_disabled = utils.is_group_disabled(plugin_event)
    if action == 'plugin_status':
        status_text = '关闭' if currently_disabled else '开启'
        utils.reply_message(plugin_event, f'当前群 CelestePlugin 状态：{status_text}')
        return
    if not utils.can_manage_group_switch(plugin_event):
        utils.reply_message(plugin_event, '仅群主、群管理员或 OlivaDiceCore 骰主可以修改本群插件开关。')
        return
    target_disabled = action == 'plugin_off'
    if currently_disabled == target_disabled:
        status_text = '关闭' if target_disabled else '开启'
        utils.reply_message(plugin_event, f'当前群 CelestePlugin 已经是{status_text}状态。')
        return
    if not utils.set_group_disabled(plugin_event, target_disabled):
        utils.reply_message(plugin_event, 'CelestePlugin 群开关保存失败，请检查磁盘权限或空间。')
        return
    status_text = '关闭' if target_disabled else '开启'
    utils.reply_message(plugin_event, f'已将当前群 CelestePlugin 设置为：{status_text}')


def send_endless_help(plugin_event) -> None:
    """无尽帮助页：Markdown + 按钮，失败才回退纯文本。"""
    if utils.can_send_markdown(plugin_event):
        text, keyboard = render.render_endless_help()
        if utils.reply_markdown(plugin_event, text, keyboard):
            return
    utils.reply_message(plugin_event, message_custom.endless_help_text)


def send_endless_record(plugin_event) -> None:
    """个人战绩页：同样走 Markdown + 按钮。"""
    record = load_endless_record(plugin_event)
    if utils.can_send_markdown(plugin_event):
        text, keyboard = render.render_endless_record(record)
        if utils.reply_markdown(plugin_event, text, keyboard):
            return
    utils.reply_message(plugin_event, function.format_endless_record(record))


def handle_endless(plugin_event, argument: str) -> None:
    action, action_argument = parse_endless_action(argument)
    if action in ['', 'help']:
        send_endless_help(plugin_event)
        return

    if action == 'record':
        send_endless_record(plugin_event)
        return

    with _get_endless_user_lock(plugin_event):
        if action == 'start':
            existing_state = load_endless_state(plugin_event)
            if existing_state.get('status') in ['active', 'pending']:
                utils.reply_message(plugin_event, '当前已有进行中的挑战；请先使用“.clst无尽 结束”，避免覆盖进度。')
                return
            if existing_state.get('status') == 'failed':
                if not record_endless_score(plugin_event, existing_state, 'replaced'):
                    return
            initial_skips = 1
            if action_argument.strip():
                if not re.fullmatch(r'\d+', action_argument.strip()):
                    utils.reply_message(plugin_event, '初始跳过次数应为 0 至 10 的整数。')
                    return
                initial_skips = int(action_argument.strip())
            if initial_skips < 0 or initial_skips > 10:
                utils.reply_message(plugin_event, '初始跳过次数应为 0 至 10。')
                return
            random_map_result = function.get_random_map(include_cover_mirror=True)
            if not random_map_result.get('ok'):
                utils.reply_message(plugin_event, f'开始失败：{random_map_result.get("error", "无法抽取地图")}')
                return
            state = function.new_endless_state(initial_skips, random_map_result['data'])
            if not persist_endless_state(plugin_event, state):
                return
            send_endless_state(plugin_event, state, notice='新的 Celeste Endless 已开始。')
            return

        state = load_endless_state(plugin_event)
        if not state:
            utils.reply_message(plugin_event, '当前没有无尽挑战，请使用“.clst无尽 开始”。')
            return

        if action == 'status':
            send_endless_state(plugin_event, state)
            return
        if action == 'continue':
            if state.get('status') != 'pending':
                utils.reply_message(plugin_event, '当前没有等待抽取的下一张地图。')
                return
            random_map_result = function.get_random_map(include_cover_mirror=True)
            if not random_map_result.get('ok'):
                utils.reply_message(plugin_event, f'仍未能抽取下一图：{random_map_result.get("error", "未知错误")}')
                return
            state['current_map'] = function.compact_endless_map(random_map_result['data'])
            state['status'] = 'active'
            state['updated_at'] = int(time.time())
            if not persist_endless_state(plugin_event, state):
                return
            send_endless_state(plugin_event, state, notice='已成功抽取下一图。')
            return
        if action == 'detail':
            current_map = state.get('current_map', {})
            if not current_map:
                utils.reply_message(plugin_event, '当前无尽挑战没有地图信息。')
                return
            reply_detail(plugin_event, current_map, show_endless=True)
            return
        if action == 'end':
            if not record_endless_score(plugin_event, state, 'ended'):
                return
            score = int(state.get('clears', 0) or 0)
            delete_endless_state(plugin_event)
            utils.reply_message(plugin_event, f'本次 Celeste Endless 已结束并记录，最终分数：{score}。')
            return

        if action == 'reroll':
            random_map_result = function.get_random_map(include_cover_mirror=True)
            if not random_map_result.get('ok'):
                utils.reply_message(plugin_event, f'操作未执行：{random_map_result.get("error", "无法抽取下一图")}')
                return
            try:
                new_state = function.transition_endless(state, action, next_map=random_map_result['data'])
            except ValueError as exception_object:
                utils.reply_message(plugin_event, utils.safe_str(exception_object))
                return
            if not persist_endless_state(plugin_event, new_state):
                return
            send_endless_state(plugin_event, new_state, notice='已将当前地图标记为坏图并免费重抽。')
            return

        try:
            new_state = function.transition_endless(state, action)
        except ValueError as exception_object:
            utils.reply_message(plugin_event, utils.safe_str(exception_object))
            return

        if action == 'undo' and state.get('score_recorded'):
            if not remove_recorded_endless_score(plugin_event, state):
                return
        if new_state.get('status') == 'failed':
            record_result = 'give_up' if action == 'give_up' else 'failed'
            if not record_endless_score(plugin_event, new_state, record_result):
                return

        # 正常流转 pending -> active 时先抽下一图再一次落盘，减少一次多余 JSON 写盘；抽图失败仍落盘 pending。
        if new_state.get('status') == 'pending':
            random_map_result = function.get_random_map(include_cover_mirror=True)
            if random_map_result.get('ok'):
                new_state['current_map'] = function.compact_endless_map(random_map_result['data'])
                new_state['status'] = 'active'
                new_state['updated_at'] = int(time.time())
        if not persist_endless_state(plugin_event, new_state):
            return
        action_message_dict = {
            'clear': '已记录普通通关，分数 +1。',
            'full_clear': '已记录全收集，分数 +1、跳过次数 +1。',
            'skip': '已执行跳过。' if state.get('skips', 0) > 0 else '没有可用跳过次数，本局挑战失败。',
            'undo': '已撤销上一步操作。',
            'give_up': '已放弃本局挑战。',
        }
        send_endless_state(
            plugin_event,
            new_state,
            notice=action_message_dict.get(action, '操作完成。'),
        )


def dispatch_clst_command(plugin_event, command_argument: str) -> None:
    argument = command_argument.strip()
    if not argument:
        send_help(plugin_event)
        return

    parsed = utils.parse_command(argument, allow_no_prefix=True, ignore_case=True)
    if mode := golden.ALIASES.get(parsed['command_name']):
        golden.run(plugin_event, mode, parsed['command_argument'], send_golden_candidates, reply_detail)
        return

    subcommand, sub_argument = parse_subcommand(argument)
    if subcommand == 'help':
        send_help(plugin_event, sub_argument)
        return
    if subcommand in ['plugin_status', 'plugin_on', 'plugin_off']:
        handle_plugin_switch(plugin_event, subcommand)
        return
    if subcommand == 'search':
        reply_search_result(plugin_event, function.search_title(sub_argument), f'标题搜索：{sub_argument}')
        return
    if subcommand == 'id':
        handle_id(plugin_event, sub_argument)
        return
    if subcommand == 'author':
        reply_search_result(plugin_event, function.search_author(sub_argument), f'作者搜索：{sub_argument}')
        return
    if subcommand == 'category':
        reply_search_result(plugin_event, function.search_category(sub_argument), f'分类搜索：{sub_argument}')
        return
    if subcommand == 'tag':
        reply_search_result(plugin_event, function.search_tag(sub_argument), f'标签搜索：{sub_argument}')
        return
    if subcommand == 'random':
        handle_random(plugin_event, sub_argument)
        return
    if subcommand in function.POOL_META:
        if not looks_like_english_pool_search(argument, sub_argument):
            handle_pool(plugin_event, subcommand, sub_argument)
            return
    if subcommand == 'pools':
        handle_pools(plugin_event)
        return
    if subcommand == 'today':
        handle_today(plugin_event)
        return
    if subcommand == 'jump':
        handle_jump(plugin_event, sub_argument)
        return
    if subcommand == 'page_prev':
        handle_page_turn(plugin_event, -1)
        return
    if subcommand == 'page_next':
        handle_page_turn(plugin_event, 1)
        return
    if subcommand == 'update':
        handle_refresh(plugin_event)
        return
    if subcommand == 'endless':
        handle_endless(plugin_event, sub_argument)
        return

    reply_search_result(plugin_event, function.search_title(argument), f'标题搜索：{argument}')


@utils.log_exception('handle_message')
def handle_message(plugin_event, Proc) -> None:
    """消息入口：先做纯内存快筛，非本插件命令且无活跃选择会话时零读盘直接返回。"""
    original_text = utils.get_message_text_from_event(plugin_event)
    cleaned_text = utils.strip_reply_segment(original_text)
    at_items, remaining_after_at = utils.parse_at_segments(cleaned_text)
    if at_items and not utils.is_force_reply_to_current_bot(at_items, plugin_event):
        return

    prefix, _remaining = utils.parse_prefix(remaining_after_at, config.allowed_prefix_list)
    root_command: dict[str, Any]
    if prefix:
        root_command = utils.parse_command(
            remaining_after_at,
            prefix_list=config.allowed_prefix_list,
            command_name=config.root_command_name,
        )
        if not root_command.get('is_command'):
            return
    else:
        with selection_lock:
            if not selection_session_dict:
                return
            session_key = build_selection_key(plugin_event)
            active_session = selection_session_dict.get(session_key)
            if active_session is None:
                return
            timeout_seconds = float(active_session.get('timeout_seconds', 300))
            if time.time() - float(active_session.get('updated_at', 0)) > timeout_seconds:
                selection_session_dict.pop(session_key, None)
                return
        root_command = {'is_command': False, 'prefix': '', 'command_name': '', 'command_argument': ''}

    raw_bot_hash = utils.ensure_runtime_storage_by_event(plugin_event)
    if not utils.check_core_group_enable(plugin_event):
        return

    global_config = utils.load_global_config()
    bot_config = utils.load_bot_config(raw_bot_hash)
    if not global_config.get('global_enable_switch', True):
        return
    if not bot_config.get('bot_enable_switch', True):
        return

    if utils.is_group_disabled(plugin_event, bot_config=bot_config):
        if root_command.get('is_command'):
            subcommand, _sub_argument = parse_subcommand(root_command.get('command_argument', ''))
            if subcommand in ['plugin_status', 'plugin_on', 'plugin_off']:
                dispatch_clst_command(plugin_event, root_command.get('command_argument', ''))
        return
    if not prefix and handle_selection_input(plugin_event, remaining_after_at):
        return
    if not root_command.get('is_command'):
        return

    dispatch_clst_command(plugin_event, root_command.get('command_argument', ''))
