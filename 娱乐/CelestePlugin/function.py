# -*- encoding: utf-8 -*-
"""Celeste 社区数据（统一走 WEGFan 镜像）、缓存、格式化与 Endless 业务逻辑。

数据来源全部是 https://celeste.weg.fan 的 /api/v2 接口：
- /submission/search  搜索、分页、按分节/分类过滤、排序
- /submission/detail  按站内 ID 取详情（含文件与 mod 清单）
- /download/files/... 或 /download/gamebanana-files/... 下载镜像

WEGFan 详情只认站内 ID，不认 GameBanana ID，所以插件会先把搜索列表抓成本地索引，
用 GameBanana ID 反查站内 ID；索引同时承担作者/分类检索与随机抽图。
"""

import copy
import datetime
import hashlib
import html
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any
from zoneinfo import ZoneInfo

try:
    import requests as _requests
    from requests.adapters import HTTPAdapter as _HTTPAdapter
except Exception:
    _requests = None
    _HTTPAdapter = None

from . import config
from . import utils


cache_lock = threading.RLock()
index_build_lock = threading.Lock()
_index_load_lock = threading.Lock()
_index_write_lock = threading.Lock()
index_memory_cache: dict[str, Any] = {}
search_memory_cache: dict[str, dict[str, Any]] = {}
detail_memory_cache: dict[str, dict[str, Any]] = {}

_http_session_lock = threading.Lock()
_http_session = None


def _get_http_session():
    """延迟创建复用连接池的 requests.Session；无 requests 时返回 None 回退 urllib。"""
    global _http_session
    if _requests is None or _HTTPAdapter is None:
        return None
    with _http_session_lock:
        if _http_session is None:
            session = _requests.Session()
            adapter = _HTTPAdapter(pool_connections=16, pool_maxsize=16)
            session.mount('https://', adapter)
            session.mount('http://', adapter)
            _http_session = session
        return _http_session


def close_http_session() -> None:
    """插件保存/卸载时关闭 HTTP 连接池，释放底层 socket。"""
    global _http_session
    with _http_session_lock:
        session = _http_session
        _http_session = None
    if session is not None:
        try:
            session.close()
        except Exception:
            pass


GAMEBANANA_SECTION_TYPES = {
    'mods': 'Mod',
    'mod': 'Mod',
    'tools': 'Tool',
    'tool': 'Tool',
    'wips': 'Wip',
    'wip': 'Wip',
    'sounds': 'Sound',
    'sound': 'Sound',
    'sprays': 'Spray',
    'spray': 'Spray',
}


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """禁止 urllib 自动跟随跳转。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_timeout_seconds() -> int:
    value = utils.load_global_config().get('api_timeout_seconds', 20)
    try:
        return max(3, int(value))
    except Exception:
        return 20


def build_headers(extra_headers: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        # WEGFan 作者要求：UA 里注明调用方 bot。
        'User-Agent': config.bot_user_agent,
        'Accept': 'application/json, text/plain, */*',
    }
    if isinstance(extra_headers, dict):
        headers.update(extra_headers)
    return headers


def http_get(
    url: str,
    extra_headers: dict[str, str] | None = None,
    no_redirect: bool = False,
    timeout_seconds: int | None = None,
) -> dict[str, Any]:
    """执行 GET，并统一返回状态、响应头和字节内容（优先复用 HTTP 连接池）。"""
    headers = build_headers(extra_headers)
    timeout = get_timeout_seconds() if timeout_seconds is None else max(1, int(timeout_seconds))
    session = _get_http_session()
    if session is not None:
        try:
            response = session.get(
                url,
                headers=headers,
                allow_redirects=not no_redirect,
                timeout=timeout,
            )
            status = int(response.status_code)
            if 200 <= status < 300:
                return {
                    'ok': True,
                    'status': status,
                    'headers': dict(response.headers),
                    'content': response.content,
                    'url': response.url,
                    'error': '',
                }
            return {
                'ok': status in (301, 302, 303, 304, 307, 308),
                'status': status,
                'headers': dict(response.headers),
                'content': response.content,
                'url': url,
                'error': f'HTTP {status}',
            }
        except _requests.exceptions.Timeout:
            return {'ok': False, 'status': 0, 'headers': {}, 'content': b'', 'url': url, 'error': '请求超时'}
        except _requests.exceptions.RequestException as exception_object:
            return {
                'ok': False,
                'status': 0,
                'headers': {},
                'content': b'',
                'url': url,
                'error': utils.safe_str(exception_object, '网络连接失败'),
            }
        except Exception as exception_object:
            return {
                'ok': False,
                'status': 0,
                'headers': {},
                'content': b'',
                'url': url,
                'error': f'{type(exception_object).__name__}: {exception_object}',
            }

    request = urllib.request.Request(url, headers=headers, method='GET')
    opener = urllib.request.build_opener(NoRedirectHandler()) if no_redirect else urllib.request.build_opener()
    try:
        with opener.open(request, timeout=timeout) as response:
            return {
                'ok': True,
                'status': int(response.status),
                'headers': dict(response.headers.items()),
                'content': response.read(),
                'url': response.geturl(),
                'error': '',
            }
    except urllib.error.HTTPError as exception_object:
        content = b''
        try:
            content = exception_object.read()
        except Exception:
            pass
        return {
            'ok': exception_object.code in [301, 302, 303, 307, 308, 304],
            'status': int(exception_object.code),
            'headers': dict(exception_object.headers.items()),
            'content': content,
            'url': url,
            'error': f'HTTP {exception_object.code}',
        }
    except urllib.error.URLError as exception_object:
        return {
            'ok': False,
            'status': 0,
            'headers': {},
            'content': b'',
            'url': url,
            'error': utils.safe_str(exception_object.reason, '网络连接失败'),
        }
    except TimeoutError:
        return {'ok': False, 'status': 0, 'headers': {}, 'content': b'', 'url': url, 'error': '请求超时'}
    except Exception as exception_object:
        return {
            'ok': False,
            'status': 0,
            'headers': {},
            'content': b'',
            'url': url,
            'error': f'{type(exception_object).__name__}: {exception_object}',
        }


def decode_json_response(response: dict[str, Any]) -> Any:
    if not response.get('ok') or response.get('status') != 200:
        raise ValueError(response.get('error') or f'HTTP {response.get("status", 0)}')
    return json.loads(response.get('content', b'').decode('utf-8'))


def log_slow_request(action_name: str, elapsed_seconds: float) -> None:
    """WEGFan 偶发慢请求：超过阈值时记一条 INFO，方便排查「半天没反应」。"""
    try:
        threshold = float(utils.load_global_config().get('slow_request_log_seconds', 3))
    except Exception:
        threshold = 3.0
    if elapsed_seconds < threshold:
        return
    utils.info_log(getattr(utils, 'runtime_proc', None), f'{action_name} 耗时 {elapsed_seconds:.1f}s')


def wegfan_get(
    path: str,
    params: dict[str, Any] | None = None,
    timeout_seconds: int | None = None,
) -> Any:
    """调用 WEGFan /api/v2 接口，校验统一响应包装并返回 data。"""
    url = f'{config.wegfan_api_base}{path}'
    if isinstance(params, dict):
        cleaned_params = {key: value for key, value in params.items() if value not in ['', None]}
        if cleaned_params:
            url = f'{url}?{urllib.parse.urlencode(cleaned_params)}'
    payload = decode_json_response(http_get(url, timeout_seconds=timeout_seconds))
    if not isinstance(payload, dict):
        raise ValueError('WEGFan 接口返回格式异常')
    code = payload.get('code')
    if code not in [200, 0, '200']:
        raise ValueError(utils.safe_str(payload.get('message'), 'WEGFan 接口返回错误') or f'WEGFan 接口返回 {code}')
    data = payload.get('data')
    if data is None:
        raise ValueError('WEGFan 未返回对应数据')
    return data


def safe_int(value: Any, default_value: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default_value


def parse_wegfan_time(value: Any) -> int:
    """把 WEGFan 的 ISO8601 时间转成时间戳（秒），失败返回 0。"""
    text = utils.safe_str(value).strip()
    if not text:
        return 0
    normalized = text.replace('Z', '+00:00')
    try:
        parsed = datetime.datetime.fromisoformat(normalized)
    except Exception:
        return 0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return int(parsed.timestamp())


def normalize_wegfan_credits(raw_credits: Any) -> list[dict[str, Any]]:
    groups = []
    for raw_group in raw_credits if isinstance(raw_credits, list) else []:
        if not isinstance(raw_group, dict):
            continue
        authors = []
        for raw_author in raw_group.get('authors') or []:
            if not isinstance(raw_author, dict):
                continue
            name = utils.safe_str(raw_author.get('name'))
            if not name:
                continue
            authors.append(
                {
                    'name': name,
                    'role': utils.safe_str(raw_author.get('role')),
                    'id': raw_author.get('id'),
                    'url': utils.safe_str(raw_author.get('url')),
                }
            )
        if authors:
            groups.append({'group': utils.safe_str(raw_group.get('groupName'), '署名') or '署名', 'authors': authors})
    return groups


def normalize_wegfan_file(raw_file: Any) -> dict[str, Any]:
    """把 WEGFan 的文件对象映射成插件内部结构（id 保留 GameBanana 文件 ID）。"""
    if not isinstance(raw_file, dict):
        return {}
    download_url = utils.safe_str(raw_file.get('url'))
    if download_url.startswith('/'):
        download_url = f'{config.wegfan_origin}{download_url}'
    raw_mods = [mod for mod in raw_file.get('mods') or [] if isinstance(mod, dict)]
    versions = [utils.safe_str(mod.get('version')) for mod in raw_mods if utils.safe_str(mod.get('version'))]
    return {
        'id': safe_int(raw_file.get('gameBananaId')),
        'weg_file_id': utils.safe_str(raw_file.get('id')),
        'name': utils.safe_str(raw_file.get('fileName')),
        'size': safe_int(raw_file.get('size')),
        'created_at': parse_wegfan_time(raw_file.get('createTime') or raw_file.get('updateTime')),
        'downloads': safe_int(raw_file.get('downloads')),
        'url': download_url,
        'version': versions[0] if versions else '',
        'description': utils.safe_str(raw_file.get('description')),
        'archived': bool(raw_file.get('deleteTime')),
        'has_everest_yaml': bool(raw_mods),
        'mods': [
            {'name': utils.safe_str(mod.get('name')), 'version': utils.safe_str(mod.get('version'))}
            for mod in raw_mods
        ],
    }


def build_updater_components(raw_files: Any) -> list[dict[str, Any]]:
    """用 WEGFan 文件里的 mod 清单生成下载分组所需的组件条目。"""
    components = []
    for raw_file in raw_files if isinstance(raw_files, list) else []:
        if not isinstance(raw_file, dict):
            continue
        file_id = safe_int(raw_file.get('gameBananaId'))
        size = safe_int(raw_file.get('size'))
        updated_at = parse_wegfan_time(raw_file.get('updateTime') or raw_file.get('createTime'))
        download_url = utils.safe_str(raw_file.get('url'))
        for raw_mod in raw_file.get('mods') or []:
            if not isinstance(raw_mod, dict):
                continue
            components.append(
                {
                    'InternalName': utils.safe_str(raw_mod.get('name')),
                    'Version': utils.safe_str(raw_mod.get('version')),
                    'GameBananaFileId': file_id,
                    'Size': size,
                    'LastUpdate': updated_at,
                    'URL': download_url,
                }
            )
    return components


def normalize_wegfan_item(raw_item: Any, compact: bool = False) -> dict[str, Any]:
    """把 WEGFan 的 submission 对象映射成插件内部条目。

    compact=True 时只保留列表/索引需要的字段，用于本地索引与搜索结果。
    """
    if not isinstance(raw_item, dict):
        return {}
    item_id = safe_int(raw_item.get('gameBananaId'))
    if item_id <= 0:
        return {}
    item_type = utils.safe_str(raw_item.get('gameBananaSection')).strip()
    if not item_type:
        matched = re.search(r'gamebanana\.com/([A-Za-z]+)/', utils.safe_str(raw_item.get('pageUrl')))
        item_type = GAMEBANANA_SECTION_TYPES.get(matched.group(1).casefold(), '') if matched else ''
    screenshots = []
    for raw_shot in raw_item.get('screenshots') or []:
        image_url = utils.safe_str(raw_shot.get('url')) if isinstance(raw_shot, dict) else utils.safe_str(raw_shot)
        if image_url and image_url not in screenshots:
            screenshots.append(image_url)
    description = utils.safe_str(raw_item.get('description'))
    item = {
        'id': item_id,
        'weg_id': utils.safe_str(raw_item.get('id')),
        'item_type': item_type or 'Mod',
        'name': utils.safe_str(raw_item.get('name'), '未知标题') or '未知标题',
        'author': utils.safe_str(raw_item.get('submitter'), '未知作者') or '未知作者',
        'subtitle': utils.safe_str(raw_item.get('subtitle')),
        'description': description if not compact else description[:600],
        'text': '',
        'page_url': utils.safe_str(raw_item.get('pageUrl')) or f'https://gamebanana.com/mods/{item_id}',
        'category': utils.safe_str(raw_item.get('categoryName')),
        'subcategory': utils.safe_str(raw_item.get('subCategoryName')),
        'views': safe_int(raw_item.get('views')),
        'likes': safe_int(raw_item.get('likes')),
        'downloads': safe_int(raw_item.get('downloads')),
        'created_at': parse_wegfan_time(raw_item.get('createTime')),
        'updated_at': parse_wegfan_time(
            raw_item.get('latestUpdateAddedTime') or raw_item.get('updateTime') or raw_item.get('createTime')
        ),
        'screenshots': screenshots[:3] if compact else screenshots,
        'mirrored_screenshots': [],
        'cover_urls': screenshots[:3],
        'cover_url': screenshots[0] if screenshots else '',
        'credits': [],
        'tags': [],
        'nsfw': False,
        'files': [],
        'updater_components': [],
        'weg_synced_at': int(time.time()),
    }
    if compact:
        return item
    raw_files = raw_item.get('files')
    if not isinstance(raw_files, list):
        raw_files = []
    item['files'] = [normalize_wegfan_file(raw_file) for raw_file in raw_files if isinstance(raw_file, dict)]
    item['updater_components'] = build_updater_components(raw_files)
    item['credits'] = normalize_wegfan_credits(raw_item.get('credits'))
    return item


# ---------------------------------------------------------------------------
# 本地索引：WEGFan 搜索列表 → GameBanana ID ↔ 站内 ID
# ---------------------------------------------------------------------------


def get_index_cache_path() -> str:
    return os.path.join(utils.get_shared_cache_dir(), f'{config.wegfan_index_cache_name}.json')


def _index_file_stamp(cache_path: str) -> tuple[str, int, int] | None:
    stat_stamp = utils._file_stat_stamp(cache_path)
    if stat_stamp is None:
        return None
    return (utils._normalize_lock_path(cache_path), stat_stamp[0], stat_stamp[1])


def prepare_index(payload: Any) -> dict[str, Any]:
    raw_items = payload.get('items') if isinstance(payload, dict) else []
    items = []
    by_gamebanana_id = {}
    map_items = []
    mod_items = []
    folded_name = []
    folded_author = []
    folded_category = []
    folded_subcategory = []
    for raw_item in raw_items if isinstance(raw_items, list) else []:
        if not isinstance(raw_item, dict):
            continue
        item_id = safe_int(raw_item.get('id'))
        if item_id <= 0:
            continue
        items.append(raw_item)
        item_type = utils.safe_str(raw_item.get('item_type'), 'Mod').casefold() or 'mod'
        by_gamebanana_id[f'{item_type}:{item_id}'] = raw_item
        category_folded = utils.safe_str(raw_item.get('category', '')).casefold()
        if item_type == 'mod':
            mod_items.append(raw_item)
            if category_folded == 'maps':
                map_items.append(raw_item)
        folded_name.append(utils.safe_str(raw_item.get('name', '')).casefold())
        folded_author.append(utils.safe_str(raw_item.get('author', '')).casefold())
        folded_category.append(category_folded)
        folded_subcategory.append(utils.safe_str(raw_item.get('subcategory', '')).casefold())
    return {
        'items': items,
        'by_gamebanana_id': by_gamebanana_id,
        'map_items': map_items,
        'mod_items': mod_items,
        '_folded_fields': {
            'name': folded_name,
            'author': folded_author,
            'category': folded_category,
            'subcategory': folded_subcategory,
        },
        'fetched_at': safe_int(payload.get('fetched_at')) if isinstance(payload, dict) else 0,
        'complete': bool(payload.get('complete', True)) if isinstance(payload, dict) else True,
        'watermark': safe_int(payload.get('watermark')) if isinstance(payload, dict) else 0,
    }


def fetch_full_index() -> dict[str, Any]:
    """逐分节抓取 WEGFan 搜索列表，构建完整索引。"""
    items: dict[str, dict[str, Any]] = {}
    error_parts = []
    page_size = max(1, int(config.wegfan_index_page_size))
    max_pages = max(1, int(config.wegfan_index_max_pages))
    index_timeout = max(30, get_timeout_seconds() * 3)
    for section in config.wegfan_index_sections:
        if utils.is_stopping():
            break
        page = 1
        consecutive_failures = 0
        while page <= max_pages:
            if utils.is_stopping():
                break
            page_data = None
            last_error = ''
            for _attempt in range(3):
                if utils.is_stopping():
                    break
                try:
                    page_data = wegfan_get(
                        config.wegfan_search_path,
                        {
                            'page': page,
                            'size': page_size,
                            'section': section,
                            'sort': config.wegfan_sort_default,
                        },
                        timeout_seconds=index_timeout,
                    )
                    break
                except Exception as exception_object:
                    last_error = utils.safe_str(exception_object)
                    page_data = None
                    if utils.is_stopping():
                        break
                    time.sleep(1.5)
            if utils.is_stopping():
                break
            if page_data is None:
                error_parts.append(f'{section} 第 {page} 页：{last_error}')
                consecutive_failures += 1
                if consecutive_failures >= 3:
                    break
                page += 1
                continue
            consecutive_failures = 0
            content = page_data.get('content') if isinstance(page_data, dict) else None
            if not isinstance(content, list) or not content:
                break
            for raw_item in content:
                record = normalize_wegfan_item(raw_item, compact=True)
                if not record.get('id'):
                    continue
                items[f"{record['item_type'].casefold()}:{record['id']}"] = record
            if not page_data.get('hasNextPage'):
                break
            page += 1
    if not items:
        return {
            'ok': False,
            'items': [],
            'fetched_at': 0,
            'complete': False,
            'error': '；'.join(error_parts) or 'WEGFan 索引为空',
        }
    return {
        'ok': True,
        'items': list(items.values()),
        'fetched_at': int(time.time()),
        'complete': not error_parts,
        'watermark': max((safe_int(item.get('updated_at')) for item in items.values()), default=0),
        'error': '；'.join(error_parts),
    }


def load_index(force_refresh: bool = False, allow_fetch: bool = True) -> dict[str, Any]:
    """读取 WEGFan 本地索引。

    有索引就立刻返回，不等网络；通过 (mtime_ns, size) 校验磁盘变化，并用单飞锁防止并发重复解析 12MB JSON。
    allow_fetch=False 时仅读取内存/磁盘缓存，不触发全量网络构建。
    """
    current_time = time.time()
    cache_path = get_index_cache_path()
    disk_stamp = _index_file_stamp(cache_path)
    if not force_refresh:
        with cache_lock:
            memory_index = index_memory_cache.get('data')
            cached_stamp = index_memory_cache.get('stamp')
        # 测试直接注入内存缓存时 stamp 为 None，保持兼容直接复用。
        if memory_index and (cached_stamp is None or cached_stamp == disk_stamp):
            return {'ok': True, 'data': memory_index, 'error': '', 'from_cache': True}

    disk_payload: dict[str, Any] = {}
    disk_has_items = False
    if not force_refresh:
        with _index_load_lock:
            disk_stamp = _index_file_stamp(cache_path)
            with cache_lock:
                memory_index = index_memory_cache.get('data')
                cached_stamp = index_memory_cache.get('stamp')
            if memory_index and (cached_stamp is None or cached_stamp == disk_stamp):
                return {'ok': True, 'data': memory_index, 'error': '', 'from_cache': True}
            if disk_stamp is not None:
                loaded_payload = utils.read_json_file(cache_path, {})
                if isinstance(loaded_payload, dict):
                    disk_payload = loaded_payload
                disk_has_items = bool(disk_payload.get('items'))
                if disk_has_items:
                    prepared = prepare_index(disk_payload)
                    with cache_lock:
                        index_memory_cache.update(
                            {'data': prepared, 'loaded_at': time.time(), 'stamp': _index_file_stamp(cache_path)}
                        )
                    return {
                        'ok': True,
                        'data': prepared,
                        'error': utils.safe_str(disk_payload.get('error')),
                        'from_cache': True,
                    }
        if not allow_fetch:
            return {'ok': False, 'data': None, 'error': 'WEGFan 本地索引尚未就绪', 'from_cache': False}
    elif disk_stamp is not None:
        loaded_payload = utils.read_json_file(cache_path, {})
        if isinstance(loaded_payload, dict):
            disk_payload = loaded_payload
            disk_has_items = bool(disk_payload.get('items'))

    if not index_build_lock.acquire(blocking=False):
        if disk_has_items:
            prepared = prepare_index(disk_payload)
            with cache_lock:
                index_memory_cache.update({'data': prepared, 'loaded_at': current_time, 'stamp': disk_stamp})
            return {'ok': True, 'data': prepared, 'error': 'WEGFan 索引正在重建，本次使用旧索引', 'from_cache': True}
        return {'ok': False, 'data': None, 'error': 'WEGFan 本地索引正在建立，请稍后再试', 'from_cache': False}

    try:
        fetched = fetch_full_index()
    finally:
        index_build_lock.release()

    if fetched.get('ok'):
        with _index_write_lock:
            utils.save_json_file(cache_path, fetched, compact=True)
            prepared = prepare_index(fetched)
            with cache_lock:
                index_memory_cache.update(
                    {'data': prepared, 'loaded_at': time.time(), 'stamp': _index_file_stamp(cache_path)}
                )
        return {'ok': True, 'data': prepared, 'error': fetched.get('error', ''), 'from_cache': False}

    if disk_has_items:
        prepared = prepare_index(disk_payload)
        with cache_lock:
            index_memory_cache.update({'data': prepared, 'loaded_at': current_time, 'stamp': disk_stamp})
        return {
            'ok': True,
            'data': prepared,
            'error': fetched.get('error', '') or 'WEGFan 索引重建失败，已沿用旧索引',
            'from_cache': True,
        }
    return {'ok': False, 'data': None, 'error': fetched.get('error', 'WEGFan 索引构建失败'), 'from_cache': False}


def refresh_community_data() -> dict[str, Any]:
    """骰主手动更新：忽略 TTL，强制重建 WEGFan 本地索引。"""
    result = load_index(force_refresh=True)
    prepared = result.get('data') if isinstance(result.get('data'), dict) else {}
    return {
        'ok': bool(result.get('ok')),
        'database_count': len(prepared.get('items', [])) if prepared else 0,
        'database_from_cache': bool(result.get('from_cache', False)),
        'error': result.get('error', ''),
    }


def resolve_weg_id(item_type: str, item_id: int) -> str:
    """GameBanana ID → WEGFan 站内 ID。"""
    index_result = load_index()
    if not index_result.get('ok'):
        return ''
    prepared = index_result.get('data') or {}
    record = (prepared.get('by_gamebanana_id') or {}).get(
        f'{utils.safe_str(item_type, "Mod").casefold()}:{safe_int(item_id)}'
    )
    return utils.safe_str(record.get('weg_id')) if isinstance(record, dict) else ''


index_refresh_state = {'last_incremental_at': 0.0, 'running': False}
index_rebuild_lock = threading.Lock()
index_incremental_lock = threading.Lock()
_incremental_interval_cache = {'value': 300, 'loaded_at': 0.0}
_rebuild_state_lock = threading.Lock()
_last_rebuild_started_at: float | None = None
_REBUILD_COOLDOWN_SECONDS = 1800


def get_index_meta_path() -> str:
    return os.path.join(utils.get_shared_cache_dir(), f'{config.wegfan_index_cache_name}_meta.json')


def load_index_meta() -> dict[str, Any]:
    meta = utils.read_json_file(get_index_meta_path(), {})
    return meta if isinstance(meta, dict) else {}


def save_index_meta(meta: dict[str, Any]) -> None:
    utils.save_json_file(get_index_meta_path(), meta, compact=True)


def get_incremental_interval() -> int:
    """定时增量的间隔（秒）；参数缓存 5 分钟，心跳每秒调用也不会反复读盘。"""
    now = time.time()
    cache = _incremental_interval_cache
    if now - float(cache.get('loaded_at', 0) or 0) > 300:
        try:
            cache['value'] = max(60, int(utils.load_global_config().get('incremental_refresh_seconds', 300)))
        except Exception:
            cache['value'] = 300
        cache['loaded_at'] = now
    return int(cache.get('value', 300))


def merge_index_items(records: list[dict[str, Any]], watermark: int = 0) -> int:
    """把新抓到的条目合并进内存与磁盘索引，返回新增条数。

    先与内存索引比对；若无任何新增或 updated_at 推进，则零读盘、零写盘、零重建索引。
    """
    if not records:
        return 0
    with _index_write_lock:
        cache_path = get_index_cache_path()
        disk_stamp = _index_file_stamp(cache_path)
        with cache_lock:
            memory_index = index_memory_cache.get('data')
            cached_stamp = index_memory_cache.get('stamp')
        memory_matches_disk = (
            isinstance(memory_index, dict)
            and isinstance(memory_index.get('by_gamebanana_id'), dict)
            and (cached_stamp is None or cached_stamp == disk_stamp)
        )
        if memory_matches_disk:
            by_gb = memory_index['by_gamebanana_id']
            has_change = False
            for record in records:
                rec_id = safe_int(record.get('id'))
                if rec_id <= 0:
                    continue
                key = f'{utils.safe_str(record.get("item_type"), "Mod").casefold()}:{rec_id}'
                old_record = by_gb.get(key)
                if old_record is None or safe_int(record.get('updated_at')) > safe_int(old_record.get('updated_at')):
                    has_change = True
                    break
            if not has_change:
                return 0
            # 直接基于已校验一致的内存索引构建新 payload，无需重复反序列化 12MB 磁盘大文件。
            existing = dict(by_gb)
            payload: dict[str, Any] = {
                'ok': True,
                'fetched_at': safe_int(memory_index.get('fetched_at')) or int(time.time()),
                'complete': bool(memory_index.get('complete', False)),
                'watermark': safe_int(memory_index.get('watermark')),
            }
        else:
            raw_payload = utils.read_json_file(cache_path, {})
            payload = raw_payload if isinstance(raw_payload, dict) else {}
            existing = {}
            for item in payload.get('items') or []:
                if not isinstance(item, dict) or safe_int(item.get('id')) <= 0:
                    continue
                existing[f'{utils.safe_str(item.get("item_type"), "Mod").casefold()}:{safe_int(item.get("id"))}'] = item

        added = 0
        updated = 0
        for record in records:
            rec_id = safe_int(record.get('id'))
            if rec_id <= 0:
                continue
            key = f'{utils.safe_str(record.get("item_type"), "Mod").casefold()}:{rec_id}'
            old_record = existing.get(key)
            if old_record is None:
                added += 1
            elif safe_int(record.get('updated_at')) > safe_int(old_record.get('updated_at')):
                updated += 1
            else:
                continue
            existing[key] = record
        if not added and not updated:
            return 0
        payload['items'] = list(existing.values())
        payload.setdefault('fetched_at', int(time.time()))
        payload['complete'] = bool(payload.get('complete', False))
        new_watermark = max(safe_int(payload.get('watermark')), safe_int(watermark))
        if not new_watermark:
            new_watermark = max((safe_int(record.get('updated_at')) for record in records), default=0)
        payload['watermark'] = new_watermark
        utils.save_json_file(cache_path, payload, compact=True)
        prepared = prepare_index(payload)
        with cache_lock:
            index_memory_cache.update(
                {'data': prepared, 'loaded_at': time.time(), 'stamp': _index_file_stamp(cache_path)}
            )
        return added


def refresh_index_incremental(
    section: str = '',
    min_interval_seconds: int = 60,
    max_pages: int | None = None,
) -> dict[str, Any]:
    """按水位线补增量：只抓 updateAdded 前几页里比 watermark 新的条目。"""
    current_time = time.time()
    with cache_lock:
        if current_time - float(index_refresh_state.get('last_incremental_at', 0) or 0) < min_interval_seconds:
            return {'ok': False, 'added': 0, 'error': '刚刚补抓过，仍在冷却期'}
        index_refresh_state['last_incremental_at'] = current_time
        prepared = index_memory_cache.get('data') or {}
        watermark = safe_int(prepared.get('watermark')) if isinstance(prepared, dict) else 0
        if not watermark and isinstance(prepared, dict):
            watermark = max(
                (safe_int(item.get('updated_at')) for item in prepared.get('items') or []),
                default=0,
            )
    meta = load_index_meta()
    old_meta_watermark = safe_int(meta.get('watermark'))
    watermark = max(watermark, old_meta_watermark)
    section_list = [section] if section else list(config.wegfan_index_sections)
    page_size = max(10, int(utils.load_global_config().get('incremental_page_size', 200)))
    # 单分节未命中时前台仅同步补抓 1 页，避免在 ID 不存在时阻塞多页请求。
    effective_max_pages = max(1, int(max_pages)) if max_pages is not None else (1 if section else 10)
    records: list[dict[str, Any]] = []
    new_watermark = watermark
    error_parts = []
    for section_name in section_list:
        if utils.is_stopping():
            break
        for page in range(1, effective_max_pages + 1):
            if utils.is_stopping():
                break
            try:
                data = wegfan_get(
                    config.wegfan_search_path,
                    {
                        'page': page,
                        'size': page_size,
                        'section': section_name,
                        'sort': config.wegfan_sort_default,
                    },
                    timeout_seconds=max(15, get_timeout_seconds()),
                )
            except Exception as exception_object:
                error_parts.append(f'{section_name} 第 {page} 页：{utils.safe_str(exception_object)}')
                break
            content = data.get('content') if isinstance(data, dict) else None
            if not isinstance(content, list) or not content:
                break
            page_records = []
            page_times = []
            for raw_item in content:
                record = normalize_wegfan_item(raw_item, compact=True)
                if not record.get('id'):
                    continue
                updated_at = safe_int(record.get('updated_at'))
                page_times.append(updated_at)
                if not watermark or updated_at >= watermark:
                    page_records.append(record)
            records.extend(page_records)
            new_watermark = max(
                [new_watermark] + page_times + [safe_int(r.get('updated_at')) for r in page_records]
            )
            oldest = min(page_times) if page_times else 0
            if not data.get('hasNextPage') or (watermark and oldest <= watermark):
                break
    added = merge_index_items(records, watermark=new_watermark)
    with cache_lock:
        current_index = index_memory_cache.get('data')
        if isinstance(current_index, dict):
            current_index['watermark'] = max(safe_int(current_index.get('watermark')), new_watermark)
    if added > 0 or new_watermark > old_meta_watermark:
        meta.update({'watermark': new_watermark, 'last_incremental_at': int(current_time)})
        save_index_meta(meta)
    return {'ok': True, 'added': added, 'watermark': new_watermark, 'error': '；'.join(error_parts)}


def maybe_schedule_incremental() -> bool:
    """心跳/命令入口调用：到点才起后台增量线程，立即返回，不阻塞正在进行的查询。"""
    if utils.is_stopping():
        return False
    prepared = index_memory_cache.get('data')
    if not prepared or index_refresh_state.get('running'):
        return False
    with index_incremental_lock:
        if index_refresh_state.get('running'):
            return False
        now = time.time()
        if now - float(index_refresh_state.get('last_incremental_at') or 0) < get_incremental_interval():
            return False
        index_refresh_state['running'] = True

    def worker():
        try:
            refresh_index_incremental(min_interval_seconds=0)
        except Exception:
            pass
        finally:
            with index_incremental_lock:
                index_refresh_state['running'] = False

    try:
        threading.Thread(target=worker, name='CelestePluginIndexIncremental', daemon=True).start()
    except RuntimeError:
        with index_incremental_lock:
            index_refresh_state['running'] = False
        return False
    return True


def start_background_index_rebuild() -> None:
    """索引未命中且补抓也没找到时，后台整份重建一次，避免阻塞当前回复（带 30 分钟冷却）。"""
    global _last_rebuild_started_at
    if utils.is_stopping():
        return
    now = time.monotonic()
    with _rebuild_state_lock:
        if _last_rebuild_started_at is not None and now - _last_rebuild_started_at < _REBUILD_COOLDOWN_SECONDS:
            return
        if not index_rebuild_lock.acquire(blocking=False):
            return
        _last_rebuild_started_at = now

    def worker():
        try:
            load_index(force_refresh=True)
        except Exception:
            pass
        finally:
            index_rebuild_lock.release()

    try:
        threading.Thread(target=worker, name='CelestePluginIndexRebuild', daemon=True).start()
    except RuntimeError:
        index_rebuild_lock.release()


def warm_index() -> dict[str, Any]:
    """插件加载时调用：有索引就只按水位线补一次增量，没有索引才全量构建。"""
    index_result = load_index()
    if not index_result.get('ok'):
        return {'ok': False, 'count': 0, 'mode': 'none', 'added': 0, 'error': index_result.get('error', '')}
    prepared = index_result.get('data') or {}
    origin_mode = 'cache' if index_result.get('from_cache') else 'full'
    error_text = utils.safe_str(index_result.get('error'))
    added = 0
    if prepared.get('fetched_at'):
        incremental = refresh_index_incremental(min_interval_seconds=0)
        added = int(incremental.get('added') or 0)
        error_text = utils.safe_str(incremental.get('error')) or error_text
        refreshed = index_memory_cache.get('data')
        if isinstance(refreshed, dict):
            prepared = refreshed
    return {
        'ok': True,
        'count': len(prepared.get('items', [])),
        'mode': 'incremental' if origin_mode == 'cache' else 'full',
        'added': added,
        'error': error_text,
    }


# ---------------------------------------------------------------------------
# 短期缓存
# ---------------------------------------------------------------------------


def get_short_cache_path(cache_group: str, cache_key: str) -> str:
    safe_group = re.sub(r'[^A-Za-z0-9_-]', '', cache_group) or 'short'
    digest = hashlib.sha256(cache_key.encode('utf-8')).hexdigest()
    folder = utils.ensure_folder(os.path.join(utils.get_shared_cache_dir(), safe_group))
    return os.path.join(folder, f'{digest}.json')


_short_cache_prune_lock = threading.Lock()
_last_short_cache_prune_at = 0.0
_SHORT_CACHE_PRUNE_INTERVAL = 1800
_SHORT_CACHE_MAX_FILES = 200


def load_short_cache(
    memory_cache: dict[str, dict[str, Any]],
    cache_group: str,
    cache_key: str,
    ttl_seconds: int,
) -> Any:
    """读取短期内存/磁盘缓存；返回 None 表示未命中，过期文件顺带清理。"""
    if ttl_seconds <= 0:
        return None
    current_time = time.time()
    with cache_lock:
        memory_value = memory_cache.get(cache_key)
        if memory_value:
            if current_time - float(memory_value.get('cached_at', 0) or 0) < ttl_seconds:
                return copy.deepcopy(memory_value.get('data'))
            memory_cache.pop(cache_key, None)
    cache_path = get_short_cache_path(cache_group, cache_key)
    if not os.path.exists(cache_path):
        return None
    cached_value = utils.read_json_file(cache_path, {})
    if not isinstance(cached_value, dict) or not cached_value:
        return None
    if current_time - float(cached_value.get('cached_at', 0) or 0) >= ttl_seconds:
        try:
            os.remove(cache_path)
        except OSError:
            pass
        return None
    with cache_lock:
        memory_cache[cache_key] = cached_value
        trim_memory_cache(memory_cache)
    return copy.deepcopy(cached_value.get('data'))


_memory_cache_limit_cache = {'value': 300, 'loaded_at': 0.0}


def get_memory_cache_limit() -> int:
    """内存缓存条数上限；参数缓存 5 分钟，避免每次写缓存都读配置。"""
    current_time = time.time()
    cache = _memory_cache_limit_cache
    if current_time - float(cache.get('loaded_at', 0) or 0) > 300:
        try:
            cache['value'] = max(20, int(utils.load_global_config().get('memory_cache_max_items', 300)))
        except Exception:
            cache['value'] = 300
        cache['loaded_at'] = current_time
    return int(cache.get('value', 300))


def trim_memory_cache(memory_cache: dict[str, dict[str, Any]]) -> None:
    """按写入时间淘汰最旧的条目，避免长时间运行后内存无限增长。"""
    limit = get_memory_cache_limit()
    if len(memory_cache) <= limit:
        return
    overflow = len(memory_cache) - limit
    stale_keys = sorted(
        memory_cache,
        key=lambda key: float((memory_cache.get(key) or {}).get('cached_at', 0) or 0),
    )[:overflow]
    for stale_key in stale_keys:
        memory_cache.pop(stale_key, None)


def save_short_cache(
    memory_cache: dict[str, dict[str, Any]],
    cache_group: str,
    cache_key: str,
    data: Any,
) -> None:
    """保存短期内存/磁盘缓存，失败时不影响主查询。"""
    cache_value = {'cached_at': int(time.time()), 'data': copy.deepcopy(data)}
    with cache_lock:
        memory_cache[cache_key] = cache_value
        trim_memory_cache(memory_cache)
    utils.save_json_file(get_short_cache_path(cache_group, cache_key), cache_value, compact=True)


def prune_short_cache_dir(
    cache_group: str,
    ttl_seconds: int,
    max_files: int = _SHORT_CACHE_MAX_FILES,
    *,
    base_dir: str | None = None,
) -> int:
    """清理短期磁盘缓存目录中的过期文件，并按最新 mtime 保留至多 max_files 个文件。"""
    safe_group = re.sub(r'[^A-Za-z0-9_-]', '', cache_group) or 'short'
    base_root = base_dir if base_dir is not None else os.path.join(config.plugin_data_dir, 'cache')
    folder = os.path.join(base_root, safe_group)
    if not os.path.isdir(folder):
        return 0
    now = time.time()
    max_age = max(60, int(ttl_seconds))
    kept: list[tuple[float, str]] = []
    removed = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        if not name.endswith('.json'):
            continue
        path = os.path.join(folder, name)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if now - mtime >= max_age:
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
        else:
            kept.append((mtime, path))
    if len(kept) > max_files:
        kept.sort()
        for _mtime, old_path in kept[: len(kept) - max_files]:
            try:
                os.remove(old_path)
                removed += 1
            except OSError:
                pass
    return removed


def maybe_prune_short_caches() -> int:
    """心跳定期清理 searches/details 磁盘短期缓存，防止小文件无限堆积。"""
    global _last_short_cache_prune_at
    if utils.is_stopping():
        return 0
    now = time.monotonic()
    with _short_cache_prune_lock:
        if _last_short_cache_prune_at and now - _last_short_cache_prune_at < _SHORT_CACHE_PRUNE_INTERVAL:
            return 0
        _last_short_cache_prune_at = now
    global_config = utils.load_global_config()
    search_ttl = max(60, int(global_config.get('search_cache_seconds', 300)))
    detail_ttl = max(60, int(global_config.get('detail_cache_seconds', 600)))
    return (
        prune_short_cache_dir('searches', search_ttl)
        + prune_short_cache_dir('details', detail_ttl)
    )


# ---------------------------------------------------------------------------
# 检索
# ---------------------------------------------------------------------------


def search_title(query: str) -> dict[str, Any]:
    query_text = utils.safe_str(query).strip()
    if not query_text:
        return {'ok': False, 'results': [], 'count': 0, 'error': '请输入搜索关键词'}
    cache_key = f'title|{query_text.casefold()}'
    cache_ttl = max(0, int(utils.load_global_config().get('search_cache_seconds', 300)))
    cached_result = load_short_cache(search_memory_cache, 'searches', cache_key, cache_ttl)
    if isinstance(cached_result, dict):
        return cached_result

    result_limit = max(1, int(utils.load_global_config().get('search_result_limit', 30)))
    request_started_at = time.time()
    try:
        data = wegfan_get(
            config.wegfan_search_path,
            {
                'search': query_text,
                'page': 1,
                'size': result_limit,
                'sort': config.wegfan_sort_default,
            },
            timeout_seconds=max(8, get_timeout_seconds()),
        )
    except Exception as exception_object:
        log_slow_request(f'WEGFan 搜索失败（{query_text}）', time.time() - request_started_at)
        fallback = search_local(['name'], query_text)
        if fallback.get('ok') and fallback.get('results'):
            fallback['notice'] = 'WEGFan 搜索接口暂时不可用，本次使用本地索引做关键词匹配。'
            save_short_cache(search_memory_cache, 'searches', cache_key, fallback)
            return fallback
        return {'ok': False, 'results': [], 'count': 0, 'error': utils.safe_str(exception_object)}
    log_slow_request(f'WEGFan 搜索（{query_text}）', time.time() - request_started_at)

    content = data.get('content') if isinstance(data, dict) else []
    results = [normalize_wegfan_item(raw_item, compact=True) for raw_item in content or []]
    results = [item for item in results if item.get('id')]
    total_count = safe_int(data.get('totalElements')) if isinstance(data, dict) else len(results)
    total_count = max(total_count, len(results))
    result = {'ok': True, 'results': results, 'count': total_count, 'error': ''}
    if total_count > len(results):
        result['notice'] = f'共匹配 {total_count} 项，列表展示前 {len(results)} 项；加关键词可以缩窄范围。'
    save_short_cache(search_memory_cache, 'searches', cache_key, result)
    return result


def search_local(field_names: list[str], query: str, limit: int = 10000) -> dict[str, Any]:
    query_text = utils.safe_str(query).strip().casefold()
    if not query_text:
        return {'ok': False, 'results': [], 'count': 0, 'error': '请输入筛选内容'}
    index_result = load_index()
    if not index_result.get('ok'):
        return {'ok': False, 'results': [], 'count': 0, 'error': index_result.get('error', 'WEGFan 索引不可用')}

    prepared = index_result['data']
    items = prepared.get('items', [])
    folded_fields = prepared.setdefault('_folded_fields', {})
    field_lists = []
    for field_name in field_names:
        cached_values = folded_fields.get(field_name)
        if cached_values is None or len(cached_values) != len(items):
            cached_values = [utils.safe_str(item.get(field_name, '')).casefold() for item in items]
            folded_fields[field_name] = cached_values
        field_lists.append(cached_values)

    exact_matches = []
    contains_matches = []
    if len(field_lists) == 1:
        values = field_lists[0]
        for item, value in zip(items, values):
            if value == query_text:
                exact_matches.append(dict(item))
            elif query_text in value:
                contains_matches.append(dict(item))
    else:
        for index, item in enumerate(items):
            matched_exact = False
            matched_contains = False
            for values in field_lists:
                value = values[index]
                if value == query_text:
                    matched_exact = True
                    break
                if not matched_contains and query_text in value:
                    matched_contains = True
            if matched_exact:
                exact_matches.append(dict(item))
            elif matched_contains:
                contains_matches.append(dict(item))
    results = exact_matches + contains_matches
    results.sort(key=lambda item: (item.get('downloads', 0), item.get('likes', 0)), reverse=True)
    return {
        'ok': True,
        'results': results[:limit],
        'count': len(results),
        'error': '',
        'notice': utils.safe_str(index_result.get('error')),
    }


def search_author(query: str) -> dict[str, Any]:
    result = search_local(['author'], query)
    if not result.get('ok'):
        return result
    notices = [notice for notice in [result.get('notice', ''), '作者检索基于 WEGFan 本地索引的投稿者字段。'] if notice]
    result['notice'] = '；'.join(notices)
    return result


def search_category(query: str) -> dict[str, Any]:
    return search_local(['category', 'subcategory'], query)


def search_tag(query: str) -> dict[str, Any]:
    """WEGFan 没有自由标签字段，按子分类、标题与简介关键词匹配。"""
    result = search_local(['subcategory', 'name', 'description'], query)
    if not result.get('ok'):
        return result
    notices = [notice for notice in [result.get('notice', ''), 'WEGFan 不提供自由标签，本次按子分类、标题与简介关键词匹配。'] if notice]
    result['notice'] = '；'.join(notices)
    result['partial'] = True
    return result


# ---------------------------------------------------------------------------
# 详情
# ---------------------------------------------------------------------------


def get_item_by_id(
    item_id: int,
    item_type: str = 'Mod',
    include_cover_mirror: bool = True,
    weg_id: str = '',
) -> dict[str, Any]:
    """按 GameBanana ID 取详情；weg_id 存在时直接用它请求 WEGFan 详情。"""
    try:
        item_id = int(item_id)
    except Exception:
        item_id = 0
    item_type = utils.safe_str(item_type, 'Mod') or 'Mod'
    detail_cache_key = f'{item_type.casefold()}:{item_id}'
    detail_cache_ttl = max(0, int(utils.load_global_config().get('detail_cache_seconds', 600)))
    cached_detail = load_short_cache(
        detail_memory_cache,
        'details',
        detail_cache_key,
        detail_cache_ttl,
    )
    if isinstance(cached_detail, dict) and cached_detail.get('id') and cached_detail.get('name'):
        return {'ok': True, 'data': cached_detail, 'error': '', 'from_cache': True}
    if item_id <= 0:
        return {'ok': False, 'data': {}, 'error': '无法解析该条目的 GameBanana ID'}

    resolved_weg_id = utils.safe_str(weg_id).strip() or resolve_weg_id(item_type, item_id)
    if not resolved_weg_id:
        # 索引里没有：先补抓该分节最新一页（刚发布/刚更新），仍没有就后台整份重建。
        refresh_index_incremental(item_type)
        resolved_weg_id = resolve_weg_id(item_type, item_id)
    if not resolved_weg_id:
        start_background_index_rebuild()
        return {
            'ok': False,
            'data': {},
            'error': (
                f'WEGFan 索引和最新更新页里都还没有 {item_type} {item_id}；'
                '如果它刚发布，等 WEGFan 收录后再试，或直接用标题搜索定位'
                '（索引正在后台补全）。'
            ),
        }

    try:
        request_started_at = time.time()
        raw_item = wegfan_get(
            config.wegfan_detail_path,
            {'id': resolved_weg_id},
            timeout_seconds=max(8, get_timeout_seconds()),
        )
        log_slow_request(f'WEGFan 详情（{item_type} {item_id}）', time.time() - request_started_at)
        detail = normalize_wegfan_item(raw_item)
        if not detail:
            raise ValueError('WEGFan 详情为空')
        if safe_int(detail.get('id')) != item_id:
            raise ValueError('WEGFan 返回的条目与请求的 GameBanana ID 不一致')
    except Exception as exception_object:
        if isinstance(cached_detail, dict) and cached_detail.get('id'):
            return {
                'ok': True,
                'data': cached_detail,
                'error': utils.safe_str(exception_object),
                'from_cache': True,
            }
        return {'ok': False, 'data': {}, 'error': utils.safe_str(exception_object), 'from_cache': False}

    detail['stale_warning'] = ''
    save_short_cache(detail_memory_cache, 'details', detail_cache_key, detail)
    return {'ok': True, 'data': detail, 'error': '', 'from_cache': False}


def hydrate_item(item: dict[str, Any]) -> dict[str, Any]:
    return get_item_by_id(
        safe_int(item.get('id', 0)),
        utils.safe_str(item.get('item_type', 'Mod'), 'Mod'),
        weg_id=utils.safe_str(item.get('weg_id', '')),
    )


# ---------------------------------------------------------------------------
# 随机与每日
# ---------------------------------------------------------------------------


def _get_base_map_items(prepared: dict[str, Any]) -> list[dict[str, Any]]:
    """优先复用 prepare_index 预切分好的 Maps/Mods 列表，兼容测试注入的精简字典。"""
    if 'map_items' in prepared:
        return prepared['map_items'] or prepared.get('mod_items', [])
    items = prepared.get('items', [])
    map_items = [
        item
        for item in items
        if utils.safe_str(item.get('item_type'), '').casefold() == 'mod'
        and utils.safe_str(item.get('category'), '').casefold() == 'maps'
    ]
    return map_items or [
        item for item in items if utils.safe_str(item.get('item_type'), '').casefold() == 'mod'
    ]


def pick_random_index_item() -> dict[str, Any]:
    index_result = load_index()
    if not index_result.get('ok'):
        return {}
    pool = _get_base_map_items(index_result['data'])
    return random.choice(pool) if pool else {}


def pick_random_via_api() -> dict[str, Any]:
    """索引不可用时的兜底：随机翻一页 WEGFan 的 Maps 搜索结果。"""
    base_params = {
        'section': 'Mod',
        'categoryId': config.wegfan_categories['maps'],
        'sort': config.wegfan_sort_default,
    }
    try:
        first_page = wegfan_get(
            config.wegfan_search_path,
            dict(base_params, page=1, size=1),
            timeout_seconds=max(8, get_timeout_seconds()),
        )
        total_count = safe_int(first_page.get('totalElements')) if isinstance(first_page, dict) else 0
        page_size = 50
        page_count = max(1, (total_count + page_size - 1) // page_size)
        page = random.randint(1, page_count)
        page_data = wegfan_get(
            config.wegfan_search_path,
            dict(base_params, page=page, size=page_size),
            timeout_seconds=max(8, get_timeout_seconds()),
        )
        content = page_data.get('content') if isinstance(page_data, dict) else []
        candidates = [normalize_wegfan_item(raw_item, compact=True) for raw_item in content or []]
        candidates = [item for item in candidates if item.get('id')]
        if not candidates:
            return {'error': 'WEGFan 搜索结果为空'}
        return random.choice(candidates)
    except Exception as exception_object:
        return {'error': utils.safe_str(exception_object)}


def get_random_map(include_cover_mirror: bool = True) -> dict[str, Any]:
    """随机地图：优先本地索引，索引不可用时随机翻页 WEGFan 搜索。"""
    picked = pick_random_index_item()
    if picked:
        detail_result = get_item_by_id(
            safe_int(picked.get('id')),
            'Mod',
            include_cover_mirror,
            weg_id=utils.safe_str(picked.get('weg_id')),
        )
        if detail_result.get('ok'):
            return detail_result
    fallback_picked = pick_random_via_api()
    if fallback_picked.get('id'):
        return get_item_by_id(
            safe_int(fallback_picked.get('id')),
            'Mod',
            include_cover_mirror,
            weg_id=utils.safe_str(fallback_picked.get('weg_id')),
        )
    return {'ok': False, 'data': {}, 'error': fallback_picked.get('error') or '无法抽取随机地图'}


def random_mods(count: int, excluded_ids: set[int] | None = None) -> dict[str, Any]:
    """批量随机，避免重复 ID。"""
    target_count = max(1, int(count))
    excluded = set(excluded_ids or set())
    results = []
    last_error = ''
    for _index in range(target_count):
        selected = None
        for _attempt in range(5):
            random_result = get_random_map(include_cover_mirror=target_count == 1)
            if not random_result.get('ok'):
                last_error = random_result.get('error', '随机地图接口不可用')
                continue
            item = random_result.get('data', {})
            item_id = safe_int(item.get('id'))
            if item_id <= 0 or item_id in excluded:
                last_error = '随机地图接口连续返回了重复条目'
                continue
            selected = item
            excluded.add(item_id)
            break
        if selected is None:
            return {'ok': False, 'results': [], 'error': last_error or '无法抽取足够数量的地图'}
        results.append(selected)
    return {'ok': True, 'results': results, 'error': ''}


# ---------------------------------------------------------------------------
# 挑图池：本地索引里的 Maps 按口径切成六个池子（新/老、热门/冷门、好图/小众）
# ---------------------------------------------------------------------------

POOL_META: dict[str, tuple[str, str]] = {
    'new': ('新图池', '新图'),
    'old': ('老图池', '老图'),
    'hot': ('热门池', '热门'),
    'cold': ('冷门池', '冷门'),
    'good': ('好图池', '好图'),
    'bad': ('小众图池', '小众图'),
}
POOL_ORDER = ['new', 'old', 'hot', 'cold', 'good', 'bad']
DAY_SECONDS = 86400


def get_pool_settings() -> dict[str, Any]:
    """六个池子的口径全部来自 global_config，改阈值不用动代码。"""
    config_dict = utils.load_global_config()

    def int_value(key: str, fallback: int) -> int:
        try:
            return max(0, int(config_dict.get(key, fallback)))
        except Exception:
            return fallback

    def float_value(key: str, fallback: float) -> float:
        try:
            return max(0.0, float(config_dict.get(key, fallback)))
        except Exception:
            return fallback

    return {
        'new_days': max(1, int_value('pool_new_days', 30)),
        'old_days': max(1, int_value('pool_old_days', 365)),
        'hot_min_downloads': int_value('hot_download_threshold', 1000),
        'cold_max_downloads': int_value('pool_cold_max_downloads', 10),
        'ratio_min_downloads': int_value('pool_ratio_min_downloads', 508),
        'good_min_ratio': float_value('pool_good_min_ratio', 2.0),
        'bad_max_ratio': float_value('pool_bad_max_ratio', 0.3),
    }


def get_hot_download_threshold() -> int:
    return int(get_pool_settings()['hot_min_downloads'])


def _format_pool_result(pool_key: str, pool: list[dict[str, Any]], rule: str) -> dict[str, Any]:
    label, short = POOL_META[pool_key]
    heading = f'{label} · {rule} · 池内 {len(pool):,} 张'
    return {
        'ok': bool(pool),
        'key': pool_key,
        'label': label,
        'short': short,
        'pool': pool,
        'pool_size': len(pool),
        'rule': rule,
        'heading': heading,
        'error': '' if pool else f'{label}现在是空的（{rule}）',
    }


def build_pool(key: str, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """按池子口径过滤本地索引里的 Maps；只读索引，不发网络请求。"""
    pool_key = utils.safe_str(key).strip().lower()
    if pool_key not in POOL_META:
        return {
            'ok': False,
            'key': pool_key,
            'label': '',
            'short': '',
            'pool': [],
            'pool_size': 0,
            'rule': '',
            'heading': '',
            'error': '没有这个池子',
        }
    label, short = POOL_META[pool_key]
    settings = settings or get_pool_settings()
    index_result = load_index()
    if not index_result.get('ok'):
        return {
            'ok': False,
            'key': pool_key,
            'label': label,
            'short': short,
            'pool': [],
            'pool_size': 0,
            'rule': '',
            'heading': '',
            'error': index_result.get('error') or 'WEGFan 本地索引不可用',
        }
    base_items = _get_base_map_items(index_result['data'])
    now = int(time.time())
    if pool_key == 'new':
        days = int(settings['new_days'])
        cutoff = now - days * DAY_SECONDS
        pool = [item for item in base_items if (created := safe_int(item.get('created_at'))) > 0 and created >= cutoff]
        rule = f'发布 < {days} 天'
    elif pool_key == 'old':
        days = int(settings['old_days'])
        cutoff = now - days * DAY_SECONDS
        pool = [item for item in base_items if 0 < (created := safe_int(item.get('created_at'))) <= cutoff]
        rule = f'发布 > {days} 天'
    elif pool_key == 'hot':
        limit = int(settings['hot_min_downloads'])
        pool = [item for item in base_items if safe_int(item.get('downloads')) > limit]
        rule = f'下载 > {limit:,}'
    elif pool_key == 'cold':
        limit = int(settings['cold_max_downloads'])
        pool = [item for item in base_items if safe_int(item.get('downloads')) < limit]
        rule = f'下载 < {limit:,}'
    else:
        min_downloads = int(settings['ratio_min_downloads'])
        ratio_limit = float(
            settings['good_min_ratio'] if pool_key == 'good' else settings['bad_max_ratio']
        )
        pool = []
        is_good = pool_key == 'good'
        for item in base_items:
            downloads = safe_int(item.get('downloads'))
            if downloads < min_downloads:
                continue
            ratio = (safe_int(item.get('likes')) * 100.0 / downloads) if downloads > 0 else 0.0
            if (ratio >= ratio_limit) if is_good else (ratio <= ratio_limit):
                pool.append(item)
        if is_good:
            rule = f'赞/下载 ≥ {ratio_limit:g}% · 下载 ≥ {min_downloads:,}'
        else:
            rule = f'赞/下载 ≤ {ratio_limit:g}% · 下载 ≥ {min_downloads:,}'
    return _format_pool_result(pool_key, pool, rule)


def build_all_pools() -> list[dict[str, Any]]:
    """发现页用：单次遍历 Maps 列表同时计算全部六个池子，避免重复过滤六遍。"""
    settings = get_pool_settings()
    index_result = load_index()
    if not index_result.get('ok'):
        error_text = index_result.get('error') or 'WEGFan 本地索引不可用'
        return [
            {
                'ok': False,
                'key': key,
                'label': POOL_META[key][0],
                'short': POOL_META[key][1],
                'pool': [],
                'pool_size': 0,
                'rule': '',
                'heading': '',
                'error': error_text,
            }
            for key in POOL_ORDER
        ]
    base_items = _get_base_map_items(index_result['data'])
    now = int(time.time())
    new_days = int(settings['new_days'])
    old_days = int(settings['old_days'])
    new_cutoff = now - new_days * DAY_SECONDS
    old_cutoff = now - old_days * DAY_SECONDS
    hot_limit = int(settings['hot_min_downloads'])
    cold_limit = int(settings['cold_max_downloads'])
    min_downloads = int(settings['ratio_min_downloads'])
    good_min_ratio = float(settings['good_min_ratio'])
    bad_max_ratio = float(settings['bad_max_ratio'])

    buckets: dict[str, list[dict[str, Any]]] = {key: [] for key in POOL_ORDER}
    new_bucket = buckets['new']
    old_bucket = buckets['old']
    hot_bucket = buckets['hot']
    cold_bucket = buckets['cold']
    good_bucket = buckets['good']
    bad_bucket = buckets['bad']
    for item in base_items:
        created = item.get('created_at')
        if type(created) is not int:
            created = safe_int(created)
        if created > 0:
            if created >= new_cutoff:
                new_bucket.append(item)
            if created <= old_cutoff:
                old_bucket.append(item)
        downloads = item.get('downloads')
        if type(downloads) is not int:
            downloads = safe_int(downloads)
        if downloads > hot_limit:
            hot_bucket.append(item)
        if downloads < cold_limit:
            cold_bucket.append(item)
        if downloads >= min_downloads:
            likes = item.get('likes')
            if type(likes) is not int:
                likes = safe_int(likes)
            ratio = (likes * 100.0 / downloads) if downloads > 0 else 0.0
            if ratio >= good_min_ratio:
                good_bucket.append(item)
            if ratio <= bad_max_ratio:
                bad_bucket.append(item)

    rules = {
        'new': f'发布 < {new_days} 天',
        'old': f'发布 > {old_days} 天',
        'hot': f'下载 > {hot_limit:,}',
        'cold': f'下载 < {cold_limit:,}',
        'good': f'赞/下载 ≥ {good_min_ratio:g}% · 下载 ≥ {min_downloads:,}',
        'bad': f'赞/下载 ≤ {bad_max_ratio:g}% · 下载 ≥ {min_downloads:,}',
    }
    return [_format_pool_result(key, buckets[key], rules[key]) for key in POOL_ORDER]


def _draw_from_pool(
    pool: list[dict[str, Any]], target_count: int
) -> tuple[list[dict[str, Any]], str]:
    """池内随机抽 count 张（不重复），逐条取详情；详情失败就换池内下一条。"""
    wanted = min(target_count, len(pool))
    max_attempts = max(3, wanted * 3)
    sample_size = min(len(pool), max_attempts)
    candidates = random.sample(pool, sample_size)
    results: list[dict[str, Any]] = []
    last_error = ''
    for item in candidates:
        if len(results) >= wanted:
            break
        detail_result = get_item_by_id(
            safe_int(item.get('id')),
            'Mod',
            target_count == 1,
            weg_id=utils.safe_str(item.get('weg_id')),
        )
        if not detail_result.get('ok'):
            last_error = detail_result.get('error', '')
            continue
        results.append(detail_result.get('data', {}))
    return results, last_error


def pool_mods(key: str, count: int) -> dict[str, Any]:
    """从指定池子随机抽 count 张，连池规模与标题一起返回给页面用。"""
    target_count = max(1, int(count))
    pool_result = build_pool(key)
    pool = list(pool_result.get('pool', []))
    base = {
        'key': pool_result.get('key', ''),
        'label': pool_result.get('label', ''),
        'short': pool_result.get('short', ''),
        'pool_size': len(pool),
        'heading': pool_result.get('heading', ''),
        'rule': pool_result.get('rule', ''),
        'count': target_count,
    }
    if not pool:
        return dict(base, ok=False, results=[], error=pool_result.get('error', '池子不可用'))
    results, last_error = _draw_from_pool(pool, target_count)
    if not results:
        return dict(base, ok=False, results=[], error=last_error or '池内地图详情获取失败')
    return dict(base, ok=True, results=results, error='')


def get_hong_kong_date() -> str:
    return datetime.datetime.now(ZoneInfo('Asia/Hong_Kong')).strftime('%Y-%m-%d')


def get_daily_mod(date_text: str | None = None) -> dict[str, Any]:
    date_value = date_text or get_hong_kong_date()
    random_result = get_random_map(include_cover_mirror=True)
    if not random_result.get('ok'):
        return {'ok': False, 'data': {}, 'date': date_value, 'error': random_result.get('error', '')}
    return {'ok': True, 'data': random_result.get('data', {}), 'date': date_value, 'error': ''}


# ---------------------------------------------------------------------------
# 下载分组与文本格式化
# ---------------------------------------------------------------------------


def extract_file_id(url_or_id: Any) -> int:
    try:
        numeric_id = int(url_or_id)
        if numeric_id > 0:
            return numeric_id
    except Exception:
        pass
    matched = re.search(r'(\d+)(?:\D*)$', utils.safe_str(url_or_id))
    return int(matched.group(1)) if matched else 0


def group_updater_components(components: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[int, dict[str, Any]] = {}
    for component in components:
        file_id = extract_file_id(component.get('GameBananaFileId', 0))
        if file_id <= 0:
            file_id = extract_file_id(component.get('URL', ''))
        if file_id <= 0:
            continue
        group = grouped.setdefault(
            file_id,
            {
                'file_id': file_id,
                'components': [],
                'versions': [],
                'entries': [],
                'size': int(component.get('Size', 0) or 0),
                'last_update': int(component.get('LastUpdate', 0) or 0),
                'verified': True,
            },
        )
        internal_name = utils.safe_str(component.get('InternalName', ''))
        version = utils.safe_str(component.get('Version', '未知'))
        if internal_name and internal_name not in group['components']:
            group['components'].append(internal_name)
        if version and version not in group['versions']:
            group['versions'].append(version)
        entry = {'name': internal_name or f'文件 {file_id}', 'version': version or '未知'}
        if entry not in group['entries']:
            group['entries'].append(entry)
        group['last_update'] = max(group['last_update'], int(component.get('LastUpdate', 0) or 0))
        group['size'] = max(group['size'], int(component.get('Size', 0) or 0))
    return sorted(grouped.values(), key=lambda item: item.get('last_update', 0), reverse=True)


def build_download_groups(detail: dict[str, Any]) -> list[dict[str, Any]]:
    groups = group_updater_components(detail.get('updater_components', []))
    if groups:
        return groups
    files = [file_item for file_item in detail.get('files', []) if not file_item.get('archived')]
    files.sort(key=lambda item: item.get('created_at', 0), reverse=True)
    if not files:
        return []
    fallback_groups = []
    for file_item in files:
        file_id = int(file_item.get('id', 0) or 0)
        if file_id <= 0:
            continue
        version = file_item.get('version') or detail.get('page_version') or file_item.get('description') or '未知'
        file_name = file_item.get('name') or detail.get('name', f'文件 {file_id}')
        fallback_groups.append(
            {
                'file_id': file_id,
                'components': [file_name],
                'versions': [version],
                'entries': [{'name': file_name, 'version': version}],
                'size': file_item.get('size', 0),
                'last_update': file_item.get('created_at', 0),
                'verified': False,
            }
        )
    return fallback_groups


def get_download_urls(file_id: int) -> dict[str, str]:
    """下载地址统一走 WEGFan 镜像。"""
    return {'wegfan': config.wegfan_gamebanana_file_url.format(file_id=int(file_id))}


def strip_html_text(source_text: str) -> str:
    text = re.sub(r'<(?:script|style)[^>]*>.*?</(?:script|style)>', ' ', source_text, flags=re.I | re.S)
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.I)
    text = re.sub(r'</(?:p|li|div|h\d)>', '\n', text, flags=re.I)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = html.unescape(text)
    text = re.sub(r'[ \t\r\f\v]+', ' ', text)
    text = re.sub(r' *\n *', '\n', text)
    text = re.sub(r'\n\s*\n+', '\n', text)
    return text.strip()


def truncate_text(source_text: str, max_length: int) -> str:
    text = strip_html_text(source_text)
    if len(text) <= max_length:
        return text
    return f'{text[: max(1, max_length - 1)].rstrip()}…'


def format_file_size(byte_size: Any) -> str:
    try:
        size = float(byte_size)
    except Exception:
        return '未知'
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024 or unit == 'GB':
            return f'{size:.1f} {unit}'
        size /= 1024
    return '未知'


def format_credit_text(detail: dict[str, Any]) -> str:
    groups = []
    for group in detail.get('credits', []):
        author_texts = []
        for author in group.get('authors', []):
            name = utils.safe_str(author.get('name', ''))
            role = utils.safe_str(author.get('role', ''))
            if name:
                author_texts.append(f'{name}（{role}）' if role else name)
        if author_texts:
            groups.append(f'{group.get("group", "署名")}：{"、".join(author_texts)}')
    return '；'.join(groups)


def format_component_entry(entry: dict[str, Any]) -> str:
    name = utils.safe_str(entry.get('name', '未知组件'), '未知组件')
    version = utils.safe_str(entry.get('version', '未知'), '未知')
    if version != '未知' and not version.lower().startswith('v'):
        version = f'v{version}'
    return f'{name} {version}'


def format_publish_time(value: Any) -> str:
    """把 created_at 时间戳格式化成香港时区的发布日期（附距今多久）。"""
    stamp = safe_int(value)
    if stamp <= 0:
        return ''
    moment = datetime.datetime.fromtimestamp(stamp, tz=ZoneInfo('Asia/Hong_Kong'))
    today = datetime.datetime.now(ZoneInfo('Asia/Hong_Kong')).date()
    days = (today - moment.date()).days
    date_text = moment.strftime('%Y-%m-%d')
    if days <= 0:
        return f'{date_text}（今天）'
    if days < 30:
        return f'{date_text}（{days} 天前）'
    if days < 365:
        return f'{date_text}（{days // 30} 个月前）'
    return f'{date_text}（{days // 365} 年前）'


def format_publish_and_update(detail: dict[str, Any]) -> tuple[str, str]:
    """详情页用的「发布 / 更新」两行文字；更新与发布同一天时只留发布。"""
    created_raw = safe_int(detail.get('created_at'))
    created_text = format_publish_time(created_raw)
    if not created_text:
        return '', ''
    updated_raw = safe_int(detail.get('updated_at'))
    if updated_raw <= 0:
        return created_text, ''
    zone = ZoneInfo('Asia/Hong_Kong')
    created_day = datetime.datetime.fromtimestamp(created_raw, tz=zone).date()
    updated_day = datetime.datetime.fromtimestamp(updated_raw, tz=zone).date()
    if updated_day <= created_day:
        return created_text, ''
    return created_text, format_publish_time(updated_raw)


def format_item_id(detail: dict[str, Any]) -> str:
    """Mod 直接显示纯数字 ID；非 Mod 分类保留 Section:ID 便于直查。"""
    item_id = safe_int(detail.get('id', 0))
    item_type = utils.safe_str(detail.get('item_type'), 'Mod').strip() or 'Mod'
    if item_type.casefold() == 'mod':
        return str(item_id)
    return f'{item_type}:{item_id}'


def format_detail(detail: dict[str, Any], compact: bool = False, heading: str = '') -> str:
    global_config = utils.load_global_config()
    description_limit = int(global_config.get('description_max_length', 320))
    credit_limit = int(global_config.get('credit_max_length', 180))
    component_limit = 1 if compact else int(global_config.get('detail_download_component_limit', 6))
    description_source = detail.get('description') or detail.get('text') or '暂无简介'
    description = truncate_text(description_source, description_limit) or '暂无简介'
    category_text = ' / '.join(
        value for value in [detail.get('category', ''), detail.get('subcategory', '')] if value
    ) or '未分类'
    tag_text = '、'.join(detail.get('tags', [])) or '无'
    active_credit_limit = min(100, credit_limit) if compact else credit_limit
    credit_text = truncate_text(format_credit_text(detail), active_credit_limit)
    author_text = truncate_text(
        utils.safe_str(detail.get('author', '未知作者'), '未知作者'),
        active_credit_limit,
    ) or '未知作者'

    image_prefix = ''
    cover_url = utils.safe_str(detail.get('cover_url', ''))
    if global_config.get('show_cover_image_switch', True) and cover_url:
        image_prefix = f'[OP:image,file={utils.op_escape(cover_url)}]'
    lines = []
    if heading:
        lines.append(heading)
    lines.extend(
        [
            f'【{detail.get("name", "未知标题")}】',
            f'ID：{format_item_id(detail)}',
            f'作者/投稿者：{author_text}',
        ]
    )
    if credit_text:
        lines.append(f'完整署名：{credit_text}')
    detail_lines = [
        f'分类：{category_text}',
        f'标签：{tag_text}',
        f'数据：下载 {detail.get("downloads", 0):,} / 浏览 {detail.get("views", 0):,} / 喜欢 {detail.get("likes", 0):,}',
    ]
    publish_text, update_text = format_publish_and_update(detail)
    if not compact:
        if update_text:
            detail_lines.insert(0, f'更新：{update_text}')
        if publish_text:
            detail_lines.insert(0, f'发布：{publish_text}')
    if not compact:
        detail_lines.append(f'简介：{description}')
    detail_lines.append(f'Mod 页面：{detail.get("page_url", "")}')
    lines.extend(detail_lines)

    download_groups = build_download_groups(detail)
    file_url_map = {}
    for file_item in detail.get('files', []):
        file_id = int(file_item.get('id', 0) or 0)
        if file_id > 0 and file_item.get('url'):
            file_url_map[file_id] = utils.safe_str(file_item['url'])
    if download_groups:
        lines.append('最新下载：')
        for index, group in enumerate(download_groups[: max(1, component_limit)], start=1):
            entry_texts = [format_component_entry(entry) for entry in group.get('entries', [])]
            component_text = '、'.join(entry_texts) or '、'.join(group.get('components', []))
            component_text = component_text or f'文件 {group.get("file_id", 0)}'
            verified = bool(group.get('verified'))
            marker = '含 Everest mod 清单' if verified else '无 mod 清单'
            lines.append(
                f'{index}. {component_text}\n'
                f'   大小：{format_file_size(group.get("size", 0))}｜{marker}'
            )
            file_id = int(group.get('file_id', 0) or 0)
            download_url = file_url_map.get(file_id) or get_download_urls(file_id)['wegfan']
            lines.append(f'   WEGFan 镜像：{download_url}')
            if not verified:
                lines.append('   提示：该文件没有 mod 清单信息，可能不是可直接加载的 Mod。')
        if len(download_groups) > component_limit:
            lines.append(f'另有 {len(download_groups) - component_limit} 个当前组件未展开。')
    else:
        lines.append('最新下载：未找到可用文件。')

    if detail.get('stale_warning'):
        lines.append('提示：部分实时数据获取失败，本次使用了缓存中的旧数据。')
    return image_prefix + '\n'.join(lines)


def format_list_item(item: dict[str, Any], index: int) -> str:
    category = ' / '.join(value for value in [item.get('category'), item.get('subcategory')] if value)
    suffix = f'｜{category}' if category else ''
    return f'{index}. {item.get("name", "未知标题")}｜{item.get("author", "未知作者")}{suffix}'


# ---------------------------------------------------------------------------
# Celeste Endless
# ---------------------------------------------------------------------------


def make_endless_snapshot(state: dict[str, Any]) -> dict[str, Any]:
    """生成紧凑撤销快照：history 仅追加不改写，因此只记录长度，避免 undo_stack 呈 O(N²) 膨胀。"""
    snapshot = {
        key: copy.deepcopy(value)
        for key, value in state.items()
        if key not in ('undo_stack', 'history')
    }
    history = state.get('history')
    snapshot['history_len'] = len(history) if isinstance(history, list) else 0
    return snapshot


def compact_endless_map(raw_map: dict[str, Any]) -> dict[str, Any]:
    item = raw_map if isinstance(raw_map, dict) else {}
    return {
        'id': safe_int(item.get('id', 0)),
        'weg_id': utils.safe_str(item.get('weg_id', '')),
        'item_type': utils.safe_str(item.get('item_type', 'Mod'), 'Mod'),
        'name': utils.safe_str(item.get('name', '未知地图'), '未知地图'),
        'author': utils.safe_str(item.get('author', '未知作者'), '未知作者'),
        'category': utils.safe_str(item.get('category', '')),
        'subcategory': utils.safe_str(item.get('subcategory', '')),
        'cover_url': utils.safe_str(item.get('cover_url', '')),
        'cover_urls': copy.deepcopy(item.get('cover_urls', [])),
        'page_url': utils.safe_str(item.get('page_url', '')),
        'credits': copy.deepcopy(item.get('credits', [])),
    }


def new_endless_state(initial_skips: int, current_map: dict[str, Any]) -> dict[str, Any]:
    current_time = int(time.time())
    return {
        'version': 2,
        'run_id': uuid.uuid4().hex,
        'status': 'active',
        'initial_skips': initial_skips,
        'skips': initial_skips,
        'clears': 0,
        'current_map': compact_endless_map(current_map),
        'history': [],
        'undo_stack': [],
        'score_recorded': False,
        'started_at': current_time,
        'updated_at': current_time,
    }


def safe_nonnegative_int(value: Any, default_value: int = 0) -> int:
    """把存档字段安全转换为非负整数。"""
    try:
        return max(0, int(value or 0))
    except Exception:
        return max(0, int(default_value))


def normalize_endless_record(record: dict[str, Any] | None) -> dict[str, Any]:
    """补齐并重新计算个人无尽战绩汇总。"""
    source = copy.deepcopy(record) if isinstance(record, dict) else {}
    raw_history = source.get('history', [])
    history = []
    seen_run_ids = set()
    if isinstance(raw_history, list):
        for raw_entry in raw_history:
            if not isinstance(raw_entry, dict):
                continue
            run_id = utils.safe_str(raw_entry.get('run_id', '')).strip()
            if not run_id or run_id in seen_run_ids:
                continue
            seen_run_ids.add(run_id)
            history.append(
                {
                    'run_id': run_id,
                    'score': safe_nonnegative_int(raw_entry.get('score', 0)),
                    'result': utils.safe_str(raw_entry.get('result', 'ended'), 'ended'),
                    'finished_at': safe_nonnegative_int(raw_entry.get('finished_at', 0)),
                }
            )
    if history:
        last_entry = history[-1]
        last_score = last_entry['score']
        best_score = max(entry['score'] for entry in history)
        last_result = last_entry['result']
        last_finished_at = last_entry['finished_at']
        total_runs = len(history)
    else:
        last_score = safe_nonnegative_int(source.get('last_endless_score', 0))
        best_score = max(last_score, safe_nonnegative_int(source.get('best_endless_score', 0)))
        total_runs = safe_nonnegative_int(source.get('total_runs', 0))
        last_result = utils.safe_str(source.get('last_result', ''))
        last_finished_at = safe_nonnegative_int(source.get('last_finished_at', 0))
    return {
        'last_endless_score': last_score,
        'best_endless_score': best_score,
        'total_runs': total_runs,
        'last_result': last_result,
        'last_finished_at': last_finished_at,
        'history': history,
    }


def add_endless_score_record(
    record: dict[str, Any] | None,
    state: dict[str, Any],
    result: str,
) -> dict[str, Any]:
    """加入一局无尽战绩；相同 run_id 不会重复计数。"""
    normalized = normalize_endless_record(record)
    run_id = utils.safe_str(state.get('run_id', '')).strip()
    if not run_id:
        raise ValueError('无尽挑战缺少 run_id')
    if any(entry.get('run_id') == run_id for entry in normalized['history']):
        return normalized
    normalized['history'].append(
        {
            'run_id': run_id,
            'score': safe_nonnegative_int(state.get('clears', 0)),
            'result': utils.safe_str(result, 'ended'),
            'finished_at': safe_nonnegative_int(state.get('finished_at', 0), int(time.time())),
        }
    )
    return normalize_endless_record(normalized)


def remove_endless_score_record(record: dict[str, Any] | None, run_id: str) -> dict[str, Any]:
    """撤销失败状态时移除对应战绩并重算个人汇总。"""
    normalized = normalize_endless_record(record)
    target_run_id = utils.safe_str(run_id).strip()
    normalized['history'] = [
        entry for entry in normalized['history'] if entry.get('run_id') != target_run_id
    ]
    normalized['last_endless_score'] = 0
    normalized['best_endless_score'] = 0
    normalized['total_runs'] = 0
    normalized['last_result'] = ''
    normalized['last_finished_at'] = 0
    return normalize_endless_record(normalized)


def format_endless_record(record: dict[str, Any] | None) -> str:
    """格式化个人无尽战绩。"""
    normalized = normalize_endless_record(record)
    result_name_dict = {
        'failed': '失败 / Failed',
        'give_up': '放弃 / Gave Up',
        'ended': '结束 / Ended',
        'replaced': '重新开始 / Restarted',
    }
    lines = [
        '【Celeste Endless 记录 / Record】',
        f'上次无尽分数 / Last Score：{normalized["last_endless_score"]}',
        f'最佳无尽分数 / Best Score：{normalized["best_endless_score"]}',
        f'已记录局数 / Runs：{normalized["total_runs"]}',
    ]
    if normalized.get('last_result'):
        result_text = result_name_dict.get(normalized['last_result'], normalized['last_result'])
        lines.append(f'上次结果 / Last Result：{result_text}')
    return '\n'.join(lines)


def transition_endless(
    state: dict[str, Any],
    action: str,
    next_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """复刻 Celeste Endless 的主要状态机。"""
    if not isinstance(state, dict) or state.get('status') not in ['active', 'pending', 'failed']:
        raise ValueError('当前没有可操作的无尽挑战')

    if action == 'undo':
        undo_stack = copy.deepcopy(state.get('undo_stack', []))
        if not undo_stack:
            raise ValueError('没有可以撤销的操作')
        restored = undo_stack.pop()
        # 兼容旧存档里含完整 history 的撤销帧，以及新版紧凑 history_len 增量帧。
        if 'history' not in restored:
            current_history = state.get('history')
            history_list = copy.deepcopy(current_history) if isinstance(current_history, list) else []
            target_len = safe_nonnegative_int(restored.pop('history_len', len(history_list)))
            restored['history'] = history_list[:target_len]
        else:
            restored.pop('history_len', None)
        restored['undo_stack'] = undo_stack
        restored['updated_at'] = int(time.time())
        return restored

    if state.get('status') == 'failed':
        raise ValueError('本局已经失败，只能撤销、重新开始或结束挑战')
    if state.get('status') == 'pending':
        raise ValueError('上一项成绩已保存，请先继续抽取下一图或撤销')

    result = copy.deepcopy(state)
    undo_stack = copy.deepcopy(result.get('undo_stack', []))
    undo_stack.append(make_endless_snapshot(result))
    result['undo_stack'] = undo_stack[-20:]

    if action == 'reroll' and next_map is None:
        raise ValueError('未能抽取下一张地图')

    current_map = compact_endless_map(result.get('current_map', {}))
    if action == 'clear':
        result['clears'] = int(result.get('clears', 0)) + 1
        result.setdefault('history', []).append({'result': 'clear', 'map': current_map})
        result['current_map'] = compact_endless_map(next_map) if next_map is not None else {}
        result['status'] = 'active' if next_map is not None else 'pending'
    elif action == 'full_clear':
        result['clears'] = int(result.get('clears', 0)) + 1
        result['skips'] = int(result.get('skips', 0)) + 1
        result.setdefault('history', []).append({'result': 'full_clear', 'map': current_map})
        result['current_map'] = compact_endless_map(next_map) if next_map is not None else {}
        result['status'] = 'active' if next_map is not None else 'pending'
    elif action == 'skip':
        if int(result.get('skips', 0)) <= 0:
            result['status'] = 'failed'
        else:
            result['skips'] = int(result.get('skips', 0)) - 1
            result.setdefault('history', []).append({'result': 'skip', 'map': current_map})
            result['current_map'] = compact_endless_map(next_map) if next_map is not None else {}
            result['status'] = 'active' if next_map is not None else 'pending'
    elif action == 'reroll':
        result['current_map'] = compact_endless_map(next_map)
    elif action == 'give_up':
        result['status'] = 'failed'
    else:
        raise ValueError('未知无尽模式操作')

    result['updated_at'] = int(time.time())
    return result


def format_endless_state(state: dict[str, Any], notice: str = '') -> str:
    status_name_dict = {'active': '进行中', 'pending': '等待抽取下一图', 'failed': '已失败'}
    status_text = status_name_dict.get(state.get('status'), '未知')
    current_map = state.get('current_map', {})
    lines = []
    if notice:
        lines.append(notice)
    lines.extend([
        '【Celeste Endless】',
        f'状态：{status_text}',
        f'分数：{int(state.get("clears", 0))}',
        f'剩余跳过：{int(state.get("skips", 0))}',
    ])
    if current_map:
        credited_names = []
        for group in current_map.get('credits', []):
            for author in group.get('authors', []):
                name = utils.safe_str(author.get('name', ''))
                if name and name not in credited_names:
                    credited_names.append(name)
        lines.extend(
            [
                f'当前地图：{current_map.get("name", "未知地图")}',
                f'作者：{current_map.get("author", "未知作者")}',
                f'页面：{current_map.get("page_url", "")}',
            ]
        )
        if credited_names:
            lines.insert(-1, f'完整署名：{"、".join(credited_names)}')
    if state.get('status') == 'active':
        lines.append('操作：通关 / 全收集 / 跳过 / 坏图 / 撤销 / 放弃')
    elif state.get('status') == 'pending':
        lines.append('上一项成绩已保存；请使用“.clst无尽 继续”重试抽取下一图，或使用“撤销”。')
    else:
        lines.append('可使用“.clst无尽 撤销”恢复，或“.clst无尽 开始”重新挑战。')
    image_prefix = ''
    cover_url = utils.safe_str(current_map.get('cover_url', ''))
    if utils.load_global_config().get('show_cover_image_switch', True) and cover_url:
        image_prefix = f'[OP:image,file={utils.op_escape(cover_url)}]'
    return image_prefix + '\n'.join(lines)
