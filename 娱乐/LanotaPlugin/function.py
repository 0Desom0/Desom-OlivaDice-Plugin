# -*- encoding: utf-8 -*-
"""Lanota 曲库业务逻辑与图片渲染。"""

import copy
import datetime
import difflib
import hashlib
import math
import re
import secrets
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from . import config
from . import utils

try:
    from PIL import Image, ImageDraw, ImageFont

    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

function_module_note = 'Lanota 曲库查询、随机、今日曲、计算与图片回复。'
DEFAULT_BG_COLOR = (247, 219, 255, 255)
FONT_SIZE = 24
PADDING = 30
LINE_SPACING = 5
MAX_WIDTH = 800
IMAGE_CACHE_PROTECT_SECONDS = 60.0
today_song_lock = threading.RLock()

_song_cache_lock = threading.RLock()
_song_cache: dict[str, Any] = {'key': None, 'data': None}
_alias_cache_lock = threading.RLock()
_alias_cache: dict[str, Any] = {'key': None, 'data': None}
_table_cache_lock = threading.RLock()
_table_cache: dict[str, Any] = {'key': None, 'data': None}
_search_index_lock = threading.RLock()
_search_index_cache: dict[str, Any] = {'key': None, 'index': None}
_font_cache_lock = threading.Lock()
_font_cache: dict[tuple[str, int | None, int], Any] = {}
_image_cache_lock = threading.Lock()

_SEARCH_NORM_RE = re.compile(r'[^\w\u4e00-\u9fff]+')
_SEARCH_MAIN_SPLIT_RE = re.compile(r'[（(\[]')
_WRAP_TOKEN_PATTERN = re.compile(
    r'(\d+[\+\-\*/=]+\d+|'
    r"[a-zA-Z_]+(?:'[a-zA-Z_]+)*|"
    r'\d+|'
    r'[^\w\s\u4e00-\u9fff]|'
    r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]|'
    r'\s)'
)


category_map = {
    'main': 'main',
    '主线': 'main',
    'side': 'side',
    '支线': 'side',
    'expansion': 'expansion',
    '扩展': 'expansion',
    '扩展包': 'expansion',
    '曲包': 'expansion',
    'event': 'event',
    '活动': 'event',
    '限时活动': 'event',
    'subscription': 'subscription',
    '书房': 'subscription',
    '订阅': 'subscription',
    'inf': 'subscription',
    '无限': 'subscription',
}

category_name_map = {
    'main': '主线',
    'side': '支线',
    'expansion': '曲包',
    'event': '活动',
    'subscription': '书房',
}


def _invalidate_song_related_caches() -> None:
    with _song_cache_lock:
        _song_cache['key'] = None
        _song_cache['data'] = None
    with _search_index_lock:
        _search_index_cache['key'] = None
        _search_index_cache['index'] = None


def _invalidate_alias_related_caches() -> None:
    with _alias_cache_lock:
        _alias_cache['key'] = None
        _alias_cache['data'] = None
    with _search_index_lock:
        _search_index_cache['key'] = None
        _search_index_cache['index'] = None


def _invalidate_table_cache() -> None:
    with _table_cache_lock:
        _table_cache['key'] = None
        _table_cache['data'] = None


def get_song_data_cache_state() -> tuple[tuple[str, int, int] | None, list[dict[str, Any]] | None]:
    with _song_cache_lock:
        return _song_cache['key'], _song_cache['data']


def get_alias_data_cache_state() -> tuple[tuple[str, int, int] | None, dict[str, list[str]] | None]:
    with _alias_cache_lock:
        return _alias_cache['key'], _alias_cache['data']


def get_table_data_cache_state() -> tuple[tuple[str, int, int] | None, dict[str, Any] | None]:
    with _table_cache_lock:
        return _table_cache['key'], _table_cache['data']


def load_song_data(copy_data: bool = False) -> list[dict[str, Any]]:
    file_path = utils.get_song_list_path()
    stamp = utils.get_file_stamp(file_path)
    if stamp is None:
        return []
    cache_key = (utils._normalize_path_key(file_path), stamp[0], stamp[1])
    with _song_cache_lock:
        if _song_cache['key'] == cache_key and isinstance(_song_cache['data'], list):
            return copy.deepcopy(_song_cache['data']) if copy_data else _song_cache['data']
    data = utils.read_json_file_cached(file_path, [])
    if not isinstance(data, list):
        return []
    from . import song_sync

    sanitized = song_sync.sanitize_song_markup(data)
    with _song_cache_lock:
        _song_cache['key'] = cache_key
        _song_cache['data'] = sanitized
    return copy.deepcopy(sanitized) if copy_data else sanitized


def save_song_data(song_data: list[dict[str, Any]]) -> bool:
    from . import song_sync

    sanitized = song_sync.sanitize_song_markup(song_data)
    saved = utils.save_json_file(utils.get_song_list_path(), sanitized)
    _invalidate_song_related_caches()
    return saved


def load_alias_data() -> dict[str, list[str]]:
    file_path = utils.get_song_alias_path()
    stamp = utils.get_file_stamp(file_path)
    if stamp is None:
        return {}
    cache_key = (utils._normalize_path_key(file_path), stamp[0], stamp[1])
    with _alias_cache_lock:
        if _alias_cache['key'] == cache_key and isinstance(_alias_cache['data'], dict):
            return _alias_cache['data']
    data = utils.read_json_file_cached(file_path, {})
    if not isinstance(data, dict):
        return {}
    with _alias_cache_lock:
        _alias_cache['key'] = cache_key
        _alias_cache['data'] = data
    return data


def save_alias_data(alias_data: dict[str, list[str]]) -> bool:
    saved = utils.save_json_file(utils.get_song_alias_path(), alias_data)
    _invalidate_alias_related_caches()
    return saved


def load_table_data() -> dict[str, Any]:
    file_path = utils.get_song_table_path()
    stamp = utils.get_file_stamp(file_path)
    if stamp is None:
        return {}
    cache_key = (utils._normalize_path_key(file_path), stamp[0], stamp[1])
    with _table_cache_lock:
        if _table_cache['key'] == cache_key and isinstance(_table_cache['data'], dict):
            return _table_cache['data']
    data = utils.read_json_file_cached(file_path, {})
    if not isinstance(data, dict):
        return {}
    with _table_cache_lock:
        _table_cache['key'] = cache_key
        _table_cache['data'] = data
    return data


def convert_excel_table_to_json(excel_path: str | Path, sheet_name: str = 'Sheet1') -> dict[str, dict[str, str]]:
    """按原 jiaoben/table.py 规则把 Excel 定数表转换为 song_table 数据。"""
    try:
        from openpyxl import load_workbook
    except Exception as exception_object:
        raise RuntimeError('缺少依赖 openpyxl，请先安装 openpyxl 后再导入 Excel 定数表。') from exception_object

    workbook = load_workbook(excel_path, data_only=True)
    real_sheet_name = sheet_name if sheet_name in workbook.sheetnames else workbook.sheetnames[0]
    sheet = workbook[real_sheet_name]
    result = {}

    for row in sheet.iter_rows(values_only=True):
        if not row or not row[0]:
            continue
        key = str(row[0]).strip()
        data = {}
        for index in range(2, len(row), 2):
            if index + 1 < len(row) and row[index] and row[index + 1]:
                data[str(row[index]).strip()] = str(row[index + 1]).strip()
        if data:
            result[key] = data

    try:
        workbook.close()
    except Exception:
        pass
    return result


def import_excel_table_to_song_table() -> tuple[bool, str]:
    table_file_list = utils.get_excel_table_file_list()
    table_dir = utils.get_excel_table_dir()
    if not table_file_list:
        return False, f'未找到 Excel 定数表，请将唯一的 .xlsx/.xlsm 文件放入：{table_dir}'
    if len(table_file_list) > 1:
        file_name_list = [Path(item).name for item in table_file_list]
        return False, 'excel_table 文件夹内只能保留一个文件，请清理后重试：\n' + '\n'.join(file_name_list)

    excel_path = Path(table_file_list[0])
    if excel_path.suffix.lower() not in config.excel_table_extension_list:
        return False, f'不支持的文件类型：{excel_path.name}\n请仅保留一个 .xlsx 或 .xlsm 文件。'

    table_data = convert_excel_table_to_json(excel_path)
    if not table_data:
        return False, f'未从 {excel_path.name} 解析到有效定数数据，请检查表格格式。'
    if not utils.save_json_file(utils.get_song_table_path(), table_data):
        return False, '写入 song_table.json 失败，请检查插件数据目录权限。'
    _invalidate_table_cache()

    chart_count = sum(len(item) for item in table_data.values() if isinstance(item, dict))
    return True, (
        'Excel 定数表转换完成。\n'
        f'来源文件：{excel_path.name}\n'
        f'乐曲条目：{len(table_data)}\n'
        f'谱面定数：{chart_count}\n'
        f'已覆盖：{utils.get_song_table_path()}'
    )


def _default_load_user_data(bot_hash: Any = None) -> dict[str, Any]:
    data = utils.read_json_file(utils.ensure_user_data_file(bot_hash), {}, copy_data=True)
    return data if isinstance(data, dict) else {}


load_user_data = _default_load_user_data


def load_user_data_readonly(bot_hash: Any = None) -> dict[str, Any]:
    """只读读取 UserData 缓存视图；若测试替身覆盖了 load_user_data 则自动回落。"""
    if load_user_data is not _default_load_user_data:
        data = load_user_data(bot_hash)
        return data if isinstance(data, dict) else {}
    data = utils.read_json_file_cached(utils.ensure_user_data_file(bot_hash), {})
    return data if isinstance(data, dict) else {}


def save_user_data(user_data: dict[str, Any], bot_hash: Any = None) -> bool:
    return utils.save_json_file(utils.ensure_user_data_file(bot_hash), user_data)


def update_user_data(bot_hash: Any, mutator) -> tuple[bool, Any]:
    """在按 bot 隔离的锁内对 UserData.json 做原子读-改-写。"""
    return utils.update_user_data(
        bot_hash,
        mutator,
        loader=load_user_data,
        saver=save_user_data,
    )


def get_today_seed() -> int:
    return int(datetime.date.today().strftime('%Y%m%d'))


def _today_song_start_index(today_seed: int, user_key: str, song_count: int) -> int:
    digest = hashlib.sha256(f'{today_seed}:{user_key}'.encode('utf-8')).digest()
    return int.from_bytes(digest[:8], 'big') % song_count


def get_user_today_song(user_hash: str, bot_hash: Any = None):
    song_data = load_song_data()
    if not song_data:
        return None
    song_by_chapter = {
        str(song.get('chapter', '')).casefold(): song
        for song in song_data
        if str(song.get('chapter', '')).strip()
    }
    today_seed = get_today_seed()
    user_key = str(user_hash)

    def _assign_today(user_data: dict[str, Any]) -> tuple[bool, Any]:
        user_info = user_data.get(user_key)
        if not isinstance(user_info, dict):
            user_info = {}
            user_data[user_key] = user_info

        cached_chapter = str(user_info.get('today_chapter', '')).casefold()
        if (
            user_info.get('today_date') == today_seed
            and str(user_info.get('today_identity_hash', '')) == user_key
            and cached_chapter in song_by_chapter
        ):
            duplicate_owners = sorted(
                str(other_user_key)
                for other_user_key, other_info in user_data.items()
                if isinstance(other_info, dict)
                and other_info.get('today_date') == today_seed
                and str(other_info.get('today_identity_hash', '')) == str(other_user_key)
                and str(other_info.get('today_chapter', '')).casefold() == cached_chapter
            )
            if not duplicate_owners or user_key == duplicate_owners[0]:
                return False, song_by_chapter[cached_chapter]

        reserved_chapters = {
            str(other_info.get('today_chapter', '')).casefold()
            for other_user_key, other_info in user_data.items()
            if str(other_user_key) != user_key
            and isinstance(other_info, dict)
            and other_info.get('today_date') == today_seed
            and str(other_info.get('today_identity_hash', '')) == str(other_user_key)
            and str(other_info.get('today_chapter', '')).strip()
        }
        start_index = _today_song_start_index(today_seed, user_key, len(song_data))
        today_song = song_data[start_index]
        for offset in range(len(song_data)):
            candidate = song_data[(start_index + offset) % len(song_data)]
            if str(candidate.get('chapter', '')).casefold() not in reserved_chapters:
                today_song = candidate
                break

        user_info['today_chapter'] = today_song.get('chapter', '')
        user_info['today_date'] = today_seed
        user_info['today_identity_hash'] = user_key
        return True, today_song

    with today_song_lock:
        _saved, result_song = update_user_data(bot_hash, _assign_today)
        return result_song


def get_value(value: Any) -> str:
    if value is None:
        return '未知'
    text = str(value).strip()
    if text.lower() in ['none', 'no', 'n/a', 'unknown', '未知', '', 'no info']:
        return '未知'
    return text


def format_table_constant(value: Any) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    if not text:
        return ''
    range_match = re.match(r'^(\d+(?:\.\d+)?)(\s*[~-]\s*)(\d+(?:\.\d+)?)$', text)
    if range_match:
        left, sep, right = range_match.groups()
        return f'{format_table_constant(left)}{sep}{format_table_constant(right)}'
    try:
        return f'{float(text):.1f}'
    except ValueError:
        return text


def format_compact_chart_constant(
    official_value: Any,
    folk_value: Any = None,
    fallback_value: Any = None,
) -> str:
    """同时显示大等级与定数，例如 15.3(15.4) 或 15+.5(15.6)。"""
    source_value = official_value if official_value not in [None, ''] else fallback_value
    official_text = format_table_constant(source_value)
    level_text = str(fallback_value or '').strip()
    plus_level_match = re.fullmatch(r'(\d+)\+', level_text)
    if plus_level_match:
        constant_match = re.fullmatch(
            rf'{re.escape(plus_level_match.group(1))}(?:\.(\d+))?',
            official_text,
        )
        if constant_match:
            fraction = constant_match.group(1)
            official_text = level_text if not fraction or int(fraction) == 0 else f'{level_text}.{fraction}'
    official_text = re.sub(r'(?<=\d)\.0(?=\D|$)', '', official_text)
    if not official_text:
        official_text = '未知'
    if folk_value in [None, '']:
        return official_text
    folk_text = format_table_constant(folk_value)
    folk_text = re.sub(r'(?<=\d)\.0(?=\D|$)', '', folk_text)
    return f'{official_text}({folk_text})'


def format_song_info(song: dict[str, Any]) -> str:
    """按原 nonebot 插件格式渲染乐曲信息。"""
    table_data = load_table_data()
    chapter = get_value(song.get('chapter'))
    chapter_difficulty = table_data.get(chapter, {}) if chapter else {}
    legacy_info = song.get('Legacy', {})
    difficulty = song.get('difficulty', {}) if isinstance(song.get('difficulty'), dict) else {}
    official_constant = (
        song.get('official_constant', {})
        if isinstance(song.get('official_constant'), dict)
        else {}
    )
    notes = song.get('notes', {}) if isinstance(song.get('notes'), dict) else {}

    def format_difficulty_info(diff_type: str) -> str:
        diff_str = get_value(difficulty.get(diff_type))
        official_value = official_constant.get(diff_type)
        table_key = diff_type.capitalize()
        table_diff = chapter_difficulty.get(table_key)
        constant_text = format_compact_chart_constant(official_value, table_diff, diff_str)
        return f'{constant_text} (物量: {get_value(notes.get(diff_type))})'

    def format_legacy_difficulty(diff_key: str, max_key: str) -> str:
        if not isinstance(legacy_info, dict):
            return '无信息'
        diff_value = legacy_info.get(diff_key)
        max_value = legacy_info.get(max_key)
        legacy_constant = legacy_info.get('official_constant', {})
        constant_value = None
        if isinstance(legacy_constant, dict):
            constant_value = legacy_constant.get(diff_key.removeprefix('Diff').lower())
        if diff_value or max_value:
            constant_text = format_compact_chart_constant(
                constant_value,
                legacy_info.get('folk_constant', {}).get(
                    diff_key.removeprefix('Diff').lower(),
                )
                if isinstance(legacy_info.get('folk_constant'), dict)
                else None,
                diff_value,
            )
            return f'{constant_text} (物量: {get_value(max_value)})'
        return '无信息'

    line_list = [
        '══════════ 乐曲信息 ══════════',
        f'▪ 乐曲ID: {get_value(song.get("id"))}',
        f'▪ 官方songId: {get_value(song.get("official_songid"))}',
        f'▪ 曲名: {get_value(song.get("title"))}',
        f'▪ 分类: {category_name_map.get(song.get("category"), get_value(song.get("category")))}',
        f'▪ 章节: {chapter}',
        f'▪ 曲师: {get_value(song.get("artist"))}',
        f'▪ 歌手: {get_value(song.get("vocals"))}',
        f'▪ 曲风: {get_value(song.get("genre"))}',
        f'▪ 乐曲BPM: {get_value(song.get("bpm"))}',
        f'▪ 时长: {get_value(song.get("time"))}',
        f'▪ 更新版本: {get_value(song.get("version"))}',
        '══════════ 难度信息 ══════════',
        f'▪ 谱师: {get_value(song.get("chart_design"))}',
        f'    ┌ Whisper: {format_difficulty_info("whisper")}',
        f'    ├ Acoustic: {format_difficulty_info("acoustic")}',
        f'    ├ Ultra: {format_difficulty_info("ultra")}',
        f'    └ Master: {format_difficulty_info("master")}',
    ]
    if isinstance(legacy_info, dict) and legacy_info:
        line_list.extend(
            [
                '══════════ 旧谱信息 ══════════',
                f'▪ 官方songId: {get_value(legacy_info.get("official_songid"))}',
                f'▪ 谱师: {get_value(legacy_info.get("Chart Design"))}',
                f'    ┌ Whisper: {format_legacy_difficulty("DiffWhisper", "MaxWhisper")}',
                f'    ├ Acoustic: {format_legacy_difficulty("DiffAcoustic", "MaxAcoustic")}',
                f'    ├ Ultra: {format_legacy_difficulty("DiffUltra", "MaxUltra")}',
                f'    └ Master: {format_legacy_difficulty("DiffMaster", "MaxMaster")}',
            ]
        )
    line_list.extend(
        [
            '══════════ 其他信息 ══════════',
            '▪ 全曲列表: https://lanota.fandom.com/wiki/Songs',
            f'▪ 信息来源: {get_value(song.get("source_url"))}',
            '═════════════════════════',
        ]
    )
    return '\n'.join(line_list)


def get_songs_by_category(song_data: list[dict[str, Any]], category: str) -> list[dict[str, Any]]:
    return [song for song in song_data if song.get('category') == category]


def get_songs_by_level(song_data: list[dict[str, Any]], level: str) -> list[dict[str, Any]]:
    return [
        song
        for song in song_data
        if str(song.get('difficulty', {}).get('whisper')) == level
        or str(song.get('difficulty', {}).get('acoustic')) == level
        or str(song.get('difficulty', {}).get('ultra')) == level
        or str(song.get('difficulty', {}).get('master')) == level
    ]


def _normalize_search_text(value: Any) -> str:
    return _SEARCH_NORM_RE.sub('', str(value).casefold())


def _normalize_search_variants(target_str: Any) -> tuple[str, ...]:
    target_text = str(target_str).strip()
    full_norm = _normalize_search_text(target_text)
    if not full_norm:
        return ()
    main_title = _SEARCH_MAIN_SPLIT_RE.split(target_text, maxsplit=1)[0]
    main_norm = _normalize_search_text(main_title)
    if main_norm and main_norm != full_norm:
        return (full_norm, main_norm)
    return (full_norm,)


def _best_ratio_for_variants(
    query: str,
    target_variants: tuple[str, ...],
    min_ratio: float = 0.0,
) -> float:
    """在保证与 SequenceMatcher + 包含加权结果完全等价的前提下做上界剪枝。"""
    q_len = len(query)
    if q_len == 0 or not target_variants:
        return -1.0
    best_ratio = 0.0
    for target in target_variants:
        t_len = len(target)
        if q_len <= t_len:
            shorter, longer = q_len, t_len
        else:
            shorter, longer = t_len, q_len
        # 先检查包含加权（纯 C 子串匹配），防止短子串被长度上界误剪。
        ratio = 0.0
        if shorter >= 3:
            containment_ratio = shorter / longer
            if query in target or (containment_ratio >= 0.7 and target in query):
                ratio = 0.75 + min(0.25, containment_ratio * 0.25)
        threshold = max(best_ratio, min_ratio, ratio)
        # 2 * shorter / (q_len + t_len) 等价于 real_quick_ratio()，可避免构造 SequenceMatcher。
        if (2.0 * shorter / (q_len + t_len)) >= threshold:
            matcher = difflib.SequenceMatcher(None, query, target)
            if matcher.quick_ratio() >= threshold:
                seq_ratio = matcher.ratio()
                if seq_ratio > ratio:
                    ratio = seq_ratio
        if ratio > best_ratio:
            best_ratio = ratio
    return best_ratio


def calculate_search_score(search_term: str, target_str: str) -> int:
    """计算规范化模糊匹配分数；0 最相似，1000 最不相似。"""
    query = _normalize_search_text(search_term)
    target_variants = _normalize_search_variants(target_str)
    if not query or not target_variants:
        return 10001
    best_ratio = _best_ratio_for_variants(query, target_variants, min_ratio=0.0)
    return round((1.0 - best_ratio) * 1000)


def _build_song_search_index(
    song_data: list[dict[str, Any]],
    alias_data: dict[str, list[str]],
) -> dict[str, Any]:
    by_chapter: dict[str, list[dict[str, Any]]] = {}
    by_id: dict[str, list[dict[str, Any]]] = {}
    by_official_id: dict[str, list[dict[str, Any]]] = {}
    by_alias: dict[str, list[dict[str, Any]]] = {}
    by_title: dict[str, list[dict[str, Any]]] = {}
    fuzzy_corpus: list[tuple[dict[str, Any], tuple[tuple[str, ...], ...]]] = []

    for song in song_data:
        chapter_key = str(song.get('chapter', '')).lower()
        if chapter_key:
            by_chapter.setdefault(chapter_key, []).append(song)

        song_id_key = str(song.get('id', '')).casefold()
        official_id_key = str(song.get('official_songid', '')).casefold()
        if song_id_key:
            by_id.setdefault(song_id_key, []).append(song)
        if official_id_key:
            by_official_id.setdefault(official_id_key, []).append(song)

        title_raw = str(song.get('title', ''))
        title_lower = title_raw.lower()
        if title_lower:
            by_title.setdefault(title_lower, []).append(song)

        aliases = alias_data.get(title_raw, [])
        seen_alias_lower: set[str] = set()
        variant_groups: list[tuple[str, ...]] = []
        title_stripped = title_raw.strip()
        if title_stripped:
            title_variants = _normalize_search_variants(title_stripped)
            if title_variants:
                variant_groups.append(title_variants)
        for alias in aliases:
            alias_str = str(alias)
            alias_lower = alias_str.lower()
            if alias_lower and alias_lower not in seen_alias_lower:
                seen_alias_lower.add(alias_lower)
                by_alias.setdefault(alias_lower, []).append(song)
            alias_variants = _normalize_search_variants(alias_str.strip())
            if alias_variants:
                variant_groups.append(alias_variants)
        if variant_groups:
            fuzzy_corpus.append((song, tuple(variant_groups)))

    return {
        'by_chapter': by_chapter,
        'by_id': by_id,
        'by_official_id': by_official_id,
        'by_alias': by_alias,
        'by_title': by_title,
        'fuzzy_corpus': fuzzy_corpus,
    }


def _get_cached_song_search_index(
    song_data: list[dict[str, Any]],
    alias_data: dict[str, list[str]],
) -> dict[str, Any] | None:
    """仅当输入与文件缓存快照一致时复用预建索引，合成测试列表自动走直通路径。"""
    song_key, cached_songs = get_song_data_cache_state()
    if song_key is None or song_data is not cached_songs:
        return None
    alias_key, cached_aliases = get_alias_data_cache_state()
    if alias_data is cached_aliases:
        effective_alias_key: Any = alias_key
    elif not alias_data:
        effective_alias_key = 'empty'
    else:
        return None
    combined_key = (song_key, effective_alias_key)
    with _search_index_lock:
        if _search_index_cache['key'] == combined_key and _search_index_cache['index'] is not None:
            return _search_index_cache['index']
    built_index = _build_song_search_index(song_data, alias_data)
    with _search_index_lock:
        _search_index_cache['key'] = combined_key
        _search_index_cache['index'] = built_index
    return built_index


def find_song_by_search_term(
    search_term: str,
    song_data: list[dict[str, Any]],
    alias_data: dict[str, list[str]] | None = None,
    max_display: int = 10,
) -> tuple[list[dict[str, Any]], str | None, int]:
    alias_data = alias_data if isinstance(alias_data, dict) else load_alias_data()
    search_text = str(search_term).strip()
    if not search_text:
        return [], None, 0

    search_lower = search_text.lower()
    search_casefold = search_text.casefold()
    index = _get_cached_song_search_index(song_data, alias_data)

    if index is not None:
        matched_songs = index['by_chapter'].get(search_lower, [])
        match_type = '章节号匹配' if matched_songs else None

        if not matched_songs:
            id_matches = index['by_id'].get(search_casefold, [])
            official_matches = index['by_official_id'].get(search_casefold, [])
            if id_matches and official_matches:
                seen_ids = {id(song) for song in id_matches}
                matched_songs = [*id_matches, *(song for song in official_matches if id(song) not in seen_ids)]
            else:
                matched_songs = id_matches or official_matches
            match_type = 'ID匹配' if matched_songs else None

        if not matched_songs:
            matched_songs = index['by_alias'].get(search_lower, [])
            match_type = '别名匹配' if matched_songs else None

        if not matched_songs:
            matched_songs = index['by_title'].get(search_lower, [])
            match_type = '曲名匹配' if matched_songs else None

        if not matched_songs:
            query = _normalize_search_text(search_text)
            if query:
                scored_songs = []
                global_best_score = 450
                min_ratio = 0.549
                for song, variant_groups in index['fuzzy_corpus']:
                    song_best_ratio = 0.0
                    for variants in variant_groups:
                        ratio = _best_ratio_for_variants(query, variants, min_ratio=max(min_ratio, song_best_ratio))
                        if ratio > song_best_ratio:
                            song_best_ratio = ratio
                    if song_best_ratio >= min_ratio:
                        best_score = round((1.0 - song_best_ratio) * 1000)
                        if best_score <= 450:
                            scored_songs.append((best_score, song))
                            if best_score < global_best_score:
                                global_best_score = best_score
                                limit = min(450, global_best_score + 150)
                                min_ratio = max(0.549, (1000 - limit - 1) / 1000.0)
                scored_songs.sort(key=lambda item: item[0])
                if scored_songs:
                    score_limit = min(450, scored_songs[0][0] + 150)
                    matched_songs = [song for score, song in scored_songs if score <= score_limit]
                    match_type = '打分制模糊搜索' if matched_songs else None

        total_count = len(matched_songs)
        return list(matched_songs[:max_display]), match_type, total_count

    matched_songs = [song for song in song_data if str(song.get('chapter', '')).lower() == search_lower]
    match_type = '章节号匹配' if matched_songs else None

    if not matched_songs:
        matched_songs = [
            song
            for song in song_data
            if search_casefold
            in {
                str(song.get('id', '')).casefold(),
                str(song.get('official_songid', '')).casefold(),
            }
        ]
        match_type = 'ID匹配' if matched_songs else None

    if not matched_songs:
        alias_matches = []
        for song in song_data:
            aliases = alias_data.get(str(song.get('title')), [])
            if any(search_lower == str(alias).lower() for alias in aliases):
                alias_matches.append(song)
        matched_songs = alias_matches
        match_type = '别名匹配' if matched_songs else None

    if not matched_songs:
        matched_songs = [song for song in song_data if str(song.get('title', '')).lower() == search_lower]
        match_type = '曲名匹配' if matched_songs else None

    if not matched_songs:
        query = _normalize_search_text(search_text)
        if query:
            scored_songs = []
            global_best_score = 450
            min_ratio = 0.549
            for song in song_data:
                song_best_ratio = 0.0
                title = str(song.get('title', '')).strip()
                if title:
                    title_variants = _normalize_search_variants(title)
                    if title_variants:
                        ratio = _best_ratio_for_variants(
                            query, title_variants, min_ratio=max(min_ratio, song_best_ratio),
                        )
                        if ratio > song_best_ratio:
                            song_best_ratio = ratio
                aliases = alias_data.get(str(song.get('title')), [])
                for alias in aliases:
                    alias_variants = _normalize_search_variants(str(alias).strip())
                    if alias_variants:
                        ratio = _best_ratio_for_variants(
                            query, alias_variants, min_ratio=max(min_ratio, song_best_ratio),
                        )
                        if ratio > song_best_ratio:
                            song_best_ratio = ratio
                if song_best_ratio >= min_ratio:
                    best_score = round((1.0 - song_best_ratio) * 1000)
                    if best_score <= 450:
                        scored_songs.append((best_score, song))
                        if best_score < global_best_score:
                            global_best_score = best_score
                            limit = min(450, global_best_score + 150)
                            min_ratio = max(0.549, (1000 - limit - 1) / 1000.0)

            scored_songs.sort(key=lambda item: item[0])
            if scored_songs:
                score_limit = min(450, scored_songs[0][0] + 150)
                matched_songs = [song for score, song in scored_songs if score <= score_limit]
                match_type = '打分制模糊搜索' if matched_songs else None

    total_count = len(matched_songs)
    return matched_songs[:max_display], match_type, total_count


def find_artist_by_search_term(search_term: str, song_data: list[dict[str, Any]], max_display: int = 10):
    search_lower = str(search_term).strip().lower()
    if not search_lower:
        return [], None, 0

    # 构建不重复的曲师列表
    artist_map = {}
    for song in song_data:
        artist = str(song.get('artist', '')).strip()
        if artist:
            artist_map.setdefault(artist.lower(), artist)
    artists = list(artist_map.values())

    # 尝试精确匹配
    matched = [artist for artist in artists if artist.lower() == search_lower]
    match_type = '曲师精确匹配' if matched else None

    # 如果精确匹配失败，使用打分制模糊搜索
    if not matched:
        query = _normalize_search_text(search_term)
        if query:
            scored_artists = []
            global_best_score = 450
            min_ratio = 0.549
            for artist in artists:
                variants = _normalize_search_variants(artist)
                if not variants:
                    continue
                ratio = _best_ratio_for_variants(query, variants, min_ratio=min_ratio)
                if ratio >= min_ratio:
                    score = round((1.0 - ratio) * 1000)
                    if score <= 450:
                        scored_artists.append((score, artist))
                        if score < global_best_score:
                            global_best_score = score
                            limit = min(450, global_best_score + 150)
                            min_ratio = max(0.549, (1000 - limit - 1) / 1000.0)

            scored_artists.sort(key=lambda x: x[0])
            if scored_artists:
                score_limit = min(450, scored_artists[0][0] + 150)
                scored_artists = [item for item in scored_artists if item[0] <= score_limit]
            matched = [artist for _, artist in scored_artists]
            match_type = '曲师打分制模糊匹配' if matched else None

    return matched[:max_display], match_type, len(matched)


def random_index(max_index: int) -> int:
    if max_index <= 0:
        return 0
    return secrets.randbelow(max_index + 1)


def parse_color(value: str):
    color_text = str(value).strip().lstrip('#')
    if not re.match(r'^[0-9a-fA-F]{6}$', color_text):
        return None
    return tuple(int(color_text[index:index + 2], 16) for index in (0, 2, 4)) + (255,)


def get_user_bg_color(user_id: str, bot_hash: Any = None):
    user_info = load_user_data_readonly(bot_hash).get(str(user_id), {})
    color = parse_color(user_info.get('bg_color', ''))
    return color or DEFAULT_BG_COLOR


def is_dark_color(color) -> bool:
    return (0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]) < 128


def get_font(size: int = FONT_SIZE):
    if not PIL_AVAILABLE:
        return None
    font_path = utils.get_font_path()
    norm_path = utils._normalize_path_key(font_path)
    stamp = utils.get_file_stamp(font_path)
    mtime_ns = stamp[0] if stamp is not None else None
    cache_key = (norm_path, mtime_ns, int(size))
    with _font_cache_lock:
        cached = _font_cache.get(cache_key)
        if cached is not None:
            return cached
    loaded_font = None
    try:
        if stamp is not None:
            loaded_font = ImageFont.truetype(font_path, int(size))
    except Exception:
        loaded_font = None
    if loaded_font is None:
        loaded_font = ImageFont.load_default()
    with _font_cache_lock:
        if len(_font_cache) >= 16:
            _font_cache.pop(next(iter(_font_cache)), None)
        _font_cache[cache_key] = loaded_font
    return loaded_font


def wrap_text(text: str, max_chars: int = 20) -> list[str]:
    lines = []

    for paragraph in str(text).split('\n'):
        if not paragraph.strip():
            lines.append('\n')
            continue

        token_list = []
        last_end = 0
        for match in _WRAP_TOKEN_PATTERN.finditer(paragraph):
            if match.start() > last_end:
                token_list.extend(list(paragraph[last_end:match.start()]))
            token_list.append(match.group())
            last_end = match.end()
        if last_end < len(paragraph):
            token_list.extend(list(paragraph[last_end:]))

        current_line = []
        current_length = 0
        for token in token_list:
            token_length = get_text_display_length(token)
            if token_length > max_chars:
                if current_line:
                    lines.append(''.join(current_line))
                    current_line = []
                    current_length = 0
                token_parts = split_text_by_display_length(token, max_chars)
                lines.extend(token_parts[:-1])
                if token_parts:
                    current_line = [token_parts[-1]]
                    current_length = get_text_display_length(token_parts[-1])
                continue
            if current_length + token_length <= max_chars:
                current_line.append(token)
                current_length += token_length
            else:
                if current_line:
                    lines.append(''.join(current_line))
                current_line = [token]
                current_length = token_length
        if current_line:
            lines.append(''.join(current_line))
    return lines


def get_text_display_length(text: str) -> int:
    """按字体视觉宽度估算行长，约 2-3 个 ASCII 字符等于一个中文字符。"""
    source = str(text)
    if not source:
        return 0
    display_length = 0
    ascii_run_length = 0
    for character in source:
        if character.isascii():
            ascii_run_length += 1
            continue
        if ascii_run_length:
            display_length += max(1, round(ascii_run_length / 2.5))
            ascii_run_length = 0
        display_length += 1
    if ascii_run_length:
        display_length += max(1, round(ascii_run_length / 2.5))
    return display_length


def split_text_by_display_length(text: str, max_length: int) -> list[str]:
    source = str(text)
    parts = []
    current_part = ''
    for character in source:
        candidate = current_part + character
        if current_part and get_text_display_length(candidate) > max_length:
            parts.append(current_part)
            current_part = character
        else:
            current_part = candidate
    if current_part:
        parts.append(current_part)
    return parts


def cubic_bezier(t: float, p0: float, p1: float, p2: float, p3: float) -> float:
    u = 1 - t
    return u**3 * p0 + 3 * u**2 * t * p1 + 3 * u * t**2 * p2 + t**3 * p3


def get_page_items(items: list[Any], page_index: int, page_size: int) -> list[Any]:
    """获取指定页的项目。"""
    start_index = page_index * page_size
    end_index = start_index + page_size
    return items[start_index:end_index]


def format_search_results_with_pagination(
    results: list[dict[str, Any]], page_index: int, page_size: int,
) -> tuple[str, int, int]:
    """格式化搜索结果为可显示的文本，包含序号。

    返回：(格式化文本, 总页数, 当前页索引)
    """
    total_count = len(results)
    total_pages = max(1, math.ceil(total_count / page_size))
    page_index = max(0, min(page_index, total_pages - 1))

    page_results = get_page_items(results, page_index, page_size)
    start_index = page_index * page_size

    result_text = f'第 {page_index + 1}/{total_pages} 页：\n'

    for idx, song in enumerate(page_results):
        display_index = start_index + idx + 1
        chapter = song.get('chapter', '?')
        title = song.get('title', '未知')
        song_id = song.get('id', '?')

        result_text += f'{display_index}. {chapter} - {title} (ID: {song_id})\n'

    result_text = result_text.rstrip('\n')

    if total_count > page_size:
        result_text += '\n\n【输入序号查看详情 | 下一页/上一页/第X页 | 结束】'
    else:
        result_text += '\n\n【输入序号查看详情 | 结束】'

    return result_text, total_pages, page_index


def get_line_size(draw, line: str, font) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), line, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def cleanup_image_cache() -> None:
    if not _image_cache_lock.acquire(blocking=False):
        return
    try:
        limit = max(0, int(getattr(config, 'image_cache_limit', 0) or 0))
        now_time = time.time()
        candidates = []
        for item in Path(utils.get_generate_image_dir()).glob('lanota_*'):
            if item.suffix.casefold() not in {'.png', '.webp'}:
                continue
            try:
                mtime = item.stat().st_mtime
            except OSError:
                continue
            candidates.append((mtime, item))
        candidates.sort(key=lambda pair: pair[0])
        excess = len(candidates) - limit
        if excess <= 0:
            return
        for mtime, file_path in candidates[:excess]:
            # 保护 60 秒内刚生成的图片，防止并发上传时被提前删除。
            if now_time - mtime < IMAGE_CACHE_PROTECT_SECONDS:
                continue
            try:
                file_path.unlink(missing_ok=True)
            except OSError:
                pass
    except Exception:
        pass
    finally:
        _image_cache_lock.release()


def _layout_basic_row(line, y, font, glyphs, kerning):
    """BASIC 按相邻字距排版；只在本张图中复用重复的字模及其边界。"""
    x = left = right = 0
    top = bottom = None
    previous = ''
    placements = []
    for char in line:
        if char not in glyphs:
            bounds = font.getbbox(char)
            x0, y0, x1, y1 = bounds
            tile = Image.new('RGB', (x1 - x0 + 2, y1 - y0 + 2))
            # 一次原生描边绘制：红通道记录带描边的覆盖率，绿通道只记录笔画。
            ImageDraw.Draw(tile).text((1 - x0, 1 - y0), char, font=font, fill=(255, 255, 0),
                                      stroke_width=1, stroke_fill=(255, 0, 0))
            masks = (tile.getchannel('R'), tile.getchannel('G')) if tile.getbbox() else None
            glyphs[char] = (font.getlength(char), bounds, masks)
        advance, (x0, y0, x1, y1), masks = glyphs[char]
        if previous:
            pair = previous + char
            if pair not in kerning:
                kerning[pair] = font.getlength(pair) - glyphs[previous][0] - advance
            x += kerning[pair]
            if not x.is_integer():
                return None  # 亚像素定位交给 FreeType 整行光栅化。
        left = min(left, int(x) + x0)
        right = max(right, int(x) + x1)
        top = y0 if top is None else min(top, y0)
        bottom = y1 if bottom is None else max(bottom, y1)
        if masks:
            placements.append(((PADDING + int(x) + x0 - 1, y + y0 - 1), masks))
        x += advance
        previous = char
    return right - left, bottom - top, placements


def create_text_image(text: str, user_id: str = '', max_chars: int | None = None, bot_hash: Any = None) -> str | None:
    if not PIL_AVAILABLE:
        return None
    cleanup_image_cache()
    font = get_font()
    max_chars = max_chars or config.image_max_chars
    lines = wrap_text(text, max_chars=max_chars)
    dummy = Image.new('RGB', (1, 1))
    draw = ImageDraw.Draw(dummy)
    content_width = 0
    content_height = 0
    text_rows = []
    # RAQM 的连字、双向排版等必须整行塑形。短文本也不值得建立字模表。
    basic = (hasattr(ImageFont, 'Layout') and getattr(font, 'layout_engine', None) == ImageFont.Layout.BASIC
             and sum(map(len, lines)) >= config.text_image_min_chars)
    glyphs = {}
    kerning = {}
    for line in lines:
        if line == '\n':
            content_height += FONT_SIZE + LINE_SPACING
            continue
        y = PADDING + content_height
        row = _layout_basic_row(line, y, font, glyphs, kerning) if basic else None
        if row is None:
            line_width, line_height = get_line_size(draw, line, font)
            text_rows.append((y, line, None))
        else:
            line_width, line_height, placements = row
            text_rows.append((y, line, placements))
        content_width = max(content_width, line_width)
        content_height += line_height + LINE_SPACING
    canvas_width = content_width + PADDING * 2
    canvas_height = content_height + PADDING * 2

    bg_color = get_user_bg_color(user_id, bot_hash)
    dark_mode = is_dark_color(bg_color)
    end_color = (0, 0, 0, 255) if dark_mode else (255, 255, 255, 255)
    # 用缩小的画布绘制同心圆，保持原画布的长宽比和渐变方向。
    small_width = max(1, round(canvas_width / 6))
    small_height = max(1, round(canvas_height / 6))
    image = Image.new('L', (small_width, small_height), 255)
    draw = ImageDraw.Draw(image)
    center_x, center_y = small_width // 2, small_height // 2
    max_radius = math.hypot(center_x, center_y)
    for step in range(256, 0, -1):
        progress = cubic_bezier(step / 256, 0, 0.2, 0.8, 1.0)
        radius = int(max_radius * progress)
        if radius > 0:
            draw.ellipse(
                (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
                fill=round(255 * progress),
            )
    image = image.resize((canvas_width, canvas_height), getattr(Image, 'Resampling', Image).LANCZOS)
    image.putpalette([int(start + (end - start) * step / 255) for step in range(256)
                      for start, end in zip(bg_color[:3], end_color[:3])])
    image = image.convert('RGB')

    text_color = (255, 255, 255) if dark_mode else (0, 0, 0)
    outline_color = (0, 0, 0) if dark_mode else (255, 255, 255)
    draw = ImageDraw.Draw(image)
    for y, line, placements in text_rows:
        if placements is None:
            draw.text((PADDING, y), line, font=font, fill=text_color, stroke_width=1, stroke_fill=outline_color)
        else:
            # 整行先描边再填充，避免相邻字的描边盖住笔画。
            for xy, (stroke, _) in placements:
                image.paste(outline_color, xy, stroke)
            for xy, (_, ink) in placements:
                image.paste(text_color, xy, ink)

    output_dir = Path(utils.get_generate_image_dir())
    output_path = output_dir / f'lanota_{uuid.uuid4().hex[:10]}.webp'
    try:
        image.save(output_path, format='WEBP', quality=90, method=0)
        return str(output_path)
    except Exception:
        fallback_path = output_path.with_suffix('.png')
        image.save(fallback_path, format='PNG', optimize=True)
        return str(fallback_path)


def build_update_report(result: dict[str, Any]) -> str:
    message = '乐曲数据更新完成！\n'
    message += f'原有乐曲: {result.get("before", 0)}首\n'
    message += '\n【官网数据对标】\n'
    catalog_size = result.get('official_catalog_size')
    if catalog_size is not None:
        message += f'本轮已读取官方曲库: {catalog_size}首（包含国际服 API）\n'
    source_errors = result.get('official_source_errors') or []
    if source_errors:
        message += '部分官方曲库来源不可用: ' + '；'.join(str(error) for error in source_errors[:3]) + '\n'
    message += f'已匹配: {result.get("official_matched", 0)}首\n'
    message += f'Legacy 已匹配: {result.get("official_legacy_matched", 0)}首\n'
    message += f'本次更新官方字段: {result.get("official_updated", 0)}首\n'
    changed_fields = result.get('official_changed_fields') or {}
    message += f'官方 songId 写入/修正: {changed_fields.get("official_songid", 0)}首\n'
    message += f'官方定数写入/修正: {changed_fields.get("official_constant", 0)}首\n'
    unmatched_catalog = result.get('official_unmatched_catalog') or []
    if unmatched_catalog:
        message += f'官方目录中尚未对应本地: {len(unmatched_catalog)}首\n'
        for item in unmatched_catalog[:10]:
            message += f'• {item.get("songId", "?")} {item.get("title", "?")}\n'
    official_pending = result.get('official_pending') or []
    message += f'待人工确认: {len(official_pending)}首\n'
    if official_pending:
        for item in official_pending[:20]:
            chapter = item.get('chapter', '?')
            title = item.get('title', '?')
            reason = item.get('reason', '')
            message += f'• {chapter} {title}'
            if reason:
                message += f'：{reason}'
            message += '\n'

    missing_songs = result.get('missing_songs', 0)
    missing_updated = result.get('missing_updated', 0)
    missing_results = result.get('missing_results', [])

    message += '\n【缺失信息更新】\n'
    if missing_songs > 0:
        message += f'待更新: {missing_songs}首\n'
        message += f'成功更新: {missing_updated}首\n'
        if missing_results:
            message += '\n详细结果:\n'
            for item in missing_results:
                status = '✓' if item.get('success') else '✗'
                missing_text = ', '.join(str(field) for field in item.get('missing', [])) or '无'
                updated_text = ', '.join(str(field) for field in item.get('updated', [])) or '无'
                chapter = item.get('chapter', '')
                title = item.get('title', '')
                message += f'{status} {chapter} {title}'.rstrip() + '\n'
                message += f'  缺失: {missing_text}\n'
                message += f'  已更新: {updated_text}\n'
                if item.get('error'):
                    message += f'  原因: {item.get("error")}\n'
    else:
        message += '✓ 所有歌曲信息完整\n'

    message += '\n【新增乐曲】\n'
    message += f'新增: {result.get("added", 0)}首\n'
    added_titles = result.get('added_titles') or []
    if added_titles:
        message += '\n新增曲目:\n' + '\n'.join(str(title) for title in added_titles[:30])
        if len(added_titles) > 30:
            message += f'\n……共{len(added_titles)}首'
        cover_result = result.get('new_cover_result') or {}
        message += '\n\n【新曲曲绘】\n'
        message += f'处理成功: {cover_result.get("ready", 0)}/{cover_result.get("total", len(added_titles))}首\n'
        message += f'可用曲绘: {cover_result.get("images", 0)}张\n'
        message += f'2:1 自动校正: {cover_result.get("adjusted", 0)}张\n'
        message += f'失败: {cover_result.get("failed", 0)}首'
        failed_songs = [str(title) for title in (cover_result.get('failed_songs') or []) if str(title).strip()]
        if failed_songs:
            message += '\n失败歌曲: ' + '、'.join(failed_songs[:10])
            if len(failed_songs) > 10:
                message += f' 等{len(failed_songs)}首'
    message += f'\n\n【总计】\n当前总乐曲: {result.get("total", 0)}首'
    return message


def build_full_check_report(result: dict[str, Any]) -> str:
    """生成全量检测覆盖报告。"""
    apply_mode = bool(result.get('apply', False))
    message = '曲库全量覆盖完成！\n' if apply_mode else '曲库全量检测完成！\n'
    message += f'检测歌曲: {result.get("checked", 0)}首\n'
    if apply_mode:
        message += f'已覆盖更新: {result.get("updated", 0)}首\n'
    else:
        message += f'检测到变化: {result.get("updated", 0)}首\n'
    message += f'新增歌曲: {result.get("added", 0)}首\n'
    message += f'无变化: {result.get("unchanged", 0)}首\n'
    message += f'失败: {result.get("failed", 0)}首\n'
    message += f'官方 songId 匹配: {result.get("official_matched", 0)}首\n'
    message += f'Legacy songId 匹配: {result.get("official_legacy_matched", 0)}首\n'
    message += f'官方字段变化: {result.get("official_updated", 0)}首\n'
    official_pending = result.get('official_pending') or []
    message += f'官方匹配待确认: {len(official_pending)}首\n'
    if apply_mode:
        message += '说明: Fandom 覆盖元数据，官网数据覆盖已有歌曲及 Legacy 的官方 ID、难度和官方定数；新曲不自动匹配 ID。\n'
    else:
        message += '说明: 当前仅检测 Fandom/官网数据与本地差异及新增歌曲，未写入本地。\n'

    if official_pending:
        message += '\n【官方匹配待确认】\n'
        for item in official_pending[:20]:
            message += f'• {item.get("chapter", "?")} {item.get("title", "?")}\n'

    added_titles = [str(title) for title in (result.get('added_titles') or []) if str(title).strip()]
    if added_titles:
        message += '\n【新增歌曲】\n'
        for title in added_titles[:30]:
            message += f'• {title}\n'
        if len(added_titles) > 30:
            message += f'……共{len(added_titles)}首新增\n'

    changed_items = [
        item for item in (result.get('results') or [])
        if item.get('success') and item.get('changed')
    ]
    failed_items = [item for item in (result.get('results') or []) if not item.get('success')]

    if changed_items:
        message += '\n【已覆盖更新的曲目】\n' if apply_mode else '\n【检测到变化的曲目】\n'
        for item in changed_items[:40]:
            chapter = item.get('chapter') or '?'
            title = item.get('title') or '?'
            fields = ', '.join(str(field) for field in item.get('changed', [])[:12])
            more = '' if len(item.get('changed', [])) <= 12 else '...'
            message += f'• {chapter} {title}\n  字段: {fields}{more}\n'
        if len(changed_items) > 40:
            message += f'……共{len(changed_items)}首有变化\n'

    if failed_items:
        message += '\n【失败曲目】\n'
        for item in failed_items[:20]:
            chapter = item.get('chapter') or '?'
            title = item.get('title') or '?'
            err = item.get('error') or '未知错误'
            message += f'• {chapter} {title}\n  原因: {err}\n'
        if len(failed_items) > 20:
            message += f'……共{len(failed_items)}首失败\n'

    if apply_mode:
        message += f'\n当前总乐曲: {result.get("total", 0)}首'
    else:
        message += (
            f'\n当前本地总乐曲: {result.get("total", 0)}首\n'
            f'应用后预计总乐曲: {result.get("projected_total", result.get("total", 0))}首'
        )
    return message
