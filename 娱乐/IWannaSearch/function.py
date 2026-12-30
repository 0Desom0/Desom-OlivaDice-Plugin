# -*- encoding: utf-8 -*-
"""I Wanna Archive API 访问与结果整理。"""

import gzip
import heapq
import json
import math
import os
import random
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import OrderedDict, deque
from typing import Any, Callable, Deque, Dict, FrozenSet, List, Optional, Tuple

from . import config
from . import utils


function_module_note = 'I Wanna Archive API 查询模块。'
# 三个高亮色：序号橙红、评分天蓝、难度浅紫，深色卡片上都清楚且互不混淆
BSLASH = chr(92)  # 反斜杠；别写字面量，源码里的 	 会被当成制表符
MARK_COLOR_INDEX = "#FF6B35"
MARK_COLOR_RATING = "#4FC3F7"
MARK_COLOR_DIFFICULTY = "#C792EA"


def mark_text(text: str, color: str = MARK_COLOR_INDEX) -> str:
    r"""需要醒目标注的片段：语法统一收在这里，改一处就够。

    QQ 只认单层 \textcolor{...}{...}，再嵌 \text{} 会整段渲染失败；
    数学模式会吞空格，所以正文里的空格写成反斜杠加空格。
    """
    if not text:
        return ''
    escaped = str(text).replace('\\', '\\\\')
    for char in ('$', '{', '}', '_', '^', '&', '%', '#'):
        escaped = escaped.replace(char, '\\' + char)
    escaped = escaped.replace(' ', '\\' + ' ')
    return f'$' + BSLASH + f'textcolor{{{color}}}{{{escaped}}}$'


default_empty_text = '暂无'


class DownloadError(Exception):
    """下载阶段可安全展示给用户的错误。"""


def normalize_download_concurrency(value: Any) -> int:
    """把并发配置限制在允许范围内。"""
    try:
        normalized_value = int(value)
    except Exception:
        normalized_value = config.download_concurrency_default
    return max(
        config.download_concurrency_min,
        min(config.download_concurrency_max, normalized_value),
    )


class DownloadTaskManager(object):
    """只启动当前并发上限数量的后台任务，并支持运行期调整上限。"""

    def __init__(self, max_concurrency: int):
        self._lock = threading.RLock()
        self._pending_task_list: Deque[Callable[[], None]] = deque()
        self._active_count = 0
        self._max_concurrency = normalize_download_concurrency(max_concurrency)
        self._stopping = False

    def set_max_concurrency(self, max_concurrency: Any) -> int:
        """设置新的并发上限；已在执行的任务不会被强行中断。"""
        normalized_value = normalize_download_concurrency(max_concurrency)
        with self._lock:
            self._max_concurrency = normalized_value
            self._start_pending_tasks_locked()
        return normalized_value

    def get_status(self) -> Dict[str, int]:
        """返回当前活动数、排队数和并发上限。"""
        with self._lock:
            return {
                'active': self._active_count,
                'pending': len(self._pending_task_list),
                'max_concurrency': self._max_concurrency,
            }

    def submit(self, task: Callable[[], None]) -> Dict[str, Any]:
        """提交一个任务，并返回是否立即开始及排队位置。"""
        if not callable(task):
            raise TypeError('下载任务必须是可调用对象')

        with self._lock:
            if self._stopping:
                raise RuntimeError('下载任务管理器已停止')

            starts_immediately = self._active_count < self._max_concurrency and not self._pending_task_list
            self._pending_task_list.append(task)
            queue_position = 0 if starts_immediately else len(self._pending_task_list)
            self._start_pending_tasks_locked()
            return {
                'started': starts_immediately,
                'queue_position': queue_position,
            }

    def _start_pending_tasks_locked(self) -> None:
        while self._pending_task_list and self._active_count < self._max_concurrency:
            task = self._pending_task_list.popleft()
            self._active_count += 1
            try:
                worker_thread = threading.Thread(
                    target=self._run_task,
                    args=(task,),
                    name='IWannaDownload',
                    daemon=True,
                )
                worker_thread.start()
            except Exception:
                self._active_count -= 1
                self._pending_task_list.appendleft(task)
                break

    def _run_task(self, task: Callable[[], None]) -> None:
        try:
            task()
        except Exception:
            # 具体任务负责把异常写入插件日志，管理器只保证释放并发名额。
            pass
        finally:
            with self._lock:
                self._active_count = max(0, self._active_count - 1)
                self._start_pending_tasks_locked()

    def stop(self) -> None:
        """停止接受新任务并清空尚未开始的任务。"""
        with self._lock:
            self._stopping = True
            self._pending_task_list.clear()


download_task_manager = DownloadTaskManager(config.download_concurrency_default)


def set_download_concurrency(value: Any) -> int:
    """更新全局下载队列的并发上限。"""
    return download_task_manager.set_max_concurrency(value)


def safe_text(value: Any, default_value: str = '') -> str:
    try:
        text = str(value)
    except Exception:
        return default_value
    return text if text else default_value


def value_is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == '':
        return True
    return False


def normalize_base_url(base_url: str) -> str:
    source_url = safe_text(base_url, 'https://fangame-archive.com').strip()
    if not source_url:
        source_url = 'https://fangame-archive.com'
    return source_url.rstrip('/')


def _append_multi_param(
    result: List[tuple],
    api_key: str,
    value: Any,
    split_comma: bool = False,
    lowercase: bool = False,
) -> None:
    """把单个值或集合值展开追加为 URL 查询参数，跳过空字符串与 None。"""
    if isinstance(value, (list, tuple, set)):
        items = list(value)
    elif split_comma:
        items = safe_text(value).split(',')
    else:
        items = [value]

    for item in items:
        if item is None:
            continue
        item_str = safe_text(item).strip()
        if not item_str:
            continue
        if lowercase:
            item_str = item_str.lower()
        result.append((api_key, item_str))


def _append_scalar_param(result: List[tuple], api_key: str, value: Any) -> None:
    """透传标量参数；若传入集合则展开为多个同名参数，跳过空字符串与 None。"""
    if isinstance(value, (list, tuple, set)):
        for item in value:
            _append_scalar_param(result, api_key, item)
        return
    if value is None:
        return
    if isinstance(value, bool):
        result.append((api_key, 'true' if value else 'false'))
        return
    val = safe_text(value).strip()
    if val:
        result.append((api_key, val))


def _has_nonempty_param(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (list, tuple, set)):
        return any(item is not None and safe_text(item).strip() != '' for item in value)
    return safe_text(value).strip() != ''


def normalize_filter_params(params: Optional[Dict[str, Any]]) -> List[tuple]:
    """把各种灵活的过滤参数转换成 API 规范的 URL 参数元组列表。"""
    if not params:
        return []
    result: List[tuple] = []

    year_val = params.get('year')
    has_explicit_date = any(
        _has_nonempty_param(params.get(k))
        for k in ('date_from', 'from_date', 'start_date', 'date_to', 'to_date', 'end_date', 'date_in')
    )
    auto_date_from = ''
    auto_date_to = ''
    if year_val and not has_explicit_date:
        year_str = safe_text(year_val).strip()
        if re.fullmatch(r'\d{4}', year_str):
            auto_date_from = f'{year_str}-01-01'
            auto_date_to = f'{year_str}-12-31'

    multi_key_map = {
        'tag': ('tag', True, False),
        'tags': ('tag', True, False),
        'tag_not': ('tag_not', True, False),
        'tags_not': ('tag_not', True, False),
        'not_tag': ('tag_not', True, False),
        'not_tags': ('tag_not', True, False),
        'tag_all': ('tag_all', True, False),
        'tags_all': ('tag_all', True, False),
        'all_tag': ('tag_all', True, False),
        'all_tags': ('tag_all', True, False),
        'date_in': ('date_in', False, False),
        'date_not': ('date_not', False, False),
        'engine': ('engine', False, False),
        'engines': ('engine', False, False),
        'engine_not': ('engine_not', False, False),
        'engines_not': ('engine_not', False, False),
        'not_engine': ('engine_not', False, False),
        'not_engines': ('engine_not', False, False),
        'source': ('source', False, True),
        'sources': ('source', False, True),
        'source_not': ('source_not', False, True),
        'sources_not': ('source_not', False, True),
        'not_source': ('source_not', False, True),
        'not_sources': ('source_not', False, True),
    }

    scalar_key_map = {
        'q': 'q',
        'query': 'q',
        'name': 'q',
        'keyword': 'q',
        'title': 'title',
        'creator': 'creator',
        'id': 'id',
        'game_id': 'id',
        'date_from': 'date_from',
        'from_date': 'date_from',
        'start_date': 'date_from',
        'date_to': 'date_to',
        'to_date': 'date_to',
        'end_date': 'date_to',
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
        'source_id': 'source_id',
        'sort': 'sort',
        'order': 'order',
        'fields': 'fields',
    }

    for key, value in params.items():
        if value is None or key == 'year':
            continue
        key_lower = safe_text(key).strip().lower()
        if key_lower in multi_key_map:
            api_key, split_comma, lowercase = multi_key_map[key_lower]
            _append_multi_param(result, api_key, value, split_comma=split_comma, lowercase=lowercase)
        elif key_lower in scalar_key_map:
            _append_scalar_param(result, scalar_key_map[key_lower], value)
        elif key_lower in {'count', 'offset', 'limit'}:
            try:
                result.append((key_lower, int(value)))
            except Exception as exc:
                utils.info_log(utils.get_runtime_proc(), f'忽略无效整数参数 {key_lower}={value!r}: {exc}')

    if auto_date_from and not any(k == 'date_from' for k, _ in result):
        result.append(('date_from', auto_date_from))
    if auto_date_to and not any(k == 'date_to' for k, _ in result):
        result.append(('date_to', auto_date_to))

    return result


def build_query_url(endpoint_path: str, base_url: str, params: Optional[Dict[str, Any]] = None) -> str:
    base = normalize_base_url(base_url)
    endpoint = endpoint_path.strip('/')
    query_tuples = normalize_filter_params(params)
    if query_tuples:
        encoded_query = urllib.parse.urlencode(query_tuples)
        return f'{base}/{endpoint}?{encoded_query}'
    return f'{base}/{endpoint}'


def build_search_url(base_url: str, query_param: str, query_value: str) -> str:
    return build_query_url('api/search', base_url, {query_param: query_value})


def build_random_url(base_url: str, count: int = 1, tag: str = '', **filter_kwargs) -> str:
    params = dict(filter_kwargs)
    params['count'] = max(1, int(count))
    if tag:
        params['tag'] = tag
    return build_query_url('api/random', base_url, params)


def fetch_json(search_url: str, timeout_seconds: int) -> Dict[str, Any]:
    request = urllib.request.Request(
        search_url,
        headers={
            'User-Agent': 'IWannaSearch/1.0',
            'Accept-Encoding': 'gzip',
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response_object:
            raw_bytes = response_object.read()
            headers = getattr(response_object, 'headers', None)
            content_encoding = safe_text(headers.get('Content-Encoding', '')).strip().lower() if headers else ''
            if 'gzip' in content_encoding or raw_bytes[:2] == b'\x1f\x8b':
                raw_bytes = gzip.decompress(raw_bytes)
            charset = (headers.get_content_charset() if headers is not None else None) or 'utf-8'
        # UTF-8 响应直接交由 json.loads(bytes) 解析，避免 15-30 MB 临时解码字符串峰值
        if charset.lower().replace('_', '-') in ('utf-8', 'utf8'):
            try:
                parsed_data = json.loads(raw_bytes)
            except UnicodeDecodeError:
                parsed_data = json.loads(raw_bytes.decode('utf-8', errors='replace'))
        else:
            parsed_data = json.loads(raw_bytes.decode(charset, errors='replace'))
        if not isinstance(parsed_data, dict):
            raise ValueError('API 返回值不是 JSON 对象')
        return parsed_data
    except urllib.error.HTTPError as exception_object:
        err_msg = f'HTTP {exception_object.code}'
        try:
            err_bytes = exception_object.read()
            headers = getattr(exception_object, 'headers', None)
            content_encoding = safe_text(headers.get('Content-Encoding', '')).strip().lower() if headers else ''
            if 'gzip' in content_encoding or err_bytes[:2] == b'\x1f\x8b':
                err_bytes = gzip.decompress(err_bytes)
            charset = (headers.get_content_charset() if headers is not None else None) or 'utf-8'
            body = err_bytes.decode(charset, errors='replace')
            data = json.loads(body)
            if isinstance(data, dict):
                server_error = data.get('error')
                if server_error:
                    err_msg = f'{err_msg}：{server_error}'
                elif data.get('errors'):
                    err_msg = f'{err_msg}：{"; ".join(str(e) for e in data.get("errors", []))}'
        except Exception:
            pass
        raise ValueError(err_msg) from exception_object


def request_api_url(api_url: str, timeout_seconds: int) -> Dict[str, Any]:
    try:
        api_data = fetch_json(api_url, timeout_seconds)
    except urllib.error.HTTPError as exception_object:
        return {'ok': False, 'error': f'HTTP {exception_object.code}', 'results': [], 'count': 0}
    except urllib.error.URLError as exception_object:
        return {'ok': False, 'error': safe_text(exception_object.reason, '网络连接失败'), 'results': [], 'count': 0}
    except TimeoutError:
        return {'ok': False, 'error': '请求超时', 'results': [], 'count': 0}
    except ValueError as exception_object:
        return {'ok': False, 'error': safe_text(exception_object, 'API 错误'), 'results': [], 'count': 0}
    except Exception as exception_object:
        return {'ok': False, 'error': f'{type(exception_object).__name__}: {exception_object}', 'results': [], 'count': 0}

    if not api_data.get('success', False):
        error_text = api_data.get('error', 'API 返回 success=false')
        return {'ok': False, 'error': error_text, 'results': [], 'count': 0}

    results = api_data.get('results', [])
    if not isinstance(results, list):
        results = []
    normalized_results = [normalize_game_item(item) for item in results if isinstance(item, dict)]
    count_value = api_data.get('count', len(normalized_results))
    try:
        count = int(count_value)
    except Exception:
        count = len(normalized_results)
    if count < len(normalized_results):
        count = len(normalized_results)

    return {'ok': True, 'error': '', 'results': normalized_results, 'count': count}


INDEX_FIELDS = (
    'id,title,creator,tags,engine,release_date,rating,difficulty,'
    'rating_count,file_size,url,page_url,source,screenshots'
)

LOCAL_INDEX_ALLOWED_KEYS = {
    'q', 'title', 'creator', 'id',
    'tag', 'tag_all', 'tag_not',
    'engine', 'engine_not', 'has_engine',
    'date_from', 'date_to', 'date_in', 'date_not', 'has_date',
    'rating_min', 'rating_max',
    'difficulty_min', 'difficulty_max',
    'reviews_min', 'reviews_max',
    'size_min_mb', 'size_max_mb',
    'source', 'source_not', 'source_id',
    'sort', 'order', 'limit',
}

LOCAL_INDEX_ALIAS_MAP = {
    'query': 'q',
    'name': 'q',
    'keyword': 'q',
    'game_id': 'id',
    'tags': 'tag',
    'tags_all': 'tag_all',
    'all_tag': 'tag_all',
    'all_tags': 'tag_all',
    'tags_not': 'tag_not',
    'not_tag': 'tag_not',
    'not_tags': 'tag_not',
    'engines': 'engine',
    'engines_not': 'engine_not',
    'not_engine': 'engine_not',
    'not_engines': 'engine_not',
    'from_date': 'date_from',
    'start_date': 'date_from',
    'to_date': 'date_to',
    'end_date': 'date_to',
    'min_rating': 'rating_min',
    'max_rating': 'rating_max',
    'min_difficulty': 'difficulty_min',
    'max_difficulty': 'difficulty_max',
    'min_reviews': 'reviews_min',
    'max_reviews': 'reviews_max',
    'sources': 'source',
    'sources_not': 'source_not',
    'not_source': 'source_not',
    'not_sources': 'source_not',
}

LOCAL_INDEX_VALID_SORTS = {
    'id', 'title', 'creator', 'rating', 'difficulty', 'date', 'reviews', 'size', 'random',
}

_EMPTY_FSET: FrozenSet[int] = frozenset()
_INDEX_REFRESH_RETRY_BACKOFF_SECONDS = 300.0
_QUERY_CACHE_MAX_SIZE = 128

_stop_event = threading.Event()
_index_lock = threading.RLock()
_index_load_lock = threading.Lock()
_index_build_lock = threading.Lock()
_index_generation = 0
_index_cache: Dict[str, Any] = {
    'path': '',
    'built_at': 0.0,
    'count': 0,
    'items': [],
    'loaded': False,
    'mtime_ns': 0,
    'size': 0,
    'generation': 0,
    'snapshot': None,
}

_query_cache_lock = threading.Lock()
_query_cache: 'OrderedDict[tuple, Tuple[int, Tuple[int, ...]]]' = OrderedDict()

_async_refresh_lock = threading.Lock()
_async_refresh_running = False
_last_refresh_failed_at = 0.0

_warm_lock = threading.Lock()
_warm_running = False

_cleanup_lock = threading.Lock()
_cleanup_running = False


def reset_stop_event() -> None:
    """在插件启动/重载时清除停止信号。"""
    _stop_event.clear()


def signal_stop() -> None:
    """在插件保存/卸载时通知后台下载与刷新循环尽快退出。"""
    _stop_event.set()


def is_index_rebuilding() -> bool:
    """判断本地索引当前是否正在重建。"""
    with _async_refresh_lock:
        return _async_refresh_running or _index_build_lock.locked()


def _parse_optional_finite_float(raw_val: Any) -> Optional[float]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    try:
        num = float(raw_val)
    except Exception:
        return None
    return num if math.isfinite(num) else None


def _parse_optional_int(raw_val: Any) -> Optional[int]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    try:
        return int(raw_val)
    except Exception:
        return None


class LocalIndexSnapshot:
    """不可变的本地全库索引编译快照：提供 O(1) ID 查找、倒排候选收敛与预聚合统计。"""

    __slots__ = (
        'items',
        'built_at',
        'generation',
        'count',
        'catalog_size',
        'id_str',
        'id_int',
        'title_lower',
        'title_sort',
        'creator_lower',
        'creator_sort',
        'tags_lower',
        'tags_set',
        'search_blob',
        'engine_str',
        'engine_lower',
        'release_date',
        'date_sort',
        'year_str',
        'rating',
        'difficulty',
        'reviews',
        'reviews_sort',
        'file_size',
        'size_mb',
        'source_types',
        'source_ids',
        'by_id',
        '_dup_ids',
        'by_tag',
        'by_tag_sorted',
        'by_engine',
        'by_engine_sorted',
        'by_source',
        'by_source_id',
        'by_year',
        'tag_stats',
        'engine_stats',
        'date_stats',
    )

    def __init__(
        self,
        items: List[Dict[str, Any]],
        built_at: float,
        generation: int,
        id_str: Tuple[str, ...],
        id_int: Tuple[Optional[int], ...],
        title_lower: Tuple[str, ...],
        title_sort: Tuple[Optional[str], ...],
        creator_lower: Tuple[str, ...],
        creator_sort: Tuple[Optional[str], ...],
        tags_lower: Tuple[Tuple[str, ...], ...],
        tags_set: Tuple[FrozenSet[str], ...],
        search_blob: Tuple[str, ...],
        engine_str: Tuple[str, ...],
        engine_lower: Tuple[str, ...],
        release_date: Tuple[str, ...],
        date_sort: Tuple[Optional[str], ...],
        year_str: Tuple[str, ...],
        rating: Tuple[Optional[float], ...],
        difficulty: Tuple[Optional[float], ...],
        reviews: Tuple[Optional[float], ...],
        reviews_sort: Tuple[Optional[int], ...],
        file_size: Tuple[Optional[float], ...],
        size_mb: Tuple[Optional[float], ...],
        source_types: Tuple[FrozenSet[str], ...],
        source_ids: Tuple[FrozenSet[str], ...],
        by_id: Dict[str, int],
        dup_ids: Dict[str, Tuple[int, ...]],
        by_tag: Dict[str, FrozenSet[int]],
        by_tag_sorted: Dict[str, Tuple[int, ...]],
        by_engine: Dict[str, FrozenSet[int]],
        by_engine_sorted: Dict[str, Tuple[int, ...]],
        by_source: Dict[str, FrozenSet[int]],
        by_source_id: Dict[str, FrozenSet[int]],
        by_year: Dict[str, FrozenSet[int]],
        tag_stats: Tuple[Dict[str, Any], ...],
        engine_stats: Tuple[Dict[str, Any], ...],
        date_stats: Dict[str, Any],
    ) -> None:
        self.items = items
        self.built_at = built_at
        self.generation = generation
        self.count = len(items)
        self.catalog_size = len(items)
        self.id_str = id_str
        self.id_int = id_int
        self.title_lower = title_lower
        self.title_sort = title_sort
        self.creator_lower = creator_lower
        self.creator_sort = creator_sort
        self.tags_lower = tags_lower
        self.tags_set = tags_set
        self.search_blob = search_blob
        self.engine_str = engine_str
        self.engine_lower = engine_lower
        self.release_date = release_date
        self.date_sort = date_sort
        self.year_str = year_str
        self.rating = rating
        self.difficulty = difficulty
        self.reviews = reviews
        self.reviews_sort = reviews_sort
        self.file_size = file_size
        self.size_mb = size_mb
        self.source_types = source_types
        self.source_ids = source_ids
        self.by_id = by_id
        self._dup_ids = dup_ids
        self.by_tag = by_tag
        self.by_tag_sorted = by_tag_sorted
        self.by_engine = by_engine
        self.by_engine_sorted = by_engine_sorted
        self.by_source = by_source
        self.by_source_id = by_source_id
        self.by_year = by_year
        self.tag_stats = tag_stats
        self.engine_stats = engine_stats
        self.date_stats = date_stats

    @classmethod
    def from_items(cls, items: List[Dict[str, Any]], built_at: float, generation: int) -> 'LocalIndexSnapshot':
        n = len(items)
        id_str_list: List[str] = [''] * n
        id_int_list: List[Optional[int]] = [None] * n
        title_lower_list: List[str] = [''] * n
        title_sort_list: List[Optional[str]] = [None] * n
        creator_lower_list: List[str] = [''] * n
        creator_sort_list: List[Optional[str]] = [None] * n
        tags_lower_list: List[Tuple[str, ...]] = [()] * n
        tags_set_list: List[FrozenSet[str]] = [frozenset()] * n
        search_blob_list: List[str] = [''] * n
        engine_str_list: List[str] = [''] * n
        engine_lower_list: List[str] = [''] * n
        release_date_list: List[str] = [''] * n
        date_sort_list: List[Optional[str]] = [None] * n
        year_str_list: List[str] = [''] * n
        rating_list: List[Optional[float]] = [None] * n
        difficulty_list: List[Optional[float]] = [None] * n
        reviews_list: List[Optional[float]] = [None] * n
        reviews_sort_list: List[Optional[int]] = [None] * n
        file_size_list: List[Optional[float]] = [None] * n
        size_mb_list: List[Optional[float]] = [None] * n
        source_types_list: List[FrozenSet[str]] = [frozenset()] * n
        source_ids_list: List[FrozenSet[str]] = [frozenset()] * n

        by_id: Dict[str, int] = {}
        dup_ids_tmp: Dict[str, List[int]] = {}
        by_tag_tmp: Dict[str, List[int]] = {}
        by_engine_tmp: Dict[str, List[int]] = {}
        by_source_tmp: Dict[str, List[int]] = {}
        by_source_id_tmp: Dict[str, List[int]] = {}
        by_year_tmp: Dict[str, List[int]] = {}

        tag_display_counts: Dict[str, int] = {}
        tag_display_name: Dict[str, str] = {}
        engine_display_counts: Dict[str, int] = {}
        engine_display_name: Dict[str, str] = {}
        dated_count = 0
        undated_count = 0
        earliest_date = ''
        latest_date = ''

        mb_divisor = 1024.0 * 1024.0

        for i, item in enumerate(items):
            raw_id = item.get('id', '')
            sid = safe_text(raw_id).strip()
            id_str_list[i] = sid
            id_int_list[i] = _parse_optional_int(raw_id)
            if sid:
                if sid not in by_id:
                    by_id[sid] = i
                else:
                    if sid not in dup_ids_tmp:
                        dup_ids_tmp[sid] = [by_id[sid], i]
                    else:
                        dup_ids_tmp[sid].append(i)

            t_low = safe_text(item.get('title', '')).lower()
            title_lower_list[i] = t_low
            t_stripped = t_low.strip()
            title_sort_list[i] = t_stripped if t_stripped else None

            c_low = safe_text(item.get('creator', '')).lower()
            creator_lower_list[i] = c_low
            c_stripped = c_low.strip()
            creator_sort_list[i] = c_stripped if c_stripped else None

            raw_tags = item.get('tags')
            if isinstance(raw_tags, list) and raw_tags:
                t_list: List[str] = []
                seen_item_tags = set()
                for raw_t in raw_tags:
                    if value_is_empty(raw_t):
                        continue
                    t_clean = safe_text(raw_t).strip()
                    if not t_clean:
                        continue
                    t_key = t_clean.lower()
                    t_list.append(t_key)
                    if t_key not in seen_item_tags:
                        seen_item_tags.add(t_key)
                        bucket = by_tag_tmp.get(t_key)
                        if bucket is None:
                            by_tag_tmp[t_key] = [i]
                        else:
                            bucket.append(i)
                        tag_display_counts[t_key] = tag_display_counts.get(t_key, 0) + 1
                        if t_key not in tag_display_name:
                            tag_display_name[t_key] = t_clean
                tags_tuple = tuple(t_list)
                tags_lower_list[i] = tags_tuple
                tags_set_list[i] = frozenset(seen_item_tags)
                search_blob_list[i] = '\x00'.join((t_low, c_low) + tags_tuple)
            else:
                search_blob_list[i] = f'{t_low}\x00{c_low}'

            raw_engine = item.get('engine')
            eng_str = '' if raw_engine is None else safe_text(raw_engine).strip()
            eng_low = eng_str.lower()
            engine_str_list[i] = eng_str
            engine_lower_list[i] = eng_low
            if eng_low:
                bucket = by_engine_tmp.get(eng_low)
                if bucket is None:
                    by_engine_tmp[eng_low] = [i]
                else:
                    bucket.append(i)
                engine_display_counts[eng_low] = engine_display_counts.get(eng_low, 0) + 1
                if eng_low not in engine_display_name:
                    engine_display_name[eng_low] = eng_str

            raw_date = item.get('release_date')
            rel_date = '' if raw_date is None else safe_text(raw_date).strip()
            release_date_list[i] = rel_date
            date_sort_list[i] = rel_date if rel_date else None
            if rel_date:
                dated_count += 1
                if not earliest_date or rel_date < earliest_date:
                    earliest_date = rel_date
                if not latest_date or rel_date > latest_date:
                    latest_date = rel_date
                if len(rel_date) >= 4 and rel_date[:4].isdigit():
                    yr = rel_date[:4]
                    year_str_list[i] = yr
                    bucket = by_year_tmp.get(yr)
                    if bucket is None:
                        by_year_tmp[yr] = [i]
                    else:
                        bucket.append(i)
            else:
                undated_count += 1

            rating_list[i] = _parse_optional_finite_float(item.get('rating'))
            difficulty_list[i] = _parse_optional_finite_float(item.get('difficulty'))

            raw_reviews = item.get('rating_count')
            reviews_list[i] = _parse_optional_finite_float(raw_reviews)
            reviews_sort_list[i] = _parse_optional_int(raw_reviews)

            fsize = _parse_optional_finite_float(item.get('file_size'))
            file_size_list[i] = fsize
            size_mb_list[i] = (fsize / mb_divisor) if fsize is not None else None

            raw_src = item.get('source')
            if raw_src:
                s_types, s_ids = _extract_item_sources(item)
                if s_types:
                    fs_types = frozenset(s_types)
                    source_types_list[i] = fs_types
                    for st_key in fs_types:
                        bucket = by_source_tmp.get(st_key)
                        if bucket is None:
                            by_source_tmp[st_key] = [i]
                        else:
                            bucket.append(i)
                if s_ids:
                    fs_ids = frozenset(s_ids)
                    source_ids_list[i] = fs_ids
                    for sid_key in fs_ids:
                        bucket = by_source_id_tmp.get(sid_key)
                        if bucket is None:
                            by_source_id_tmp[sid_key] = [i]
                        else:
                            bucket.append(i)

        dup_ids = {k: tuple(v) for k, v in dup_ids_tmp.items()}
        by_tag = {k: frozenset(v) for k, v in by_tag_tmp.items()}
        by_tag_sorted = {k: tuple(v) for k, v in by_tag_tmp.items()}
        by_engine = {k: frozenset(v) for k, v in by_engine_tmp.items()}
        by_engine_sorted = {k: tuple(v) for k, v in by_engine_tmp.items()}
        by_source = {k: frozenset(v) for k, v in by_source_tmp.items()}
        by_source_id = {k: frozenset(v) for k, v in by_source_id_tmp.items()}
        by_year = {k: frozenset(v) for k, v in by_year_tmp.items()}

        tag_stats = tuple(
            {'tag': tag_display_name[k], 'count': cnt}
            for k, cnt in sorted(tag_display_counts.items(), key=lambda pair: (-pair[1], pair[0]))
        )
        engine_stats = tuple(
            {'engine': engine_display_name[k], 'count': cnt}
            for k, cnt in sorted(engine_display_counts.items(), key=lambda pair: (-pair[1], pair[0]))
        )
        by_year_stats = [
            {'year': yr, 'count': len(idx_list)}
            for yr, idx_list in sorted(by_year_tmp.items(), key=lambda pair: pair[0])
        ]
        date_stats = {
            'dated': dated_count,
            'undated': undated_count,
            'games_considered': n,
            'earliest': earliest_date or default_empty_text,
            'latest': latest_date or default_empty_text,
            'by_year': by_year_stats,
        }

        return cls(
            items=items,
            built_at=built_at,
            generation=generation,
            id_str=tuple(id_str_list),
            id_int=tuple(id_int_list),
            title_lower=tuple(title_lower_list),
            title_sort=tuple(title_sort_list),
            creator_lower=tuple(creator_lower_list),
            creator_sort=tuple(creator_sort_list),
            tags_lower=tuple(tags_lower_list),
            tags_set=tuple(tags_set_list),
            search_blob=tuple(search_blob_list),
            engine_str=tuple(engine_str_list),
            engine_lower=tuple(engine_lower_list),
            release_date=tuple(release_date_list),
            date_sort=tuple(date_sort_list),
            year_str=tuple(year_str_list),
            rating=tuple(rating_list),
            difficulty=tuple(difficulty_list),
            reviews=tuple(reviews_list),
            reviews_sort=tuple(reviews_sort_list),
            file_size=tuple(file_size_list),
            size_mb=tuple(size_mb_list),
            source_types=tuple(source_types_list),
            source_ids=tuple(source_ids_list),
            by_id=by_id,
            dup_ids=dup_ids,
            by_tag=by_tag,
            by_tag_sorted=by_tag_sorted,
            by_engine=by_engine,
            by_engine_sorted=by_engine_sorted,
            by_source=by_source,
            by_source_id=by_source_id,
            by_year=by_year,
            tag_stats=tag_stats,
            engine_stats=engine_stats,
            date_stats=date_stats,
        )


def get_index_path() -> str:
    """返回本地全库索引文件路径。"""
    return os.path.join(config.plugin_data_dir, 'cache', 'iwanna_index.json')


def get_index_meta_path(index_path: Optional[str] = None) -> str:
    """返回轻量级本地索引侧车元数据路径。"""
    target_dir = os.path.dirname(index_path) if index_path else os.path.join(config.plugin_data_dir, 'cache')
    return os.path.join(target_dir, 'iwanna_index.meta.json')


def _read_index_meta(index_path: str, mtime_ns: int, size: int) -> Optional[Dict[str, Any]]:
    """读取并校验与当前索引文件 (mtime_ns, size) 匹配的侧车元数据。"""
    meta_path = get_index_meta_path(index_path)
    try:
        with open(meta_path, 'rb') as f:
            meta = json.loads(f.read())
    except Exception:
        return None
    if not isinstance(meta, dict):
        return None
    if meta.get('mtime_ns') != mtime_ns or meta.get('size') != size:
        return None
    if not isinstance(meta.get('built_at'), (int, float)) or not isinstance(meta.get('count'), int):
        return None
    return meta


def _write_index_meta(index_path: str, built_at: float, count: int, mtime_ns: int, size: int) -> None:
    """原子写入轻量级索引侧车元数据。"""
    meta_path = get_index_meta_path(index_path)
    meta_payload = {
        'built_at': built_at,
        'count': count,
        'mtime_ns': mtime_ns,
        'size': size,
    }
    tmp_path = ''
    try:
        tmp_path = f'{meta_path}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp'
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(meta_payload, f, ensure_ascii=False, separators=(',', ':'))
            f.flush()
        os.replace(tmp_path, meta_path)
        tmp_path = ''
    except Exception as exc:
        utils.info_log(utils.get_runtime_proc(), f'写入索引元数据失败：{type(exc).__name__}: {exc}')
    finally:
        if tmp_path and os.path.exists(tmp_path):
            _remove_file(tmp_path)


def _get_index_refresh_hours() -> float:
    global_config = utils.load_global_config()
    try:
        hours = float(global_config.get('index_refresh_hours', 24))
    except Exception as exc:
        utils.info_log(utils.get_runtime_proc(), f'读取 index_refresh_hours 失败，使用默认值 24：{exc}')
        hours = 24.0
    return hours


def _get_index_build_timeout() -> int:
    global_config = utils.load_global_config()
    try:
        timeout = int(global_config.get('index_build_timeout_seconds', 180))
    except Exception as exc:
        utils.info_log(utils.get_runtime_proc(), f'读取 index_build_timeout_seconds 失败，使用默认值 180：{exc}')
        timeout = 180
    return max(10, timeout)


def _is_local_index_enabled() -> bool:
    global_config = utils.load_global_config()
    return bool(global_config.get('local_index_enable', True))


def _clear_query_cache() -> None:
    with _query_cache_lock:
        _query_cache.clear()


def _install_index_snapshot(
    index_path: str,
    items: List[Dict[str, Any]],
    built_at: float,
    mtime_ns: int,
    size: int,
) -> Dict[str, Any]:
    """编译不可变快照并原子切换内存缓存，清空旧代次查询缓存。"""
    global _index_generation
    with _index_lock:
        next_gen = _index_generation + 1
    snapshot = LocalIndexSnapshot.from_items(items, built_at, next_gen)
    entry = {
        'path': index_path,
        'built_at': built_at,
        'count': len(items),
        'items': items,
        'loaded': True,
        'mtime_ns': mtime_ns,
        'size': size,
        'generation': next_gen,
        'snapshot': snapshot,
    }
    with _index_lock:
        _index_generation = next_gen
        _index_cache.update(entry)
    _clear_query_cache()
    return entry


def _read_index_from_disk(index_path: str) -> Optional[Dict[str, Any]]:
    """从磁盘读取本地索引文件并校验基本结构（直接 bytes 解析减少内存峰值）。"""
    try:
        st = os.stat(index_path)
    except OSError:
        return None
    try:
        with open(index_path, 'rb') as f:
            data = json.loads(f.read())
        if not isinstance(data, dict):
            utils.error_log(utils.get_runtime_proc(), f'本地索引文件格式无效（非对象）：{index_path}')
            return None
        items = data.get('items')
        if not isinstance(items, list):
            utils.error_log(utils.get_runtime_proc(), f'本地索引文件缺少 items 列表：{index_path}')
            return None
        valid_items = [item for item in items if isinstance(item, dict)]
        try:
            built_at = float(data.get('built_at', 0) or 0)
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'本地索引 built_at 解析失败，按 0 处理：{exc}')
            built_at = 0.0
        return {
            'path': index_path,
            'built_at': built_at,
            'count': len(valid_items),
            'items': valid_items,
            'loaded': True,
            'mtime_ns': st.st_mtime_ns,
            'size': st.st_size,
        }
    except Exception as exc:
        utils.error_log(utils.get_runtime_proc(), f'读取本地索引文件失败 {index_path}：{type(exc).__name__}: {exc}')
        return None


def _get_cached_or_disk_entry() -> Optional[Dict[str, Any]]:
    """按 (path, mtime_ns, size) 获取编译好的内存快照；冷启动使用单飞锁避免并发重复读盘。"""
    index_path = get_index_path()
    try:
        st = os.stat(index_path)
    except OSError:
        return None

    sig_mtime = st.st_mtime_ns
    sig_size = st.st_size
    with _index_lock:
        if (
            _index_cache.get('loaded')
            and _index_cache.get('path') == index_path
            and _index_cache.get('mtime_ns') == sig_mtime
            and _index_cache.get('size') == sig_size
            and _index_cache.get('snapshot') is not None
        ):
            return dict(_index_cache)

    with _index_load_lock:
        try:
            st = os.stat(index_path)
        except OSError:
            return None
        sig_mtime = st.st_mtime_ns
        sig_size = st.st_size
        with _index_lock:
            if (
                _index_cache.get('loaded')
                and _index_cache.get('path') == index_path
                and _index_cache.get('mtime_ns') == sig_mtime
                and _index_cache.get('size') == sig_size
                and _index_cache.get('snapshot') is not None
            ):
                return dict(_index_cache)

        disk_entry = _read_index_from_disk(index_path)
        if disk_entry is None:
            return None
        return _install_index_snapshot(
            index_path=index_path,
            items=disk_entry['items'],
            built_at=disk_entry['built_at'],
            mtime_ns=disk_entry['mtime_ns'],
            size=disk_entry['size'],
        )


def _get_loaded_snapshot_for_stats() -> Optional[LocalIndexSnapshot]:
    """仅当本地索引开启且已载入内存并与磁盘一致时返回快照，避免统计接口阻塞读盘。"""
    if not _is_local_index_enabled():
        return None
    index_path = get_index_path()
    try:
        st = os.stat(index_path)
    except OSError:
        return None
    with _index_lock:
        snapshot = _index_cache.get('snapshot')
        if (
            snapshot is not None
            and _index_cache.get('loaded')
            and _index_cache.get('path') == index_path
            and _index_cache.get('mtime_ns') == st.st_mtime_ns
            and _index_cache.get('size') == st.st_size
        ):
            return snapshot
    return None


def index_is_stale() -> bool:
    """判断本地索引是否已超过刷新周期；绝不触发 15 MB 索引文件的同步解析。"""
    index_path = get_index_path()
    try:
        st = os.stat(index_path)
    except OSError:
        return True

    refresh_hours = _get_index_refresh_hours()
    if refresh_hours <= 0:
        return True

    built_at = 0.0
    with _index_lock:
        if (
            _index_cache.get('loaded')
            and _index_cache.get('path') == index_path
            and _index_cache.get('mtime_ns') == st.st_mtime_ns
            and _index_cache.get('size') == st.st_size
        ):
            built_at = float(_index_cache.get('built_at', 0) or 0)

    if built_at <= 0:
        meta = _read_index_meta(index_path, st.st_mtime_ns, st.st_size)
        if meta is not None:
            built_at = float(meta.get('built_at', 0) or 0)

    if built_at <= 0:
        # 未加载进内存且无侧车元数据时直接按文件 mtime 判断，避免阻塞主线程解析大文件
        built_at = float(st.st_mtime)

    if built_at <= 0:
        return True
    return (time.time() - built_at) > (refresh_hours * 3600.0)


def rebuild_index(base_url: str = '', timeout_seconds: Optional[int] = None) -> Dict[str, Any]:
    """同步请求 /api/all 构建本地索引并原子写盘（含侧车元数据与编译快照）。"""
    global _last_refresh_failed_at
    global_config = utils.load_global_config()
    target_base = normalize_base_url(base_url or global_config.get('api_base_url', config.api_default_base_url))
    if timeout_seconds is not None:
        try:
            target_timeout = max(5, int(timeout_seconds))
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'索引构建超时参数无效，改用配置默认值：{exc}')
            target_timeout = _get_index_build_timeout()
    else:
        target_timeout = _get_index_build_timeout()

    query_url = build_query_url(
        'api/all',
        target_base,
        {'limit': 0, 'fields': INDEX_FIELDS},
    )

    with _index_build_lock:
        if _stop_event.is_set():
            return {'ok': False, 'items': [], 'count': 0, 'built_at': 0, 'error': '插件正在停止，已取消索引构建'}
        tmp_path = ''
        try:
            data = fetch_json(query_url, target_timeout)
            if _stop_event.is_set():
                return {'ok': False, 'items': [], 'count': 0, 'built_at': 0, 'error': '插件正在停止，已取消索引构建'}
            if not data.get('success', False):
                err_msg = safe_text(data.get('error', 'API 返回 success=false'))
                utils.error_log(utils.get_runtime_proc(), f'构建本地索引失败：{err_msg}')
                return {'ok': False, 'items': [], 'count': 0, 'built_at': 0, 'error': err_msg}

            raw_results = data.get('results', [])
            if not isinstance(raw_results, list):
                err_msg = 'API 返回的 results 不是列表'
                utils.error_log(utils.get_runtime_proc(), f'构建本地索引失败：{err_msg}')
                return {'ok': False, 'items': [], 'count': 0, 'built_at': 0, 'error': err_msg}

            items = [item for item in raw_results if isinstance(item, dict)]
            built_at = int(time.time())
            count = len(items)
            payload = {
                'built_at': built_at,
                'count': count,
                'items': items,
            }

            index_path = get_index_path()
            cache_dir = os.path.dirname(index_path)
            os.makedirs(cache_dir, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(prefix='iwanna_index_', suffix='.tmp', dir=cache_dir)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as tmp_file:
                    json.dump(payload, tmp_file, ensure_ascii=False, separators=(',', ':'))
                    tmp_file.flush()
                os.replace(tmp_path, index_path)
                tmp_path = ''
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    _remove_file(tmp_path)

            st = os.stat(index_path)
            _write_index_meta(index_path, float(built_at), count, st.st_mtime_ns, st.st_size)
            _install_index_snapshot(
                index_path=index_path,
                items=items,
                built_at=float(built_at),
                mtime_ns=st.st_mtime_ns,
                size=st.st_size,
            )
            with _async_refresh_lock:
                _last_refresh_failed_at = 0.0

            utils.info_log(utils.get_runtime_proc(), f'本地索引构建完成：共 {count} 条。')
            return {'ok': True, 'items': items, 'count': count, 'built_at': built_at, 'error': ''}
        except Exception as exc:
            err_msg = f'{type(exc).__name__}: {safe_text(exc)}'
            utils.error_log(utils.get_runtime_proc(), f'构建本地索引异常：{err_msg}')
            return {'ok': False, 'items': [], 'count': 0, 'built_at': 0, 'error': err_msg}


def load_index(force: bool = False) -> Dict[str, Any]:
    """加载本地索引：内存缓存 -> 磁盘 -> 重建。"""
    if not force:
        entry = _get_cached_or_disk_entry()
        if entry is not None:
            return {
                'ok': True,
                'items': entry['items'],
                'count': entry['count'],
                'built_at': entry['built_at'],
                'error': '',
            }
    return rebuild_index()


def warm_index_async() -> None:
    """在后台线程将磁盘索引预读并编译进内存，绝不在调用线程做磁盘 I/O。"""
    global _warm_running
    if _stop_event.is_set() or not _is_local_index_enabled():
        return
    index_path = get_index_path()
    with _index_lock:
        if (
            _index_cache.get('loaded') and _index_cache.get('path') == index_path
            and _index_cache.get('snapshot') is not None
        ):
            return
    with _warm_lock:
        if _warm_running:
            return
        _warm_running = True

    def _worker() -> None:
        global _warm_running
        try:
            if _stop_event.is_set():
                return
            entry = _get_cached_or_disk_entry()
            if entry:
                utils.info_log(
                    utils.get_runtime_proc(),
                    f'本地索引已预读入内存：{len(entry.get("items") or [])} 条',
                )
        except Exception as exc:  # noqa: BLE001
            utils.error_log(utils.get_runtime_proc(), f'预读本地索引失败：{type(exc).__name__}: {exc}')
        finally:
            with _warm_lock:
                _warm_running = False

    try:
        threading.Thread(target=_worker, name='IWannaIndexWarm', daemon=True).start()
    except Exception as exc:  # noqa: BLE001
        with _warm_lock:
            _warm_running = False
        utils.error_log(utils.get_runtime_proc(), f'启动索引预读线程失败：{type(exc).__name__}: {exc}')


def maybe_refresh_index_async(force: bool = False) -> None:
    """在后台线程按需刷新本地索引；失败后自动退避 5 分钟，避免心跳高频打挂远端 API。"""
    global _async_refresh_running
    if _stop_event.is_set() or not _is_local_index_enabled():
        return
    if not force:
        with _async_refresh_lock:
            if (
                _last_refresh_failed_at > 0.0
                and (time.time() - _last_refresh_failed_at) < _INDEX_REFRESH_RETRY_BACKOFF_SECONDS
            ):
                return
        if not index_is_stale():
            return

    with _async_refresh_lock:
        if _async_refresh_running or _index_build_lock.locked():
            return
        _async_refresh_running = True

    def _worker() -> None:
        global _async_refresh_running, _last_refresh_failed_at
        try:
            if _stop_event.is_set():
                return
            utils.info_log(utils.get_runtime_proc(), '开始后台刷新本地游戏索引...')
            res = rebuild_index()
            with _async_refresh_lock:
                if res.get('ok', False):
                    _last_refresh_failed_at = 0.0
                else:
                    _last_refresh_failed_at = time.time()
        except Exception as exc:
            with _async_refresh_lock:
                _last_refresh_failed_at = time.time()
            utils.error_log(utils.get_runtime_proc(), f'后台刷新本地索引失败：{type(exc).__name__}: {exc}')
        finally:
            with _async_refresh_lock:
                _async_refresh_running = False

    try:
        worker = threading.Thread(target=_worker, name='IWannaIndexRefresh', daemon=True)
        worker.start()
    except Exception as exc:
        with _async_refresh_lock:
            _async_refresh_running = False
        utils.error_log(utils.get_runtime_proc(), f'启动本地索引刷新线程失败：{type(exc).__name__}: {exc}')


def cleanup_orphan_files_async(max_age_seconds: float = 6 * 3600.0) -> None:
    """后台非阻塞清理超时残留的索引临时文件与下载临时文件。"""
    global _cleanup_running
    if _stop_event.is_set():
        return
    with _cleanup_lock:
        if _cleanup_running:
            return
        _cleanup_running = True

    data_dir = config.plugin_data_dir

    def _worker() -> None:
        global _cleanup_running
        try:
            now_ts = time.time()
            cutoff = now_ts - max(0.0, float(max_age_seconds))
            cache_dir = os.path.join(data_dir, 'cache')
            if os.path.isdir(cache_dir):
                try:
                    for name in os.listdir(cache_dir):
                        if _stop_event.is_set():
                            return
                        if not (name.startswith('iwanna_index_') and name.endswith('.tmp')):
                            continue
                        full_path = os.path.join(cache_dir, name)
                        try:
                            if os.path.isfile(full_path) and os.path.getmtime(full_path) < cutoff:
                                os.remove(full_path)
                        except OSError:
                            continue
                except OSError:
                    pass

            if os.path.isdir(data_dir):
                try:
                    sub_names = os.listdir(data_dir)
                except OSError:
                    sub_names = []
                for sub_name in sub_names:
                    if _stop_event.is_set():
                        return
                    dl_dir = os.path.join(
                        data_dir, sub_name, config.storage_folder_name, config.download_temp_folder_name,
                    )
                    if not os.path.isdir(dl_dir):
                        continue
                    try:
                        for name in os.listdir(dl_dir):
                            if _stop_event.is_set():
                                return
                            if not name.startswith('iwanna_'):
                                continue
                            full_path = os.path.join(dl_dir, name)
                            try:
                                if os.path.isfile(full_path) and os.path.getmtime(full_path) < cutoff:
                                    os.remove(full_path)
                            except OSError:
                                continue
                    except OSError:
                        continue
        finally:
            with _cleanup_lock:
                _cleanup_running = False

    try:
        threading.Thread(target=_worker, name='IWannaOrphanCleanup', daemon=True).start()
    except Exception:
        with _cleanup_lock:
            _cleanup_running = False


def get_index_status() -> Dict[str, Any]:
    """获取本地索引状态摘要，优先使用内存或侧车元数据，避免无谓解析大文件。"""
    index_path = get_index_path()
    try:
        st = os.stat(index_path)
        exists = True
        size_bytes = st.st_size
    except OSError:
        st = None
        exists = False
        size_bytes = 0

    count = 0
    built_at = 0.0
    if exists and st is not None:
        matched_mem = False
        with _index_lock:
            if (
                _index_cache.get('loaded')
                and _index_cache.get('path') == index_path
                and _index_cache.get('mtime_ns') == st.st_mtime_ns
                and _index_cache.get('size') == st.st_size
            ):
                count = int(_index_cache.get('count', 0))
                built_at = float(_index_cache.get('built_at', 0) or 0)
                matched_mem = True
        if not matched_mem:
            meta = _read_index_meta(index_path, st.st_mtime_ns, st.st_size)
            if meta is not None:
                count = int(meta.get('count', 0))
                built_at = float(meta.get('built_at', 0) or 0)
            else:
                entry = _get_cached_or_disk_entry()
                if entry:
                    count = int(entry.get('count', 0))
                    built_at = float(entry.get('built_at', 0) or 0)
    return {
        'enabled': _is_local_index_enabled(),
        'exists': exists,
        'count': count,
        'built_at': built_at,
        'size_mb': size_bytes / 1024.0 / 1024.0,
        'stale': index_is_stale(),
    }


def _collect_str_list(value: Any, split_comma: bool = False, lowercase: bool = False) -> List[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        raw_items = list(value)
    elif split_comma:
        raw_items = safe_text(value).split(',')
    else:
        raw_items = [value]
    out: List[str] = []
    for item in raw_items:
        if item is None:
            continue
        s = safe_text(item).strip()
        if not s:
            continue
        if lowercase:
            s = s.lower()
        out.append(s)
    return out


def _parse_bool_filter(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    s = safe_text(value).strip().lower()
    if s in {'true', '1', 'yes', 'on'}:
        return True
    if s in {'false', '0', 'no', 'off'}:
        return False
    return None


def _parse_float_filter(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    s = safe_text(value).strip()
    if not s:
        return None
    val = float(s)
    if not math.isfinite(val):
        raise ValueError('非有限数值')
    return val


def _normalize_date_bound(bound: str, is_end: bool) -> str:
    s = bound.strip()
    if not s:
        return ''
    if re.fullmatch(r'\d{4}', s):
        return f'{s}-12-31' if is_end else f'{s}-01-01'
    if re.fullmatch(r'\d{4}-\d{2}', s):
        return f'{s}-31' if is_end else f'{s}-01'
    return s


def _parse_date_range_expr(expr: str) -> tuple:
    text = safe_text(expr).strip()
    if ':' in text:
        start_raw, _, end_raw = text.partition(':')
    else:
        start_raw, end_raw = text, text
    return _normalize_date_bound(start_raw, False), _normalize_date_bound(end_raw, True)


def _date_in_bounds(rel_date: str, start_bound: str, end_bound: str) -> bool:
    if start_bound and rel_date < start_bound:
        return False
    if end_bound and rel_date > end_bound:
        return False
    return True


def _match_numeric_bounds(raw_val: Any, min_val: Optional[float], max_val: Optional[float], divisor: float = 1.0) -> bool:
    if min_val is None and max_val is None:
        return True
    if raw_val is None or isinstance(raw_val, bool):
        return False
    try:
        num = float(raw_val) / divisor
    except Exception as exc:
        utils.info_log(utils.get_runtime_proc(), f'索引数值字段解析失败，已排除：{raw_val!r} ({exc})')
        return False
    if not math.isfinite(num):
        return False
    if min_val is not None and num < min_val:
        return False
    if max_val is not None and num > max_val:
        return False
    return True


def _extract_item_sources(item: Dict[str, Any]) -> tuple:
    source_types = set()
    source_ids = set()
    for src in (item.get('source') or []):
        if not isinstance(src, dict):
            continue
        s_type = safe_text(src.get('type', '')).strip().lower()
        s_site = safe_text(src.get('site', '')).strip().lower()
        s_url = safe_text(src.get('url', '')).strip().lower()
        s_id = safe_text(src.get('id', '')).strip()
        if s_type:
            source_types.add(s_type)
        if s_site:
            source_types.add(s_site)
        if 'delicious-fruit' in s_url or 'delicious' in s_site:
            source_types.add('df')
        if 'iwannawiki' in s_url or 'wiki' in s_site:
            source_types.add('wiki')
        if s_id:
            source_ids.add(s_id)
    return source_types, source_ids


def _prepare_local_filters(filters: Optional[Dict[str, Any]]) -> tuple:
    """将输入 filters 规范化并检查是否全部可由本地索引求值。"""
    if not filters:
        return True, {}
    normalized: Dict[str, Any] = {}
    for key, value in filters.items():
        if value is None:
            continue
        key_lower = safe_text(key).strip().lower()
        if not key_lower:
            continue
        if key_lower == 'year':
            normalized['year'] = value
            continue
        mapped = LOCAL_INDEX_ALIAS_MAP.get(key_lower, key_lower)
        if mapped not in LOCAL_INDEX_ALLOWED_KEYS:
            return False, {}
        normalized[mapped] = value

    year_val = normalized.pop('year', None)
    has_explicit_date = any(
        _has_nonempty_param(normalized.get(k)) for k in ('date_from', 'date_to', 'date_in')
    )
    if year_val is not None and not has_explicit_date:
        year_str = safe_text(year_val).strip()
        if year_str:
            if not re.fullmatch(r'\d{4}', year_str):
                return False, {}
            normalized['date_from'] = f'{year_str}-01-01'
            normalized['date_to'] = f'{year_str}-12-31'

    sort_val = safe_text(normalized.get('sort', '')).strip().lower()
    if sort_val and sort_val not in LOCAL_INDEX_VALID_SORTS:
        return False, {}

    # 布尔/数值参数无法解析时回落 API，保持报错或边界语义一致
    for bool_key in ('has_engine', 'has_date'):
        if bool_key in normalized and _has_nonempty_param(normalized[bool_key]):
            if _parse_bool_filter(normalized[bool_key]) is None:
                return False, {}

    for num_key in (
        'rating_min', 'rating_max',
        'difficulty_min', 'difficulty_max',
        'reviews_min', 'reviews_max',
        'size_min_mb', 'size_max_mb',
    ):
        if num_key in normalized and _has_nonempty_param(normalized[num_key]):
            try:
                _parse_float_filter(normalized[num_key])
            except Exception as exc:
                utils.info_log(utils.get_runtime_proc(), f'过滤参数 {num_key}={normalized[num_key]!r} 非有效数字，回落 API：{exc}')
                return False, {}

    return True, normalized


def _canonicalize_filters(filters: Dict[str, Any]) -> tuple:
    """把已规范化的查询条件转成可哈希键，供确定性查询结果 LRU 缓存使用。"""
    parts = []
    for key in sorted(filters.keys()):
        val = filters[key]
        if isinstance(val, (list, tuple)):
            parts.append((key, tuple(safe_text(v) for v in val)))
        elif isinstance(val, set):
            parts.append((key, tuple(sorted(safe_text(v) for v in val))))
        else:
            parts.append((key, safe_text(val)))
    return tuple(parts)


def _filter_snapshot_indices(snapshot: LocalIndexSnapshot, filters: Dict[str, Any]) -> Optional[Tuple[int, ...]]:
    """在编译快照上利用倒排索引收敛候选集并返回升序下标元组；返回 None 表示全量命中。"""
    q_lower = safe_text(filters.get('q', '')).strip().lower()
    title_lower = safe_text(filters.get('title', '')).strip().lower()
    creator_lower = safe_text(filters.get('creator', '')).strip().lower()
    target_ids = set(_collect_str_list(filters.get('id'), split_comma=True))

    tags_any = _collect_str_list(filters.get('tag'), split_comma=True, lowercase=True)
    tags_all = _collect_str_list(filters.get('tag_all'), split_comma=True, lowercase=True)
    tags_not = set(_collect_str_list(filters.get('tag_not'), split_comma=True, lowercase=True))

    engines_any = set(_collect_str_list(filters.get('engine'), split_comma=False, lowercase=True))
    engines_not = set(_collect_str_list(filters.get('engine_not'), split_comma=False, lowercase=True))
    has_engine = (
        _parse_bool_filter(filters.get('has_engine'))
        if _has_nonempty_param(filters.get('has_engine')) else None
    )

    has_date = _parse_bool_filter(filters.get('has_date')) if _has_nonempty_param(filters.get('has_date')) else None
    date_from = _normalize_date_bound(safe_text(filters.get('date_from', '')), False)
    date_to = _normalize_date_bound(safe_text(filters.get('date_to', '')), True)
    date_in_ranges = [_parse_date_range_expr(expr) for expr in _collect_str_list(filters.get('date_in'))]
    date_not_ranges = [_parse_date_range_expr(expr) for expr in _collect_str_list(filters.get('date_not'))]
    has_date_range_filter = bool(date_from or date_to or date_in_ranges or date_not_ranges)

    rating_min = _parse_float_filter(filters.get('rating_min'))
    rating_max = _parse_float_filter(filters.get('rating_max'))
    difficulty_min = _parse_float_filter(filters.get('difficulty_min'))
    difficulty_max = _parse_float_filter(filters.get('difficulty_max'))
    reviews_min = _parse_float_filter(filters.get('reviews_min'))
    reviews_max = _parse_float_filter(filters.get('reviews_max'))
    size_min_mb = _parse_float_filter(filters.get('size_min_mb'))
    size_max_mb = _parse_float_filter(filters.get('size_max_mb'))

    sources_any = set(_collect_str_list(filters.get('source'), split_comma=False, lowercase=True))
    sources_not = set(_collect_str_list(filters.get('source_not'), split_comma=False, lowercase=True))
    source_ids_req = set(_collect_str_list(filters.get('source_id'), split_comma=True))

    has_numeric_filter = (
        rating_min is not None or rating_max is not None
        or difficulty_min is not None or difficulty_max is not None
        or reviews_min is not None or reviews_max is not None
        or size_min_mb is not None or size_max_mb is not None
    )
    has_post_filter = (
        bool(q_lower) or bool(title_lower) or bool(creator_lower)
        or has_engine is not None or has_date is not None
        or has_date_range_filter or has_numeric_filter
    )
    has_neg_index_filter = bool(tags_not or engines_not or sources_not)
    has_pos_index_filter = bool(
        target_ids or tags_any or tags_all or engines_any or sources_any or source_ids_req
    )

    # 1. 空条件快速路径：直接表示全量命中，无需分配下标列表
    if not (has_post_filter or has_neg_index_filter or has_pos_index_filter):
        return None

    # 2. 单 ID 精确查找快速路径：O(1)
    if (
        len(target_ids) == 1
        and not (has_post_filter or has_neg_index_filter)
        and not (tags_any or tags_all or engines_any or sources_any or source_ids_req)
    ):
        tid = next(iter(target_ids))
        dup = snapshot._dup_ids.get(tid)
        if dup is not None:
            return dup
        idx = snapshot.by_id.get(tid)
        return (idx,) if idx is not None else ()

    # 3. 单标签快速路径：O(1) 返回预排序元组
    if (
        len(tags_any) == 1
        and not (has_post_filter or has_neg_index_filter)
        and not (target_ids or tags_all or engines_any or sources_any or source_ids_req)
    ):
        return snapshot.by_tag_sorted.get(tags_any[0], ())

    # 4. 单引擎快速路径：O(1) 返回预排序元组
    if (
        len(engines_any) == 1
        and not (has_post_filter or has_neg_index_filter)
        and not (target_ids or tags_any or tags_all or sources_any or source_ids_req)
    ):
        return snapshot.by_engine_sorted.get(next(iter(engines_any)), ())

    # 5. 纯关键词 q 搜索快速路径：利用 \x00 拼接串走 C 级子串匹配
    if (
        q_lower
        and '\x00' not in q_lower
        and not (title_lower or creator_lower or has_engine is not None or has_date is not None
                 or has_date_range_filter or has_numeric_filter
                 or has_neg_index_filter or has_pos_index_filter)
    ):
        return tuple(i for i, blob in enumerate(snapshot.search_blob) if q_lower in blob)

    # 6. 通用路径：优先用倒排索引求交/并/差收敛候选集
    candidates: Optional[set] = None

    def _intersect(idx_set: FrozenSet[int]) -> bool:
        nonlocal candidates
        if not idx_set:
            candidates = set()
            return False
        if candidates is None:
            candidates = set(idx_set)
        else:
            candidates.intersection_update(idx_set)
        return bool(candidates)

    if target_ids:
        id_hits: List[int] = []
        for tid in target_ids:
            dup = snapshot._dup_ids.get(tid)
            if dup is not None:
                id_hits.extend(dup)
            else:
                hit = snapshot.by_id.get(tid)
                if hit is not None:
                    id_hits.append(hit)
        if not id_hits:
            return ()
        candidates = set(id_hits)

    for tag_key in tags_all:
        if not _intersect(snapshot.by_tag.get(tag_key, _EMPTY_FSET)):
            return ()

    if tags_any:
        if len(tags_any) == 1:
            if not _intersect(snapshot.by_tag.get(tags_any[0], _EMPTY_FSET)):
                return ()
        else:
            union_tags: set = set()
            for tag_key in tags_any:
                union_tags.update(snapshot.by_tag.get(tag_key, _EMPTY_FSET))
            if not union_tags:
                return ()
            if candidates is None:
                candidates = union_tags
            else:
                candidates.intersection_update(union_tags)
                if not candidates:
                    return ()

    if engines_any:
        if len(engines_any) == 1:
            if not _intersect(snapshot.by_engine.get(next(iter(engines_any)), _EMPTY_FSET)):
                return ()
        else:
            union_eng: set = set()
            for eng_key in engines_any:
                union_eng.update(snapshot.by_engine.get(eng_key, _EMPTY_FSET))
            if not union_eng:
                return ()
            if candidates is None:
                candidates = union_eng
            else:
                candidates.intersection_update(union_eng)
                if not candidates:
                    return ()

    if sources_any:
        union_src: set = set()
        for src_key in sources_any:
            union_src.update(snapshot.by_source.get(src_key, _EMPTY_FSET))
        if not union_src:
            return ()
        if candidates is None:
            candidates = union_src
        else:
            candidates.intersection_update(union_src)
            if not candidates:
                return ()

    if source_ids_req:
        union_sid: set = set()
        for sid_key in source_ids_req:
            union_sid.update(snapshot.by_source_id.get(sid_key, _EMPTY_FSET))
        if not union_sid:
            return ()
        if candidates is None:
            candidates = union_sid
        else:
            candidates.intersection_update(union_sid)
            if not candidates:
                return ()

    # 若 date_from 与 date_to 均含 4 位年份，先按年份倒排收敛候选集
    if (
        date_from and date_to
        and len(date_from) >= 4 and date_from[:4].isdigit()
        and len(date_to) >= 4 and date_to[:4].isdigit()
    ):
        y_start = date_from[:4]
        y_end = date_to[:4]
        if y_start > y_end:
            return ()
        union_years: set = set()
        for yr, yr_set in snapshot.by_year.items():
            if y_start <= yr <= y_end:
                union_years.update(yr_set)
        if not union_years:
            return ()
        if candidates is None:
            candidates = union_years
        else:
            candidates.intersection_update(union_years)
            if not candidates:
                return ()

    if candidates is not None:
        for tag_key in tags_not:
            exc_set = snapshot.by_tag.get(tag_key)
            if exc_set:
                candidates.difference_update(exc_set)
                if not candidates:
                    return ()
        for eng_key in engines_not:
            exc_set = snapshot.by_engine.get(eng_key)
            if exc_set:
                candidates.difference_update(exc_set)
                if not candidates:
                    return ()
        for src_key in sources_not:
            exc_set = snapshot.by_source.get(src_key)
            if exc_set:
                candidates.difference_update(exc_set)
                if not candidates:
                    return ()

        ordered_candidates = sorted(candidates)
        if not has_post_filter:
            return tuple(ordered_candidates)
        iter_indices: Any = ordered_candidates
        need_neg_check = False
    else:
        iter_indices = range(snapshot.count)
        need_neg_check = has_neg_index_filter

    s_blobs = snapshot.search_blob
    s_titles = snapshot.title_lower
    s_creators = snapshot.creator_lower
    s_tags_lower = snapshot.tags_lower
    s_tags_set = snapshot.tags_set
    s_engines = snapshot.engine_str
    s_engines_low = snapshot.engine_lower
    s_dates = snapshot.release_date
    s_ratings = snapshot.rating
    s_diffs = snapshot.difficulty
    s_reviews = snapshot.reviews
    s_sizes_mb = snapshot.size_mb
    s_sources = snapshot.source_types
    q_has_nul = '\x00' in q_lower

    matched_indices: List[int] = []
    for i in iter_indices:
        if need_neg_check:
            if tags_not and not s_tags_set[i].isdisjoint(tags_not):
                continue
            if engines_not and s_engines_low[i] in engines_not:
                continue
            if sources_not and not s_sources[i].isdisjoint(sources_not):
                continue

        if q_lower:
            if q_has_nul:
                if (
                    q_lower not in s_titles[i]
                    and q_lower not in s_creators[i]
                    and not any(q_lower in t for t in s_tags_lower[i])
                ):
                    continue
            elif q_lower not in s_blobs[i]:
                continue
        if title_lower and title_lower not in s_titles[i]:
            continue
        if creator_lower and creator_lower not in s_creators[i]:
            continue

        if has_engine is not None:
            if has_engine and not s_engines[i]:
                continue
            if not has_engine and s_engines[i]:
                continue

        if has_date is not None or has_date_range_filter:
            rel_date = s_dates[i]
            if has_date is True and not rel_date:
                continue
            if has_date is False and rel_date:
                continue
            if has_date_range_filter:
                if not rel_date:
                    continue
                if (date_from or date_to) and not _date_in_bounds(rel_date, date_from, date_to):
                    continue
                if date_in_ranges and not any(_date_in_bounds(rel_date, s, e) for s, e in date_in_ranges):
                    continue
                if date_not_ranges and any(_date_in_bounds(rel_date, s, e) for s, e in date_not_ranges):
                    continue

        if rating_min is not None or rating_max is not None:
            v = s_ratings[i]
            if v is None or (rating_min is not None and v < rating_min) or (rating_max is not None and v > rating_max):
                continue
        if difficulty_min is not None or difficulty_max is not None:
            v = s_diffs[i]
            if (
                v is None or (difficulty_min is not None and v < difficulty_min)
                or (difficulty_max is not None and v > difficulty_max)
            ):
                continue
        if reviews_min is not None or reviews_max is not None:
            v = s_reviews[i]
            if (
                v is None or (reviews_min is not None and v < reviews_min)
                or (reviews_max is not None and v > reviews_max)
            ):
                continue
        if size_min_mb is not None or size_max_mb is not None:
            v = s_sizes_mb[i]
            if (
                v is None or (size_min_mb is not None and v < size_min_mb)
                or (size_max_mb is not None and v > size_max_mb)
            ):
                continue

        matched_indices.append(i)

    return tuple(matched_indices)


def _filter_local_items(items: List[Dict[str, Any]], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    """按 API 语义对本地索引记录列表执行纯内存过滤（命中缓存快照时走编译索引）。"""
    with _index_lock:
        snapshot = _index_cache.get('snapshot')
    if snapshot is not None and items is snapshot.items:
        indices = _filter_snapshot_indices(snapshot, filters)
        if indices is None:
            return list(snapshot.items)
        return [snapshot.items[i] for i in indices]

    q_lower = safe_text(filters.get('q', '')).strip().lower()
    title_lower = safe_text(filters.get('title', '')).strip().lower()
    creator_lower = safe_text(filters.get('creator', '')).strip().lower()
    target_ids = set(_collect_str_list(filters.get('id'), split_comma=True))

    tags_any = _collect_str_list(filters.get('tag'), split_comma=True, lowercase=True)
    tags_all = _collect_str_list(filters.get('tag_all'), split_comma=True, lowercase=True)
    tags_not = set(_collect_str_list(filters.get('tag_not'), split_comma=True, lowercase=True))

    engines_any = set(_collect_str_list(filters.get('engine'), split_comma=False, lowercase=True))
    engines_not = set(_collect_str_list(filters.get('engine_not'), split_comma=False, lowercase=True))
    has_engine = (
        _parse_bool_filter(filters.get('has_engine'))
        if _has_nonempty_param(filters.get('has_engine')) else None
    )

    has_date = _parse_bool_filter(filters.get('has_date')) if _has_nonempty_param(filters.get('has_date')) else None
    date_from = _normalize_date_bound(safe_text(filters.get('date_from', '')), False)
    date_to = _normalize_date_bound(safe_text(filters.get('date_to', '')), True)
    date_in_ranges = [_parse_date_range_expr(expr) for expr in _collect_str_list(filters.get('date_in'))]
    date_not_ranges = [_parse_date_range_expr(expr) for expr in _collect_str_list(filters.get('date_not'))]
    has_date_range_filter = bool(date_from or date_to or date_in_ranges or date_not_ranges)

    rating_min = _parse_float_filter(filters.get('rating_min'))
    rating_max = _parse_float_filter(filters.get('rating_max'))
    difficulty_min = _parse_float_filter(filters.get('difficulty_min'))
    difficulty_max = _parse_float_filter(filters.get('difficulty_max'))
    reviews_min = _parse_float_filter(filters.get('reviews_min'))
    reviews_max = _parse_float_filter(filters.get('reviews_max'))
    size_min_mb = _parse_float_filter(filters.get('size_min_mb'))
    size_max_mb = _parse_float_filter(filters.get('size_max_mb'))

    sources_any = set(_collect_str_list(filters.get('source'), split_comma=False, lowercase=True))
    sources_not = set(_collect_str_list(filters.get('source_not'), split_comma=False, lowercase=True))
    source_ids_req = set(_collect_str_list(filters.get('source_id'), split_comma=True))

    matched: List[Dict[str, Any]] = []
    for item in items:
        if target_ids and safe_text(item.get('id', '')).strip() not in target_ids:
            continue

        item_title = safe_text(item.get('title', '')).lower()
        item_creator = safe_text(item.get('creator', '')).lower()
        raw_tags = item.get('tags') if isinstance(item.get('tags'), list) else []
        item_tags_lower = [safe_text(t).strip().lower() for t in raw_tags if not value_is_empty(t)]
        item_tags_set = set(item_tags_lower)

        if q_lower:
            if (
                q_lower not in item_title
                and q_lower not in item_creator
                and not any(q_lower in t for t in item_tags_lower)
            ):
                continue
        if title_lower and title_lower not in item_title:
            continue
        if creator_lower and creator_lower not in item_creator:
            continue

        if tags_any and not any(t in item_tags_set for t in tags_any):
            continue
        if tags_all and not all(t in item_tags_set for t in tags_all):
            continue
        if tags_not and any(t in item_tags_set for t in tags_not):
            continue

        raw_engine = item.get('engine')
        engine_str = '' if raw_engine is None else safe_text(raw_engine).strip()
        engine_lower = engine_str.lower()
        if has_engine is True and not engine_str:
            continue
        if has_engine is False and engine_str:
            continue
        if engines_any and (not engine_str or engine_lower not in engines_any):
            continue
        if engines_not and engine_lower in engines_not:
            continue

        raw_date = item.get('release_date')
        rel_date = '' if raw_date is None else safe_text(raw_date).strip()
        if has_date is True and not rel_date:
            continue
        if has_date is False and rel_date:
            continue
        if has_date_range_filter:
            if not rel_date:
                continue
            if (date_from or date_to) and not _date_in_bounds(rel_date, date_from, date_to):
                continue
            if date_in_ranges and not any(_date_in_bounds(rel_date, s, e) for s, e in date_in_ranges):
                continue
            if date_not_ranges and any(_date_in_bounds(rel_date, s, e) for s, e in date_not_ranges):
                continue

        if not _match_numeric_bounds(item.get('rating'), rating_min, rating_max):
            continue
        if not _match_numeric_bounds(item.get('difficulty'), difficulty_min, difficulty_max):
            continue
        if not _match_numeric_bounds(item.get('rating_count'), reviews_min, reviews_max):
            continue
        if not _match_numeric_bounds(item.get('file_size'), size_min_mb, size_max_mb, divisor=1024.0 * 1024.0):
            continue

        if sources_any or sources_not or source_ids_req:
            item_sources, item_source_ids = _extract_item_sources(item)
            if sources_any and not any(src in item_sources for src in sources_any):
                continue
            if sources_not and any(src in item_sources for src in sources_not):
                continue
            if source_ids_req and not any(sid in item_source_ids for sid in source_ids_req):
                continue

        matched.append(item)

    return matched


def _extract_sort_key(item: Dict[str, Any], sort_field: str):
    if sort_field == 'id':
        try:
            return int(item.get('id'))
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'索引排序字段 id 解析失败：{item.get("id")!r} ({exc})')
            return None
    if sort_field == 'title':
        val = safe_text(item.get('title', '')).strip().lower()
        return val if val else None
    if sort_field == 'creator':
        val = safe_text(item.get('creator', '')).strip().lower()
        return val if val else None
    if sort_field == 'rating':
        val = item.get('rating')
        if val is None or isinstance(val, bool):
            return None
        try:
            num = float(val)
            return num if math.isfinite(num) else None
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'索引排序字段 rating 解析失败：{val!r} ({exc})')
            return None
    if sort_field == 'difficulty':
        val = item.get('difficulty')
        if val is None or isinstance(val, bool):
            return None
        try:
            num = float(val)
            return num if math.isfinite(num) else None
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'索引排序字段 difficulty 解析失败：{val!r} ({exc})')
            return None
    if sort_field == 'date':
        val = item.get('release_date')
        s = '' if val is None else safe_text(val).strip()
        return s if s else None
    if sort_field == 'reviews':
        val = item.get('rating_count')
        if val is None or isinstance(val, bool):
            return None
        try:
            return int(val)
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'索引排序字段 rating_count 解析失败：{val!r} ({exc})')
            return None
    if sort_field == 'size':
        val = item.get('file_size')
        if val is None or isinstance(val, bool):
            return None
        try:
            num = float(val)
            return num if math.isfinite(num) else None
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'索引排序字段 file_size 解析失败：{val!r} ({exc})')
            return None
    return None


def _sort_local_items(items: List[Dict[str, Any]], sort_field: str, order: str) -> List[Dict[str, Any]]:
    if not sort_field:
        return items
    if sort_field == 'random':
        shuffled = list(items)
        random.shuffle(shuffled)
        return shuffled

    reverse = safe_text(order).strip().lower() == 'desc'
    with_key = []
    without_key = []
    for item in items:
        key = _extract_sort_key(item, sort_field)
        if key is None:
            without_key.append(item)
        else:
            with_key.append((key, item))
    with_key.sort(key=lambda pair: pair[0], reverse=reverse)
    return [pair[1] for pair in with_key] + without_key


def _sort_snapshot_indices(
    snapshot: LocalIndexSnapshot,
    indices: Optional[Tuple[int, ...]],
    sort_field: str,
    order: str,
    limit_val: int,
) -> Tuple[int, Tuple[int, ...]]:
    """在编译快照上对匹配下标排序并切片；优先使用 random.sample 与 heapq top-K 减少全量排序开销。"""
    total_count = snapshot.count if indices is None else len(indices)
    if total_count == 0:
        return 0, ()

    if not sort_field:
        if indices is None:
            end = total_count if limit_val == 0 else min(limit_val, total_count)
            return total_count, tuple(range(end))
        return total_count, indices if limit_val == 0 else indices[:limit_val]

    if sort_field == 'random':
        if limit_val > 0 and limit_val < total_count:
            pool = range(snapshot.count) if indices is None else indices
            return total_count, tuple(random.sample(pool, limit_val))
        shuffled = list(range(snapshot.count)) if indices is None else list(indices)
        random.shuffle(shuffled)
        return total_count, tuple(shuffled)

    sort_col_map = {
        'id': (snapshot.id_int, True),
        'title': (snapshot.title_sort, False),
        'creator': (snapshot.creator_sort, False),
        'rating': (snapshot.rating, True),
        'difficulty': (snapshot.difficulty, True),
        'date': (snapshot.date_sort, False),
        'reviews': (snapshot.reviews_sort, True),
        'size': (snapshot.file_size, True),
    }
    col_info = sort_col_map.get(sort_field)
    if col_info is None:
        if indices is None:
            end = total_count if limit_val == 0 else min(limit_val, total_count)
            return total_count, tuple(range(end))
        return total_count, indices if limit_val == 0 else indices[:limit_val]

    col_values, is_numeric = col_info
    reverse = safe_text(order).strip().lower() == 'desc'
    iter_src = range(snapshot.count) if indices is None else indices

    with_key: List[tuple] = []
    without_key: List[int] = []
    for i in iter_src:
        key = col_values[i]
        if key is None:
            without_key.append(i)
        else:
            with_key.append((key, i))

    # 仅需前 K 条且 K 远小于匹配总数时采用 heapq top-K，同时保持与稳定排序一致的下标顺序
    use_heap = 0 < limit_val and len(with_key) > 64 and limit_val * 4 < len(with_key)
    if use_heap:
        if not reverse:
            top_pairs = heapq.nsmallest(limit_val, with_key)
            ordered = [idx for _k, idx in top_pairs]
        elif is_numeric:
            top_pairs = heapq.nsmallest(limit_val, ((-k, idx) for k, idx in with_key))
            ordered = [idx for _neg_k, idx in top_pairs]
        else:
            top_pairs = heapq.nlargest(limit_val, with_key, key=lambda pair: (pair[0], -pair[1]))
            ordered = [idx for _k, idx in top_pairs]
        if len(ordered) < limit_val and without_key:
            ordered.extend(without_key[: limit_val - len(ordered)])
        return total_count, tuple(ordered)

    with_key.sort(key=lambda pair: pair[0], reverse=reverse)
    ordered = [idx for _k, idx in with_key]
    if without_key:
        ordered.extend(without_key)
    if limit_val > 0:
        ordered = ordered[:limit_val]
    return total_count, tuple(ordered)


def _clone_game_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """轻量克隆单条游戏记录，避免调用方修改污染编译快照或查询缓存。"""
    copied = dict(item)
    tags = copied.get('tags')
    if isinstance(tags, list):
        copied['tags'] = list(tags)
    shots = copied.get('screenshots')
    if isinstance(shots, list):
        copied['screenshots'] = list(shots)
    sources = copied.get('source')
    if isinstance(sources, list):
        copied['source'] = [dict(s) if isinstance(s, dict) else s for s in sources]
    return copied


def _materialize_snapshot_items(snapshot: LocalIndexSnapshot, sliced_indices: Tuple[int, ...]) -> List[Dict[str, Any]]:
    """返回结果副本，避免调用方修改污染编译快照或查询缓存。"""
    items = snapshot.items
    if len(sliced_indices) <= 200:
        return [_clone_game_item(items[i]) for i in sliced_indices]
    return [dict(items[i]) for i in sliced_indices]


def search_local_index(filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """基于本地索引执行纯本地过滤、排序与限量截取，返回原始记录副本。"""
    entry = _get_cached_or_disk_entry()
    if entry is None:
        return {'ok': False, 'error': '本地索引不可用', 'results': [], 'count': 0}

    ok, normalized = _prepare_local_filters(filters)
    if not ok:
        return {'ok': False, 'error': '包含不支持本地求值的过滤参数', 'results': [], 'count': 0}

    sort_field = safe_text(normalized.get('sort', '')).strip().lower()
    order = safe_text(normalized.get('order', 'asc')).strip().lower()

    limit_val = 100
    if 'limit' in normalized and _has_nonempty_param(normalized.get('limit')):
        try:
            parsed_limit = int(normalized['limit'])
            if parsed_limit >= 0:
                limit_val = parsed_limit
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'本地索引 limit 参数无效，使用默认 100：{exc}')

    snapshot: Optional[LocalIndexSnapshot] = entry.get('snapshot')
    if snapshot is None:
        matched = _filter_local_items(entry['items'], normalized)
        sorted_items = _sort_local_items(matched, sort_field, order)
        total_count = len(sorted_items)
        sliced = sorted_items if limit_val == 0 else sorted_items[:limit_val]
        return {
            'ok': True,
            'error': '',
            'results': (
                [utils._clone_value(item) for item in sliced] if len(sliced) <= 200
                else [dict(item) for item in sliced]
            ),
            'count': total_count,
        }

    is_deterministic = sort_field != 'random'
    cache_key = None
    if is_deterministic:
        cache_key = (snapshot.generation, _canonicalize_filters(normalized), limit_val)
        with _query_cache_lock:
            cached = _query_cache.get(cache_key)
            if cached is not None:
                _query_cache.move_to_end(cache_key)
                return {
                    'ok': True,
                    'error': '',
                    'results': _materialize_snapshot_items(snapshot, cached[1]),
                    'count': cached[0],
                }

    indices = _filter_snapshot_indices(snapshot, normalized)
    total_count, sliced_indices = _sort_snapshot_indices(snapshot, indices, sort_field, order, limit_val)

    if is_deterministic and cache_key is not None:
        with _query_cache_lock:
            _query_cache[cache_key] = (total_count, sliced_indices)
            _query_cache.move_to_end(cache_key)
            while len(_query_cache) > _QUERY_CACHE_MAX_SIZE:
                _query_cache.popitem(last=False)

    return {
        'ok': True,
        'error': '',
        'results': _materialize_snapshot_items(snapshot, sliced_indices),
        'count': total_count,
    }


def random_local_index(count: int = 1, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """基于本地索引按条件随机抽样，返回原始记录副本；空条件 O(k) 直接抽样。"""
    entry = _get_cached_or_disk_entry()
    if entry is None:
        return {'ok': False, 'error': '本地索引不可用', 'results': [], 'count': 0}

    ok, normalized = _prepare_local_filters(filters)
    if not ok:
        return {'ok': False, 'error': '包含不支持本地求值的过滤参数', 'results': [], 'count': 0}

    req_count = max(1, int(count))
    snapshot: Optional[LocalIndexSnapshot] = entry.get('snapshot')
    if snapshot is not None:
        indices = _filter_snapshot_indices(snapshot, normalized)
        if indices is None:
            total_count = snapshot.count
            if total_count <= 0:
                return {'ok': True, 'error': '', 'results': [], 'count': 0}
            sampled_raw = random.sample(snapshot.items, min(req_count, total_count))
            return {
                'ok': True,
                'error': '',
                'results': [utils._clone_value(item) for item in sampled_raw],
                'count': total_count,
            }
        total_count = len(indices)
        if total_count <= 0:
            return {'ok': True, 'error': '', 'results': [], 'count': 0}
        sampled_indices = tuple(random.sample(indices, min(req_count, total_count)))
        return {
            'ok': True,
            'error': '',
            'results': _materialize_snapshot_items(snapshot, sampled_indices),
            'count': total_count,
        }

    matched = _filter_local_items(entry['items'], normalized)
    total_count = len(matched)
    sampled = random.sample(matched, min(req_count, total_count)) if total_count > 0 else []
    return {
        'ok': True,
        'error': '',
        'results': [utils._clone_value(item) for item in sampled],
        'count': total_count,
    }


def _try_local_search(filters: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not _is_local_index_enabled():
        return None
    can_eval, normalized = _prepare_local_filters(filters)
    if not can_eval:
        return None
    # 后台重建期间继续使用上一份不可变快照服务查询，不因 _index_build_lock 退化打远端 API
    if _get_cached_or_disk_entry() is None:
        return None
    local_res = search_local_index(normalized)
    if not local_res.get('ok', False):
        return None
    return {
        'ok': True,
        'error': '',
        'results': [normalize_game_item(item) for item in local_res.get('results', [])],
        'count': local_res.get('count', 0),
    }


def _try_local_random(count: int, filters: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not _is_local_index_enabled():
        return None
    can_eval, normalized = _prepare_local_filters(filters)
    if not can_eval:
        return None
    # 后台重建期间继续使用上一份不可变快照服务随机抽样
    if _get_cached_or_disk_entry() is None:
        return None
    local_res = random_local_index(count, normalized)
    if not local_res.get('ok', False):
        return None
    return {
        'ok': True,
        'error': '',
        'results': [normalize_game_item(item) for item in local_res.get('results', [])],
        'count': local_res.get('count', 0),
    }


def request_search(
    query_param_or_filters: Any,
    query_value: Any = None,
    base_url: Any = '',
    timeout_seconds: int = 10,
) -> Dict[str, Any]:
    if isinstance(query_param_or_filters, dict):
        filters = dict(query_param_or_filters)
        if query_value is not None:
            # 3 参数位置调用：request_search(filters, base_url, timeout_seconds)
            target_base = safe_text(query_value)
            target_timeout = base_url if (base_url != '' and base_url is not None) else timeout_seconds
        else:
            # 关键字调用：request_search(filters, base_url=..., timeout_seconds=...)
            target_base = safe_text(base_url)
            target_timeout = timeout_seconds
        try:
            target_timeout = int(target_timeout)
        except Exception as exc:
            utils.info_log(utils.get_runtime_proc(), f'解析搜索超时失败，使用默认值 10：{exc}')
            target_timeout = 10
    else:
        filters = {safe_text(query_param_or_filters): query_value}
        target_base = safe_text(base_url)
        target_timeout = timeout_seconds

    try:
        local_payload = _try_local_search(filters)
        if local_payload is not None:
            return local_payload
    except Exception as exc:
        utils.error_log(utils.get_runtime_proc(), f'本地索引搜索异常，回落 API：{type(exc).__name__}: {exc}')

    search_url = build_query_url('api/search', target_base, filters)
    return request_api_url(search_url, target_timeout)


def search_by_id(game_id: str, base_url: str, timeout_seconds: int) -> Dict[str, Any]:
    return request_search('id', safe_text(game_id).strip(), base_url, timeout_seconds)


def search_by_name(game_name: str, base_url: str, timeout_seconds: int, **filter_kwargs) -> Dict[str, Any]:
    filters = dict(filter_kwargs)
    safe_name = safe_text(game_name).strip()
    if safe_name:
        filters['q'] = safe_name
    return request_search(filters, base_url, timeout_seconds)


def search_catalog(filters: Dict[str, Any], base_url: str, timeout_seconds: int) -> Dict[str, Any]:
    return request_search(filters, base_url, timeout_seconds)


def random_games(count: int = 1, tag: str = '', base_url: str = '', timeout_seconds: int = 10, **filter_kwargs) -> Dict[str, Any]:
    req_count = max(1, int(count))
    local_filters = dict(filter_kwargs)
    if tag:
        local_filters['tag'] = tag
    try:
        local_payload = _try_local_random(req_count, local_filters)
        if local_payload is not None:
            return local_payload
    except Exception as exc:
        utils.error_log(utils.get_runtime_proc(), f'本地索引随机异常，回落 API：{type(exc).__name__}: {exc}')

    params = dict(local_filters)
    params['count'] = req_count
    return request_api_url(build_query_url('api/random', base_url, params), timeout_seconds)


def fetch_catalog_all(base_url: str, timeout_seconds: int, **filter_kwargs) -> Dict[str, Any]:
    # 本地快照已就绪且仅含 limit 参数时直接复用本地全库统计，保留远端回退
    if not filter_kwargs or set(filter_kwargs.keys()) <= {'limit'}:
        snapshot = _get_loaded_snapshot_for_stats()
        if snapshot is not None:
            raw_limit = filter_kwargs.get('limit', 100)
            try:
                limit_val = max(0, int(raw_limit))
            except Exception:
                limit_val = 100
            raw_slice = snapshot.items if limit_val == 0 else snapshot.items[:limit_val]
            normalized = [normalize_game_item(item) for item in raw_slice]
            return {
                'ok': True,
                'error': '',
                'catalog_size': snapshot.catalog_size,
                'total': snapshot.catalog_size,
                'count': len(normalized),
                'results': normalized,
            }

    query_url = build_query_url('api/all', base_url, filter_kwargs)
    try:
        data = fetch_json(query_url, timeout_seconds)
    except Exception as exc:
        return {'ok': False, 'error': safe_text(exc), 'results': [], 'count': 0, 'catalog_size': 0, 'total': 0}
    if not data.get('success', False):
        return {'ok': False, 'error': safe_text(data.get('error', 'API 返回 success=false')), 'results': [], 'count': 0, 'catalog_size': 0, 'total': 0}
    results = data.get('results', [])
    if not isinstance(results, list):
        results = []
    normalized = [normalize_game_item(item) for item in results if isinstance(item, dict)]
    return {
        'ok': True,
        'error': '',
        'catalog_size': int(data.get('catalog_size', len(normalized))),
        'total': int(data.get('total', len(normalized))),
        'count': int(data.get('count', len(normalized))),
        'results': normalized,
    }


def fetch_tags(base_url: str, timeout_seconds: int, **filter_kwargs) -> Dict[str, Any]:
    if not filter_kwargs:
        snapshot = _get_loaded_snapshot_for_stats()
        if snapshot is not None:
            return {
                'ok': True,
                'error': '',
                'count': len(snapshot.tag_stats),
                'tags': [dict(item) for item in snapshot.tag_stats],
            }

    query_url = build_query_url('api/tag', base_url, filter_kwargs)
    try:
        data = fetch_json(query_url, timeout_seconds)
    except Exception as exc:
        return {'ok': False, 'error': safe_text(exc), 'tags': [], 'count': 0}
    if not data.get('success', False):
        return {'ok': False, 'error': safe_text(data.get('error', 'API 返回 success=false')), 'tags': [], 'count': 0}
    tags = data.get('tags', [])
    if not isinstance(tags, list):
        tags = []
    return {
        'ok': True,
        'error': '',
        'count': int(data.get('count', len(tags))),
        'tags': tags,
    }


def fetch_engines(base_url: str, timeout_seconds: int, **filter_kwargs) -> Dict[str, Any]:
    if not filter_kwargs:
        snapshot = _get_loaded_snapshot_for_stats()
        if snapshot is not None:
            return {
                'ok': True,
                'error': '',
                'count': len(snapshot.engine_stats),
                'engines': [dict(item) for item in snapshot.engine_stats],
            }

    query_url = build_query_url('api/engine', base_url, filter_kwargs)
    try:
        data = fetch_json(query_url, timeout_seconds)
    except Exception as exc:
        return {'ok': False, 'error': safe_text(exc), 'engines': [], 'count': 0}
    if not data.get('success', False):
        return {'ok': False, 'error': safe_text(data.get('error', 'API 返回 success=false')), 'engines': [], 'count': 0}
    engines = data.get('engines', [])
    if not isinstance(engines, list):
        engines = []
    return {
        'ok': True,
        'error': '',
        'count': int(data.get('count', len(engines))),
        'engines': engines,
    }


def fetch_release_dates(base_url: str, timeout_seconds: int, **filter_kwargs) -> Dict[str, Any]:
    if not filter_kwargs:
        snapshot = _get_loaded_snapshot_for_stats()
        if snapshot is not None:
            date_stats = snapshot.date_stats
            return {
                'ok': True,
                'error': '',
                'dated': int(date_stats.get('dated', 0)),
                'undated': int(date_stats.get('undated', 0)),
                'games_considered': int(date_stats.get('games_considered', 0)),
                'earliest': safe_text(date_stats.get('earliest', default_empty_text), default_empty_text),
                'latest': safe_text(date_stats.get('latest', default_empty_text), default_empty_text),
                'by_year': [dict(item) for item in date_stats.get('by_year', [])],
            }

    query_url = build_query_url('api/releasedate', base_url, filter_kwargs)
    try:
        data = fetch_json(query_url, timeout_seconds)
    except Exception as exc:
        return {'ok': False, 'error': safe_text(exc), 'dated': 0, 'undated': 0, 'earliest': default_empty_text, 'latest': default_empty_text, 'by_year': []}
    if not data.get('success', False):
        return {'ok': False, 'error': safe_text(data.get('error', 'API 返回 success=false')), 'dated': 0, 'undated': 0, 'earliest': default_empty_text, 'latest': default_empty_text, 'by_year': []}
    return {
        'ok': True,
        'error': '',
        'dated': int(data.get('dated', 0)),
        'undated': int(data.get('undated', 0)),
        'games_considered': int(data.get('games_considered', 0)),
        'earliest': safe_text(data.get('earliest', default_empty_text), default_empty_text),
        'latest': safe_text(data.get('latest', default_empty_text), default_empty_text),
        'by_year': data.get('by_year', []) if isinstance(data.get('by_year'), list) else [],
    }


def parse_file_size_bytes(value: Any) -> Optional[int]:
    """解析 API 或 HTTP 头中的字节数；非正数和非有限值视为无效。"""
    if value_is_empty(value) or isinstance(value, bool):
        return None
    try:
        numeric_value = float(value)
    except Exception:
        return None
    if not math.isfinite(numeric_value) or numeric_value <= 0:
        return None
    integer_value = int(numeric_value)
    if numeric_value != integer_value:
        return None
    return integer_value


def build_download_file_name(game_item: Dict[str, Any]) -> str:
    """从下载 URL 生成安全的群文件名，避免把路径片段直接带入本地文件名。"""
    game_id = safe_text(game_item.get('id', 'iwanna')).strip() or 'iwanna'
    download_url = safe_text(game_item.get('url', '')).strip()
    url_name = os.path.basename(urllib.parse.unquote(urllib.parse.urlsplit(download_url).path))
    extension = os.path.splitext(url_name)[1]
    if not re.fullmatch(r'\.[A-Za-z0-9]{1,12}', extension):
        extension = '.zip'

    title = safe_text(game_item.get('title', '')).strip()
    file_stem = f'{game_id}_{title}' if title else game_id
    file_stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', file_stem).rstrip(' .')
    file_stem = file_stem[:140] or game_id
    return f'{file_stem}{extension.lower()}'


def validate_download_item(game_item: Dict[str, Any], max_file_size_bytes: int) -> Dict[str, Any]:
    """在发起下载前校验 API 给出的 URL 和文件大小。"""
    if not isinstance(game_item, dict):
        return {'ok': False, 'error_key': 'invalid_item', 'error': 'API 返回的游戏数据无效。'}

    download_url = safe_text(game_item.get('url', '')).strip()
    parsed_url = urllib.parse.urlsplit(download_url)
    if parsed_url.scheme not in {'http', 'https'} or not parsed_url.netloc:
        return {'ok': False, 'error_key': 'url_missing', 'error': 'API 未返回可下载链接。'}

    file_size = parse_file_size_bytes(game_item.get('file_size'))
    if file_size is None:
        return {'ok': False, 'error_key': 'size_unknown', 'error': 'API 未返回有效的文件大小。'}
    if file_size >= max_file_size_bytes:
        return {
            'ok': False,
            'error_key': 'too_large',
            'error': f'文件大小为 {format_file_size(file_size)}，必须小于 200 MB。',
            'file_size': file_size,
        }

    return {
        'ok': True,
        'url': download_url,
        'file_size': file_size,
        'file_name': build_download_file_name(game_item),
    }


def _remove_file(file_path: str) -> None:
    """尽力删除临时文件；调用方负责记录删除失败。"""
    if not file_path:
        return
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception:
        pass


def download_game_file(
    download_info: Dict[str, Any],
    target_dir: str,
    timeout_seconds: int,
    max_file_size_bytes: int,
) -> Dict[str, Any]:
    """流式下载游戏文件，并在本地再次执行严格大小限制。"""
    download_url = safe_text(download_info.get('url', '')).strip()
    expected_size = parse_file_size_bytes(download_info.get('file_size'))
    if not download_url or expected_size is None:
        raise DownloadError('下载信息不完整，已取消下载。')
    if expected_size >= max_file_size_bytes:
        raise DownloadError('文件大小达到 200 MB 上限，已取消下载。')

    os.makedirs(target_dir, exist_ok=True)
    file_name = safe_text(download_info.get('file_name', 'iwanna.zip')).strip() or 'iwanna.zip'
    file_suffix = os.path.splitext(file_name)[1] or '.zip'
    temporary_path = ''
    try:
        file_descriptor, temporary_path = tempfile.mkstemp(
            prefix='iwanna_',
            suffix=file_suffix,
            dir=target_dir,
        )
        os.close(file_descriptor)

        request = urllib.request.Request(download_url, headers={'User-Agent': 'IWannaSearch/1.0'})
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response_object:
            headers = getattr(response_object, 'headers', None)
            content_length = parse_file_size_bytes(headers.get('Content-Length')) if headers is not None else None
            if content_length is not None and content_length >= max_file_size_bytes:
                raise DownloadError('下载源文件大小达到 200 MB 上限，已取消下载。')

            total_size = 0
            with open(temporary_path, 'wb') as file_object:
                while True:
                    if _stop_event.is_set():
                        raise DownloadError('插件正在停止，已取消下载。')
                    chunk = response_object.read(config.download_chunk_size_bytes)
                    if not chunk:
                        break
                    total_size += len(chunk)
                    if total_size >= max_file_size_bytes:
                        raise DownloadError('实际下载文件达到 200 MB 上限，已取消下载。')
                    file_object.write(chunk)

        if total_size <= 0:
            raise DownloadError('下载源返回了空文件。')

        return {
            'path': temporary_path,
            'file_name': file_name,
            'file_size': total_size,
            'api_file_size': expected_size,
        }
    except DownloadError:
        _remove_file(temporary_path)
        raise
    except urllib.error.HTTPError as exception_object:
        _remove_file(temporary_path)
        raise DownloadError(f'下载源返回 HTTP {exception_object.code}') from exception_object
    except urllib.error.URLError as exception_object:
        _remove_file(temporary_path)
        raise DownloadError(f'无法连接下载源：{safe_text(exception_object.reason, "网络连接失败")}') from exception_object
    except TimeoutError as exception_object:
        _remove_file(temporary_path)
        raise DownloadError('下载超时。') from exception_object
    except Exception as exception_object:
        _remove_file(temporary_path)
        raise DownloadError(f'{type(exception_object).__name__}: {safe_text(exception_object)}') from exception_object


def normalize_game_item(item: Dict[str, Any]) -> Dict[str, Any]:
    tags = item.get('tags', [])
    if not isinstance(tags, list):
        tags = []

    source_list = item.get('source', [])
    if not isinstance(source_list, list):
        source_list = []

    df_url = ''
    wiki_url = ''
    source_names = []
    for s in source_list:
        if isinstance(s, dict):
            s_type = safe_text(s.get('type', '')).lower()
            s_url = safe_text(s.get('url', ''))
            s_site = safe_text(s.get('site', ''))
            if s_type == 'df' or 'delicious-fruit' in s_url or 'delicious' in s_site.lower():
                df_url = s_url
                if 'Delicious Fruit' not in source_names:
                    source_names.append('Delicious Fruit')
            elif s_type == 'wiki' or 'iwannawiki' in s_url or 'wiki' in s_site.lower():
                wiki_url = s_url
                if 'IWanna Wiki' not in source_names:
                    source_names.append('IWanna Wiki')
            elif s_site and s_site not in source_names:
                source_names.append(s_site)

    ext_parts = []
    if df_url:
        ext_parts.append(f'DF: {df_url}')
    if wiki_url:
        ext_parts.append(f'Wiki: {wiki_url}')
    external_urls = ' | '.join(ext_parts) if ext_parts else default_empty_text
    sources_text = ', '.join(source_names) if source_names else default_empty_text

    game_id = safe_text(item.get('id', default_empty_text), default_empty_text)
    page_url = safe_text(item.get('page_url', ''))
    if not page_url and game_id != default_empty_text:
        page_url = f'https://fangame-archive.com/?game={game_id}'
    if not page_url:
        page_url = default_empty_text

    # 封面：API 的 screenshots 第一张；外部页面按来源逐条留存，详情页拿来做按钮
    screenshot_list = [
        safe_text(shot).strip()
        for shot in (item.get('screenshots') or [])
        if safe_text(shot).strip().startswith(('http://', 'https://'))
    ]
    external_sources = []
    for source_item in source_list:
        if isinstance(source_item, dict) and safe_text(source_item.get('url')):
            external_sources.append({
                'site': safe_text(source_item.get('site')) or safe_text(source_item.get('type')).upper(),
                'url': safe_text(source_item.get('url')),
            })

    return {
        'id': game_id,
        'screenshots': screenshot_list,
        'cover_url': screenshot_list[0] if screenshot_list else '',
        'external_sources': external_sources,
        'title': safe_text(item.get('title', default_empty_text), default_empty_text),
        'creator': safe_text(item.get('creator', default_empty_text), default_empty_text),
        'url': safe_text(item.get('url', default_empty_text), default_empty_text),
        'tags': [safe_text(tag) for tag in tags if safe_text(tag)],
        'engine': item.get('engine'),
        'release_date': item.get('release_date'),
        'rating': item.get('rating'),
        'difficulty': item.get('difficulty'),
        'rating_count': item.get('rating_count'),
        'file_size': item.get('file_size'),
        'page_url': page_url,
        'df_url': df_url or default_empty_text,
        'wiki_url': wiki_url or default_empty_text,
        'sources': sources_text,
        'external_urls': external_urls,
    }


def format_score_value(value: Any, scale: int = 10) -> str:
    if value_is_empty(value):
        return default_empty_text
    try:
        return f'{float(value):.1f}/{scale}'
    except Exception:
        return default_empty_text


def format_rating_count(value: Any) -> str:
    if value_is_empty(value):
        return default_empty_text
    try:
        return f'{int(value)}人'
    except Exception:
        return f'{safe_text(value, default_empty_text)}人'


def format_file_size(value: Any) -> str:
    if value_is_empty(value):
        return default_empty_text
    try:
        byte_size = float(value)
        if byte_size <= 0:
            return default_empty_text
        return f'{byte_size / 1024 / 1024:.1f} MB'
    except Exception:
        return default_empty_text


def format_engine_value(value: Any) -> str:
    if value_is_empty(value):
        return '未知'
    return safe_text(value, '未知')


def format_release_date(value: Any) -> str:
    if value_is_empty(value):
        return default_empty_text
    return safe_text(value, default_empty_text)


def build_game_template_value(game_item: Dict[str, Any], index: int = 0) -> Dict[str, str]:
    tag_text = ', '.join(game_item.get('tags', [])) or default_empty_text
    raw_rating = game_item.get('rating')
    raw_difficulty = game_item.get('difficulty')
    rating_text = format_score_value(raw_rating, 10)
    difficulty_text = format_score_value(raw_difficulty, 100)
    meta_parts = []
    # 醒目标注：橙红色（#FF6B35）在这套深色卡片上对比强、又不刺眼；
    # QQ Markdown 不吃 <font color>，实测认 KaTeX 的 	extcolor（见 mark_text）。
    if not value_is_empty(raw_rating) and rating_text != default_empty_text:
        meta_parts.append(f' · 评分 {mark_text(rating_text, MARK_COLOR_RATING)}')
    if not value_is_empty(raw_difficulty) and difficulty_text != default_empty_text:
        meta_parts.append(f' · 难度 {mark_text(difficulty_text, MARK_COLOR_DIFFICULTY)}')
    return {
        'index': safe_text(index),
        # 列表序号由 markdown 层上色（见 markdown.mark_index），模板仍可用 {index}
        'index_mark': mark_text(safe_text(index)) if safe_text(index) else '',
        'id': safe_text(game_item.get('id', default_empty_text), default_empty_text),
        'title': safe_text(game_item.get('title', default_empty_text), default_empty_text),
        'meta': ''.join(meta_parts),
        'creator': safe_text(game_item.get('creator', default_empty_text), default_empty_text),
        'release_date': format_release_date(game_item.get('release_date')),
        # 详情页的 {rating}/{difficulty} 保持纯文本，颜色由 markdown.convert 按“评分：/难度：”统一加，
        # 这样各 bot 已保存的旧自定义模板也能变色
        'rating': rating_text,
        'difficulty': difficulty_text,
        'rating_count': format_rating_count(game_item.get('rating_count')),
        'tags': tag_text,
        'engine': format_engine_value(game_item.get('engine')),
        'url': safe_text(game_item.get('url', default_empty_text), default_empty_text),
        'file_size': format_file_size(game_item.get('file_size')),
        'page_url': safe_text(game_item.get('page_url', default_empty_text), default_empty_text),
        'df_url': safe_text(game_item.get('df_url', default_empty_text), default_empty_text),
        'wiki_url': safe_text(game_item.get('wiki_url', default_empty_text), default_empty_text),
        'sources': safe_text(game_item.get('sources', default_empty_text), default_empty_text),
        'external_urls': safe_text(game_item.get('external_urls', default_empty_text), default_empty_text),
    }


def get_page_items(results: List[Dict[str, Any]], page_index: int, page_size: int) -> List[Dict[str, Any]]:
    start_index = max(page_index, 0) * max(page_size, 1)
    end_index = start_index + max(page_size, 1)
    return results[start_index:end_index]
