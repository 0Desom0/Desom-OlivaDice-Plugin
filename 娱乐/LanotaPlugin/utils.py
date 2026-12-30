# -*- encoding: utf-8 -*-
"""OlivOS 通用工具与安全封装。"""

import copy
import functools
import hashlib
import html
import json
import os
import re
import shutil
import tempfile
import threading
import traceback
import uuid
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from . import config

runtime_proc = None
initialized = False
# 保留旧导出符号 file_lock 以兼容外部调用，内部优先使用按路径细粒度锁。
file_lock = threading.RLock()
_path_locks_guard = threading.Lock()
_path_locks: dict[str, threading.RLock] = {}
_json_cache_lock = threading.RLock()
_json_cache: dict[str, tuple[tuple[int, int], Any]] = {}
_config_cache: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_JSON_CACHE_MAX_ENTRIES = 128
_JSON_CACHE_INLINE_PARSE_LIMIT = 131072
_BINARY_SEED_EXTENSIONS = frozenset({
    '.ttf', '.otf', '.ttc', '.png', '.webp', '.jpg', '.jpeg', '.gif', '.ico',
})
reply_segment_pattern = re.compile(r'^\[(?:OP|CQ):reply(?:,[^\]]*)?\]', re.IGNORECASE)
at_segment_pattern = re.compile(r'^\[(?P<mode>OP|CQ):at,(?P<params>[^\]]*)\]', re.IGNORECASE)

has_oliva_dice_core = False
try:
    import OlivaDiceCore

    has_oliva_dice_core = True
except Exception:
    has_oliva_dice_core = False


def safe_str(value: Any) -> str:
    try:
        return str(value)
    except Exception:
        return ''


def set_runtime_proc(Proc) -> None:
    global runtime_proc
    if Proc is not None:
        runtime_proc = Proc


def log_message(Proc, level: int, level_name: str, text: str) -> None:
    message_text = f'[{config.plugin_name}][{level_name}] {safe_str(text)}'
    if Proc is not None and hasattr(Proc, 'log'):
        try:
            Proc.log(level, message_text, [])
            return
        except Exception:
            pass
    print(message_text)


def info_log(Proc, text: str) -> None:
    log_message(Proc, 2, 'INFO', text)


def error_log(Proc, text: str) -> None:
    log_message(Proc, 4, 'ERROR', text)


def debug_log(Proc, text: str) -> None:
    if load_global_config().get('global_debug_mode_switch', False):
        log_message(Proc, 0, 'DEBUG', text)


def log_exception(action_name: str):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            Proc = kwargs.get('Proc')
            if Proc is None and len(args) >= 2:
                Proc = args[1]
            try:
                return func(*args, **kwargs)
            except Exception as exception_object:
                error_log(
                    Proc,
                    f'{action_name} 执行失败：{type(exception_object).__name__}: '
                    f'{safe_str(exception_object)}\n{traceback.format_exc()}',
                )
                return None

        return wrapper

    return decorator


def ensure_folder(path: str | Path) -> str:
    os.makedirs(path, exist_ok=True)
    return str(path)


def _normalize_path_key(file_path: str | Path) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(file_path)))


def _get_path_lock(file_path: str | Path) -> threading.RLock:
    """按规范化路径返回可重入锁，避免无关文件互相阻塞。"""
    key = _normalize_path_key(file_path)
    with _path_locks_guard:
        lock = _path_locks.get(key)
        if lock is None:
            lock = threading.RLock()
            _path_locks[key] = lock
        return lock


def get_file_stamp(file_path: str | Path) -> tuple[int, int] | None:
    """返回文件的 (st_mtime_ns, st_size) 指纹；文件不存在时返回 None。"""
    try:
        st = os.stat(file_path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def invalidate_json_cache(file_path: str | Path | None = None) -> None:
    """清理指定文件或全部 JSON 内存缓存。"""
    with _json_cache_lock:
        if file_path is None:
            _json_cache.clear()
            _config_cache.clear()
            return
        norm_key = _normalize_path_key(file_path)
        _json_cache.pop(norm_key, None)
        _config_cache.pop(norm_key, None)


def _store_json_cache(norm_key: str, stamp: tuple[int, int], data: Any) -> None:
    with _json_cache_lock:
        if norm_key not in _json_cache and len(_json_cache) >= _JSON_CACHE_MAX_ENTRIES:
            oldest_key = next(iter(_json_cache))
            _json_cache.pop(oldest_key, None)
            _config_cache.pop(oldest_key, None)
        _json_cache[norm_key] = (stamp, data)


def _clone_flat_config(data: dict[str, Any]) -> dict[str, Any]:
    return {
        key: list(value) if isinstance(value, list) else (dict(value) if isinstance(value, dict) else value)
        for key, value in data.items()
    }


def read_json_file(file_path: str | Path, default_value: Any, *, copy_data: bool = True) -> Any:
    try:
        target_path = os.fspath(file_path)
        norm_key = _normalize_path_key(target_path)
        stamp = get_file_stamp(target_path)
        if stamp is None:
            invalidate_json_cache(target_path)
            return copy.deepcopy(default_value)
        with _json_cache_lock:
            cached = _json_cache.get(norm_key)
            if cached is not None and cached[0] == stamp:
                return copy.deepcopy(cached[1]) if copy_data else cached[1]
        with _get_path_lock(target_path):
            stamp = get_file_stamp(target_path)
            if stamp is None:
                invalidate_json_cache(target_path)
                return copy.deepcopy(default_value)
            with _json_cache_lock:
                cached = _json_cache.get(norm_key)
                if cached is not None and cached[0] == stamp:
                    return copy.deepcopy(cached[1]) if copy_data else cached[1]
            with open(target_path, 'r', encoding='utf-8') as file_object:
                parsed = json.load(file_object)
            _store_json_cache(norm_key, stamp, parsed)
            return copy.deepcopy(parsed) if copy_data else parsed
    except Exception:
        return copy.deepcopy(default_value)


def read_json_file_cached(file_path: str | Path, default_value: Any) -> Any:
    """内部只读接口：直接返回受 (mtime_ns, size) 校验的缓存视图，避免无谓深拷贝。"""
    return read_json_file(file_path, default_value, copy_data=False)


def save_json_file(file_path: str | Path, data: Any) -> bool:
    target_path = os.fspath(file_path)
    norm_key = _normalize_path_key(target_path)
    temp_path = ''
    try:
        serialized = json.dumps(data, ensure_ascii=False, indent=2)
        with _get_path_lock(target_path):
            ensure_folder(Path(target_path).parent)
            temp_path = (
                f'{target_path}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp'
            )
            with open(temp_path, 'w', encoding='utf-8') as file_object:
                file_object.write(serialized)
            os.replace(temp_path, target_path)
            temp_path = ''
            stamp = get_file_stamp(target_path)
            with _json_cache_lock:
                _config_cache.pop(norm_key, None)
                if stamp is not None and len(serialized) <= _JSON_CACHE_INLINE_PARSE_LIMIT:
                    # 直接用刚序列化的文本反序列化为独立缓存副本，隔离调用方后续原地修改。
                    _store_json_cache(norm_key, stamp, json.loads(serialized))
                else:
                    _json_cache.pop(norm_key, None)
        return True
    except Exception:
        invalidate_json_cache(target_path)
        return False
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


def merge_dict_with_default(source: Any, default: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(default)
    if isinstance(source, dict):
        merged.update(source)
    return merged


def get_plugin_data_dir() -> str:
    return ensure_folder(config.plugin_data_dir)


def get_global_config_path() -> str:
    return os.path.join(get_plugin_data_dir(), config.global_config_file_name)


def get_linked_bot_hash(bot_hash: Any) -> str:
    """按照 OlivaDiceCore 群链规则获取 linked bot hash。"""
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
    """获取原始 bot hash，用于 bot_config。"""
    return safe_str(bot_hash).strip() or 'default'


def get_bot_hash_from_event(plugin_event, use_linked: bool = False) -> str:
    try:
        raw_bot_hash = safe_str(plugin_event.bot_info.hash).strip() or 'default'
        if use_linked:
            return get_linked_bot_hash(raw_bot_hash)
        return get_config_bot_hash(raw_bot_hash)
    except Exception:
        return 'default'


def get_bot_root_dir() -> str:
    """所有 bot 独立数据统一放在 plugin/data/LanotaPlugin/bot/ 下。"""
    return ensure_folder(os.path.join(config.plugin_data_dir, 'bot'))


def get_bot_config_dir(bot_hash: Any) -> str:
    return ensure_folder(os.path.join(get_bot_root_dir(), get_config_bot_hash(bot_hash)))


def get_bot_config_path(bot_hash: Any) -> str:
    return os.path.join(get_bot_config_dir(bot_hash), config.bot_config_file_name)


def load_global_config() -> dict[str, Any]:
    file_path = get_global_config_path()
    norm_key = _normalize_path_key(file_path)
    stamp = get_file_stamp(file_path)
    if stamp is not None:
        with _json_cache_lock:
            cached = _config_cache.get(norm_key)
            if cached is not None and cached[0] == stamp:
                return _clone_flat_config(cached[1])
    file_exists = stamp is not None
    file_data = read_json_file(file_path, config.default_global_config, copy_data=False)
    data = merge_dict_with_default(file_data, config.default_global_config)
    data['configured_master_list'] = normalize_id_list(data.get('configured_master_list', []))
    if not file_exists or data != file_data:
        save_json_file(file_path, data)
        stamp = get_file_stamp(file_path)
    if stamp is not None:
        with _json_cache_lock:
            _config_cache[norm_key] = (stamp, _clone_flat_config(data))
    return data


def save_global_config(global_config: dict[str, Any]) -> bool:
    data = merge_dict_with_default(global_config, config.default_global_config)
    data['configured_master_list'] = normalize_id_list(data.get('configured_master_list', []))
    return save_json_file(get_global_config_path(), data)


def migrate_configured_master_list_to_global(master_list: Any) -> None:
    legacy_master_list = normalize_id_list(master_list)
    if not legacy_master_list:
        return
    global_config = load_global_config()
    configured_master_list = normalize_id_list(global_config.get('configured_master_list', []))
    changed = False
    for master_id in legacy_master_list:
        if master_id not in configured_master_list:
            configured_master_list.append(master_id)
            changed = True
    if changed:
        global_config['configured_master_list'] = configured_master_list
        save_global_config(global_config)


def load_bot_config(bot_hash: Any) -> dict[str, Any]:
    file_path = get_bot_config_path(bot_hash)
    norm_key = _normalize_path_key(file_path)
    stamp = get_file_stamp(file_path)
    if stamp is not None:
        with _json_cache_lock:
            cached = _config_cache.get(norm_key)
            if cached is not None and cached[0] == stamp:
                return _clone_flat_config(cached[1])
    file_exists = stamp is not None
    file_data = read_json_file(file_path, config.default_bot_config, copy_data=False)
    migrated = False
    if isinstance(file_data, dict) and 'configured_master_list' in file_data:
        migrate_configured_master_list_to_global(file_data.get('configured_master_list', []))
        file_data = dict(file_data)
        file_data.pop('configured_master_list', None)
        migrated = True
    data = merge_dict_with_default(file_data, config.default_bot_config)
    data['disabled_group_list'] = normalize_group_id_list(data.get('disabled_group_list', []))
    if not file_exists or migrated or data != file_data:
        save_json_file(file_path, data)
        stamp = get_file_stamp(file_path)
    if stamp is not None:
        with _json_cache_lock:
            _config_cache[norm_key] = (stamp, _clone_flat_config(data))
    return data


def save_bot_config(bot_hash: Any, bot_config: dict[str, Any]) -> bool:
    data = merge_dict_with_default(bot_config, config.default_bot_config)
    if 'configured_master_list' in data:
        migrate_configured_master_list_to_global(data.get('configured_master_list', []))
        data.pop('configured_master_list', None)
    data['disabled_group_list'] = normalize_group_id_list(data.get('disabled_group_list', []))
    return save_json_file(get_bot_config_path(bot_hash), data)


def get_runtime_bot_dir(bot_hash: Any) -> str:
    """获取 linked 运行期目录，用于个人数据等 storage 内容。"""
    return ensure_folder(os.path.join(get_bot_root_dir(), get_linked_bot_hash(bot_hash)))


def get_storage_dir(bot_hash: Any = None) -> str:
    return ensure_folder(os.path.join(get_runtime_bot_dir(bot_hash or 'default'), 'storage'))


def get_user_data_path(bot_hash: Any = None) -> str:
    return os.path.join(get_storage_dir(bot_hash), config.user_data_file_name)


def ensure_user_data_file(bot_hash: Any = None) -> str:
    """确保 bot 个人数据文件存在于 bot/<hash>/storage/ 下。"""
    user_data_path = get_user_data_path(bot_hash)
    if os.path.exists(user_data_path):
        return user_data_path
    with _get_path_lock(user_data_path):
        if not os.path.exists(user_data_path):
            save_json_file(user_data_path, {})
    return user_data_path


def get_user_data_lock(bot_hash: Any = None) -> threading.RLock:
    """按 linked bot 的 UserData.json 路径返回可重入 RMW 锁。"""
    return _get_path_lock(get_user_data_path(bot_hash))


def update_user_data(bot_hash: Any, mutator, *, loader=None, saver=None) -> tuple[bool, Any]:
    """在按 bot 隔离的锁内原子完成 UserData.json 的读-改-写。

    mutator(user_data) 可返回 (should_save: bool, result) 以按需跳过写盘，
    或直接返回结果值（默认写盘）。
    """
    with get_user_data_lock(bot_hash):
        if loader is None:
            user_data_path = ensure_user_data_file(bot_hash)
            raw_data = read_json_file(user_data_path, {}, copy_data=True)
        else:
            raw_data = loader(bot_hash)
        user_data = raw_data if isinstance(raw_data, dict) else {}
        outcome = mutator(user_data)
        should_save = True
        result = outcome
        if isinstance(outcome, tuple) and len(outcome) == 2 and isinstance(outcome[0], bool):
            should_save, result = outcome
        if not should_save:
            return True, result
        if saver is None:
            user_data_path = ensure_user_data_file(bot_hash)
            saved = save_json_file(user_data_path, user_data)
        else:
            saved = bool(saver(user_data, bot_hash))
        return saved, result


def get_song_data_dir() -> str:
    return ensure_folder(os.path.join(config.plugin_data_dir, 'SongList'))


def get_song_list_path() -> str:
    return os.path.join(get_song_data_dir(), config.song_list_file_name)


def get_song_alias_path() -> str:
    return os.path.join(get_song_data_dir(), config.song_alias_file_name)


def get_song_table_path() -> str:
    return os.path.join(get_song_data_dir(), config.song_table_file_name)


def get_cover_art_dir() -> str:
    """获取运行期曲绘缓存目录。"""
    return ensure_folder(os.path.join(config.plugin_data_dir, config.cover_art_folder_name))


def get_cover_index_path() -> str:
    """获取曲绘缓存索引文件。"""
    return os.path.join(get_cover_art_dir(), config.cover_index_file_name)


def get_adjusted_cover_art_dir() -> str:
    """获取纵向校正后的曲绘缓存目录。"""
    return ensure_folder(os.path.join(get_cover_art_dir(), config.adjusted_cover_art_folder_name))


def get_b30_cover_thumb_dir() -> str:
    """获取 B30 专用的 332x332 WebP 缩略图缓存目录。"""
    return ensure_folder(os.path.join(get_cover_art_dir(), 'Thumb332'))


def get_seed_cover_art_dir() -> str:
    """获取随插件源码/安装包发布的预置曲绘目录。"""
    return str(config.asset_data_dir / config.cover_art_folder_name)


def get_seed_cover_index_path() -> str:
    return os.path.join(get_seed_cover_art_dir(), config.cover_index_file_name)


def get_excel_table_dir() -> str:
    return ensure_folder(os.path.join(config.plugin_data_dir, config.excel_table_folder_name))


def get_seed_excel_table_dir() -> Path:
    return config.asset_data_dir / config.excel_table_folder_name


def get_excel_table_file_list() -> list[str]:
    """列出运行期 excel_table 内的普通文件，忽略 Excel 临时锁文件。"""
    table_dir = Path(get_excel_table_dir())
    result = []
    try:
        for item in table_dir.iterdir():
            if item.is_file() and not item.name.startswith('~$'):
                result.append(str(item))
    except Exception:
        return []
    return sorted(result)


def copy_seed_excel_table_if_empty() -> None:
    """首次运行时把随插件携带的 Excel 定数表复制到运行期目录。"""
    try:
        target_dir = Path(get_excel_table_dir())
        if get_excel_table_file_list():
            return
        seed_dir = get_seed_excel_table_dir()
        if not seed_dir.exists():
            return
        seed_files = [
            item
            for item in sorted(seed_dir.iterdir())
            if item.is_file()
            and not item.name.startswith('~$')
            and item.suffix.lower() in config.excel_table_extension_list
        ]
        if seed_files:
            shutil.copy2(seed_files[0], target_dir / seed_files[0].name)
    except Exception:
        return


def get_generate_image_dir() -> str:
    return ensure_folder(os.path.join(config.plugin_data_dir, 'generate_image'))


def get_font_path() -> str:
    return os.path.join(config.plugin_data_dir, config.font_file_name)


def get_portal_font_path(file_name: str) -> str:
    return os.path.join(config.plugin_data_dir, file_name)


def get_b30_asset_dir() -> str:
    return ensure_folder(os.path.join(config.plugin_data_dir, 'B30Assets'))


def sync_b30_assets() -> None:
    """把 B30 图片资源同步到 OlivOS 运行期数据目录；尺寸与时间戳一致时跳过复制。"""
    try:
        source_dir = config.asset_data_dir / 'B30Assets'
        if not source_dir.is_dir():
            return
        target_dir = Path(get_b30_asset_dir())
        for source_path in source_dir.iterdir():
            if not source_path.is_file():
                continue
            target_path = target_dir / source_path.name
            try:
                src_stat = source_path.stat()
                if target_path.is_file():
                    dst_stat = target_path.stat()
                    if dst_stat.st_size == src_stat.st_size and dst_stat.st_mtime_ns == src_stat.st_mtime_ns:
                        continue
            except OSError:
                pass
            shutil.copy2(source_path, target_path)
    except Exception as exception_object:
        error_log(None, f'B30 资源同步失败：{type(exception_object).__name__}: {exception_object}')


def _is_binary_seed_path(seed_path: Path, target_path: str | Path) -> bool:
    return (
        Path(target_path).suffix.lower() in _BINARY_SEED_EXTENSIONS
        or seed_path.suffix.lower() in _BINARY_SEED_EXTENSIONS
    )


def copy_binary_seed_file(seed_path: Path, target_path: str | Path, min_bytes: int = 1024) -> bool:
    """复制字体/图片等二进制种子文件并校验大小；绝不回退写入 `{}` 破坏二进制文件。"""
    target_str = os.fspath(target_path)
    temp_path = ''
    try:
        with _get_path_lock(target_str):
            if os.path.isfile(target_str) and os.path.getsize(target_str) > min_bytes:
                return True
            if not seed_path.is_file():
                return False
            if seed_path.stat().st_size <= min_bytes:
                return False
            ensure_folder(Path(target_str).parent)
            temp_path = (
                f'{target_str}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp'
            )
            shutil.copy2(seed_path, temp_path)
            if os.path.getsize(temp_path) <= min_bytes:
                return False
            os.replace(temp_path, target_str)
            temp_path = ''
            return True
    except Exception as exception_object:
        debug_log(
            None,
            f'二进制种子文件复制失败：{seed_path} -> {target_str}：'
            f'{type(exception_object).__name__}: {exception_object}',
        )
        return False
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


def copy_seed_file(seed_path: Path, target_path: str, default_value: Any) -> None:
    if _is_binary_seed_path(seed_path, target_path):
        copy_binary_seed_file(seed_path, target_path)
        return
    try:
        if os.path.exists(target_path):
            return
        ensure_folder(Path(target_path).parent)
        if seed_path.exists():
            shutil.copy2(seed_path, target_path)
            invalidate_json_cache(target_path)
        else:
            save_json_file(target_path, default_value)
    except Exception:
        save_json_file(target_path, default_value)


def ensure_runtime_bot_config_files(Proc=None) -> None:
    """初始化时为当前进程已知 bot 预生成 bot_config。"""
    try:
        bot_info_dict = getattr(Proc, 'Proc_data', {}).get('bot_info_dict', {}) if Proc is not None else {}
        for bot_hash in bot_info_dict.keys():
            load_bot_config(bot_hash)
    except Exception:
        pass


def initialize_plugin(Proc=None) -> None:
    """初始化数据目录并复制种子数据。"""
    global initialized
    try:
        ensure_folder(config.plugin_data_dir)
        ensure_folder(get_bot_root_dir())
        ensure_folder(get_storage_dir())
        ensure_folder(get_song_data_dir())
        ensure_folder(get_cover_art_dir())
        ensure_folder(get_adjusted_cover_art_dir())
        ensure_folder(get_excel_table_dir())
        ensure_folder(get_generate_image_dir())
        # load_global_config 在文件缺失或结构需补全时才落盘，避免每次 init 无条件重写。
        load_global_config()
        ensure_runtime_bot_config_files(Proc)

        copy_seed_file(config.asset_data_dir / 'SongList' / config.song_list_file_name, get_song_list_path(), [])
        copy_seed_file(config.asset_data_dir / 'SongList' / config.song_alias_file_name, get_song_alias_path(), {})
        copy_seed_file(config.asset_data_dir / 'SongList' / config.song_table_file_name, get_song_table_path(), {})
        copy_seed_excel_table_if_empty()
        copy_binary_seed_file(config.asset_data_dir / config.font_file_name, get_font_path())
        for portal_font_file_name in config.portal_font_file_name_list:
            copy_binary_seed_file(
                config.asset_data_dir / portal_font_file_name,
                get_portal_font_path(portal_font_file_name),
            )
        sync_b30_assets()
        if not os.path.exists(get_user_data_path()):
            save_json_file(get_user_data_path(), {})
        if not initialized:
            info_log(Proc, 'LanotaPlugin 数据目录初始化完成。')
        initialized = True
    except Exception as exception_object:
        error_log(Proc, f'初始化失败：{type(exception_object).__name__}: {exception_object}')


def get_message_text_from_event(plugin_event) -> str:
    try:
        return safe_str(plugin_event.data.message)
    except Exception:
        return ''


def get_sender_id_from_event(plugin_event) -> str:
    try:
        return safe_str(plugin_event.data.user_id)
    except Exception:
        return ''


def get_user_hash_from_event(plugin_event) -> str:
    """优先使用 OlivaDiceCore 用户哈希；无 Core 时返回跨平台兼容哈希。"""
    user_id = get_sender_id_from_event(plugin_event)
    try:
        platform_data = getattr(plugin_event, 'platform', {})
        platform = safe_str(platform_data.get('platform', '')) if isinstance(platform_data, dict) else ''
    except Exception:
        platform = ''
    platform = platform.strip() or 'unknown'
    if has_oliva_dice_core:
        try:
            user_hash = safe_str(
                OlivaDiceCore.userConfig.getUserHash(
                    user_id,
                    'user',
                    platform,
                )
            ).strip()
            if user_hash:
                return user_hash
        except Exception:
            pass
    return hashlib.sha256(f'{platform}:{user_id}'.encode('utf-8')).hexdigest()


def get_sender_name_from_event(plugin_event) -> str:
    try:
        sender = getattr(plugin_event.data, 'sender', {})
        if isinstance(sender, dict):
            return safe_str(sender.get('name') or sender.get('nickname') or '')
    except Exception:
        pass
    return ''


def get_group_id_from_event(plugin_event) -> str:
    try:
        return safe_str(getattr(plugin_event.data, 'group_id', '') or '')
    except Exception:
        return ''


def get_platform_from_event(plugin_event) -> str:
    try:
        return safe_str(plugin_event.platform.get('platform', 'unknown'))
    except Exception:
        return 'unknown'


def get_self_id_from_event(plugin_event) -> str:
    target_id_list = get_current_bot_target_ids(plugin_event)
    return target_id_list[0] if target_id_list else ''


def get_current_bot_target_ids(plugin_event) -> list[str]:
    """获取消息中可用于指名当前机器人的全部账号 ID。"""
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


def strip_reply_segment(message_text: str) -> str:
    remaining = safe_str(message_text)
    while True:
        remaining = remaining.lstrip()
        match = reply_segment_pattern.match(remaining)
        if not match:
            return remaining
        remaining = remaining[match.end():]


def parse_message_segment_params(param_text: str) -> dict[str, str]:
    param_dict = {}
    for param_item in safe_str(param_text).split(','):
        key, separator, value = param_item.partition('=')
        if separator:
            param_dict[key.strip().casefold()] = value.strip()
    return param_dict


def parse_at_segments(message_text: str):
    remaining = safe_str(message_text)
    at_list = []
    while True:
        remaining = remaining.lstrip()
        match = at_segment_pattern.match(remaining)
        if not match:
            break
        param_dict = parse_message_segment_params(match.group('params'))
        target_id = param_dict.get('id') or param_dict.get('qq') or ''
        at_list.append({'id': safe_str(target_id).strip(), 'raw': match.group(0)})
        remaining = remaining[match.end():]
    return at_list, remaining.lstrip()


def is_force_reply_to_current_bot(at_list: list[dict[str, str]], plugin_event) -> bool:
    current_bot_id_set = set(get_current_bot_target_ids(plugin_event))
    current_bot_id_set.add('all')
    return any(safe_str(item.get('id')).strip() in current_bot_id_set for item in at_list)


def parse_prefix(message_text: str, prefix_list: list[str] | None = None):
    source = safe_str(message_text)
    real_prefix_list = config.allowed_prefix_list if prefix_list is None else prefix_list
    for prefix in real_prefix_list:
        if source.startswith(prefix):
            return prefix, source[len(prefix):].lstrip()
    return '', source


def split_first_token(message_text: str) -> tuple[str, str]:
    source = safe_str(message_text).strip()
    if not source:
        return '', ''
    parts = source.split(None, 1)
    return parts[0], parts[1] if len(parts) > 1 else ''


def parse_command(
    message_text: str,
    prefix_list: list[str] | None = None,
    allow_no_prefix: bool = False,
    command_name: Any = None,
    ignore_case: bool = True,
) -> dict[str, Any]:
    """模板式命令解析。

    传入 command_name 时按长度从长到短贪婪匹配，不要求命令名后存在空格。
    """
    cleaned_text = strip_reply_segment(message_text)
    matched_prefix = ''
    remaining_text = cleaned_text
    if prefix_list is not None and prefix_list:
        matched_prefix, remaining_text = parse_prefix(cleaned_text, prefix_list)
    if prefix_list is not None and not matched_prefix and not allow_no_prefix:
        return {
            'is_command': False,
            'prefix': '',
            'command_name': '',
            'command_argument': '',
            'remaining_text': cleaned_text,
        }

    command_source = remaining_text if matched_prefix else cleaned_text.lstrip()
    command_text = ''
    command_argument = ''

    if command_name is None:
        command_text, command_argument = split_first_token(command_source)
    else:
        command_name_list = [command_name] if isinstance(command_name, str) else list(command_name or [])
        normalized_list = []
        for item in command_name_list:
            raw_name = safe_str(item).strip()
            if not raw_name:
                continue
            normalized_list.append((raw_name, raw_name.lower() if ignore_case else raw_name))

        compare_source = command_source.lower() if ignore_case else command_source
        for raw_name, compare_name in sorted(normalized_list, key=lambda item: len(item[0]), reverse=True):
            if compare_source.startswith(compare_name):
                command_text = raw_name
                command_argument = command_source[len(raw_name):].lstrip()
                break

    return {
        'is_command': bool(command_text),
        'prefix': matched_prefix,
        'command_name': safe_str(command_text).lower() if ignore_case else safe_str(command_text),
        'command_argument': command_argument,
        'remaining_text': command_source,
    }


def normalize_id_list(value: Any) -> list[str]:
    if isinstance(value, str):
        raw_list = re.split(r'[\s,;，；]+', value)
    elif isinstance(value, list):
        raw_list = value
    else:
        raw_list = []
    result = []
    for item in raw_list:
        normalized = re.sub(r'[^0-9]', '', safe_str(item))
        if normalized and normalized not in result:
            result.append(normalized)
    return result


def normalize_group_id_list(value: Any) -> list[str]:
    """规范化跨平台群 ID，并保留 qqguildv2 等平台的非数字字符。"""
    if isinstance(value, str):
        raw_list = re.split(r'[\s,;，；]+', value)
    elif isinstance(value, (list, tuple, set)):
        raw_list = value
    else:
        raw_list = []
    result = []
    for item in raw_list:
        normalized = safe_str(item).strip()
        if re.fullmatch(r'[0-9a-fA-F]{32}', normalized):
            normalized = normalized.lower()
        if normalized and normalized not in result:
            result.append(normalized)
    return result


def get_configured_master_list(bot_hash: Any = None) -> list[str]:
    return normalize_id_list(load_global_config().get('configured_master_list', []))


def set_configured_master_list(bot_hash: Any, master_list: list[str]) -> bool:
    global_config = load_global_config()
    global_config['configured_master_list'] = normalize_id_list(master_list)
    return save_global_config(global_config)


def sender_is_core_master(plugin_event) -> bool:
    if not has_oliva_dice_core:
        return False
    try:
        user_hash = OlivaDiceCore.userConfig.getUserHash(
            plugin_event.data.user_id,
            'user',
            plugin_event.platform['platform'],
        )
        return bool(OlivaDiceCore.ordinaryInviteManager.isInMasterList(plugin_event.bot_info.hash, user_hash))
    except Exception:
        return False


def sender_has_master_permission(plugin_event) -> bool:
    sender_id = get_sender_id_from_event(plugin_event)
    return sender_is_core_master(plugin_event) or sender_id in get_configured_master_list()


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


def sender_has_group_management_permission(plugin_event) -> bool:
    """群级管理权限：插件管理员、骰主、群主或群管。"""
    return sender_has_master_permission(plugin_event) or is_group_admin(plugin_event)


def get_disabled_group_list(bot_hash: Any) -> list[str]:
    """获取当前原始 bot 的群禁用列表。"""
    return normalize_group_id_list(load_bot_config(bot_hash).get('disabled_group_list', []))


def set_disabled_group_list(bot_hash: Any, group_id_list: list[str]) -> bool:
    """保存当前原始 bot 的群禁用列表。"""
    bot_config = load_bot_config(bot_hash)
    bot_config['disabled_group_list'] = normalize_group_id_list(group_id_list)
    return save_bot_config(bot_hash, bot_config)


def is_group_disabled(plugin_event) -> bool:
    """检查当前群是否已在本插件中禁用。"""
    group_id_list = normalize_group_id_list([get_group_id_from_event(plugin_event)])
    if not group_id_list:
        return False
    return group_id_list[0] in get_disabled_group_list(get_bot_hash_from_event(plugin_event))


def add_disabled_group(bot_hash: Any, group_id: Any) -> bool:
    disabled_group_list = get_disabled_group_list(bot_hash)
    target_group_list = normalize_group_id_list([group_id])
    changed = False
    for target_group in target_group_list:
        if target_group not in disabled_group_list:
            disabled_group_list.append(target_group)
            changed = True
    if changed:
        return set_disabled_group_list(bot_hash, disabled_group_list)
    return True


def remove_disabled_group(bot_hash: Any, group_id: Any) -> bool:
    disabled_group_list = get_disabled_group_list(bot_hash)
    target_group_list = normalize_group_id_list([group_id])
    new_group_list = [item for item in disabled_group_list if item not in target_group_list]
    return set_disabled_group_list(bot_hash, new_group_list)


def is_group_message(plugin_event) -> bool:
    return bool(get_group_id_from_event(plugin_event))


def is_alias_group_allowed(plugin_event) -> bool:
    group_id_list = normalize_group_id_list([get_group_id_from_event(plugin_event)])
    if not group_id_list:
        return False
    allowed_group_list = normalize_group_id_list(load_global_config().get('alias_groups', []))
    return group_id_list[0] in allowed_group_list


def check_core_group_enable(plugin_event) -> bool:
    if not has_oliva_dice_core or not get_group_id_from_event(plugin_event):
        return True
    try:
        group_enable = OlivaDiceCore.userConfig.getUserConfigByKey(
            userId=get_group_id_from_event(plugin_event),
            userType='group',
            platform=plugin_event.platform['platform'],
            userConfigKey='groupEnable',
            botHash=plugin_event.bot_info.hash,
        )
        return bool(group_enable)
    except Exception:
        return True


def op_escape(value: Any) -> str:
    return safe_str(value).replace('&', '&amp;').replace('[', '&#91;').replace(']', '&#93;').replace(',', '&#44;')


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


def add_reply_quote(plugin_event, message_text: str) -> str:
    source = safe_str(message_text)
    if reply_segment_pattern.match(source.lstrip()):
        return source
    return f'{build_reply_quote_segment(plugin_event)}{source}'


def _send_reply(plugin_event, message_text: str):
    if (getattr(plugin_event, 'plugin_info', {}) or {}).get('func_type') == 'button_click':
        # OlivOS 已安排互动 ACK；reply() 不支持按钮事件，业务回复只使用 event_id。
        kind, chat_id = _markdown_chat(plugin_event)
        event_id = (getattr(plugin_event.data, 'extend', None) or {}).get('event_id')
        return plugin_event.indeAPI.send_message(kind, chat_id, message_text, event_id=event_id)
    return plugin_event.reply(add_reply_quote(plugin_event, message_text))


def reply_message(plugin_event, message_text: str) -> Any:
    try:
        return _send_reply(plugin_event, message_text)
    except Exception:
        return None


def send_private_message(plugin_event, user_id: Any, message_text: str) -> bool:
    """使用当前事件对应的 Bot 主动发送私聊消息。"""
    target_id = safe_str(user_id).strip()
    if not target_id:
        return False
    try:
        plugin_event.send('private', target_id, safe_str(message_text))
        return True
    except Exception as exception_object:
        error_log(None, f'主动私聊发送失败：{type(exception_object).__name__}: {exception_object}')
        return False


def build_image_message(image_path: str) -> str:
    try:
        file_uri = Path(image_path).resolve().as_uri()
        return f'[OP:image,file={op_escape(file_uri)}]'
    except Exception:
        return ''


def get_reply_mode(plugin_event, bot_config=None) -> str:
    if bot_config is None:
        bot_config = load_bot_config(get_bot_hash_from_event(plugin_event))
    if 'reply_mode' in bot_config:
        mode = bot_config['reply_mode']
        return mode if mode in ('markdown', 'image', 'text') else 'markdown'
    return 'text' if bot_config.get('plain_text_mode') or not bot_config.get('send_as_image', True) else 'image'


def is_qq_channel(plugin_event) -> bool:
    data = getattr(plugin_event, 'data', None)
    extend = getattr(data, 'extend', None) or {}
    return bool(extend.get('chat_type') in ('guild_channel', 'guild_private') or extend.get('host_group_id')
                or getattr(data, 'host_id', None) or extend.get('flag_from_qq') is False)


def _markdown_chat(plugin_event) -> tuple[str, str]:
    data = getattr(plugin_event, 'data', None)
    extend = getattr(data, 'extend', None) or {}
    platform = getattr(plugin_event, 'platform', {}) or {}
    if platform.get('sdk') not in (None, 'qqGuildv2_link') or is_qq_channel(plugin_event):
        return '', ''
    if extend.get('chat_type'):
        kind = extend['chat_type']
        if kind not in ('qq_group', 'qq_private'):
            return '', ''
        return kind, str(extend.get('chat_id') or '')
    group_id = get_group_id_from_event(plugin_event)
    return ('qq_group', group_id) if group_id else ('qq_private', str(getattr(data, 'user_id', '') or ''))


def group_callback_user(plugin_event) -> str:
    kind, chat_id = _markdown_chat(plugin_event)
    if kind != 'qq_group' or not chat_id:
        return ''
    return str(getattr(plugin_event.data, 'user_id', '') or '')


def can_send_markdown(plugin_event) -> bool:
    sender = getattr(getattr(plugin_event, 'indeAPI', None), 'create_markdown_message', None)
    return callable(sender) and bool(_markdown_chat(plugin_event)[1]) and load_global_config().get(
        'markdown_enable_switch', True,
    )


def build_markdown_header(plugin_event) -> str:
    if _markdown_chat(plugin_event)[0] != 'qq_group':
        return ''
    user = getattr(plugin_event.data, 'user_id', None)
    if not user:
        return ''
    source = re.sub(r'\[OP:[^\]]*\]', '', get_message_text_from_event(plugin_event))
    source = ' '.join(source.splitlines()).strip()
    if len(source) > 40:
        source = source[:40] + '…'
    mention = f'> <qqbot-at-user id="{html.escape(str(user), quote=True)}" />'
    return f'{mention}：{html.escape(source, quote=False)}' if source else mention


def _markdown_body(text: str) -> str:
    lines = []
    previous_item = False
    for line in text.splitlines():
        line = line.strip()
        if not line:
            if lines and lines[-1]:
                lines.append('')
            continue
        # 普通分页保留章节和 ID 的旧布局，Markdown 强调标题并避免 QQ 解析为有序列表。
        line = re.sub(r'^(\d+\.) .+? - (.+) \(ID: ([^()]+)\)$', r'\1 [\3] \2', line)
        item = bool(re.match(r'^\d+\.\s', line))
        if item:
            if previous_item and lines[-1] == '':
                lines.pop()
            line = f'**{line}**'
        else:
            # QQ 客户端会把 `- ` 列表和紧跟的正文并成一段，帮助类文案统一换成间隔点。
            line = re.sub(r'^[-*]\s+', '· ', line)
            line = re.sub(r'^·\s*([^：]+)：', r'**\1**：', line)
            line = re.sub(r'【([^】]+)】', r'**\1**', line)
        previous_item = item
        lines.append(line)
    return '\n'.join(lines).strip()


def reply_markdown(plugin_event, text: str, *, images=None, keyboard=None, include_header: bool = True) -> bool:
    if not can_send_markdown(plugin_event):
        return False
    kind, chat_id = _markdown_chat(plugin_event)
    data = plugin_event.data
    payload = {'chat_type': kind, 'chat_id': chat_id}
    if keyboard:
        payload['keyboard'] = keyboard
    event_id = (getattr(data, 'extend', None) or {}).get('event_id')
    msg_id = str(getattr(data, 'message_id', '') or '').strip()
    is_click = (getattr(plugin_event, 'plugin_info', {}) or {}).get('func_type') == 'button_click'
    # 适配器要求 msg_id 与 event_id 互斥，两个都传会直接 inactive；
    # 按钮回调只能用互动 id，普通消息优先用 msg_id。
    if is_click:
        if event_id:
            payload['event_id'] = str(event_id)
    elif msg_id and msg_id != '-1':
        payload['msg_id'] = msg_id
    elif event_id:
        payload['event_id'] = str(event_id)
    parts = [build_markdown_header(plugin_event) if include_header else '', _markdown_body(text)]
    try:
        with ExitStack() as stack:
            if images:
                # 适配器同步读取 data/images 下的相对路径；请求结束即释放，不生成第二套永久缓存。
                image_root = Path('data/images').resolve()
                root = image_root / config.plugin_name
                root.mkdir(parents=True, exist_ok=True)
                folder = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True)))
                local = {}
                items = images.items() if isinstance(images, dict) else (
                    (f'图片{i}', source) for i, source in enumerate(images, 1)
                )
                for index, (label, source) in enumerate(items, 1):
                    dest = folder / f'{index}{Path(source).suffix}'
                    try:
                        os.link(source, dest)
                    except OSError:
                        shutil.copyfile(source, dest)
                    local[label] = dest.relative_to(image_root).as_posix()
                    marker = '{{' + label + '}}'
                    if marker not in text:
                        parts.append(marker)
                payload['local_images'] = local
            payload['markdown'] = {'content': '\n\n'.join(filter(None, parts))}
            result = plugin_event.indeAPI.create_markdown_message(**payload)
    except Exception as exc:
        error_log(runtime_proc, f'Markdown 图文发送失败：{type(exc).__name__}: {exc}')
        return False
    if isinstance(result, dict) and not result.get('active', False):
        detail = result.get('data') or {}
        # 失败原因必须落日志：只写「inactive」等于把平台错误码吞掉。
        error_log(
            runtime_proc,
            'Markdown 发送失败：error=%r http_status=%r error_code=%r payload=%r response=%r'
            % (
                detail.get('error'),
                detail.get('http_status'),
                detail.get('error_code'),
                {key: value for key, value in payload.items() if key != 'markdown'},
                str(detail.get('response'))[:500]
            )
        )
        return False
    return True


def reply_image(plugin_event, image_path: str, fallback_text: str) -> Any:
    try:
        image_message = build_image_message(image_path)
        if not image_message:
            raise ValueError('图片路径无效。')
        return _send_reply(plugin_event, image_message)
    except Exception:
        return reply_message(plugin_event, fallback_text)


def reply_images_with_text(plugin_event, image_path_list: list[str], message_text: str = '') -> Any:
    if get_reply_mode(plugin_event) == 'markdown' and reply_markdown(
        plugin_event, message_text, images=image_path_list,
    ):
        return True
    return reply_image_segments(plugin_event, image_path_list, message_text)


def reply_image_segments(
    plugin_event,
    image_path_list: list[str],
    message_text: str = '',
    *,
    fallback_text: str | None = None,
) -> Any:
    """把多张图片与文字段合并为一条消息发送；仅在发送异常时回退文字。"""
    segment_list = []
    for image_path in image_path_list:
        if not image_path or not os.path.isfile(image_path):
            continue
        file_uri = Path(image_path).resolve().as_uri()
        segment_list.append(f'[OP:image,file={op_escape(file_uri)}]')
    if message_text:
        segment_list.append(safe_str(message_text))
    fallback = message_text if fallback_text is None else fallback_text
    if not segment_list:
        return reply_message(plugin_event, fallback) if fallback else None
    combined_message = ''.join(segment_list)
    try:
        return _send_reply(plugin_event, combined_message)
    except Exception:
        return reply_message(plugin_event, fallback) if fallback else None


def split_text_by_line(message_text: str, max_chars: int = 1000) -> list[str]:
    """按行切分长文本，避免纯文本消息过长。"""
    source = safe_str(message_text).strip()
    if not source:
        return []

    chunk_list = []
    current_lines = []
    current_length = 0
    for raw_line in source.splitlines():
        line = raw_line.rstrip()
        line_length = len(line) + 1
        if current_lines and current_length + line_length > max_chars:
            chunk_list.append('\n'.join(current_lines).strip())
            current_lines = []
            current_length = 0
        if len(line) > max_chars:
            if current_lines:
                chunk_list.append('\n'.join(current_lines).strip())
                current_lines = []
                current_length = 0
            for start in range(0, len(line), max_chars):
                chunk_list.append(line[start:start + max_chars])
            continue
        current_lines.append(line)
        current_length += line_length
    if current_lines:
        chunk_list.append('\n'.join(current_lines).strip())
    return [chunk for chunk in chunk_list if chunk]


def create_forward_node(plugin_event, content: str) -> dict[str, Any]:
    bot_id = safe_str(getattr(getattr(plugin_event, 'bot_info', None), 'id', '')).strip() or '0'
    return {
        'type': 'node',
        'data': {
            'user_id': bot_id,
            'nickname': config.plugin_name,
            'content': safe_str(content),
        },
    }


def send_forward_messages(plugin_event, message_list: list[str]) -> bool:
    """QQ 环境优先使用合并转发，接口不可用时返回 False。"""
    if get_platform_from_event(plugin_event).lower() != 'qq':
        return False

    forward_messages = [create_forward_node(plugin_event, message_text)
                        for message_text in message_list if message_text]
    if not forward_messages:
        return False

    group_id = get_group_id_from_event(plugin_event)
    try:
        if group_id and hasattr(plugin_event, 'send_group_forward_msg'):
            plugin_event.send_group_forward_msg(group_id, forward_messages)
            return True
        if hasattr(plugin_event, 'send_private_forward_msg'):
            plugin_event.send_private_forward_msg(get_sender_id_from_event(plugin_event), forward_messages)
            return True
    except Exception:
        return False
    return False


def reply_long_plain_text(plugin_event, message_text: str, max_chars: int = 1000) -> None:
    chunk_list = split_text_by_line(message_text, max_chars=max_chars)
    if not chunk_list:
        return
    if len(chunk_list) > 1 and send_forward_messages(plugin_event, chunk_list):
        return
    for chunk in chunk_list:
        reply_message(plugin_event, chunk)
