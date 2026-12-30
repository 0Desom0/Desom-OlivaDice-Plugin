# -*- encoding: utf-8 -*-
"""IWannaSearch 消息解析与回复。"""

import datetime
import json
import math
import os
import re
import threading
import time
from typing import Any, Dict, List, Tuple

from . import config
from . import function
from . import markdown
from . import utils


management_command_name_set = {'iwglobal', 'iwbot'}
_selection_lock = threading.RLock()
_MAX_SELECTION_SESSIONS = 300
_MAX_SELECTION_ITEMS = 200
_INDEX_UPDATE_FAST_WAIT_SECONDS = 0.2
selection_session_dict: Dict[str, Dict[str, Any]] = {}
number_pattern = re.compile(r'^\d+$')
random_tag_pattern = re.compile(r'--tag=(.*)')

FLAG_KEY_MAP = {
    'tag': 'tag',
    'tags': 'tag',
    'tag_not': 'tag_not',
    'tags_not': 'tag_not',
    'not_tag': 'tag_not',
    'not_tags': 'tag_not',
    'tag_all': 'tag_all',
    'tags_all': 'tag_all',
    'all_tag': 'tag_all',
    'all_tags': 'tag_all',
    'engine': 'engine',
    'engines': 'engine',
    'engine_not': 'engine_not',
    'engines_not': 'engine_not',
    'not_engine': 'engine_not',
    'not_engines': 'engine_not',
    'year': 'year',
    'date_from': 'date_from',
    'date_to': 'date_to',
    'from_date': 'date_from',
    'to_date': 'date_to',
    'date_in': 'date_in',
    'date_not': 'date_not',
    'rating_min': 'rating_min',
    'min_rating': 'rating_min',
    'rating_max': 'rating_max',
    'max_rating': 'rating_max',
    'difficulty_min': 'difficulty_min',
    'min_difficulty': 'difficulty_min',
    'difficulty_max': 'difficulty_max',
    'max_difficulty': 'difficulty_max',
    'reviews_min': 'reviews_min',
    'min_reviews': 'reviews_min',
    'reviews_max': 'reviews_max',
    'max_reviews': 'reviews_max',
    'size_min_mb': 'size_min_mb',
    'size_max_mb': 'size_max_mb',
    'local': 'local',
    'has_download': 'has_download',
    'has_engine': 'has_engine',
    'has_date': 'has_date',
    'source': 'source',
    'sources': 'source',
    'source_not': 'source_not',
    'sources_not': 'source_not',
    'not_source': 'source_not',
    'not_sources': 'source_not',
    'source_id': 'source_id',
    'sort': 'sort',
    'order': 'order',
    'fields': 'fields',
    'limit': 'limit',
    'offset': 'offset',
}

MULTI_VALUE_FLAG_KEYS = {
    'tag',
    'tag_not',
    'tag_all',
    'date_in',
    'date_not',
    'engine',
    'engine_not',
    'source',
    'source_not',
}
ALWAYS_LIST_FLAG_KEYS = {'tag_all', 'date_in', 'date_not'}


def parse_filter_flags(argument_text: str):
    """从命令参数中提取过滤器（tag, engine, date, source 等）并返回清洗后的文本和过滤器字典。"""
    raw = utils.safe_str(argument_text).strip()
    if not raw:
        return '', {}

    try:
        import shlex
        tokens = shlex.split(raw)
    except Exception as exc:
        utils.info_log(utils.get_runtime_proc(), f'过滤参数 shlex 分词回退空白切分：{exc}')
        tokens = raw.split()

    filters: Dict[str, Any] = {}
    remaining_tokens: List[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        flag_match = re.match(r'^(?:--|-|—+)([a-zA-Z0-9_\-]+)(?:=(.*))?$', token)
        if flag_match:
            raw_flag = flag_match.group(1).lower().replace('-', '_')
            normalized_key = FLAG_KEY_MAP.get(raw_flag)
            inline_val = flag_match.group(2)
            if normalized_key:
                val = ''
                if inline_val is not None:
                    val = inline_val.strip('\"\'')
                    index += 1
                elif index + 1 < len(tokens) and not re.match(r'^(?:--|-|—+)', tokens[index + 1]):
                    val = tokens[index + 1].strip('\"\'')
                    index += 2
                else:
                    val = 'true'
                    index += 1

                if normalized_key in MULTI_VALUE_FLAG_KEYS:
                    if normalized_key in filters:
                        existing = filters[normalized_key]
                        if isinstance(existing, list):
                            existing.append(val)
                        else:
                            filters[normalized_key] = [existing, val]
                    elif normalized_key in ALWAYS_LIST_FLAG_KEYS:
                        filters[normalized_key] = [val]
                    else:
                        filters[normalized_key] = val
                else:
                    filters[normalized_key] = val
                continue
        remaining_tokens.append(token)
        index += 1

    clean_text = ' '.join(remaining_tokens).strip()
    return clean_text, filters


def handle_init(plugin_event, Proc) -> None:
    function.reset_stop_event()
    function.set_download_concurrency(get_api_runtime_config()['download_concurrency'])
    utils.info_log(Proc, 'IWannaSearch init 完成。')


def handle_init_after(plugin_event, Proc) -> None:
    function.reset_stop_event()
    function.set_download_concurrency(get_api_runtime_config()['download_concurrency'])
    function.warm_index_async()
    function.maybe_refresh_index_async()
    function.cleanup_orphan_files_async()
    utils.debug_log(Proc, 'IWannaSearch init_after 已执行。', plugin_event=plugin_event)


def handle_private_message(plugin_event, Proc) -> None:
    handle_message(plugin_event, Proc)


def handle_group_message(plugin_event, Proc) -> None:
    handle_message(plugin_event, Proc)


def handle_heartbeat(plugin_event, Proc) -> None:
    clear_expired_selection_sessions()
    if utils.load_global_config().get('local_index_enable', True) and function.index_is_stale():
        function.maybe_refresh_index_async()


def handle_save(plugin_event, Proc) -> None:
    function.signal_stop()
    clear_expired_selection_sessions(force=True)


def is_management_command(command_name: str) -> bool:
    return command_name in management_command_name_set


def _load_render_context(plugin_event, command_argument: str = '') -> Tuple[Dict[str, str], Dict[str, Any]]:
    """单次加载回复词、全局配置、Bot 配置与变量，供整页/整条消息复用。"""
    config_bot_hash = utils.get_bot_hash_from_event(plugin_event)
    reply_bot_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
    custom_message_dict = utils.load_bot_message_custom(reply_bot_hash)
    global_config = utils.load_global_config()
    bot_config = utils.load_bot_config(config_bot_hash)
    # 复用已读取的 bot_config['configured_master_list']，避免重复读取 bot_config.json
    configured_master_list = bot_config.get('configured_master_list', [])
    variable_dict = utils.load_bot_message_variables(reply_bot_hash)

    base_value_dict = utils.build_base_template_value_dict(
        plugin_event,
        command_argument=command_argument,
        extra_value_dict={
            'global_enable': 'ON' if global_config.get('global_enable_switch', True) else 'OFF',
            'global_debug': 'ON' if global_config.get('global_debug_mode_switch', False) else 'OFF',
            'bot_enable': 'ON' if bot_config.get('bot_enable_switch', True) else 'OFF',
            'merge_forward': 'ON' if bot_config.get('merge_forward_enabled', True) else 'OFF',
            'download_concurrency': get_int_config(
                global_config,
                'max_download_concurrency',
                config.download_concurrency_default,
                config.download_concurrency_min,
                config.download_concurrency_max,
            ),
            'configured_masters': ', '.join(configured_master_list) or '无',
            'function_module_note': function.function_module_note,
        },
    )
    base_value_dict.update(variable_dict)
    return custom_message_dict, base_value_dict


def _render_from_context(
    custom_message_dict: Dict[str, str],
    base_value_dict: Dict[str, Any],
    message_key: str,
    extra_value_dict=None,
) -> str:
    template_text = custom_message_dict.get(message_key, '')
    if isinstance(extra_value_dict, dict) and extra_value_dict:
        value_dict = dict(base_value_dict)
        value_dict.update(extra_value_dict)
    else:
        value_dict = base_value_dict
    return utils.render_text_template(template_text, value_dict)


def build_runtime_value_dict(plugin_event, command_argument: str = '', extra_value_dict=None):
    config_bot_hash = utils.get_bot_hash_from_event(plugin_event)
    reply_bot_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
    global_config = utils.load_global_config()
    bot_config = utils.load_bot_config(config_bot_hash)
    configured_master_list = bot_config.get('configured_master_list', [])
    variable_dict = utils.load_bot_message_variables(reply_bot_hash)

    runtime_value_dict = utils.build_base_template_value_dict(
        plugin_event,
        command_argument=command_argument,
        extra_value_dict={
            'global_enable': 'ON' if global_config.get('global_enable_switch', True) else 'OFF',
            'global_debug': 'ON' if global_config.get('global_debug_mode_switch', False) else 'OFF',
            'bot_enable': 'ON' if bot_config.get('bot_enable_switch', True) else 'OFF',
            'merge_forward': 'ON' if bot_config.get('merge_forward_enabled', True) else 'OFF',
            'download_concurrency': get_int_config(
                global_config,
                'max_download_concurrency',
                config.download_concurrency_default,
                config.download_concurrency_min,
                config.download_concurrency_max,
            ),
            'configured_masters': ', '.join(configured_master_list) or '无',
            'function_module_note': function.function_module_note,
        },
    )
    runtime_value_dict.update(variable_dict)
    if isinstance(extra_value_dict, dict):
        runtime_value_dict.update(extra_value_dict)
    return runtime_value_dict


def render_custom_message(plugin_event, message_key: str, command_argument: str = '', extra_value_dict=None) -> str:
    custom_message_dict, base_value_dict = _load_render_context(plugin_event, command_argument)
    return _render_from_context(custom_message_dict, base_value_dict, message_key, extra_value_dict)


def sender_has_master_permission(plugin_event) -> bool:
    return utils.get_master_permission_info(plugin_event)['sender_is_master']


def is_merge_forward_enabled(plugin_event) -> bool:
    """检查当前 bot 是否启用了合并转发。"""
    config_bot_hash = utils.get_bot_hash_from_event(plugin_event)
    bot_config = utils.load_bot_config(config_bot_hash)
    return bool(bot_config.get('merge_forward_enabled', True))


def reply_permission_denied(plugin_event) -> None:
    utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_permission_denied'))


def parse_secondary_action(command_argument: str):
    return utils.split_first_token(command_argument)


def handle_iw_help(plugin_event) -> None:
    utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_help'))


def handle_iwglobal(plugin_event, command_argument: str) -> None:
    if not sender_has_master_permission(plugin_event):
        reply_permission_denied(plugin_event)
        return

    global_config = utils.load_global_config()
    action_name, action_argument = parse_secondary_action(command_argument)
    if action_name in ['', 'status']:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_global_status'))
        return
    if action_name == 'on':
        global_config['global_enable_switch'] = True
    elif action_name == 'off':
        global_config['global_enable_switch'] = False
    elif action_name == 'debug':
        debug_action, _unused_argument = parse_secondary_action(action_argument)
        if debug_action == 'on':
            global_config['global_debug_mode_switch'] = True
        elif debug_action == 'off':
            global_config['global_debug_mode_switch'] = False
        else:
            utils.reply_message(plugin_event, '用法：.iwglobal debug on 或 .iwglobal debug off')
            return
    elif action_name in [
        'concurrency',
        'download',
        'download-concurrency',
        'download_concurrency',
        'max-download-concurrency',
        '并发',
        '下载并发',
    ]:
        if not number_pattern.fullmatch(action_argument.strip()):
            utils.reply_message(
                plugin_event,
                render_custom_message(plugin_event, 'reply_global_usage_concurrency'),
            )
            return
        requested_concurrency = int(action_argument.strip())
        if not config.download_concurrency_min <= requested_concurrency <= config.download_concurrency_max:
            utils.reply_message(
                plugin_event,
                render_custom_message(plugin_event, 'reply_global_usage_concurrency'),
            )
            return
        global_config['max_download_concurrency'] = requested_concurrency
    else:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_global_usage'))
        return

    utils.save_global_config(global_config)
    function.set_download_concurrency(global_config.get('max_download_concurrency', config.download_concurrency_default))
    utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_global_status'))


def handle_iwbot(plugin_event, command_argument: str) -> None:
    if not sender_has_master_permission(plugin_event):
        reply_permission_denied(plugin_event)
        return

    config_bot_hash = utils.get_bot_hash_from_event(plugin_event)
    bot_config = utils.load_bot_config(config_bot_hash)
    action_name, action_argument = parse_secondary_action(command_argument)
    if action_name in ['', 'status']:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_bot_status'))
        return
    if action_name == 'on':
        bot_config['bot_enable_switch'] = True
        utils.save_bot_config(config_bot_hash, bot_config)
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_bot_status'))
        return
    if action_name == 'off':
        bot_config['bot_enable_switch'] = False
        utils.save_bot_config(config_bot_hash, bot_config)
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_bot_status'))
        return
    if action_name == 'merge':
        merge_action, _unused_argument = parse_secondary_action(action_argument)
        if merge_action == 'on':
            bot_config['merge_forward_enabled'] = True
            utils.save_bot_config(config_bot_hash, bot_config)
            utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_bot_status'))
            return
        if merge_action == 'off':
            bot_config['merge_forward_enabled'] = False
            utils.save_bot_config(config_bot_hash, bot_config)
            utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_bot_status'))
            return
        utils.reply_message(plugin_event, '用法：.iwbot merge on/off')
        return
    if action_name in ['concurrency', 'download', 'download-concurrency', 'download_concurrency', '并发', '下载并发']:
        handle_iwglobal(plugin_event, f'concurrency {action_argument}'.strip())
        return
    if action_name == 'master':
        master_action, master_argument = parse_secondary_action(action_argument)
        configured_master_list = utils.get_configured_master_list(config_bot_hash)
        target_master_id_list = utils.normalize_id_list(master_argument)
        if master_action in ['', 'list']:
            utils.reply_message(plugin_event, f'当前本插件配置骰主列表：{", ".join(configured_master_list) or "无"}')
            return
        if master_action == 'add':
            for target_master_id in target_master_id_list:
                if target_master_id not in configured_master_list:
                    configured_master_list.append(target_master_id)
            utils.set_configured_master_list(config_bot_hash, configured_master_list)
            utils.reply_message(plugin_event, f'已更新本插件配置骰主列表：{", ".join(configured_master_list) or "无"}')
            return
        if master_action == 'del':
            configured_master_list = [item for item in configured_master_list if item not in target_master_id_list]
            utils.set_configured_master_list(config_bot_hash, configured_master_list)
            utils.reply_message(plugin_event, f'已更新本插件配置骰主列表：{", ".join(configured_master_list) or "无"}')
            return
    utils.reply_message(plugin_event, '用法：.iwbot status/on/off/merge on/merge off 或 .iwbot master list/add/del [用户ID]')


def get_int_config(global_config: Dict[str, Any], key: str, default_value: int, min_value: int, max_value: int) -> int:
    try:
        value = int(global_config.get(key, default_value))
    except Exception:
        value = default_value
    return max(min_value, min(max_value, value))


def get_api_runtime_config() -> Dict[str, Any]:
    global_config = utils.load_global_config()
    return {
        'base_url': function.normalize_base_url(global_config.get('api_base_url', config.api_default_base_url)),
        'timeout_seconds': get_int_config(
            global_config,
            'api_timeout_seconds',
            config.api_timeout_seconds,
            config.api_timeout_min,
            config.api_timeout_max,
        ),
        'page_size': get_int_config(
            global_config,
            'result_page_size',
            config.result_page_size,
            config.result_page_size_min,
            config.result_page_size_max,
        ),
        'selection_timeout': get_int_config(
            global_config,
            'selection_timeout_seconds',
            config.selection_timeout_seconds,
            config.selection_timeout_min,
            config.selection_timeout_max,
        ),
        'download_concurrency': get_int_config(
            global_config,
            'max_download_concurrency',
            config.download_concurrency_default,
            config.download_concurrency_min,
            config.download_concurrency_max,
        ),
    }


def build_selection_key(plugin_event) -> str:
    bot_hash = utils.get_bot_hash_from_event(plugin_event)
    user_id = utils.get_sender_id_from_event(plugin_event)
    host_id = utils.get_host_id_from_event(plugin_event)
    group_id = utils.get_group_id_from_event(plugin_event)
    if group_id:
        return f'{bot_hash}|group|{host_id}|{group_id}|{user_id}'
    return f'{bot_hash}|private|{user_id}'


def get_user_hash_from_event(plugin_event) -> str:
    platform_name = utils.safe_str(getattr(plugin_event, 'platform', {}).get('platform', 'unknown'))
    user_id = utils.get_sender_id_from_event(plugin_event) or 'unknown'
    return utils.get_user_hash(user_id, 'user', platform_name)


def sanitize_path_name(source_text: str) -> str:
    sanitized_text = re.sub(r'[^0-9A-Za-z_.-]+', '_', utils.safe_str(source_text).strip())
    return sanitized_text or 'unknown'


def get_today_cache_file_path(plugin_event) -> str:
    user_hash = get_user_hash_from_event(plugin_event)
    storage_dir = utils.get_storage_dir(utils.get_bot_hash_from_event(plugin_event, use_linked=True))
    user_dir = utils.ensure_folder(os.path.join(storage_dir, 'user', sanitize_path_name(user_hash)))
    return os.path.join(user_dir, 'today.json')


def clear_expired_selection_sessions(force: bool = False) -> None:
    now_time = time.time()
    with _selection_lock:
        if force:
            selection_session_dict.clear()
            return
        expired_key_list = []
        for session_key, session_data in list(selection_session_dict.items()):
            timeout_seconds = session_data.get('selection_timeout', config.selection_timeout_seconds)
            if now_time - session_data.get('updated_at', now_time) > timeout_seconds:
                expired_key_list.append(session_key)
        for session_key in expired_key_list:
            selection_session_dict.pop(session_key, None)


def has_active_selection_session(plugin_event) -> bool:
    """纯内存快速检查当前用户是否存在未过期的选择会话，不触发任何磁盘 I/O。"""
    with _selection_lock:
        if not selection_session_dict:
            return False
        session_key = build_selection_key(plugin_event)
        session_data = selection_session_dict.get(session_key)
        if not session_data:
            return False
        timeout_seconds = session_data.get('selection_timeout', config.selection_timeout_seconds)
        if time.time() - session_data.get('updated_at', 0.0) > timeout_seconds:
            selection_session_dict.pop(session_key, None)
            return False
        return True


def get_valid_selection_session(plugin_event) -> Dict[str, Any]:
    now_time = time.time()
    session_key = build_selection_key(plugin_event)
    with _selection_lock:
        session_data = selection_session_dict.get(session_key)
        if not session_data:
            return {}
        timeout_seconds = session_data.get('selection_timeout', config.selection_timeout_seconds)
        if now_time - session_data.get('updated_at', now_time) > timeout_seconds:
            selection_session_dict.pop(session_key, None)
            return {}
        return session_data


def save_selection_session(plugin_event, results: List[Dict[str, Any]], count: int, page_size: int, selection_timeout: int) -> None:
    session_key = build_selection_key(plugin_event)
    capped_results = list(results[:_MAX_SELECTION_ITEMS]) if isinstance(results, list) else []
    now_time = time.time()
    with _selection_lock:
        if len(selection_session_dict) >= _MAX_SELECTION_SESSIONS and session_key not in selection_session_dict:
            clear_expired_selection_sessions()
        selection_session_dict[session_key] = {
            'results': capped_results,
            'count': count,
            'page_index': 0,
            'page_size': page_size,
            'selection_timeout': selection_timeout,
            'updated_at': now_time,
        }
        while len(selection_session_dict) > _MAX_SELECTION_SESSIONS:
            oldest_key = min(
                selection_session_dict.keys(),
                key=lambda k: selection_session_dict[k].get('updated_at', 0.0),
            )
            selection_session_dict.pop(oldest_key, None)


def pop_selection_session(plugin_event) -> None:
    session_key = build_selection_key(plugin_event)
    with _selection_lock:
        selection_session_dict.pop(session_key, None)


def render_game_metadata(plugin_event, game_item: Dict[str, Any]) -> str:
    return render_custom_message(
        plugin_event,
        'reply_game_metadata',
        extra_value_dict=function.build_game_template_value(game_item),
    )


def render_game_detail_with_prefix(plugin_event, game_item: Dict[str, Any], prefix_key: str) -> str:
    custom_message_dict, base_value_dict = _load_render_context(plugin_event)
    prefix_text = _render_from_context(custom_message_dict, base_value_dict, prefix_key).strip()
    metadata_text = _render_from_context(
        custom_message_dict,
        base_value_dict,
        'reply_game_metadata',
        extra_value_dict=function.build_game_template_value(game_item),
    )
    if prefix_text:
        return f'{prefix_text}\n{metadata_text}'
    return metadata_text


def send_game_detail(plugin_event, game_item: Dict[str, Any], prefix_key: str = '') -> None:
    """详情页发送：Markdown 正文 + 链接按钮 + 封面，失败回退纯文本（不再重复尝试 Markdown）。"""
    if prefix_key:
        content = render_game_detail_with_prefix(plugin_event, game_item, prefix_key)
    else:
        content = render_game_metadata(plugin_event, game_item)
    try:
        if markdown.reply_detail(plugin_event, content, game_item):
            return
    except Exception as error:
        try:
            utils.error_log(utils.get_runtime_proc(), f'[Markdown] 详情发送失败 {type(error).__name__}: {error}')
        except Exception:
            pass
    utils.reply_message(plugin_event, content, try_markdown=False)


def render_search_game_detail(plugin_event, game_item: Dict[str, Any]) -> str:
    return render_game_detail_with_prefix(plugin_event, game_item, 'reply_search_result_prefix')


def render_random_game_detail(plugin_event, game_item: Dict[str, Any]) -> str:
    return render_game_detail_with_prefix(plugin_event, game_item, 'reply_random_result_prefix')


def create_forward_node(plugin_event, content: str) -> Dict[str, Any]:
    bot_id = utils.safe_str(getattr(getattr(plugin_event, 'bot_info', None), 'id', '')).strip() or '0'
    bot_name = utils.get_bot_display_name(plugin_event) or config.plugin_name
    return {
        'type': 'node',
        'data': {
            'user_id': bot_id,
            'nickname': bot_name,
            'content': content,
        },
    }


def send_forward_detail_messages(plugin_event, detail_text_list: List[str]) -> bool:
    if utils.safe_str(getattr(plugin_event, 'platform', {}).get('platform', '')).lower() != 'qq':
        return False

    forward_messages = [create_forward_node(plugin_event, detail_text) for detail_text in detail_text_list if detail_text]
    if not forward_messages:
        return False

    group_id = utils.get_group_id_from_event(plugin_event)
    try:
        if group_id and hasattr(plugin_event, 'send_group_forward_msg'):
            plugin_event.send_group_forward_msg(group_id, forward_messages)
            return True
        if hasattr(plugin_event, 'send_private_forward_msg'):
            plugin_event.send_private_forward_msg(utils.get_sender_id_from_event(plugin_event), forward_messages)
            return True
    except Exception:
        return False
    return False


def send_detail_messages(plugin_event, detail_text_list: List[str]) -> None:
    normalized_text_list = [utils.safe_str(detail_text).strip() for detail_text in detail_text_list if detail_text]
    if not normalized_text_list:
        return
    if len(normalized_text_list) > 1 and is_merge_forward_enabled(plugin_event) and send_forward_detail_messages(plugin_event, normalized_text_list):
        return
    for index, detail_text in enumerate(normalized_text_list):
        if index > 0:
            time.sleep(1)
        utils.reply_message(plugin_event, detail_text)


def render_result_list(plugin_event, session_data: Dict[str, Any], compact: bool = False) -> str:
    results = session_data.get('results', [])
    count = int(session_data.get('count', len(results)))
    available_count = len(results)
    page_size = int(session_data.get('page_size', config.result_page_size))
    page_index = int(session_data.get('page_index', 0))
    total_page = max(1, math.ceil(available_count / max(page_size, 1)))
    page_index = max(0, min(page_index, total_page - 1))
    start_index = page_index * page_size
    page_items = function.get_page_items(results, page_index, page_size)

    # 整页渲染仅读取一次配置/回复词/变量，消除每条结果重复读盘
    custom_message_dict, base_value_dict = _load_render_context(plugin_event)

    line_list = [
        _render_from_context(
            custom_message_dict,
            base_value_dict,
            'reply_multiple_header',
            extra_value_dict={'count': count},
        )
    ]
    for offset, game_item in enumerate(page_items):
        display_index = start_index + offset + 1
        line_list.append(
            _render_from_context(
                custom_message_dict,
                base_value_dict,
                'reply_multiple_item',
                extra_value_dict=function.build_game_template_value(game_item, display_index),
            )
        )

    if len(results) > page_size:
        line_list.append(
            _render_from_context(
                custom_message_dict,
                base_value_dict,
                'reply_page_info',
                extra_value_dict={'current_page': page_index + 1, 'total_page': total_page},
            )
        )
        if count > available_count:
            line_list.append(
                _render_from_context(
                    custom_message_dict,
                    base_value_dict,
                    'reply_result_limited_note',
                    extra_value_dict={
                        'count': count,
                        'available_count': available_count,
                        'total_page': total_page,
                    },
                )
            )
        # Markdown 页面用短提示，长页脚会把消息撑得半屏高；但「输入序号」这句必须留着，
        # 否则列表只有按钮、没人知道还能直接敲序号。
        footer_key = 'reply_paged_footer' if not compact else 'reply_paged_footer_short'
        line_list.append(_render_from_context(custom_message_dict, base_value_dict, footer_key))
    else:
        line_list.append(_render_from_context(custom_message_dict, base_value_dict, 'reply_multiple_footer'))
    return '\n'.join(line_list)


def reply_result_page(plugin_event, session_data: Dict[str, Any]) -> None:
    """搜索列表页：Markdown + 翻页键盘（上一页/下一页回调，跳页填命令）。"""
    content = render_result_list(plugin_event, session_data, compact=True)
    results = session_data.get('results', [])
    page_size = max(1, int(session_data.get('page_size', config.result_page_size)))
    total_page = max(1, math.ceil(len(results) / page_size))
    page_index = max(0, min(int(session_data.get('page_index', 0)), total_page - 1))
    try:
        keyboard_dict = markdown.page_keyboard(page_index, total_page) if total_page > 1 else None
        if markdown.reply_markdown(plugin_event, content, keyboard_dict):
            return
    except Exception:
        pass
    utils.reply_message(plugin_event, content, try_markdown=False)


def reply_search_payload(plugin_event, payload: Dict[str, Any]) -> None:
    if not payload.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=payload))
        return

    results = payload.get('results', [])
    count = int(payload.get('count', len(results)))
    if not results or count <= 0:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_not_found'))
        return

    if count == 1 or len(results) == 1:
        pop_selection_session(plugin_event)
        send_game_detail(plugin_event, results[0], prefix_key='reply_search_result_prefix')
        return

    runtime_config = get_api_runtime_config()
    save_selection_session(
        plugin_event,
        results,
        count,
        runtime_config['page_size'],
        runtime_config['selection_timeout'],
    )
    session_data = get_valid_selection_session(plugin_event)
    reply_result_page(plugin_event, session_data)


def handle_iw_id(plugin_event, query_text: str) -> None:
    game_id = utils.safe_str(query_text).strip()
    if not game_id:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_empty_query'))
        return
    runtime_config = get_api_runtime_config()
    payload = function.search_by_id(game_id, runtime_config['base_url'], runtime_config['timeout_seconds'])
    reply_search_payload(plugin_event, payload)


def reply_download_message(plugin_event, message_key: str, extra_value_dict=None) -> None:
    """发送下载流程状态，不引用原始命令，避免后台消息引用过期。"""
    utils.reply_message(
        plugin_event,
        render_custom_message(plugin_event, message_key, extra_value_dict=extra_value_dict),
        quote_reply=False,
    )


def get_download_error_message(plugin_event, validation_result: Dict[str, Any]) -> str:
    """把下载预检结果映射到可自定义的回复词。"""
    error_key_map = {
        'url_missing': 'reply_download_url_missing',
        'size_unknown': 'reply_download_size_unknown',
        'too_large': 'reply_download_too_large',
        'invalid_item': 'reply_download_failed',
    }
    message_key = error_key_map.get(validation_result.get('error_key'), 'reply_download_failed')
    extra_value_dict = {
        'error': validation_result.get('error', '下载信息无效。'),
        'file_size': function.format_file_size(validation_result.get('file_size')),
    }
    return render_custom_message(plugin_event, message_key, extra_value_dict=extra_value_dict)


def parse_upload_response(send_result: Any) -> Dict[str, Any]:
    """解析 OlivOS 文件上传接口的同步返回值。"""
    if send_result is None:
        raise function.DownloadError('协议端没有返回文件上传结果。')
    if send_result is True:
        return {'active': True, 'status': 'ok', 'retcode': 0}
    if send_result is False:
        raise function.DownloadError('协议端拒绝了文件上传请求。')

    if isinstance(send_result, dict):
        response_data = send_result
    else:
        status_code = getattr(send_result, 'status_code', None)
        if isinstance(status_code, int) and status_code >= 400:
            raise function.DownloadError(f'协议端返回 HTTP {status_code}。')

        response_data = None
        json_method = getattr(send_result, 'json', None)
        if callable(json_method):
            try:
                response_data = json_method()
            except Exception:
                response_data = None
        if not isinstance(response_data, dict):
            response_text = utils.safe_str(getattr(send_result, 'text', '')).strip()
            if response_text:
                try:
                    response_data = json.loads(response_text)
                except Exception as exception_object:
                    raise function.DownloadError('协议端返回了无法解析的上传结果。') from exception_object

    if not isinstance(response_data, dict):
        raise function.DownloadError('协议端返回了无效的文件上传结果。')

    if 'active' in response_data:
        if response_data.get('active') is not True:
            raise function.DownloadError('协议端返回文件上传失败。')
        return response_data

    retcode = response_data.get('retcode')
    if retcode is not None:
        try:
            if int(retcode) != 0:
                raise function.DownloadError(f'协议端返回错误码 {retcode}。')
        except (TypeError, ValueError) as exception_object:
            raise function.DownloadError(f'协议端返回无效错误码 {retcode}。') from exception_object

    status = utils.safe_str(response_data.get('status', '')).strip().lower()
    if status and status not in {'ok', 'success', 'succeeded'}:
        raise function.DownloadError(f'协议端返回上传状态 {status}。')
    if retcode is None and not status:
        raise function.DownloadError('协议端没有返回可确认的上传状态。')
    return response_data


def _target_id_for_upload(value: Any) -> Any:
    """把事件目标 ID 转成文件上传接口可接受的 ID。"""
    target_id = utils.safe_str(value).strip()
    if not target_id:
        raise function.DownloadError('无法确定文件上传目标。')
    try:
        return int(target_id)
    except ValueError:
        return target_id


def send_download_file(plugin_event, local_file_path: str, file_name: str) -> Any:
    """通过 OlivOS 文件上传接口发送，并要求适配器返回明确成功结果。"""
    normalized_file_path = os.path.abspath(local_file_path)
    if not os.path.isfile(normalized_file_path):
        raise function.DownloadError('待上传的本地文件不存在。')
    group_id = utils.get_group_id_from_event(plugin_event)
    sender_id = utils.get_sender_id_from_event(plugin_event)
    if group_id:
        upload_method = getattr(plugin_event, 'upload_group_file', None)
        upload_args = (_target_id_for_upload(group_id), normalized_file_path, file_name)
    else:
        upload_method = getattr(plugin_event, 'upload_private_file', None)
        upload_args = (_target_id_for_upload(sender_id), normalized_file_path, file_name)
    if not callable(upload_method):
        raise function.DownloadError('当前 OlivOS 版本太旧，暂不支持文件上传。')

    try:
        send_result = upload_method(*upload_args)
    except Exception as exception_object:
        raise function.DownloadError(f'协议端文件上传失败：{utils.safe_str(exception_object)}') from exception_object
    return parse_upload_response(send_result)


def run_download_task(
    plugin_event,
    Proc,
    game_item: Dict[str, Any],
    download_info: Dict[str, Any],
    runtime_config: Dict[str, Any],
) -> None:
    """执行单个下载、上传和临时文件清理任务。"""
    local_file_path = ''
    file_name = utils.safe_str(download_info.get('file_name', 'iwanna.zip'))
    upload_succeeded = False
    cleanup_error = ''

    try:
        reply_download_message(
            plugin_event,
            'reply_download_started',
            extra_value_dict={
                'id': game_item.get('id', ''),
                'title': game_item.get('title', ''),
                'file_size': function.format_file_size(download_info.get('file_size')),
            },
        )

        storage_dir = utils.get_storage_dir(utils.get_bot_hash_from_event(plugin_event, use_linked=True))
        download_dir = utils.ensure_folder(os.path.join(storage_dir, config.download_temp_folder_name))
        download_result = function.download_game_file(
            download_info,
            download_dir,
            max(runtime_config.get('timeout_seconds', config.api_timeout_seconds), 30),
            config.download_size_limit_bytes,
        )
        local_file_path = utils.safe_str(download_result.get('path', ''))
        file_name = utils.safe_str(download_result.get('file_name', file_name)) or file_name

        reply_download_message(
            plugin_event,
            'reply_download_uploading',
            extra_value_dict={
                'id': game_item.get('id', ''),
                'title': game_item.get('title', ''),
                'file_name': file_name,
                'file_size': function.format_file_size(download_result.get('file_size')),
            },
        )

        send_download_file(plugin_event, local_file_path, file_name)
        upload_succeeded = True
    except function.DownloadError as exception_object:
        reply_download_message(
            plugin_event,
            'reply_download_failed',
            extra_value_dict={'error': utils.safe_str(exception_object)},
        )
    except Exception as exception_object:
        utils.error_log(
            Proc,
            f'I Wanna 下载任务失败：{type(exception_object).__name__}: {utils.safe_str(exception_object)}',
        )
        reply_download_message(
            plugin_event,
            'reply_download_failed',
            extra_value_dict={'error': f'{type(exception_object).__name__}: {utils.safe_str(exception_object)}'},
        )
    finally:
        if local_file_path:
            try:
                if os.path.exists(local_file_path):
                    os.remove(local_file_path)
            except Exception as exception_object:
                cleanup_error = utils.safe_str(exception_object)
                utils.error_log(Proc, f'I Wanna 临时文件删除失败：{local_file_path}：{cleanup_error}')

    if upload_succeeded:
        if cleanup_error:
            reply_download_message(
                plugin_event,
                'reply_download_complete_cleanup_failed',
                extra_value_dict={'file_name': file_name},
            )
        else:
            reply_download_message(
                plugin_event,
                'reply_download_complete',
                extra_value_dict={'file_name': file_name},
            )


def handle_iw_download(plugin_event, query_text: str, Proc=None) -> None:
    """按游戏 ID 预检文件大小后，排队下载并发送到当前会话。"""
    game_id = utils.safe_str(query_text).strip()
    if not number_pattern.fullmatch(game_id):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_download_id_invalid'))
        return

    runtime_config = get_api_runtime_config()
    payload = function.search_by_id(game_id, runtime_config['base_url'], runtime_config['timeout_seconds'])
    if not payload.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=payload))
        return

    results = payload.get('results', [])
    if not results:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_not_found'))
        return

    matching_items = [
        item for item in results if utils.safe_str(item.get('id', '')).strip() == game_id
    ]
    if matching_items:
        game_item = matching_items[0]
    elif len(results) == 1:
        # 某些旧 API 会把 ID 转成数字或丢失 id 字段，单结果时仍可安全使用它。
        game_item = results[0]
    else:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_not_found'))
        return
    validation_result = function.validate_download_item(game_item, config.download_size_limit_bytes)
    if not validation_result.get('ok', False):
        utils.reply_message(plugin_event, get_download_error_message(plugin_event, validation_result))
        return

    function.set_download_concurrency(runtime_config['download_concurrency'])
    try:
        submit_result = function.download_task_manager.submit(
            lambda: run_download_task(
                plugin_event,
                Proc,
                game_item,
                validation_result,
                runtime_config,
            ),
        )
    except Exception as exception_object:
        utils.error_log(Proc, f'I Wanna 下载任务排队失败：{type(exception_object).__name__}: {utils.safe_str(exception_object)}')
        utils.reply_message(
            plugin_event,
            render_custom_message(
                plugin_event,
                'reply_download_failed',
                extra_value_dict={'error': '下载队列暂不可用。'},
            ),
        )
        return

    if not submit_result.get('started', False):
        utils.reply_message(
            plugin_event,
            render_custom_message(
                plugin_event,
                'reply_download_queued',
                extra_value_dict={'queue_position': submit_result.get('queue_position', 1)},
            ),
        )


def handle_iw_search(plugin_event, query_text: str) -> None:
    clean_query, filters = parse_filter_flags(query_text)
    if clean_query:
        filters['q'] = clean_query

    if not filters:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_empty_query'))
        return

    runtime_config = get_api_runtime_config()
    payload = function.search_catalog(filters, runtime_config['base_url'], runtime_config['timeout_seconds'])
    reply_search_payload(plugin_event, payload)


def parse_random_argument(argument_text: str) -> Dict[str, Any]:
    clean_text, filters = parse_filter_flags(argument_text)
    count_val = 1
    error_key = ''
    if clean_text:
        tokens = clean_text.split()
        first_token = tokens[0]
        if number_pattern.fullmatch(first_token):
            count_num = int(first_token)
            if count_num < 1:
                error_key = 'reply_random_count_invalid'
            elif count_num > 10:
                error_key = 'reply_random_count_too_large'
            else:
                count_val = count_num
            remaining_query = ' '.join(tokens[1:]).strip()
            if remaining_query and 'q' not in filters:
                filters['q'] = remaining_query
        else:
            if 'q' not in filters:
                filters['q'] = clean_text

    return {
        'ok': not error_key,
        'count': count_val,
        'filters': filters,
        'error_key': error_key,
    }


def reply_random_payload(plugin_event, payload: Dict[str, Any], requested_count: int) -> None:
    if not payload.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=payload))
        return

    results = payload.get('results', [])
    if not results:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_not_found'))
        return

    if requested_count <= 1 or len(results) == 1:
        send_game_detail(plugin_event, results[0], prefix_key='reply_random_result_prefix')
        return

    prefix_text = render_custom_message(plugin_event, 'reply_random_result_prefix').strip()
    if prefix_text:
        utils.reply_message(plugin_event, prefix_text)
    for detail_index, game_item in enumerate(results):
        if detail_index > 0:
            time.sleep(1)
        send_game_detail(plugin_event, game_item)


def handle_iw_random(plugin_event, argument_text: str) -> None:
    random_argument = parse_random_argument(argument_text)
    if not random_argument.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, random_argument.get('error_key', 'reply_random_count_invalid')))
        return

    runtime_config = get_api_runtime_config()
    payload = function.random_games(
        count=random_argument['count'],
        base_url=runtime_config['base_url'],
        timeout_seconds=runtime_config['timeout_seconds'],
        **random_argument['filters'],
    )
    reply_random_payload(plugin_event, payload, random_argument['count'])


def handle_iw_year(plugin_event, command_argument: str) -> None:
    clean_text, filters = parse_filter_flags(command_argument)
    tokens = clean_text.split()
    if not tokens and 'year' not in filters and 'date_from' not in filters:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_year_empty'))
        return

    if tokens:
        year_token = tokens[0]
        if not re.fullmatch(r'\d{4}', year_token):
            utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_year_invalid'))
            return
        filters['year'] = year_token
        sub_query = ' '.join(tokens[1:]).strip()
        if sub_query:
            filters['q'] = sub_query

    runtime_config = get_api_runtime_config()
    payload = function.search_catalog(filters, runtime_config['base_url'], runtime_config['timeout_seconds'])
    reply_search_payload(plugin_event, payload)


def handle_iw_tag(plugin_event, command_argument: str) -> None:
    clean_text, filters = parse_filter_flags(command_argument)
    tag_name = clean_text.strip()
    runtime_config = get_api_runtime_config()
    if tag_name:
        filters['tag'] = tag_name
        payload = function.search_catalog(filters, runtime_config['base_url'], runtime_config['timeout_seconds'])
        reply_search_payload(plugin_event, payload)
        return

    data = function.fetch_tags(runtime_config['base_url'], runtime_config['timeout_seconds'], **filters)
    if not data.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=data))
        return

    tags = data.get('tags', [])
    top_tags = tags[:25]
    tag_items = '\n'.join(
        f'{idx + 1}. {t.get("tag")} ({t.get("count")}部)' for idx, t in enumerate(top_tags)
    ) or '暂无标签数据'
    utils.reply_message(
        plugin_event,
        render_custom_message(
            plugin_event,
            'reply_tag_list',
            extra_value_dict={'count': data.get('count', len(tags)), 'tag_items': tag_items},
        ),
    )


def handle_iw_engine(plugin_event, command_argument: str) -> None:
    clean_text, filters = parse_filter_flags(command_argument)
    engine_name = clean_text.strip()
    runtime_config = get_api_runtime_config()
    if engine_name:
        filters['engine'] = engine_name
        payload = function.search_catalog(filters, runtime_config['base_url'], runtime_config['timeout_seconds'])
        reply_search_payload(plugin_event, payload)
        return

    data = function.fetch_engines(runtime_config['base_url'], runtime_config['timeout_seconds'], **filters)
    if not data.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=data))
        return

    engines = data.get('engines', [])
    engine_items = '\n'.join(
        f'{idx + 1}. {e.get("engine")} ({e.get("count")}部)' for idx, e in enumerate(engines)
    ) or '暂无引擎数据'
    utils.reply_message(
        plugin_event,
        render_custom_message(
            plugin_event,
            'reply_engine_list',
            extra_value_dict={'count': data.get('count', len(engines)), 'engine_items': engine_items},
        ),
    )


def handle_iw_date(plugin_event, command_argument: str) -> None:
    _clean_text, filters = parse_filter_flags(command_argument)
    runtime_config = get_api_runtime_config()
    data = function.fetch_release_dates(runtime_config['base_url'], runtime_config['timeout_seconds'], **filters)
    if not data.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=data))
        return

    by_year = data.get('by_year', [])
    recent_years = by_year[-6:] if len(by_year) > 6 else by_year
    year_items = '\n'.join(
        f'· {y.get("year")} 年：{y.get("count")} 部' for y in reversed(recent_years)
    ) or '暂无年度分布'
    utils.reply_message(
        plugin_event,
        render_custom_message(
            plugin_event,
            'reply_date_summary',
            extra_value_dict={
                'dated': data.get('dated', 0),
                'undated': data.get('undated', 0),
                'earliest': data.get('earliest', '暂无'),
                'latest': data.get('latest', '暂无'),
                'year_items': year_items,
            },
        ),
    )


def handle_iw_catalog(plugin_event, command_argument: str) -> None:
    _clean_text, filters = parse_filter_flags(command_argument)
    runtime_config = get_api_runtime_config()
    catalog_params = {'limit': 1}
    catalog_params.update(filters)
    catalog_data = function.fetch_catalog_all(
        runtime_config['base_url'],
        runtime_config['timeout_seconds'],
        **catalog_params,
    )
    if not catalog_data.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=catalog_data))
        return

    date_data = function.fetch_release_dates(runtime_config['base_url'], runtime_config['timeout_seconds'])
    engine_data = function.fetch_engines(runtime_config['base_url'], runtime_config['timeout_seconds'])
    tag_data = function.fetch_tags(runtime_config['base_url'], runtime_config['timeout_seconds'])

    utils.reply_message(
        plugin_event,
        render_custom_message(
            plugin_event,
            'reply_catalog_summary',
            extra_value_dict={
                'catalog_size': catalog_data.get('catalog_size', catalog_data.get('total', 0)),
                'dated': date_data.get('dated', 0),
                'engine_count': engine_data.get('count', 0),
                'tag_count': tag_data.get('count', 0),
            },
        ),
    )


def load_today_cache(plugin_event) -> Dict[str, Any]:
    return utils.read_json_file(get_today_cache_file_path(plugin_event), {})


def save_today_cache(plugin_event, game_item: Dict[str, Any], today_text: str) -> None:
    cache_data = {
        'date': today_text,
        'user_hash': get_user_hash_from_event(plugin_event),
        'iw': game_item,
    }
    utils.save_json_file(get_today_cache_file_path(plugin_event), cache_data)


def reply_today_game(plugin_event, game_item: Dict[str, Any]) -> None:
    detail_text = render_game_detail_with_prefix(plugin_event, game_item, 'reply_today_title')
    utils.reply_message(plugin_event, detail_text)


def handle_iw_today(plugin_event) -> None:
    today_text = datetime.date.today().isoformat()
    cache_data = load_today_cache(plugin_event)
    if not isinstance(cache_data, dict):
        cache_data = {}
    cached_game = cache_data.get('iw') if isinstance(cache_data, dict) else None
    if cache_data.get('date') == today_text and isinstance(cached_game, dict):
        reply_today_game(plugin_event, cached_game)
        return

    runtime_config = get_api_runtime_config()
    payload = function.random_games(1, '', runtime_config['base_url'], runtime_config['timeout_seconds'])
    if not payload.get('ok', False):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_api_error', extra_value_dict=payload))
        return

    results = payload.get('results', [])
    if not results:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_not_found'))
        return

    today_game = results[0]
    save_today_cache(plugin_event, today_game, today_text)
    reply_today_game(plugin_event, today_game)


def get_current_page_range(session_data: Dict[str, Any]) -> range:
    results = session_data.get('results', [])
    page_size = int(session_data.get('page_size', config.result_page_size))
    page_index = int(session_data.get('page_index', 0))
    start_index = page_index * page_size
    end_index = min(start_index + page_size, len(results))
    return range(start_index + 1, end_index + 1)


def handle_jump_page_input(plugin_event, session_data: Dict[str, Any], page_text: str) -> bool:
    results = session_data.get('results', [])
    page_size = int(session_data.get('page_size', config.result_page_size))
    total_page = max(1, math.ceil(len(results) / max(page_size, 1)))
    stripped_page_text = utils.safe_str(page_text).strip()
    if not stripped_page_text:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_jump_page_empty'))
        return True
    if not number_pattern.match(stripped_page_text):
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_jump_page_invalid'))
        return True

    target_page = int(stripped_page_text)
    if target_page < 1 or target_page > total_page:
        utils.reply_message(
            plugin_event,
            render_custom_message(
                plugin_event,
                'reply_jump_page_out_of_range',
                extra_value_dict={'total_page': total_page},
            ),
        )
        return True

    with _selection_lock:
        session_data['page_index'] = target_page - 1
        session_data['updated_at'] = time.time()
    # 跳页后同样要有翻页按钮，别退回纯文本的一次性列表。
    reply_result_page(plugin_event, session_data)
    return True


def handle_button_click(plugin_event, Proc) -> None:
    """处理翻页回调按钮：iw:pg:next / iw:pg:prev。"""
    data = getattr(plugin_event, 'data', None)
    button_data = utils.safe_str(getattr(data, 'button_data', '')).strip()
    if not button_data.startswith('iw:pg:'):
        return
    argument = button_data.split(':', 2)[2] if button_data.count(':') >= 2 else ''
    session_data = get_valid_selection_session(plugin_event)
    if not session_data:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_session_expired'))
        return
    with _selection_lock:
        results = session_data.get('results', [])
        page_size = max(1, int(session_data.get('page_size', config.result_page_size)))
        total_page = max(1, math.ceil(len(results) / page_size))
        page_index = max(0, min(int(session_data.get('page_index', 0)), total_page - 1))
        if argument == 'next':
            if page_index >= total_page - 1:
                utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_last_page'))
                return
            session_data['page_index'] = page_index + 1
        elif argument == 'prev':
            if page_index <= 0:
                utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_first_page'))
                return
            session_data['page_index'] = page_index - 1
        else:
            return
        session_data['updated_at'] = time.time()
    reply_result_page(plugin_event, session_data)


def handle_selection_input(plugin_event, input_text: str) -> bool:
    session_data = get_valid_selection_session(plugin_event)
    if not session_data:
        return False

    stripped_text = utils.safe_str(input_text).strip()
    if stripped_text.lower() in ['end', '结束']:
        pop_selection_session(plugin_event)
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_selection_ended'))
        return True

    results = session_data.get('results', [])
    page_size = int(session_data.get('page_size', config.result_page_size))
    total_page = max(1, math.ceil(len(results) / max(page_size, 1)))

    jump_info = utils.parse_command(
        stripped_text,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['跳页', 'page'],
    )
    if jump_info['is_command']:
        return handle_jump_page_input(plugin_event, session_data, jump_info['command_argument'])

    page_match = re.match(r'^第(\d+)页$', stripped_text)
    if page_match:
        return handle_jump_page_input(plugin_event, session_data, page_match.group(1))

    if stripped_text.lower() in ['下一页', '上一页', 'down', 'up', 'next', 'prev']:
        if len(results) <= page_size:
            utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_input_invalid'))
            return True
        boundary_key = ''
        with _selection_lock:
            cur_page = int(session_data.get('page_index', 0))
            if stripped_text.lower() in ['下一页', 'down', 'next']:
                if cur_page >= total_page - 1:
                    boundary_key = 'reply_last_page'
                else:
                    session_data['page_index'] = cur_page + 1
                    session_data['updated_at'] = time.time()
            else:
                if cur_page <= 0:
                    boundary_key = 'reply_first_page'
                else:
                    session_data['page_index'] = cur_page - 1
                    session_data['updated_at'] = time.time()
        if boundary_key:
            utils.reply_message(plugin_event, render_custom_message(plugin_event, boundary_key))
        reply_result_page(plugin_event, session_data)
        return True

    if not number_pattern.match(stripped_text):
        message_key = 'reply_paged_input_invalid' if len(results) > page_size else 'reply_input_invalid'
        utils.reply_message(plugin_event, render_custom_message(plugin_event, message_key))
        return True

    selected_index = int(stripped_text)
    current_range = get_current_page_range(session_data)
    if selected_index not in current_range:
        utils.reply_message(plugin_event, render_custom_message(plugin_event, 'reply_index_out_of_range'))
        return True

    game_item = results[selected_index - 1]
    pop_selection_session(plugin_event)
    send_game_detail(plugin_event, game_item, prefix_key='reply_search_result_prefix')
    return True


def handle_iw_index(plugin_event, command_argument: str) -> None:
    """处理 .iw index status / update 命令。"""
    action_name, _unused = parse_secondary_action(command_argument)
    action_lower = utils.safe_str(action_name).strip().lower()
    if action_lower in ('', 'status', '状态'):
        status = function.get_index_status()
        built_ts = float(status.get('built_at', 0) or 0)
        if built_ts > 0:
            built_at_text = datetime.datetime.fromtimestamp(built_ts).strftime('%Y-%m-%d %H:%M:%S')
        else:
            built_at_text = '未构建'
        extra = {
            'enabled': '开启' if status.get('enabled', True) else '关闭',
            'count': status.get('count', 0),
            'built_at': built_at_text,
            'size_mb': f"{float(status.get('size_mb', 0.0)):.2f}",
            'stale': '是' if status.get('stale', True) else '否',
        }
        utils.reply_message(
            plugin_event,
            render_custom_message(plugin_event, 'reply_index_status', extra_value_dict=extra),
        )
        return

    if action_lower in ('update', 'rebuild', 'refresh', '更新', '重建'):
        if not sender_has_master_permission(plugin_event):
            reply_permission_denied(plugin_event)
            return
        if function.is_index_rebuilding():
            utils.reply_message(plugin_event, '本地索引正在后台更新中，请稍候。')
            return

        # 在后台线程重建索引避免阻塞事件循环；若重建在短暂窗口内快速完成（如单测 mock），则直接回报结果
        completed_event = threading.Event()
        ack_finished = threading.Event()
        ack_lock = threading.Lock()
        ack_sent = {'value': False}
        result_holder: Dict[str, Any] = {}

        def _send_completion(result: Dict[str, Any]) -> None:
            if function._stop_event.is_set():
                return
            if not result.get('ok', False):
                utils.reply_message(
                    plugin_event,
                    render_custom_message(
                        plugin_event,
                        'reply_api_error',
                        extra_value_dict={'error': result.get('error', '本地索引重建失败')},
                    ),
                    quote_reply=False,
                )
                return
            status = function.get_index_status()
            utils.reply_message(
                plugin_event,
                render_custom_message(
                    plugin_event,
                    'reply_index_updated',
                    extra_value_dict={
                        'count': result.get('count', 0),
                        'size_mb': f"{float(status.get('size_mb', 0.0)):.2f}",
                    },
                ),
                quote_reply=False,
            )

        def _worker() -> None:
            try:
                res = function.rebuild_index()
            except Exception as exc:
                res = {'ok': False, 'error': f'{type(exc).__name__}: {utils.safe_str(exc)}'}
            result_holder['result'] = res
            with ack_lock:
                already_acked = ack_sent['value']
                completed_event.set()
            if already_acked:
                ack_finished.wait(timeout=5.0)
                _send_completion(res)

        try:
            worker = threading.Thread(target=_worker, name='IWannaIndexManualRebuild', daemon=True)
            worker.start()
        except Exception as exc:
            utils.reply_message(
                plugin_event,
                render_custom_message(
                    plugin_event,
                    'reply_api_error',
                    extra_value_dict={'error': f'启动后台更新线程失败：{type(exc).__name__}: {exc}'},
                ),
            )
            return

        completed_event.wait(timeout=_INDEX_UPDATE_FAST_WAIT_SECONDS)
        with ack_lock:
            done = completed_event.is_set()
            if not done:
                ack_sent['value'] = True
        if done:
            _send_completion(result_holder.get('result', {'ok': False, 'error': '本地索引重建失败'}))
        else:
            try:
                utils.reply_message(
                    plugin_event,
                    '已开始在后台更新本地索引，期间查询仍可正常使用旧索引，完成后将自动通知。',
                )
            finally:
                ack_finished.set()
        return

    utils.reply_message(plugin_event, '用法：.iw index status 或 .iw index update')


def parse_iw_command(plugin_event, remaining_text: str, Proc=None) -> None:
    command_info = utils.parse_command(
        remaining_text,
        prefix_list=[],
        allow_no_prefix=True,
        command_name='iw',
    )
    if not command_info['is_command']:
        return

    command_argument = command_info['command_argument'].strip()
    if command_argument == 'help':
        handle_iw_help(plugin_event)
        return

    today_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name='today',
    )
    if today_info['is_command']:
        handle_iw_today(plugin_event)
        return

    jump_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['跳页', '跳转', 'jump', 'page'],
    )
    if jump_info['is_command']:
        session = get_valid_selection_session(plugin_event)
        if not session:
            utils.reply_message(
                plugin_event, render_custom_message(plugin_event, 'reply_session_expired')
            )
            return
        handle_jump_page_input(plugin_event, session, jump_info['command_argument'])
        return

    random_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['random', 'rand'],
    )
    if random_info['is_command']:
        handle_iw_random(plugin_event, random_info['command_argument'])
        return

    download_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name='download',
    )
    if download_info['is_command']:
        handle_iw_download(plugin_event, download_info['command_argument'], Proc=Proc)
        return

    id_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name='id',
    )
    if id_info['is_command']:
        handle_iw_id(plugin_event, id_info['command_argument'])
        return

    year_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['year', '年份'],
    )
    if year_info['is_command']:
        handle_iw_year(plugin_event, year_info['command_argument'])
        return

    tag_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['tag', 'tags', '标签'],
    )
    if tag_info['is_command']:
        handle_iw_tag(plugin_event, tag_info['command_argument'])
        return

    engine_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['engine', 'engines', '引擎'],
    )
    if engine_info['is_command']:
        handle_iw_engine(plugin_event, engine_info['command_argument'])
        return

    date_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['date', 'dates', 'releasedate', '日期'],
    )
    if date_info['is_command']:
        handle_iw_date(plugin_event, date_info['command_argument'])
        return

    catalog_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['all', 'catalog', '全库', '概况'],
    )
    if catalog_info['is_command']:
        handle_iw_catalog(plugin_event, catalog_info['command_argument'])
        return

    index_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['index', '索引'],
    )
    if index_info['is_command']:
        handle_iw_index(plugin_event, index_info['command_argument'])
        return

    search_info = utils.parse_command(
        command_argument,
        prefix_list=[],
        allow_no_prefix=True,
        command_name='search',
    )
    if search_info['is_command']:
        handle_iw_search(plugin_event, search_info['command_argument'])
        return

    handle_iw_search(plugin_event, command_argument)


@utils.log_exception('handle_message')
def handle_message(plugin_event, Proc) -> None:
    # 纯内存快速出口：在触发任何目录检查与配置读盘之前，先排除普通闲聊及非本插件命令
    original_message_text = utils.get_message_text_from_event(plugin_event)
    cleaned_message_text = utils.strip_reply_segment(original_message_text)
    at_item_list, remaining_after_at = utils.parse_at_segments(cleaned_message_text, allow_multi=True)
    if at_item_list and not utils.is_force_reply_to_current_bot(at_item_list, plugin_event):
        return

    matched_prefix, remaining_after_prefix = utils.parse_prefix(remaining_after_at, config.allowed_prefix_list)
    if not matched_prefix:
        if not has_active_selection_session(plugin_event):
            return
    else:
        if not remaining_after_prefix.lstrip().lower().startswith('iw'):
            return

    config_bot_hash = utils.ensure_runtime_storage_by_event(plugin_event, Proc)

    if not utils.check_core_group_enable(plugin_event):
        utils.debug_log(Proc, '当前群在 OlivaDiceCore 中处于关闭状态，插件不继续处理。', plugin_event=plugin_event)
        return

    global_config = utils.load_global_config()
    bot_config = utils.load_bot_config(config_bot_hash)
    if not matched_prefix:
        if not global_config.get('global_enable_switch', True):
            return
        if not bot_config.get('bot_enable_switch', True):
            return
        if handle_selection_input(plugin_event, remaining_after_at):
            return
        return

    management_info = utils.parse_command(
        remaining_after_prefix,
        prefix_list=[],
        allow_no_prefix=True,
        command_name=['iwglobal', 'iwbot'],
    )
    if management_info['is_command']:
        if management_info['command_name'] == 'iwglobal':
            handle_iwglobal(plugin_event, management_info['command_argument'])
            return
        if management_info['command_name'] == 'iwbot':
            handle_iwbot(plugin_event, management_info['command_argument'])
            return

    if not global_config.get('global_enable_switch', True):
        utils.debug_log(Proc, '全局启用开关已关闭，普通命令不再处理。', plugin_event=plugin_event)
        return
    if not bot_config.get('bot_enable_switch', True):
        utils.debug_log(Proc, '当前 Bot 开关已关闭，普通命令不再处理。', plugin_event=plugin_event)
        return

    iw_info = utils.parse_command(
        remaining_after_prefix,
        prefix_list=[],
        allow_no_prefix=True,
        command_name='iw',
    )
    if iw_info['is_command']:
        parse_iw_command(plugin_event, remaining_after_prefix, Proc=Proc)
        return
