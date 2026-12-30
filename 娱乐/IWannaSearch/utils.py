# -*- encoding: utf-8 -*-
"""
公共方法模块。

这个文件承担插件模板里绝大多数“可复用能力”，包括：

1. 日志输出封装。
2. 插件初始化与分 bot 数据目录初始化。
3. 群链辅助方法。
4. 前缀、命令、at 解析。
5. 回复封装，并提供“是否主动写入 OlivaDiceLogger”开关。
6. 通用文件/文件夹读写封装。
7. 权限相关辅助方法，例如骰主、群主、群管识别。
8. 在存在 OlivaDiceCore 时，检查当前群是否处于 bot on/off 可用状态。
"""

import copy
import hashlib
import json
import os
import re
import threading
import traceback
import urllib.request
import uuid
import weakref
from collections import OrderedDict
from functools import wraps
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import OlivOS

from . import config
from . import markdown
from . import message_custom

has_oliva_dice_core = False
try:
    import OlivaDiceCore

    has_oliva_dice_core = True
except Exception:
    has_oliva_dice_core = False

# 保留全局 file_lock 供外部模块兼容使用；常规文件读写改用按路径细粒度锁避免互锁
file_lock = threading.RLock()
runtime_proc = None

_SCALAR_TYPES = (str, int, float, bool, type(None))
_JSON_CACHE_MAX_ENTRIES = 512


class _PathRLock:
    """支持 weakref 的可重入路径锁，按文件路径隔离并发读写且用完可自动回收。"""

    __slots__ = ('_lock', '__weakref__')

    def __init__(self) -> None:
        self._lock = threading.RLock()

    def __enter__(self) -> '_PathRLock':
        self._lock.acquire()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._lock.release()


_path_locks_guard = threading.Lock()
_path_locks: 'weakref.WeakValueDictionary[str, _PathRLock]' = weakref.WeakValueDictionary()

# JSON 内存缓存：key 为规范化绝对路径，value 为 (mtime_ns, size, parsed_data)
_json_cache_lock = threading.Lock()
_json_cache: 'OrderedDict[str, Tuple[int, int, Any]]' = OrderedDict()

# 已初始化的 bot 目录集合：(norm_data_dir, norm_config_bot_dir, norm_reply_bot_dir)
_initialized_storage_lock = threading.Lock()
_initialized_bot_storages: Set[Tuple[str, str, str]] = set()

# 封面缓存写入与裁剪专用锁
_cover_cache_lock = threading.RLock()

reply_segment_pattern = re.compile(r'^\[(?:OP|CQ):reply(?:,[^\]]*)?\]', re.IGNORECASE)
at_segment_pattern = re.compile(r'^\[(?:OP|CQ):at,(?P<params>[^\]]*)\]', re.IGNORECASE)


def _normalize_path_key(file_path: str) -> str:
    return os.path.normcase(os.path.abspath(safe_str(file_path)))


def _get_path_lock(file_path: str) -> _PathRLock:
    key = _normalize_path_key(file_path)
    with _path_locks_guard:
        lock = _path_locks.get(key)
        if lock is None:
            lock = _PathRLock()
            _path_locks[key] = lock
        return lock


def invalidate_json_cache(file_path: Optional[str] = None) -> None:
    """清理指定路径或全部 JSON 内存缓存。"""
    with _json_cache_lock:
        if file_path is None:
            _json_cache.clear()
        else:
            _json_cache.pop(_normalize_path_key(file_path), None)


def _clone_list(value: list) -> list:
    copied = list(value)
    for idx, item in enumerate(copied):
        if not isinstance(item, _SCALAR_TYPES):
            copied[idx] = _clone_value(item)
    return copied


def _clone_value(value: Any) -> Any:
    """对常见 JSON/配置对象做单遍轻量级隔离拷贝，避免 copy.deepcopy 的高额开销。"""
    if isinstance(value, _SCALAR_TYPES):
        return value
    if isinstance(value, dict):
        copied = dict(value)
        for k, v in copied.items():
            if not isinstance(v, _SCALAR_TYPES):
                copied[k] = _clone_list(v) if isinstance(v, list) else _clone_value(v)
        return copied
    if isinstance(value, list):
        return _clone_list(value)
    return copy.deepcopy(value)


def safe_str(value: Any) -> str:
    """
    尽量把任意对象安全转成字符串。
    模板里很多值来自 OlivOS 事件对象。为了避免某些协议端字段缺失时抛异常，
    这里统一做一个轻量级兜底转换。
    """
    try:
        return str(value)
    except Exception:
        return ''


def op_escape(value: Any) -> str:
    """转义 OP 码参数中的保留字符。"""
    return (
        safe_str(value)
        .replace('&', '&amp;')
        .replace('[', '&#91;')
        .replace(']', '&#93;')
        .replace(',', '&#44;')
    )


def get_user_hash(user_id: Any, user_type: Any, platform: Any, sub_id: Any = None) -> str:
    """复刻 OlivaDiceCore.userConfig.getUserHash 的哈希规则。"""
    hash_object = hashlib.new('md5')
    if sub_id is not None:
        id_text = f'{safe_str(sub_id)}|{safe_str(user_id)}'
        hash_object.update(id_text.encode(encoding='UTF-8'))
    else:
        hash_object.update(safe_str(user_id).encode(encoding='UTF-8'))
    hash_object.update(safe_str(user_type).encode(encoding='UTF-8'))
    hash_object.update(safe_str(platform).encode(encoding='UTF-8'))
    if sub_id is not None:
        hash_object.update(safe_str(sub_id).encode(encoding='UTF-8'))
    return hash_object.hexdigest()


def deep_copy_default(default_value: Any) -> Any:
    """对默认值做隔离拷贝，避免把模块级默认字典直接改脏。"""
    return _clone_value(default_value)


def merge_dict_with_default(source_dict: Any, default_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    用默认值补齐配置缺失字段。

    这个行为在模板里很重要，因为用户手动改配置文件时，可能删除某些字段。
    我们在读取时自动补齐，模板就不会因为老配置缺少新字段而直接崩掉。
    """
    merged_dict = _clone_value(default_dict)
    if isinstance(source_dict, dict):
        for key, value in source_dict.items():
            merged_dict[key] = value
    return merged_dict


def ensure_folder(folder_path: str) -> str:
    """确保目录存在，并返回该目录路径。"""
    os.makedirs(folder_path, exist_ok=True)
    return folder_path


def list_folder_entries(
    folder_path: str,
    only_file: bool = False,
    only_folder: bool = False,
) -> List[str]:
    """
    读取目录内容。

    这个封装给模板使用者一个统一入口，避免未来想换成更复杂的过滤逻辑时，
    还得在各个业务模块里到处改 os.listdir。
    """
    if not os.path.exists(folder_path):
        return []

    entry_list = []
    for entry_name in os.listdir(folder_path):
        entry_path = os.path.join(folder_path, entry_name)
        if only_file and not os.path.isfile(entry_path):
            continue
        if only_folder and not os.path.isdir(entry_path):
            continue
        entry_list.append(entry_name)
    return sorted(entry_list)


def read_json_file(file_path: str, default_value: Any) -> Any:
    """
    读取 JSON 文件（带 (mtime_ns, size) 校验的内存缓存），失败时返回默认值。

    这里不直接把异常抛给业务层，是因为模板更重视“先稳定跑起来”。
    真正要查错时，会通过 error_log 输出详细信息。
    """
    key = _normalize_path_key(file_path)
    try:
        st = os.stat(file_path)
    except OSError:
        with _json_cache_lock:
            _json_cache.pop(key, None)
        return deep_copy_default(default_value)

    sig_mtime = st.st_mtime_ns
    sig_size = st.st_size
    with _json_cache_lock:
        cached = _json_cache.get(key)
        if cached is not None and cached[0] == sig_mtime and cached[1] == sig_size:
            _json_cache.move_to_end(key)
            return _clone_value(cached[2])

    with _get_path_lock(file_path):
        try:
            st = os.stat(file_path)
        except OSError:
            with _json_cache_lock:
                _json_cache.pop(key, None)
            return deep_copy_default(default_value)
        sig_mtime = st.st_mtime_ns
        sig_size = st.st_size
        with _json_cache_lock:
            cached = _json_cache.get(key)
            if cached is not None and cached[0] == sig_mtime and cached[1] == sig_size:
                _json_cache.move_to_end(key)
                return _clone_value(cached[2])
        try:
            with open(file_path, 'r', encoding='utf-8') as file_object:
                parsed = json.load(file_object)
        except Exception:
            with _json_cache_lock:
                _json_cache.pop(key, None)
            return deep_copy_default(default_value)
        with _json_cache_lock:
            _json_cache[key] = (sig_mtime, sig_size, parsed)
            _json_cache.move_to_end(key)
            while len(_json_cache) > _JSON_CACHE_MAX_ENTRIES:
                _json_cache.popitem(last=False)
        return _clone_value(parsed)


def save_json_file(file_path: str, data: Any) -> bool:
    """原子保存 JSON 文件并刷新内存缓存，成功返回 True。"""
    key = _normalize_path_key(file_path)
    with _get_path_lock(file_path):
        tmp_path = ''
        try:
            parent_dir = os.path.dirname(file_path)
            if parent_dir:
                ensure_folder(parent_dir)
            serialized = json.dumps(data, ensure_ascii=False, indent=2)
            tmp_path = f'{file_path}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp'
            with open(tmp_path, 'w', encoding='utf-8') as file_object:
                file_object.write(serialized)
                file_object.flush()
            os.replace(tmp_path, file_path)
            tmp_path = ''
            try:
                st = os.stat(file_path)
                cached_copy = json.loads(serialized)
                with _json_cache_lock:
                    _json_cache[key] = (st.st_mtime_ns, st.st_size, cached_copy)
                    _json_cache.move_to_end(key)
                    while len(_json_cache) > _JSON_CACHE_MAX_ENTRIES:
                        _json_cache.popitem(last=False)
            except Exception:
                with _json_cache_lock:
                    _json_cache.pop(key, None)
            return True
        except Exception:
            with _json_cache_lock:
                _json_cache.pop(key, None)
            return False
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass


def read_text_file(file_path: str, default_value: str = '') -> str:
    """读取纯文本文件。"""
    if not os.path.exists(file_path):
        return default_value

    with _get_path_lock(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as file_object:
                return file_object.read()
        except Exception:
            return default_value


def save_text_file(file_path: str, text_content: str) -> bool:
    """保存纯文本文件。"""
    with _get_path_lock(file_path):
        tmp_path = ''
        try:
            parent_dir = os.path.dirname(file_path)
            if parent_dir:
                ensure_folder(parent_dir)
            tmp_path = f'{file_path}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp'
            with open(tmp_path, 'w', encoding='utf-8') as file_object:
                file_object.write(text_content)
                file_object.flush()
            os.replace(tmp_path, file_path)
            tmp_path = ''
            return True
        except Exception:
            return False
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass


def log_message(Proc, log_level: int, level_name: str, message_text: str) -> None:
    """
    底层日志输出函数。

    这里尽量贴近 OlivOS 的 Proc.log 调用习惯：
    - info 和 debug 走正常输出。
    - error 仅用于错误日志。
    - 如果当前环境拿不到 Proc，则退化为 print，保证模板在脱离 OlivOS 单测时也能看日志。
    """
    full_message = f'[{config.plugin_name}][{level_name}] {safe_str(message_text)}'
    if Proc is not None and hasattr(Proc, 'log'):
        try:
            Proc.log(log_level, full_message, [])
            return
        except Exception:
            pass
    print(full_message)


def debug_log(Proc, message_text: str, plugin_event=None, bot_hash: Optional[str] = None) -> None:
    """
    Debug 级日志。

    调试模式开关属于所有 bot 共用的全局配置。
    因此这里虽然保留 bot_hash 参数以兼容旧调用，但实际判断只读取
    plugin/data/IWannaSearch/global_config.json 这一份共享配置。
    """
    global_config = load_global_config()
    if global_config.get('global_debug_mode_switch', False):
        log_message(Proc, 2, 'DEBUG', message_text)


def info_log(Proc, message_text: str) -> None:
    """Info 级日志，直接输出。"""
    log_message(Proc, 2, 'INFO', message_text)


def error_log(Proc, message_text: str) -> None:
    """Error 级日志，仅用于错误输出。"""
    log_message(Proc, 3, 'ERROR', message_text)


def log_exception(action_name: str):
    """
    异常拦截装饰器。

    模板里常见的事件处理函数几乎都接受 (plugin_event, Proc) 作为前两个参数。
    这个装饰器会自动尝试抓取 Proc，并把异常写到 error_log 中，方便模板使用者
    在需要时直接复用。
    """

    def decorator(target_function):
        @wraps(target_function)
        def wrapper(*args, **kwargs):
            Proc = kwargs.get('Proc')
            if Proc is None and len(args) >= 2:
                Proc = args[1]
            try:
                return target_function(*args, **kwargs)
            except Exception as exception_object:
                error_log(
                    Proc,
                    f'{action_name} 执行失败：{type(exception_object).__name__}: '
                    f'{safe_str(exception_object)}\n{traceback.format_exc()}',
                )
                return None

        return wrapper

    return decorator


def set_runtime_proc(Proc) -> None:
    """
    缓存当前运行期 Proc。

    Proc 在插件 init 阶段确定后就不会再变化，
    因此只需要在 init 时全局缓存一次即可。
    """
    global runtime_proc
    if Proc is not None:
        runtime_proc = Proc


def get_runtime_proc():
    """获取当前缓存的运行期 Proc。"""
    return runtime_proc


def get_linked_bot_hash(bot_hash: Any) -> str:
    """
    按照 OlivaDiceCore 的 bot 群链规则，获取真正用于读写配置的 bot hash。

    为什么模板要做这一步：
    1. 用户可能把多个 bot 账号链接到同一个主 bot。
    2. 这时配置如果还按原始 bot hash 各存一份，会出现配置割裂。
    3. 因此模板统一把配置目录落到“群链后的 bot hash”上。
    """
    raw_bot_hash = safe_str(bot_hash).strip() or 'default'
    if has_oliva_dice_core:
        try:
            linked_bot_hash = OlivaDiceCore.console.getMasterBotHash(raw_bot_hash)
            if linked_bot_hash:
                return safe_str(linked_bot_hash)
        except Exception:
            pass
    return raw_bot_hash


def get_config_bot_hash(bot_hash: Any) -> str:
    """
    获取当前 bot 的原始配置 hash。

    当前模板里，bot_config.json 仍按原始 bot 单独保存，
    不跟随 linked_bot_hash。
    """
    return safe_str(bot_hash).strip() or 'default'


def get_reply_runtime_bot_hash(bot_hash: Any) -> str:
    """获取运行期用于读取 linked 目录数据的 linked_bot_hash。"""
    return get_linked_bot_hash(bot_hash)


def get_bot_hash_from_event(plugin_event, use_linked: bool = False) -> str:
    """
    从事件对象中获取当前 bot 的 hash。

    参数说明：
    - use_linked=False：返回原始 bot hash，用于 bot_config.json。
    - use_linked=True：返回 linked_bot_hash，用于 configured_master_list、storage、
      message_custom.json、message_variable.json。
    """
    try:
        raw_bot_hash = plugin_event.bot_info.hash
        if use_linked:
            return get_reply_runtime_bot_hash(raw_bot_hash)
        return get_config_bot_hash(raw_bot_hash)
    except Exception:
        return 'default'


def get_raw_bot_hash_from_event(plugin_event) -> str:
    """从事件对象中获取原始 bot hash。"""
    try:
        return safe_str(plugin_event.bot_info.hash)
    except Exception:
        return 'default'


def get_bot_id_from_event(plugin_event) -> str:
    """从事件对象中获取 bot_id。"""
    try:
        return safe_str(plugin_event.bot_info.id)
    except Exception:
        return ''


def get_self_id_from_event(plugin_event) -> str:
    """拿到当前 bot 的首个可指名 ID。"""
    target_id_list = get_current_bot_target_ids(plugin_event)
    return target_id_list[0] if target_id_list else ''


def get_current_bot_target_ids(plugin_event) -> List[str]:
    """获取可用于指名当前机器人的全部账号 ID。"""
    target_id_list = []
    try:
        base_info = plugin_event.base_info
        if isinstance(base_info, dict):
            target_id_list.append(base_info.get('self_id'))
        else:
            target_id_list.append(getattr(base_info, 'self_id', None))
    except Exception:
        pass
    try:
        target_id_list.append(plugin_event.bot_info.id)
    except Exception:
        pass
    try:
        extend = getattr(plugin_event.data, 'extend', {}) or {}
        for key in ['sub_self_id', 'sub_self_open_id']:
            if isinstance(extend, dict):
                target_id_list.append(extend.get(key))
            else:
                target_id_list.append(getattr(extend, key, None))
    except Exception:
        pass
    normalized_id_list = []
    for target_id in target_id_list:
        normalized_id = safe_str(target_id).strip() if target_id is not None else ''
        if normalized_id and normalized_id not in normalized_id_list:
            normalized_id_list.append(normalized_id)
    return normalized_id_list


def get_sender_id_from_event(plugin_event) -> str:
    """获取发送者 user_id。"""
    try:
        return safe_str(plugin_event.data.user_id)
    except Exception:
        return ''


def get_sender_name_from_event(plugin_event) -> str:
    """获取发送者昵称。"""
    try:
        return safe_str(plugin_event.data.sender.get('name', ''))
    except Exception:
        return ''


def get_host_id_from_event(plugin_event) -> str:
    """获取 host_id。没有时返回空字符串。"""
    try:
        return safe_str(getattr(plugin_event.data, 'host_id', '') or '')
    except Exception:
        return ''


def get_group_id_from_event(plugin_event) -> str:
    """获取 group_id。没有时返回空字符串。"""
    try:
        return safe_str(getattr(plugin_event.data, 'group_id', '') or '')
    except Exception:
        return ''


def get_message_text_from_event(plugin_event) -> str:
    """获取当前事件的原始消息字符串。"""
    try:
        return safe_str(plugin_event.data.message)
    except Exception:
        return ''


def get_config_bot_root_dir(bot_hash: Any) -> str:
    """
    获取某个 bot 的原始配置目录。

    这个目录用于保存：
    - bot_config.json

    当前模板里，只有 bot_config.json 仍固定保存在原始 bot 目录。
    """
    folder_bot_hash = get_config_bot_hash(bot_hash)
    return ensure_folder(os.path.join(config.plugin_data_dir, folder_bot_hash))


def get_reply_bot_root_dir(bot_hash: Any) -> str:
    """
    获取运行期用于读取 linked 数据的目录。

    当前模板里，这个目录会按 linked_bot_hash 折叠，统一保存：
    - storage/
    - message_custom.json
    - message_variable.json

    但 bot_config.json 和 configured_master_list 不在这里，
    它们仍保存在原始 bot 目录。
    """
    folder_bot_hash = get_reply_runtime_bot_hash(bot_hash)
    return ensure_folder(os.path.join(config.plugin_data_dir, folder_bot_hash))


def get_bot_root_dir(bot_hash: Any) -> str:
    """兼容旧调用，返回当前 bot 的 linked 目录。"""
    return get_reply_bot_root_dir(bot_hash)


def get_raw_bot_root_dir(bot_hash: Any) -> str:
    """兼容旧调用，返回当前 bot 的原始配置目录。"""
    return get_config_bot_root_dir(bot_hash)


def get_storage_dir(bot_hash: Any) -> str:
    """
    获取某个 bot 的通用存储目录。

    当前模板里，storage 跟随 linked_bot_hash。
    """
    return ensure_folder(os.path.join(get_reply_bot_root_dir(bot_hash), config.storage_folder_name))


def ensure_raw_bot_init_folder(bot_hash: Any) -> str:
    """
    为原始 bot hash 预先建立初始化目录。

    当前只负责 bot_config 所在的原始目录。
    """
    raw_bot_root_dir = get_config_bot_root_dir(bot_hash)
    return raw_bot_root_dir


def get_global_config_file_path(bot_hash: Any = None) -> str:
    """
    获取全局配置文件路径。

    这里的“全局”就是整个插件所有 bot 共用的一份全局配置。
    为了兼容旧调用，函数仍然保留 bot_hash 形参，但该参数不会参与路径计算。
    """
    ensure_folder(config.plugin_data_dir)
    return os.path.join(config.plugin_data_dir, config.global_config_file_name)


def get_bot_config_file_path(bot_hash: Any) -> str:
    """
    获取 bot 配置文件路径。

    这个文件只保存 bot 自己的基础开关信息。
    当前模板里，它不跟随 linked_bot_hash。
    """
    return os.path.join(get_config_bot_root_dir(bot_hash), config.bot_config_file_name)


def get_message_custom_file_path(bot_hash: Any) -> str:
    """
    获取自定义回复词文件路径。

    回复词文件在模板里会按 linked_bot_hash 生效。
    这意味着主从 bot 会自动读取主账号目录中的自定义回复。
    """
    return os.path.join(get_reply_bot_root_dir(bot_hash), config.message_custom_file_name)


def get_message_variable_file_path(bot_hash: Any) -> str:
    """
    获取自定义变量文件路径。

    变量文件和回复词文件保持同一套 linked_bot_hash 路径，
    方便一套回复词与其变量同时被主从 bot 共用。
    """
    return os.path.join(get_reply_bot_root_dir(bot_hash), config.message_variable_file_name)


def load_global_config(bot_hash: Any = None) -> Dict[str, Any]:
    """
    读取全局配置。

    读取后会自动用默认结构补齐字段，避免老配置缺少新字段时直接报错。
    这份配置对所有 bot 共用。
    """
    file_path = get_global_config_file_path(bot_hash)
    file_data = read_json_file(file_path, config.default_global_config)
    return merge_dict_with_default(file_data, config.default_global_config)


def save_global_config(global_config: Dict[str, Any], bot_hash: Any = None) -> bool:
    """
    保存全局配置。

    保存前同样先做一次默认结构补齐，防止调用方误传不完整字典。
    这里写入的是所有 bot 共用的一份 global_config.json。
    """
    final_config = merge_dict_with_default(global_config, config.default_global_config)
    return save_json_file(get_global_config_file_path(), final_config)


def load_bot_config(bot_hash: Any) -> Dict[str, Any]:
    """
    读取 bot 配置。

    这里除了补齐默认字段外，还会把 configured_master_list 统一清洗成
    只包含数字字符串、且不重复的列表。
    """
    file_path = get_bot_config_file_path(bot_hash)
    file_data = read_json_file(file_path, config.default_bot_config)
    merged_config = merge_dict_with_default(file_data, config.default_bot_config)
    merged_config['configured_master_list'] = normalize_id_list(merged_config.get('configured_master_list', []))
    return merged_config


def save_bot_config(bot_hash: Any, bot_config: Dict[str, Any]) -> bool:
    """
    保存 bot 配置。

    模板要求 bot_config 与 configured_master_list 都按原始 bot 隔离，
    这个函数就是它们的统一持久化出口。
    """
    final_config = merge_dict_with_default(bot_config, config.default_bot_config)
    for legacy_key in ['bot_id', 'bot_hash', 'raw_bot_hash']:
        final_config.pop(legacy_key, None)
    final_config['configured_master_list'] = normalize_id_list(final_config.get('configured_master_list', []))
    return save_json_file(get_bot_config_file_path(bot_hash), final_config)


def require_json_object(data: Any, kind: str = '配置') -> Dict[str, Any]:
    """校验导入数据是不超过上限的 JSON 对象。"""
    if not isinstance(data, dict):
        raise ValueError(f'{kind}必须是 JSON 对象。')
    if len(data) > config.json_import_max_keys:
        raise ValueError(f'{kind}不能超过 {config.json_import_max_keys} 项。')
    return data


def require_known_bool_fields(incoming: Dict[str, Any], defaults: Dict[str, Any]) -> None:
    """只校验默认配置里本来就是布尔值的字段。"""
    for key, default_value in defaults.items():
        if key in incoming and isinstance(default_value, bool) and not isinstance(incoming[key], bool):
            raise ValueError(f'{key} 必须为 true 或 false。')


def is_message_custom_modified(message_key: str, message_text: Any) -> bool:
    """
    判断一条回复是否相对模板默认值发生了修改。

    比较对象是默认文本，而不是“文件里有没有这个 key”或“当前是不是空字符串”。
    没有默认文本的扩展回复词始终视为已修改。
    """
    if message_key not in message_custom.default_custom_message_dict:
        return True
    return safe_str(message_text) != safe_str(message_custom.default_custom_message_dict[message_key])


def build_message_custom_overlay(custom_message_dict: Any) -> Dict[str, str]:
    """
    从运行时回复词字典抽出需要落盘的覆盖层。

    只保留：
    1. 模板默认回复词中，内容和默认文本不同的条目；
    2. 模板里没有的扩展回复词。
    """
    overlay_dict: Dict[str, str] = {}
    if not isinstance(custom_message_dict, dict):
        return overlay_dict
    for message_key, message_text in custom_message_dict.items():
        text_key = safe_str(message_key)
        if not text_key:
            continue
        text_value = safe_str(message_text)
        if is_message_custom_modified(text_key, text_value):
            overlay_dict[text_key] = text_value
    return overlay_dict


def load_bot_message_custom_overlay(bot_hash: Any) -> Dict[str, str]:
    """
    读取磁盘上的回复词覆盖层。

    文件不存在、损坏或不是对象时，视为没有任何自定义覆盖。
    """
    file_data = read_json_file(get_message_custom_file_path(bot_hash), {})
    if not isinstance(file_data, dict):
        return {}
    overlay_dict: Dict[str, str] = {}
    for message_key, message_text in file_data.items():
        text_key = safe_str(message_key)
        if not text_key:
            continue
        overlay_dict[text_key] = safe_str(message_text)
    return overlay_dict


def save_bot_message_custom_overlay(bot_hash: Any, overlay_dict: Any) -> bool:
    """把覆盖层写回 message_custom.json，写入前再次丢掉与默认相同的条目。"""
    return save_json_file(get_message_custom_file_path(bot_hash), build_message_custom_overlay(overlay_dict))


def load_bot_message_custom(bot_hash: Any) -> Dict[str, str]:
    """
    读取当前 bot 实际生效的回复词。

    运行时始终是“模板默认值 + 覆盖层”。磁盘文件只保存覆盖层。
    """
    return merge_dict_with_default(
        load_bot_message_custom_overlay(bot_hash),
        message_custom.default_custom_message_dict,
    )


def save_bot_message_custom(bot_hash: Any, custom_message_dict: Dict[str, str]) -> bool:
    """
    保存当前 bot 的自定义回复词。

    传入的是运行时完整字典也可以，函数会只把相对默认值改过的条目写入文件。
    """
    return save_bot_message_custom_overlay(bot_hash, custom_message_dict)


def load_bot_message_variables(bot_hash: Any) -> Dict[str, str]:
    """读取当前 bot 的自定义变量。"""
    file_path = get_message_variable_file_path(bot_hash)
    file_data = read_json_file(file_path, message_custom.default_custom_variable_dict)
    return merge_dict_with_default(file_data, message_custom.default_custom_variable_dict)


def save_bot_message_variables(bot_hash: Any, variable_dict: Dict[str, str]) -> bool:
    """保存当前 bot 的自定义变量。"""
    final_dict = merge_dict_with_default(variable_dict, message_custom.default_custom_variable_dict)
    return save_json_file(get_message_variable_file_path(bot_hash), final_dict)


def get_bot_message_key_list(bot_hash: Any) -> List[str]:
    """
    获取当前 bot 可编辑的自定义回复词 key 列表。

    这里会合并三部分来源：
    1. 模板默认内置的回复词 key。
    2. 说明字典里存在的 key。
    3. 当前 bot 覆盖层里已经保存过的自定义 key。

    这样 GUI 无论面对“模板自带词条”还是“用户后续扩展词条”，都能把它们列出来。
    """
    key_set = set(message_custom.default_custom_message_dict.keys())
    key_set.update(message_custom.custom_message_note_dict.keys())
    key_set.update(load_bot_message_custom_overlay(bot_hash).keys())
    return sorted(key_set)


def get_message_note_text(message_key: str) -> str:
    """获取某个回复词 key 在 GUI 中显示的说明文本。"""
    return safe_str(message_custom.custom_message_note_dict.get(message_key, '这个回复词当前没有额外说明。'))


def get_bot_message_custom_items(bot_hash: Any) -> List[Dict[str, Any]]:
    """整理 GUI / WebUI 使用的回复词列表，modified 始终和默认文本比较。"""
    # 只读一次 message_custom.json 覆盖层，避免 runtime_dict 与 key_list 重复读盘
    overlay_dict = load_bot_message_custom_overlay(bot_hash)
    runtime_dict = merge_dict_with_default(overlay_dict, message_custom.default_custom_message_dict)
    key_set = set(message_custom.default_custom_message_dict.keys())
    key_set.update(message_custom.custom_message_note_dict.keys())
    key_set.update(overlay_dict.keys())
    item_list = []
    for message_key in sorted(key_set):
        message_text = safe_str(runtime_dict.get(message_key, ''))
        has_default = message_key in message_custom.default_custom_message_dict
        default_text = (
            safe_str(message_custom.default_custom_message_dict[message_key]) if has_default else None
        )
        item_list.append(
            {
                'key': message_key,
                'note': get_message_note_text(message_key),
                'value': message_text,
                'is_default': has_default,
                'modified': is_message_custom_modified(message_key, message_text),
                'default': default_text,
            }
        )
    return item_list


def set_bot_message_custom_value(bot_hash: Any, message_key: str, message_text: str) -> bool:
    """
    设置当前 bot 某一条自定义回复词。

    写入内容如果和默认文本相同，会从覆盖层删掉这一条，效果等于恢复默认。
    """
    overlay_dict = load_bot_message_custom_overlay(bot_hash)
    overlay_dict[safe_str(message_key)] = safe_str(message_text)
    return save_bot_message_custom_overlay(bot_hash, overlay_dict)


def reset_bot_message_custom_value(bot_hash: Any, message_key: str) -> bool:
    """
    恢复某一条回复词。

    做法是从覆盖层删除该 key 再重新加载：模板默认词回到默认文本，扩展词则消失。
    如果这一条本来就没有自定义内容，文件不会产生新的变化。
    """
    overlay_dict = load_bot_message_custom_overlay(bot_hash)
    text_key = safe_str(message_key)
    if text_key not in overlay_dict:
        return True
    overlay_dict.pop(text_key)
    return save_bot_message_custom_overlay(bot_hash, overlay_dict)


def reset_all_bot_message_custom(bot_hash: Any) -> bool:
    """清空覆盖层，当前 Bot 的回复词全部回到模板默认值，扩展词一并删除。"""
    return save_bot_message_custom_overlay(bot_hash, {})


def get_export_filename(kind: str, bot_hash: Any = '') -> str:
    """生成导入导出使用的默认文件名。"""
    plugin = config.plugin_name
    if kind == 'global':
        return f'{plugin}-global-config.json'
    if kind == 'bot':
        suffix = safe_str(bot_hash)[:8] or 'bot'
        return f'{plugin}-bot-config-{suffix}.json'
    return f'{plugin}-replies.json'


def export_global_config() -> Dict[str, Any]:
    """导出当前全局配置。"""
    return load_global_config()


def import_global_config(data: Any) -> bool:
    """导入全局配置：同名字段覆盖，未知字段保留，缺省字段仍按默认值补齐。"""
    incoming = require_json_object(data, '全局配置')
    require_known_bool_fields(incoming, config.default_global_config)
    current_config = load_global_config()
    current_config.update(incoming)
    return save_global_config(current_config)


def export_bot_config(bot_hash: Any) -> Dict[str, Any]:
    """导出当前原始 Bot 的 bot_config。"""
    return load_bot_config(bot_hash)


def import_bot_config(bot_hash: Any, data: Any) -> bool:
    """导入 Bot 配置：同名字段覆盖，已知布尔开关会做类型校验，列表由 save_bot_config 清洗。"""
    incoming = require_json_object(data, 'Bot 配置')
    require_known_bool_fields(incoming, config.default_bot_config)
    current_config = load_bot_config(bot_hash)
    current_config.update(incoming)
    return save_bot_config(bot_hash, current_config)


def export_bot_message_custom(bot_hash: Any) -> Dict[str, str]:
    """导出回复词覆盖层，也就是相对默认值真正改过的条目。"""
    return load_bot_message_custom_overlay(bot_hash)


def import_bot_message_custom(bot_hash: Any, data: Any) -> bool:
    """
    导入回复词覆盖层。

    同名条目覆盖当前自定义内容；导入值和默认文本相同的条目不会写入文件。
    """
    incoming = require_json_object(data, '回复词')
    overlay_dict = load_bot_message_custom_overlay(bot_hash)
    for message_key, message_text in incoming.items():
        if not isinstance(message_key, str) or not message_key:
            raise ValueError('回复词条目名必须是非空文本。')
        if len(message_key) > config.message_custom_key_max_length:
            raise ValueError(f'回复词条目名不能超过 {config.message_custom_key_max_length} 字。')
        if not isinstance(message_text, str):
            raise ValueError('回复词必须是文本。')
        if len(message_text) > config.message_custom_value_max_length:
            raise ValueError(f'回复词不能超过 {config.message_custom_value_max_length} 字。')
        overlay_dict[message_key] = message_text
    return save_bot_message_custom_overlay(bot_hash, overlay_dict)


def initialize_bot_storage(bot_hash: Any, bot_id: Any = '') -> Dict[str, Any]:
    """
    初始化单个 bot 的目录与配置文件。

    每次 bot 首次出现时，会把必要的初始化文件都准备好：
    - 原始 bot 目录中的 bot_config.json
    - 解析后的 linked_bot_hash 目录中的 storage/
    - 解析后的 linked_bot_hash 目录中的 message_custom.json（只写覆盖层，默认值不落盘）
    - 解析后的 linked_bot_hash 目录中的 message_variable.json
    """
    config_bot_hash = get_config_bot_hash(bot_hash)
    reply_bot_hash = get_reply_runtime_bot_hash(bot_hash)
    data_dir = config.plugin_data_dir
    config_bot_dir = os.path.join(data_dir, config_bot_hash)
    reply_bot_dir = os.path.join(data_dir, reply_bot_hash)
    storage_dir = os.path.join(reply_bot_dir, config.storage_folder_name)
    global_config_path = os.path.join(data_dir, config.global_config_file_name)
    bot_config_path = os.path.join(config_bot_dir, config.bot_config_file_name)
    message_custom_path = os.path.join(reply_bot_dir, config.message_custom_file_name)
    message_variable_path = os.path.join(reply_bot_dir, config.message_variable_file_name)

    init_key = (
        _normalize_path_key(data_dir),
        _normalize_path_key(config_bot_dir),
        _normalize_path_key(reply_bot_dir),
    )
    # 内存记录已初始化目录，同时校验关键文件仍在磁盘上以兼容单测清空重建临时目录
    with _initialized_storage_lock:
        already_initialized = init_key in _initialized_bot_storages
    if (
        already_initialized
        and os.path.isfile(global_config_path)
        and os.path.isfile(bot_config_path)
        and os.path.isdir(storage_dir)
    ):
        return {
            'bot_id': safe_str(bot_id),
            'config_bot_hash': safe_str(config_bot_hash),
            'reply_bot_hash': safe_str(reply_bot_hash),
        }

    ensure_folder(data_dir)
    if not os.path.exists(global_config_path):
        save_global_config(config.default_global_config)

    ensure_folder(config_bot_dir)
    ensure_folder(reply_bot_dir)
    ensure_folder(storage_dir)

    # 仅在 bot_config.json 缺失或规范化确实改变字段时才写盘，杜绝无条件写盘风暴
    if not os.path.exists(bot_config_path):
        save_bot_config(config_bot_hash, config.default_bot_config)
    else:
        raw_bot_config = read_json_file(bot_config_path, None)
        normalized_bot_config = merge_dict_with_default(raw_bot_config, config.default_bot_config)
        for legacy_key in ('bot_id', 'bot_hash', 'raw_bot_hash'):
            normalized_bot_config.pop(legacy_key, None)
        normalized_bot_config['configured_master_list'] = normalize_id_list(
            normalized_bot_config.get('configured_master_list', [])
        )
        if not isinstance(raw_bot_config, dict) or raw_bot_config != normalized_bot_config:
            save_bot_config(config_bot_hash, normalized_bot_config)

    if not os.path.exists(message_custom_path):
        save_bot_message_custom(reply_bot_hash, message_custom.default_custom_message_dict)

    if not os.path.exists(message_variable_path):
        save_bot_message_variables(reply_bot_hash, message_custom.default_custom_variable_dict)

    with _initialized_storage_lock:
        _initialized_bot_storages.add(init_key)

    return {
        'bot_id': safe_str(bot_id),
        'config_bot_hash': safe_str(config_bot_hash),
        'reply_bot_hash': safe_str(reply_bot_hash),
    }


def initialize_plugin(Proc) -> None:
    """
    初始化整个插件的数据目录。

    OlivOS 在 init 阶段通常会把 bot_info_dict 放在 Proc.Proc_data 中。
    模板在这里把所有 bot 的目录预先建立好，后续 message.py 读取配置时
    就不会遇到“目录还没创建”的问题。
    """
    ensure_folder(config.plugin_data_dir)

    bot_info_dict = {}
    try:
        bot_info_dict = getattr(Proc, 'Proc_data', {}).get('bot_info_dict', {})
    except Exception:
        bot_info_dict = {}

    if not isinstance(bot_info_dict, dict):
        info_log(Proc, '初始化时未获取到可用的 bot_info_dict，跳过批量目录初始化。')
        return

    for raw_bot_hash, bot_info in bot_info_dict.items():
        bot_id = getattr(bot_info, 'id', '')
        runtime_info = initialize_bot_storage(raw_bot_hash, bot_id=bot_id)
        info_log(
            Proc,
            f'已初始化 bot 目录：bot_id={runtime_info["bot_id"]} '
            f'config_bot_hash={runtime_info["config_bot_hash"]} '
            f'reply_bot_hash={runtime_info["reply_bot_hash"]}',
        )


def ensure_runtime_storage_by_event(plugin_event, Proc=None) -> str:
    """按当前事件确保当前 bot 的目录已初始化。"""
    raw_bot_hash = get_raw_bot_hash_from_event(plugin_event)
    bot_id = get_bot_id_from_event(plugin_event)
    runtime_info = initialize_bot_storage(raw_bot_hash, bot_id=bot_id)
    debug_log(
        Proc,
        f'已确认当前事件目录可用：config={runtime_info["config_bot_hash"]} '
        f'reply={runtime_info["reply_bot_hash"]}',
        plugin_event=plugin_event,
    )
    return runtime_info['config_bot_hash']


def build_hag_id(host_id: Any, group_id: Any) -> str:
    """
    构建 hag_id。

    这里的 hag_id 指的是 host_id|group_id 这一组标识。
    在 OlivaDice 相关插件里，很多群级配置都使用这个形式作为 key：

    1. 如果消息来自带 host 的场景，则使用 host_id|group_id。
    2. 如果消息来自普通群场景，则直接使用 group_id。

    因此它是“群上下文标识”，不是 bot 群链。
    """
    safe_host_id = safe_str(host_id).strip()
    safe_group_id = safe_str(group_id).strip()
    if not safe_group_id:
        return ''
    if safe_host_id:
        return f'{safe_host_id}|{safe_group_id}'
    return safe_group_id


def split_hag_id(hag_id: str) -> Tuple[str, str]:
    """把 hag_id 拆回 host_id 与 group_id。"""
    if '|' in safe_str(hag_id):
        host_id, group_id = safe_str(hag_id).split('|', 1)
        return host_id, group_id
    return '', safe_str(hag_id)


def get_hag_id_from_event(plugin_event) -> str:
    """从事件对象中直接构建当前 hag_id。"""
    return build_hag_id(get_host_id_from_event(plugin_event), get_group_id_from_event(plugin_event))


def strip_reply_segment(message_text: str) -> str:
    """
    去掉消息开头的 [OP:reply,id=xxx]。

    模板的命令解析不应被回复头干扰，因此这里先统一做一次剥离。
    """
    remaining_text = safe_str(message_text)
    while True:
        remaining_text = remaining_text.lstrip()
        matched_reply = reply_segment_pattern.match(remaining_text)
        if not matched_reply:
            return remaining_text
        remaining_text = remaining_text[matched_reply.end() :]


def parse_prefix(message_text: str, prefix_list: Optional[Iterable[str]] = None) -> Tuple[str, str]:
    """
    解析前缀。

    返回值是 (命中的前缀, 去掉前缀后的剩余字符串)。
    如果没有命中前缀，则前缀返回空字符串，剩余字符串返回原文。
    """
    source_text = safe_str(message_text)
    real_prefix_list = list(prefix_list or config.allowed_prefix_list)
    for prefix_text in real_prefix_list:
        if source_text.startswith(prefix_text):
            return prefix_text, source_text[len(prefix_text) :].lstrip()
    return '', source_text


def split_first_token(message_text: str) -> Tuple[str, str]:
    """
    从字符串头部切出第一个 token。

    例如：
    'abc def ghi' -> ('abc', 'def ghi')
    'abc' -> ('abc', '')
    '' -> ('', '')
    """
    stripped_text = safe_str(message_text).lstrip()
    if not stripped_text:
        return '', ''
    token_list = stripped_text.split(None, 1)
    first_token = token_list[0]
    remaining_text = token_list[1] if len(token_list) > 1 else ''
    return first_token, remaining_text


def parse_command(
    message_text: str,
    prefix_list: Optional[Iterable[str]] = None,
    allow_no_prefix: bool = False,
    command_name: Any = None,
    ignore_case: bool = True,
) -> Dict[str, Any]:
    """
    解析命令。

    默认行为是把命令头切成“第一个 token + 剩余参数”。
    如果传入 command_name：
    - 可以是单个字符串，也可以是字符串列表。
    - 会按长度从长到短做贪婪匹配。
    - 命中后把右侧剩余部分作为 command_argument 返回。

    例如：
    - command_name=['clear', 'clea'] 时，'clear ab' 会先命中 clear。
    - 同样地，'clea ab' 也能正确命中 clea。
    """
    cleaned_text = strip_reply_segment(message_text)
    matched_prefix, remaining_text = parse_prefix(cleaned_text, prefix_list)

    if not matched_prefix and not allow_no_prefix:
        return {
            'is_command': False,
            'prefix': '',
            'command_name': '',
            'command_argument': '',
            'remaining_text': cleaned_text,
        }

    command_source = remaining_text if matched_prefix else cleaned_text.lstrip()
    command_name_text = ''
    command_argument = ''

    if command_name is None:
        command_name_text, command_argument = split_first_token(command_source)
    else:
        compare_source = command_source.lower() if ignore_case else command_source
        command_name_list = [command_name] if isinstance(command_name, str) else list(command_name or [])
        normalized_name_list = []
        for command_item in command_name_list:
            raw_command_name = safe_str(command_item).strip()
            if raw_command_name == '':
                continue
            compare_command_name = raw_command_name.lower() if ignore_case else raw_command_name
            normalized_name_list.append((raw_command_name, compare_command_name))

        for raw_command_name, compare_command_name in sorted(
            normalized_name_list,
            key=lambda item: len(item[0]),
            reverse=True,
        ):
            if len(compare_source) < len(compare_command_name):
                continue
            if compare_source[: len(compare_command_name)] != compare_command_name:
                continue
            command_name_text = raw_command_name
            command_argument = command_source[len(raw_command_name) :].lstrip()
            break

    return {
        'is_command': bool(command_name_text),
        'prefix': matched_prefix,
        'command_name': safe_str(command_name_text).lower(),
        'command_argument': command_argument,
        'remaining_text': command_source,
    }


def parse_at_segments(message_text: str, allow_multi: bool = True) -> Tuple[List[Dict[str, str]], str]:
    """
    解析开头连续出现的 at 段。

    这是用户特别指定的行为：
    - 只从当前字符串起始位置往后解析。
    - 支持多 at，可通过 allow_multi 开关控制。
    - 一旦遇到第一个“不是 at 的内容”，立即停止。
    - 返回值为 (at 列表, 剩余字符串)，两者都可能为空。

    这里默认按 compatible_svn 190+、message_mode 为 olivos_string 的 OP 码处理，
    因此识别的是 [OP:at,id=xxx,name=xxx] 或 [OP:at,id=xxx]。
    """
    remaining_text = safe_str(message_text)
    at_item_list: List[Dict[str, str]] = []

    while True:
        remaining_text = remaining_text.lstrip()
        matched_at = at_segment_pattern.match(remaining_text)
        if not matched_at:
            break

        param_dict = {}
        for param_item in safe_str(matched_at.group('params')).split(','):
            key, separator, value = param_item.partition('=')
            if separator:
                param_dict[key.strip().casefold()] = value.strip()
        at_item_list.append(
            {
                'id': safe_str(param_dict.get('id') or param_dict.get('qq') or '').strip(),
                'name': safe_str(param_dict.get('name')).strip(),
                'raw': matched_at.group(0),
            }
        )
        remaining_text = remaining_text[matched_at.end() :]
        if not allow_multi:
            break

    return at_item_list, remaining_text.lstrip()


def is_force_reply_to_current_bot(at_item_list: List[Dict[str, str]], plugin_event) -> bool:
    """
    判断解析出的 at 列表里是否包含当前 bot 或 all。

    这类判断通常用于“前置 at 时，只允许 at 到当前 bot / all 的消息继续进入命令解析”。
    """
    current_bot_id_set = set(get_current_bot_target_ids(plugin_event))
    current_bot_id_set.add('all')
    return any(
        safe_str(at_item.get('id', '')).strip() in current_bot_id_set
        for at_item in at_item_list
    )


def normalize_id_list(id_iterable: Any) -> List[str]:
    """把用户输入的各种 id 列表统一清洗成去重后的字符串列表。"""
    if isinstance(id_iterable, str):
        raw_item_list = re.split(r'[\s,;，；]+', id_iterable)
    elif isinstance(id_iterable, list):
        raw_item_list = id_iterable
    else:
        raw_item_list = []

    normalized_id_list = []
    for raw_item in raw_item_list:
        normalized_id = re.sub(r'[^0-9]', '', safe_str(raw_item))
        if normalized_id and normalized_id not in normalized_id_list:
            normalized_id_list.append(normalized_id)
    return normalized_id_list


def get_configured_master_list(bot_hash: Any) -> List[str]:
    """获取当前 bot 的本插件配置骰主列表。"""
    bot_config = load_bot_config(bot_hash)
    return normalize_id_list(bot_config.get('configured_master_list', []))


def set_configured_master_list(bot_hash: Any, master_id_list: Iterable[str]) -> bool:
    """保存当前 bot 的本插件配置骰主列表。"""
    bot_config = load_bot_config(bot_hash)
    bot_config['configured_master_list'] = normalize_id_list(list(master_id_list))
    return save_bot_config(bot_hash, bot_config)


def is_sender_configured_master(plugin_event) -> bool:
    """判断发送者是否属于当前 bot 的本插件配置骰主。"""
    sender_id = get_sender_id_from_event(plugin_event)
    config_bot_hash = get_bot_hash_from_event(plugin_event)
    return sender_id in get_configured_master_list(config_bot_hash)


def is_sender_core_master(plugin_event) -> bool:
    """
    判断发送者是否属于 OlivaDiceCore 骰主。

    这里用的是 ordinaryInviteManager.isInMasterList，
    这是模板里最稳妥、最常见的判定方式。
    """
    if not has_oliva_dice_core:
        return False

    try:
        user_hash = OlivaDiceCore.userConfig.getUserHash(
            plugin_event.data.user_id,
            'user',
            plugin_event.platform['platform'],
        )
        return bool(
            OlivaDiceCore.ordinaryInviteManager.isInMasterList(
                plugin_event.bot_info.hash,
                user_hash,
            )
        )
    except Exception:
        return False


def get_master_permission_info(plugin_event) -> Dict[str, Any]:
    """
    获取骰主权限信息。

    这个函数不只判断“是不是骰主”，还会把两类来源拆开返回：
    - OlivaDiceCore 骰主
    - 本插件配置骰主

    这样模板使用者后续扩展权限时，就不会把两套权限来源混在一起。
    """
    configured_master_list = get_configured_master_list(get_bot_hash_from_event(plugin_event))
    sender_is_core_master = is_sender_core_master(plugin_event)
    sender_is_configured_master = is_sender_configured_master(plugin_event)
    return {
        'configured_master_list': configured_master_list,
        'sender_is_core_master': sender_is_core_master,
        'sender_is_configured_master': sender_is_configured_master,
        'sender_is_master': sender_is_core_master or sender_is_configured_master,
    }


def is_group_owner(plugin_event) -> bool:
    """判断发送者是否是群主。"""
    try:
        return safe_str(plugin_event.data.sender.get('role', '')).lower() == 'owner'
    except Exception:
        return False


def is_group_admin(plugin_event) -> bool:
    """判断发送者是否是群主或群管。"""
    try:
        return safe_str(plugin_event.data.sender.get('role', '')).lower() in ['owner', 'admin', 'sub_admin']
    except Exception:
        return False


def check_core_group_enable(plugin_event) -> bool:
    """
    在存在 OlivaDiceCore 时，检查当前上下文是否允许 bot 工作。

    这里采用与你提供的 MusicSearch 思路相同的轻量规则：
    - host 场景检查 hostLocalEnable
    - group 场景检查 groupEnable
    - 没有 OlivaDiceCore 时直接放行
    """
    if not has_oliva_dice_core:
        return True

    try:
        is_group_message = safe_str(plugin_event.plugin_info.get('func_type', '')) == 'group_message'
        if not is_group_message:
            return True

        host_id = getattr(plugin_event.data, 'host_id', None)
        hag_id = get_hag_id_from_event(plugin_event)

        if host_id is not None:
            host_local_enable = OlivaDiceCore.userConfig.getUserConfigByKey(
                userId=host_id,
                userType='host',
                platform=plugin_event.platform['platform'],
                userConfigKey='hostLocalEnable',
                botHash=plugin_event.bot_info.hash,
            )
            if not host_local_enable:
                return False

        if hag_id:
            group_enable = OlivaDiceCore.userConfig.getUserConfigByKey(
                userId=hag_id,
                userType='group',
                platform=plugin_event.platform['platform'],
                userConfigKey='groupEnable',
                botHash=plugin_event.bot_info.hash,
            )
            if not group_enable:
                return False
    except Exception:
        return True

    return True


class TemplateValueDict(dict):
    """安全格式化用字典。缺失字段时原样保留占位符，而不是抛 KeyError。"""

    def __missing__(self, key):
        return '{' + safe_str(key) + '}'


def render_text_template(template_text: str, value_dict: Dict[str, Any]) -> str:
    """用安全字典格式化回复词。"""
    try:
        return safe_str(template_text).format_map(TemplateValueDict(value_dict))
    except Exception:
        return safe_str(template_text)


def build_base_template_value_dict(
    plugin_event,
    command_argument: str = '',
    extra_value_dict: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    构建最常见的回复格式化变量。

    这里把 hag_id 直接放进默认变量里，是为了让模板使用者后续写回复词时
    可以直接引用当前群上下文标识，而不用再手动拼 host_id|group_id。
    """
    config_bot_hash = get_bot_hash_from_event(plugin_event)
    reply_bot_hash = get_bot_hash_from_event(plugin_event, use_linked=True)
    value_dict = {
        'bot_id': get_bot_id_from_event(plugin_event),
        'bot_hash': config_bot_hash,
        'config_bot_hash': config_bot_hash,
        'linked_bot_hash': reply_bot_hash,
        'reply_bot_hash': reply_bot_hash,
        'user_id': get_sender_id_from_event(plugin_event),
        'user_name': get_sender_name_from_event(plugin_event),
        'group_id': get_group_id_from_event(plugin_event),
        'host_id': get_host_id_from_event(plugin_event),
        'hag_id': get_hag_id_from_event(plugin_event),
        'command_argument': safe_str(command_argument),
        'prefix': config.allowed_prefix_list[0],
    }
    if isinstance(extra_value_dict, dict):
        value_dict.update(extra_value_dict)
    return value_dict


def get_bot_display_name(plugin_event) -> str:
    """
    获取用于日志记录的 bot 显示名。

    若当前环境已经接入 OlivaDiceCore 自定义 bot 名字，则优先拿它；
    否则退化为 bot_id，保证日志里至少有一个稳定标识。
    """
    if has_oliva_dice_core:
        try:
            bot_hash = plugin_event.bot_info.hash
            return safe_str(OlivaDiceCore.msgCustom.dictStrCustomDict[bot_hash]['strBotName'])
        except Exception:
            pass
    return get_bot_id_from_event(plugin_event)


def send_message_force(bot_hash: Any, send_type: str, target_id: Any, message_text: str, Proc=None) -> Any:
    """
    主动发送消息封装。

    设计目的与官方模板的 send_message_force 一致：
    - 当前逻辑没有现成 plugin_event 可用时，仍可指定 bot 主动发消息。
    - 典型场景包括定时任务、后台线程、菜单操作或其他非消息事件回调。

    参数说明：
        - bot_hash：传哪个 bot_hash，就严格使用哪个 bot 发消息。
            这里不会再按 link 做反查或自动切换。
    - send_type：通常为 group 或 private。
    - target_id：目标群号或用户号。
    - message_text：要发送的文本内容。
    - Proc：可选；不传则尝试使用 init/init_after 缓存的 Proc。
    """
    Proc = Proc or get_runtime_proc()
    if Proc is None:
        return None

    runtime_bot_hash = safe_str(bot_hash).strip()
    bot_info_dict = getattr(Proc, 'Proc_data', {}).get('bot_info_dict', {})
    if not runtime_bot_hash or runtime_bot_hash not in bot_info_dict:
        return None

    try:
        plugin_event = OlivOS.API.Event(
            OlivOS.contentAPI.fake_sdk_event(
                bot_info=bot_info_dict[runtime_bot_hash],
                fakename=config.plugin_name,
            ),
            Proc.log,
        )
        return plugin_event.send(safe_str(send_type), target_id, safe_str(message_text))
    except Exception:
        return None


def record_reply_to_logger(plugin_event, message_text: str) -> None:
    """
    主动把回复写入 OlivaDiceLogger 的消息钩子。
    也就是说，如果回复调用了这个钩子，bot 的消息就能在日志染色网站上看到
    """
    if not has_oliva_dice_core:
        return

    try:
        msg_hook = OlivaDiceCore.crossHook.dictHookFunc.get('msgHook')
        if not callable(msg_hook):
            return

        msg_hook(
            plugin_event,
            'reply',
            {
                'name': get_bot_display_name(plugin_event),
                'id': get_bot_id_from_event(plugin_event),
            },
            [
                get_host_id_from_event(plugin_event) or None,
                get_group_id_from_event(plugin_event) or None,
                get_sender_id_from_event(plugin_event) or None,
            ],
            safe_str(message_text),
        )
    except Exception:
        pass


def get_cover_cache_dir() -> str:
    """临时封面目录（相对 OlivOS 根目录）。

    适配器读本地图走 contentAPI.resourcePathTransform('images', path)：绝对路径
    原样用，相对路径拼到 <OlivOS>/data/images/ 下。所以直接落在
    data/images/IWannaSearch/covers，交给适配器的也是同一个相对路径。
    """
    base = os.path.join('data', 'images', 'IWannaSearch', 'covers')
    os.makedirs(base, exist_ok=True)
    return base


def get_cover_cache_limit() -> int:
    """封面缓存条数上限（默认 100），配错就按 100 处理。"""
    try:
        return max(1, int(load_global_config().get('cover_cache_max_items', 100)))
    except Exception:
        return 100


def get_cover_cache_entries() -> List[Tuple[float, str]]:
    """列出封面缓存文件，按最后使用时间（mtime）升序，最旧的在前。"""
    folder = get_cover_cache_dir()
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    entries = []
    for name in names:
        if name.endswith('.tmp'):
            continue
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        try:
            entries.append((os.path.getmtime(path), path))
        except OSError:
            continue
    entries.sort()
    return entries


def trim_cover_cache() -> int:
    """超出上限就删最久没被用过的那几张，返回删除数量。"""
    with _cover_cache_lock:
        limit = get_cover_cache_limit()
        entries = get_cover_cache_entries()
        overflow = len(entries) - limit
        if overflow <= 0:
            return 0
        removed = 0
        for _mtime, path in entries[:overflow]:
            try:
                os.remove(path)
                removed += 1
            except OSError:
                continue
        return removed


def prepare_local_image(url: str) -> str:
    """封面先落本地再交给适配器。

    适配器下载远程图只有 5 秒超时，超时会让整条 Markdown 退回纯文本
    （用户看到的就是带 ** 的原文）。这里用 15 秒超时自己下，失败返回空串，
    调用方就不带图发 Markdown。
    """
    source = safe_str(url).strip()
    if not source.startswith(('http://', 'https://')):
        return ''
    digest = hashlib.sha1(source.encode('utf-8')).hexdigest()
    cover_dir = get_cover_cache_dir()
    with _cover_cache_lock:
        for suffix in ('.jpg', '.png'):
            candidate = os.path.join(cover_dir, digest + suffix)
            if os.path.isfile(candidate) and os.path.getsize(candidate) > 0:
                try:
                    # 命中即刷新使用时间，常发的封面不会被新图挤掉。
                    os.utime(candidate, None)
                except OSError:
                    pass
                return 'IWannaSearch/covers/' + digest + suffix
    headers = {
        'User-Agent': 'Mozilla/5.0 (compatible; IWannaSearch)',
        # 截图站不带 Referer 会返回 200 + 0 字节
        'Referer': 'https://fangame-archive.com/',
        'Accept': 'image/*',
    }
    for _attempt in range(2):
        tmp_path = ''
        try:
            request = urllib.request.Request(source, headers=headers)
            with urllib.request.urlopen(request, timeout=15) as response:
                data = response.read(10 * 1024 * 1024 + 1)
            if not data or len(data) > 10 * 1024 * 1024:
                continue
            if data[:8] == b'\x89PNG\r\n\x1a\n':
                suffix = '.png'
            else:
                suffix = '.jpg'
            target_path = os.path.join(cover_dir, digest + suffix)
            tmp_path = f'{target_path}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp'
            with open(tmp_path, 'wb') as handle:
                handle.write(data)
                handle.flush()
            with _cover_cache_lock:
                os.replace(tmp_path, target_path)
                tmp_path = ''
                trim_cover_cache()
            return 'IWannaSearch/covers/' + digest + suffix
        except Exception:
            continue
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
    return ''


def release_local_image(resource: str) -> None:
    """封面改为缓存复用，发送后不再删除；保留空实现兼容旧调用点。

    清理交给 trim_cover_cache（上限 cover_cache_max_items），这里删文件会让缓存永远命中不了。
    """
    return None


def reply_message(
    plugin_event,
    message_text: str,
    record_by_logger: bool = True,
    at_sender: bool = False,
    quote_reply: bool = True,
    try_markdown: bool = True,
) -> Any:
    """
    统一回复封装。

    参数说明：
    - record_by_logger=True：主动调用 Logger 钩子，便于被日志系统记录。
    - record_by_logger=False：不主动调用 Logger 钩子，只发送消息。
    - at_sender=True：在消息前追加一个 at 当前用户的 OP 码。
    - quote_reply=False：发送消息但不引用触发消息，适合后台下载状态提示。
    - try_markdown=False：调用方已尝试过 Markdown 发送时直接走纯文本通道，避免重复尝试。
    """
    final_message = safe_str(message_text)
    if at_sender:
        sender_id = get_sender_id_from_event(plugin_event)
        if sender_id:
            final_message = f'[OP:at,id={sender_id}] {final_message}'

    if record_by_logger:
        record_reply_to_logger(plugin_event, final_message)

    # QQ 官方机器人优先走 Markdown；不支持或发送失败时回退到原来的纯文本。
    if try_markdown:
        try:
            if markdown.reply_markdown(plugin_event, final_message):
                return None
        except Exception as error_markdown:
            try:
                error_log(get_runtime_proc(), f'[Markdown] 发送异常 {type(error_markdown).__name__}: {error_markdown}')
            except Exception:
                pass

    try:
        # 纯文本通道：先把 Markdown / LaTeX 标记洗干净再发，避免露出 ** 和 \textcolor
        plain_message = strip_markup(final_message)
        outgoing_message = add_reply_quote(plugin_event, plain_message) if quote_reply else plain_message
        # 回调事件没有 reply 通道；必须走 send_message 并带 event_id 才是被动回复
        func_type = safe_str((getattr(plugin_event, 'plugin_info', {}) or {}).get('func_type', ''))
        if func_type == 'button_click':
            chat_type, chat_id = markdown.get_chat_context(plugin_event)
            sender = getattr(getattr(plugin_event, 'indeAPI', None), 'send_message', None)
            extend = getattr(getattr(plugin_event, 'data', None), 'extend', None)
            event_id = safe_str(extend.get('event_id')) if isinstance(extend, dict) else ''
            card_id = safe_str(getattr(getattr(plugin_event, 'data', None), 'message_id', '')).strip()
            if not (chat_type and chat_id and callable(sender)):
                return None
            # 回调回复：先试卡片 msg_id（最稳），再试 event_id，最后退回主动发送。
            last_result = None
            for extra in (
                {'msg_id': card_id} if card_id and card_id != '-1' else None,
                {'event_id': event_id} if event_id else None,
                {},
            ):
                if extra is None:
                    continue
                try:
                    result = sender(
                        chat_type=chat_type, chat_id=chat_id, message=plain_message, **(extra or {})
                    )
                except Exception as send_error:
                    error_log(
                        get_runtime_proc(),
                        f'[回调] send_message 失败（{extra or "主动"}）：{type(send_error).__name__}: {send_error}',
                    )
                    continue
                last_result = result
                if isinstance(result, dict) and result.get('active', False):
                    return result
                error_log(get_runtime_proc(), f'[回调] send_message 未激活（{extra or "主动"}）：{result}')
            return last_result
        return plugin_event.reply(outgoing_message)
    except Exception:
        return None


def build_reply_quote_segment(plugin_event) -> str:
    """群聊回复时引用触发命令的原消息。"""
    if not get_group_id_from_event(plugin_event):
        return ''
    try:
        message_id = safe_str(getattr(plugin_event.data, 'message_id', '')).strip()
    except Exception:
        return ''
    if not message_id or message_id == '-1':
        return ''
    return f'[OP:reply,id={op_escape(message_id)}]'


LATEX_MARK_PATTERN = re.compile(r'\$\s*\\textcolor\{#[0-9A-Fa-f]{6}\}\{((?:[^{}]|\\.)*)\}\s*\$')


MARKUP_AT_PATTERN = re.compile(r'<qqbot-at-user id="[^"]*"\s*/>')


def strip_markup(text: str) -> str:
    """纯文本通道（民间机器人、Markdown 不支持时）清洗：不留任何 md / LaTeX 符号。"""
    out = safe_str(text)
    # 1) 拆掉 LaTeX 颜色标记：$\textcolor{#RRGGBB}{正文}$ → 正文
    while True:
        start = out.find('$' + chr(92) + 'textcolor{')
        if start < 0:
            break
        depth, cursor = 0, start + 1
        end = -1
        while cursor < len(out):
            char = out[cursor]
            if char == chr(123):
                depth += 1
            elif char == chr(125):
                depth -= 1
            elif char == chr(36) and depth == 0:
                end = cursor
                break
            cursor += 1
        if end < 0:
            break
        segment = out[start + 1:end]
        body_split = segment.find(chr(125) + chr(123))
        body = segment[body_split + 2:] if body_split >= 0 else segment
        if body.endswith(chr(125)):
            body = body[:-1]
        body = body.replace('\\' + ' ', ' ')
        for mark in ('{', '}', chr(36), '_', '#', '%', '&', '^'):
            body = body.replace('\\' + mark, mark)
        body = body.replace('\\\\', '\\')
        out = out[:start] + body + out[end + 1:]
    # 2) 去掉 Markdown 记号
    out = MARKUP_AT_PATTERN.sub('', out)
    for mark in ('**', '__', '~~', '`'):
        out = out.replace(mark, '')
    return out


def add_reply_quote(plugin_event, message_text: str) -> str:
    source = safe_str(message_text)
    if reply_segment_pattern.match(source.lstrip()):
        return source
    # QQ 官方机器人的图文混排消息：带 reply 段时适配器会整条拒绝走 Markdown
    # （日志「带引用的图文消息不走 Markdown」），所以自己拼成 Markdown 引用行。
    if '[OP:image' in source and load_global_config().get('markdown_enable_switch', True):
        if markdown.get_chat_context(plugin_event)[0] == 'qq_group':
            header = markdown.build_header(plugin_event)
            return f'{header}\n\n{source}' if header else source
    return f'{build_reply_quote_segment(plugin_event)}{source}'
