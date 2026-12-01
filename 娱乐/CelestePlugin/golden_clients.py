"""金榜与难图榜（Hist）公共接口。全量数据只由后台任务更新，查询只读快照。"""

import json
import math
import os
import re
import threading
import time
import urllib.parse
import uuid
from collections import OrderedDict
from dataclasses import dataclass

from . import config, function, utils


_GB = 'https://goldberries.net/api'
_GIST = 'https://cngist.com/api'
_CNHIST = 'https://bbs.celemiao.com/api/hist'
_HISY = 'https://www.hardclears.com'
_MINUTE = 60
_HOUR = 60 * _MINUTE
_TIMEOUT = 15
_CACHE_LIMIT = 300
_HIST_LIMIT = 200
_RSC_LIMIT = 8 * 1024 * 1024
_RSC_LOG_INTERVAL = 5 * _MINUTE

_cache_lock = threading.Lock()
_memory_cache = OrderedDict()
_refresh_lock = threading.Lock()
_refresh_retry_at = {}
_next_refresh_check = 0.0
_target_lock = threading.Lock()
_target_pending = set()
_TARGET_LIMIT = 8

_cnhist_lock = threading.Lock()
_last_cnhist_request = None
_cnhist_failures = 0
_cnhist_retry_at = 0.0
_CNHIST_INTERVAL = 5.0
_CNHIST_QUEUE_TIMEOUT = 30.0
_CNHIST_PAGE_QUEUE_LIMIT = 16
_CNHIST_MAX_PAGES = 25
_cnhist_pages_lock = threading.Lock()
_cnhist_pages_pending = {}
_cnhist_pages_active = False

_hisy_lock = threading.Lock()
_gb_map_lock = threading.Lock()
_failure_delays = {}
_rsc_log_times = {}


def _log(message):
    utils.error_log(getattr(utils, 'runtime_proc', None), message)


def _cache_path(key):
    return os.path.join(config.plugin_data_dir, 'cache', 'golden', f'{key}.json')


def _read_disk(key):
    entry = utils.read_json_file(_cache_path(key), None)
    if not isinstance(entry, dict) or not isinstance(entry.get('data'), (dict, list)):
        return None
    saved_at = entry.get('saved_at')
    if type(saved_at) not in (int, float) or not 0 <= saved_at < math.inf:
        return None
    return entry


def _write_disk(key, data):
    return utils.save_json_file(_cache_path(key), {'saved_at': time.time(), 'data': data})


def _memory_get(key):
    with _cache_lock:
        entry = _memory_cache.get(key)
        if entry is not None:
            _memory_cache.move_to_end(key)
        return entry


def _memory_put(key, saved_at, data):
    with _cache_lock:
        _memory_store(key, (saved_at, data))


def _memory_store(key, entry):
    # 调用者持有 _cache_lock。
    _memory_cache[key] = entry
    _memory_cache.move_to_end(key)
    if key[0] in ('cnhist_map', 'cnhist_player', 'cnhist_user', 'hisy_map', 'hisy_player'):
        site = key[0].split('_', 1)[0]
        group = [cached for cached in _memory_cache if len(cached) == 2 and cached[0].startswith(f'{site}_')]
        if len(group) > _HIST_LIMIT:
            del _memory_cache[group[0]]
    if len(_memory_cache) > _CACHE_LIMIT:
        _memory_cache.popitem(last=False)


def _is_fresh(entry, ttl):
    return entry is not None and 0 <= time.time() - entry[0] < ttl


def _url(base, path, params=()):
    url = f'{base}{path}'
    if params:
        url += '?' + urllib.parse.urlencode(params, doseq=True)
    return url


def _path_component(value):
    return urllib.parse.quote(str(value), safe='')


def _http(url, *, headers=None, timeout=_TIMEOUT):
    try:
        return function.http_get(url, extra_headers=headers, timeout_seconds=timeout)
    except (OSError, ValueError):
        return {}


def _json(url, expected, timeout=_TIMEOUT):
    response = _http(url, timeout=timeout)
    status = response.get('status', 0)
    if status != 200 or not response.get('ok'):
        return status, None
    try:
        payload = function.decode_json_response(response)
    except (ValueError, RecursionError):
        return status, None
    return status, payload if isinstance(payload, expected) else None


def _site_request(site, lock, request):
    """串行访问 GB 单图及 Hisy；失败后的冷却不在前台重试。"""
    if not lock.acquire(timeout=_TIMEOUT):
        return 0, None
    try:
        failures, retry_at = _failure_delays.get(site, (0, 0))
        if time.monotonic() < retry_at:
            return 0, None
        status, data = request()
        if data is not None or status == 404:
            _failure_delays.pop(site, None)
        else:
            delay = 2 ** min(failures, 2)
            _failure_delays[site] = (min(failures + 1, 3), time.monotonic() + delay)
        return status, data
    finally:
        lock.release()


def _cached_json(key, ttl, url, expected):
    entry = _memory_get(key)
    if _is_fresh(entry, ttl):
        return entry[1]
    _, data = _json(url, expected)
    if data is not None:
        _memory_put(key, time.time(), data)
    return data


def gb_map_result(map_id):
    identifier = str(map_id)
    if not re.fullmatch(r'[0-9]+', identifier):
        return None, 404
    key = ('gb_map', identifier)
    entry = _memory_get(key)
    if _is_fresh(entry, 30 * _MINUTE):
        return entry[1], 200
    url = _url(_GB, '/map', {'id': identifier, 'challenges': 'true', 'submissions': 'true'})
    status, data = _site_request('gb_map', _gb_map_lock, lambda: _json(url, dict))
    if data is not None:
        _memory_put(key, time.time(), data)
    return data, status


def gb_map(map_id):
    return gb_map_result(map_id)[0]


def gb_map_cached(map_id):
    entry = _memory_get(('gb_map', str(map_id)))
    return entry[1] if entry is not None else None


def _challenge_key(challenge_ids):
    try:
        return tuple(sorted({int(challenge_id) for challenge_id in challenge_ids}))
    except (TypeError, ValueError, OverflowError):
        return None


def gb_tag_counts(challenge_ids, *, cache_only=False):
    ids = _challenge_key(challenge_ids)
    if ids is None:
        return None
    if not ids:
        return []
    key = ('gb_tag_counts', ids)
    if cache_only:
        entry = _memory_get(key)
        return entry[1] if entry is not None else None
    url = _url(_GB, '/tag/challenge', {'challenge_id[]': ids})
    return _cached_json(key, 30 * _MINUTE, url, list)


def schedule_gb_tags(challenge_ids):
    ids = _challenge_key(challenge_ids)
    if ids and not _is_fresh(_memory_get(('gb_tag_counts', ids)), 30 * _MINUTE):
        _schedule_target(('gb_tag_counts', ids), lambda: gb_tag_counts(ids))


def gb_search(q):
    q = str(q)
    return _cached_json(('gb_search', q), 10 * _MINUTE, _url(_GB, '/search', {'q': q, 'in': 'maps'}), dict)


def gb_player_stats(pid):
    url = _url(_GB, '/player/stats', {'id': pid})
    return _cached_json(('gb_player_stats', str(pid)), _HOUR, url, dict)


def gb_player_submissions(pid):
    url = _url(_GB, '/player/submissions', {'player_id': pid})
    return _cached_json(('gb_player_submissions', str(pid)), 30 * _MINUTE, url, list)


def gb_online():
    return _cached_json(('gb_online',), _MINUTE, _url(_GB, '/ingame-status/online'), list)


def gb_campaign_by_gb_url(url):
    url = str(url)
    endpoint = _url(_GB, '/campaign/find-by-gb-url', {'gamebanana_url': url})
    return _cached_json(('gb_campaign_by_url', url), _HOUR, endpoint, list)


def gist_online():
    return _cached_json(('gist_online',), 30, _url(_GIST, '/online'), dict)


def _refresh_gb_maps():
    # 旧 data-dump 接口返回 HTTP 500；当前 /api/map 的全量模式返回相同的地图集。
    maps = _bg_json(_GB, '/map', list, {'id': 'all', 'challenges': 'false', 'submissions': 'false'})
    if maps is None:
        return None
    result = []
    for item in maps:
        if not isinstance(item, dict) or 'id' not in item or 'name' not in item:
            continue
        row = _select_fields(item, ('id', 'name', 'url', 'author_gb_name', 'campaign_id', 'date_created'))
        campaign = item.get('campaign')
        if isinstance(campaign, dict):
            row['campaign'] = _select_fields(campaign, ('id', 'name', 'url', 'author_gb_name', 'icon_url'))
        result.append(row)
    return result


def _cnhist_request(path, *, params=(), base=_CNHIST, attempts=1, matches=None):
    global _last_cnhist_request, _cnhist_failures, _cnhist_retry_at
    deadline = time.monotonic() + _CNHIST_QUEUE_TIMEOUT
    result = (0, None)
    url = _url(base, path, params)
    for _ in range(attempts):
        if not _cnhist_lock.acquire(timeout=max(0, deadline - time.monotonic())):
            break
        try:
            now = time.monotonic()
            ready_at = max(now, _cnhist_retry_at)
            if _last_cnhist_request is not None:
                ready_at = max(ready_at, _last_cnhist_request + _CNHIST_INTERVAL)
            if deadline <= ready_at:
                break
            if now < ready_at:
                time.sleep(ready_at - now)
            if time.monotonic() >= deadline:
                break
            result = _json(url, dict)
            _last_cnhist_request = time.monotonic()
            status, data = result
            if data is not None and matches is not None and not matches(data):
                data = None
                result = (status, None)
            if data is not None or status == 404:
                _cnhist_failures = 0
                _cnhist_retry_at = 0.0
                break
            _cnhist_retry_at = _last_cnhist_request + _CNHIST_INTERVAL * 2 ** _cnhist_failures
            _cnhist_failures = min(_cnhist_failures + 1, 2)
        finally:
            _cnhist_lock.release()
    return result


def _cnhist_detail(group, path, identifier, detail_key, *, params=(), base=_CNHIST, cache_only=False):
    key = (group, identifier)
    entry = _memory_get(key)
    if _is_fresh(entry, _HOUR):
        return entry[1], False
    if cache_only:
        return (entry[1], True) if entry is not None else (None, False)
    status, data = _cnhist_request(
        path, params=params, base=base, matches=lambda value: isinstance(value.get(detail_key), dict),
    )
    if data is not None:
        _memory_put(key, time.time(), data)
        return data, False
    if status == 404:
        with _cache_lock:
            _memory_cache.pop(key, None)
        return None, False
    return (entry[1] if entry is not None else None), True


def cnhist_map_result(slug):
    slug = str(slug)
    data, stale = _cnhist_detail('cnhist_map', f'/maps/{_path_component(slug)}', slug, 'map')
    if data is not None and not stale:
        _schedule_cnhist_pages(slug, data)
    return data, stale


def cnhist_map(slug):
    return cnhist_map_result(slug)[0]


def _schedule_cnhist_pages(slug, data):
    global _cnhist_pages_active
    pagination = data.get('runsPagination')
    runs = data.get('runs')
    if data.get('runsComplete') or not isinstance(pagination, dict) or not isinstance(runs, list):
        return
    pages = pagination.get('totalPages')
    total = pagination.get('total')
    if type(pages) is not int or not 1 < pages <= _CNHIST_MAX_PAGES or type(total) is not int or len(runs) >= total:
        return
    with _cnhist_pages_lock:
        if slug in _cnhist_pages_pending or len(_cnhist_pages_pending) >= _CNHIST_PAGE_QUEUE_LIMIT:
            return
        _cnhist_pages_pending[slug] = None
        if _cnhist_pages_active:
            return
        _cnhist_pages_active = True
        try:
            worker = threading.Thread(target=_cnhist_pages_worker, name='CelestePluginCNHistPages', daemon=True)
            worker.start()
        except RuntimeError as exc:
            _cnhist_pages_active = False
            _cnhist_pages_pending.clear()
            _log(f'无法启动 CNHist 通关分页查询：{exc}')


def _complete_cnhist_pages(slug):
    key = ('cnhist_map', slug)
    entry = _memory_get(key)
    if not _is_fresh(entry, _HOUR):
        return
    data = entry[1]
    pagination = data['runsPagination']
    total = pagination['total']
    pages = pagination['totalPages']
    runs = list(data['runs'])
    path = f'/maps/{_path_component(slug)}'
    for page in range(2, pages + 1):
        _, response = _cnhist_request(path, params={'page': page})
        if response is None:
            return
        metadata = response.get('runsPagination')
        next_runs = response.get('runs')
        if (
            not isinstance(metadata, dict) or metadata.get('page') != page or metadata.get('total') != total
            or metadata.get('totalPages') != pages or not isinstance(next_runs, list)
        ):
            return
        runs.extend(next_runs)
    ids = {row.get('runId') for row in runs if isinstance(row, dict) and type(row.get('runId')) is int}
    if len(runs) != total or len(ids) != total:
        return
    with _cache_lock:
        if _memory_cache.get(key) is entry:
            _memory_store(key, (entry[0], {**data, 'runs': runs, 'runsComplete': True}))


def _cnhist_pages_worker():
    global _cnhist_pages_active
    while True:
        with _cnhist_pages_lock:
            if not _cnhist_pages_pending:
                _cnhist_pages_active = False
                return
            slug = next(iter(_cnhist_pages_pending))
        try:
            _complete_cnhist_pages(slug)
        except Exception as exc:
            _log(f'CNHist 通关分页查询失败：{type(exc).__name__}')
        finally:
            with _cnhist_pages_lock:
                del _cnhist_pages_pending[slug]


def _flight_models(content):
    """按 Flight 帧读取 JSON；定长文本/二进制帧可能含换行。"""
    if isinstance(content, str):
        content = content.encode('utf-8')
    if not isinstance(content, bytes) or len(content) > _RSC_LIMIT:
        return
    offset = 0
    while offset < len(content):
        header = re.match(rb'[0-9a-f]+:', content[offset:offset + 17])
        if header is None:
            newline = content.find(b'\n', offset)
            if newline == -1:
                break
            offset = newline + 1
            continue
        start = offset + header.end()
        if start < len(content) and content[start] in b'TAOoUSsLlGgMmV':
            length = re.match(rb'[0-9a-f]+,', content[start + 1:start + 18])
            if length is not None:
                offset = start + 1 + length.end() + int(length[0][:-1], 16)
                continue
        end = content.find(b'\n', start)
        if end == -1:
            end = len(content)
        offset = end + 1
        if content[start:start + 1] not in (b'[', b'{'):
            continue
        try:
            yield json.loads(content[start:end])
        except (ValueError, RecursionError):
            continue


def _flight_props(content, matches):
    for model in _flight_models(content):
        pending = [model]
        while pending:
            node = pending.pop()
            if isinstance(node, dict):
                if matches(node):
                    return node
                pending.extend(node.values())
            elif isinstance(node, list):
                pending.extend(node)
    return None


def _log_rsc_parse_failure(route, content):
    now = time.monotonic()
    if now >= _rsc_log_times.get(route, -math.inf) + _RSC_LOG_INTERVAL:
        _rsc_log_times[route] = now
        prefix = content[:500] if isinstance(content, (bytes, str)) else ''
        _log(f'Hisy {route} RSC 解析失败，载荷开头：{prefix!r}')


def _hisy_query(path, route, matches):
    def request():
        url = _url(_HISY, path, {'_rsc': uuid.uuid4().hex})
        response = _http(url, headers={'RSC': '1'})
        status = response.get('status', 0)
        if status != 200 or not response.get('ok'):
            return status, None
        content = response.get('content', b'')
        props = _flight_props(content, matches)
        if props is None:
            _log_rsc_parse_failure(route, content)
        return status, props

    return _site_request('hisy', _hisy_lock, request)[1]


def _hisy_detail(route, path, identifier, matches, *, cache_only=False):
    key = (route, identifier)
    entry = _memory_get(key)
    if _is_fresh(entry, 6 * _HOUR):
        return entry[1]
    if cache_only:
        return entry[1] if entry is not None else None
    data = _hisy_query(path, route, matches)
    if data is not None:
        _memory_put(key, time.time(), data)
    return data


def hisy_map(slug):
    slug = str(slug)

    def matches(props):
        item = props.get('map')
        return isinstance(item, dict) and str(item.get('slug', slug)).casefold() == slug.casefold() and (
            isinstance(item.get('runs'), list) or isinstance(props.get('runs'), list)
        )

    return _hisy_detail('hisy_map', f'/maps/{_path_component(slug)}', slug, matches)


def hisy_player(handle, *, cache_only=False):
    handle = str(handle)

    def matches(props):
        return 'playerHandle' in props and 'playerId' in props and isinstance(props.get('runs'), list)

    path = f'/players/{_path_component(handle)}'
    return _hisy_detail('hisy_player', path, handle, matches, cache_only=cache_only)


def schedule_hisy_player(handle):
    handle = str(handle)
    if handle and not _is_fresh(_memory_get(('hisy_player', handle)), 6 * _HOUR):
        _schedule_target(('hisy_player', handle), lambda: hisy_player(handle))


def cnhist_player_result(player_id, *, cache_only=False):
    player_id = str(player_id)
    path = f'/players/{_path_component(player_id)}'
    return _cnhist_detail('cnhist_player', path, player_id, 'player', cache_only=cache_only)


def cnhist_player(player_id, *, cache_only=False):
    return cnhist_player_result(player_id, cache_only=cache_only)[0]


def cnhist_user_result(username, *, cache_only=False):
    username = str(username)
    path = f'/users/{_path_component(username)}'
    return _cnhist_detail(
        'cnhist_user', path, username, 'data', params={'bySlug': 'true'},
        base='https://bbs.celemiao.com/api', cache_only=cache_only,
    )


def cnhist_user(username, *, cache_only=False):
    return cnhist_user_result(username, cache_only=cache_only)[0]


def gb_campaign(campaign_id, *, cache_only=False):
    if not re.fullmatch(r'[0-9]+', str(campaign_id)):
        return None
    key = ('gb_campaign', str(campaign_id))
    if cache_only:
        entry = _memory_get(key)
        return entry[1] if entry is not None else None
    url = _url(_GB, '/campaign', {'id': campaign_id, 'maps': 'true'})
    return _cached_json(key, _HOUR, url, dict)


def schedule_gb_campaign(campaign_id):
    _schedule_target(('gb_campaign', str(campaign_id)), lambda: gb_campaign(campaign_id))


@dataclass(frozen=True)
class _GistSnapshot:
    catalog: dict
    indexes: dict


_GIST_FIELDS = {
    'campaigns': ('id', 'name', 'cnName', 'shortName', 'author', 'url', 'gameBananaUrl', 'searchAliases'),
    'maps': ('id', 'campaignId', 'name', 'cnName', 'author', 'url', 'gameBananaUrl', 'primaryTier', 'searchAliases'),
    'challenges': ('id', 'mapId', 'name', 'type', 'tier', 'clearCount'),
    'multiMapChallenges': ('id', 'campaignId', 'name', 'tier', 'clearCount'),
    'players': ('id', 'name', 'bilibiliUids', 'bilibiliUid', 'bilibiliUrl', 'status'),
    'submissions': ('id', 'challengeId', 'playerId', 'achievedAt', 'tags', 'status', 'verified'),
}


def _select_fields(record, fields):
    return {key: record[key] for key in fields if key in record}


def _gist_snapshot(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get('maps'), list):
        return None
    catalog = {}
    for key, fields in _GIST_FIELDS.items():
        records = raw.get(key)
        catalog[key] = [_select_fields(record, fields) for record in records if isinstance(record, dict)] if (
            isinstance(records, list)
        ) else []

    def by_id(rows):
        return {row['id']: row for row in rows if type(row.get('id')) is int}

    def by_parent(rows, field):
        index = {}
        for row in rows:
            parent = row.get(field)
            if type(parent) is int:
                index.setdefault(parent, []).append(row)
        return index

    indexes = {f'{key}_by_id': by_id(catalog[key]) for key in ('campaigns', 'maps', 'challenges', 'players')}
    indexes['challenges_by_map'] = by_parent(catalog['challenges'], 'mapId')
    indexes['multi_challenges_by_campaign'] = by_parent(catalog['multiMapChallenges'], 'campaignId')
    indexes['submissions_by_player'] = by_parent(catalog['submissions'], 'playerId')
    return _GistSnapshot(catalog, indexes)


def _bulk_entry(key):
    cache_key = (key,)
    entry = _memory_get(cache_key)
    if entry is not None:
        return entry
    disk = _read_disk(key)
    if disk is None:
        return None
    data = _gist_snapshot(disk['data']) if key == 'cngist_catalog' else disk['data']
    if data is None:
        return None
    # 后台可能在磁盘读取/投影期间发布了更新；旧文件不能覆盖新快照。
    with _cache_lock:
        entry = _memory_cache.get(cache_key)
        if entry is None:
            entry = (disk['saved_at'], data)
            _memory_store(cache_key, entry)
        else:
            _memory_cache.move_to_end(cache_key)
        return entry


def _bulk_data(key, cache_only):
    if not cache_only:
        schedule_refresh()
    entry = _bulk_entry(key)
    return entry[1] if entry is not None else None


def gb_maps(*, cache_only=True):
    return _bulk_data('gb_maps', cache_only)


def gb_difficulties(*, cache_only=True):
    return _bulk_data('gb_difficulties', cache_only)


def gb_player_all(*, cache_only=True):
    return _bulk_data('gb_players', cache_only)


def gb_tag_dict(challenge_id=None, *, cache_only=True):
    # 此接口任意有效挑战返回同一份全局字典，后台用已验证的样本挑战 1。
    return _bulk_data('gb_tags', cache_only)


def gist_catalog(*, cache_only=True):
    snapshot = _bulk_data('cngist_catalog', cache_only)
    return snapshot.catalog if snapshot is not None else None


def gist_indexes(*, cache_only=True):
    snapshot = _bulk_data('cngist_catalog', cache_only)
    return snapshot.indexes if snapshot is not None else None


def cnhist_maps(*, cache_only=True):
    return _bulk_data('cnhist_maps', cache_only)


def hisy_maps(*, cache_only=True):
    return _bulk_data('hisy_maps', cache_only)


def _refresh_hisy_maps():
    props = _hisy_query('/maps', 'hisy_maps', lambda value: isinstance(value.get('initialMaps'), list))
    if props is None:
        return None
    result = []
    for item in props['initialMaps']:
        if not isinstance(item, dict) or not item.get('slug'):
            continue
        row = _select_fields(item, ('id', 'slug', 'name', 'stars', 'gamebananaUrl', 'createdAt', 'updatedAt'))
        creator = item.get('creator')
        if isinstance(creator, dict) and 'name' in creator:
            row['creator'] = {'name': creator['name']}
        result.append(row)
    return result


def _refresh_cnhist_maps():
    return _cnhist_request('/maps', attempts=3, matches=lambda value: isinstance(value.get('maps'), list))[1]


def _refresh_one(key, ttl, fetch):
    entry = _bulk_entry(key)
    if _is_fresh(entry, ttl) or time.monotonic() < _refresh_retry_at.get(key, 0):
        return
    data = fetch()
    published = _gist_snapshot(data) if key == 'cngist_catalog' else data
    if published is None:
        _refresh_retry_at[key] = time.monotonic() + 5 * _MINUTE
        return
    if not _write_disk(key, data):
        _log(f'金榜缓存 {key} 落盘失败；当前进程继续使用内存快照')
    _memory_put((key,), time.time(), published)
    _refresh_retry_at.pop(key, None)


def _bg_json(base, path, expected, params=()):
    return _json(_url(base, path, params), expected)[1]


def _refresh_worker():
    global _next_refresh_check
    try:
        jobs = (
            ('gb_tags', 24 * _HOUR, lambda: _bg_json(_GB, '/tag', list, {'challenge': 1})),
            ('gb_difficulties', 24 * _HOUR, lambda: _bg_json(_GB, '/difficulty', list, {'id': 'all'})),
            ('cngist_catalog', 6 * _HOUR, lambda: _bg_json(_GIST, '/catalog', dict)),
            ('hisy_maps', 24 * _HOUR, _refresh_hisy_maps),
            ('gb_players', 6 * _HOUR, lambda: _bg_json(_GB, '/player/all', list)),
            ('gb_maps', 6 * _HOUR, _refresh_gb_maps),
            ('cnhist_maps', 30 * _MINUTE, _refresh_cnhist_maps),
        )
        for key, ttl, fetch in jobs:
            _refresh_one(key, ttl, fetch)
        tier_colors()
        goldenberry_icon_path()
    finally:
        _next_refresh_check = time.monotonic() + _MINUTE
        _refresh_lock.release()


def schedule_refresh():
    """在 init / 心跳启动一次过期快照刷新；并发心跳不会重复启动。"""
    if time.monotonic() < _next_refresh_check:
        return
    if not _refresh_lock.acquire(blocking=False):
        return
    try:
        worker = threading.Thread(target=_refresh_worker, name='CelestePluginGoldenRefresh', daemon=True)
        worker.start()
    except RuntimeError as exc:
        _refresh_lock.release()
        _log(f'无法启动金榜后台刷新：{exc}')


def _schedule_target(key, fetch):
    with _target_lock:
        if key in _target_pending or len(_target_pending) >= _TARGET_LIMIT:
            return
        _target_pending.add(key)

    def work():
        try:
            fetch()
        except Exception as exc:
            _log(f'金榜 {key[0]} 后台请求失败：{type(exc).__name__}')
        finally:
            with _target_lock:
                _target_pending.remove(key)

    try:
        worker = threading.Thread(target=work, name='CelestePluginGoldenDetail', daemon=True)
        worker.start()
    except RuntimeError as exc:
        with _target_lock:
            _target_pending.remove(key)
        _log(f'无法启动金榜后台请求：{exc}')


_tier_color_lock = threading.Lock()
_tier_color_cache = None
_tier_color_retry_at = 0.0
_berry_icon_lock = threading.Lock()
_berry_icon_retry_at = 0.0

_FALLBACK_TIER_COLORS = {
    'undetermined': '#d8d8d8',
    'trivial': '#9a9da3',
    't22': '#b052e6', 't21': '#d05de9', 't20': '#f874c6', 't19': '#ff97d8',
    't18': '#fea6dc', 't17': '#fcb5e0', 't16': '#ff7b67', 't15': '#ff9989',
    't14': '#fcb6ab', 't13': '#ffc874', 't12': '#ffd595', 't11': '#f8dcb2',
    't10': '#ffec87', 't9': '#ffebb0', 't8': '#fbf3cf', 't7': '#b0ff78',
    't6': '#78f6a0', 't5': '#60eec7', 't4': '#63e7e7', 't3': '#5ac0e1',
    't2': '#70a9e3', 't1': '#7f8ee1',
}


def _tier_colors_path():
    return os.path.join(config.plugin_data_dir, 'tier_colors.json')


def _read_pinned_tier_colors():
    payload = utils.read_json_file(_tier_colors_path(), None)
    if not isinstance(payload, dict):
        return {}
    raw = payload.get('colors')
    if not isinstance(raw, dict):
        return {}
    result = {}
    for key, value in raw.items():
        name = str(key).strip().lower()
        color = str(value).strip().lower()
        if name and re.fullmatch(r'#[0-9a-f]{6}', color):
            result[name] = color
    return result


def _write_pinned_tier_colors(colors):
    return utils.save_json_file(
        _tier_colors_path(),
        {'source': 'https://cngist.com', 'updated_at': int(time.time()), 'colors': dict(sorted(colors.items()))},
    )


def _fetch_text(url):
    response = _http(url, timeout=_TIMEOUT)
    if response.get('status') != 200 or not response.get('ok'):
        return ''
    content = response.get('content', b'')
    if not isinstance(content, (bytes, bytearray)):
        return ''
    return content.decode('utf-8', 'replace')


def _fetch_cngist_tier_colors():
    """从 cngist.com CSS 提取官方深色主题难度色（--tier-*）。"""
    html = _fetch_text('https://cngist.com')
    if not html:
        return {}
    colors = {}
    for path in re.findall(r'(?:src|href)=["\'](/assets/[^"\']+\.css(?:\?[^"\']*)?)["\']', html):
        css = _fetch_text('https://cngist.com' + path)
        for key, hex_color in re.findall(r'--tier-([a-z0-9_-]+)\s*:\s*(#[0-9a-fA-F]{6})', css):
            # 取首次出现（深色主题根变量），不被 light 主题覆盖。
            colors.setdefault(key.lower(), hex_color.lower())
    if colors:
        return colors
    for path in re.findall(r'(?:src|href)=["\'](/assets/index-[^"\']+\.js(?:\?[^"\']*)?)["\']', html):
        js = _fetch_text('https://cngist.com' + path)
        block = re.search(r'hh=\{([^}]+)\}', js)
        if block:
            for key, hex_color in re.findall(r'([a-z0-9_]+)\s*:\s*[`"\'](#[0-9a-fA-F]{6})[`"\']', block.group(1)):
                colors.setdefault(key.lower(), hex_color.lower())
    return colors


def tier_colors(needed_keys=()):
    """获取 Tier 难度色：已固定在本地的直接复用，缺失时才从网站在线补齐并固定。"""
    global _tier_color_cache, _tier_color_retry_at
    required = {str(key).strip().lower() for key in needed_keys if str(key).strip()}
    with _tier_color_lock:
        if _tier_color_cache is None:
            _tier_color_cache = _read_pinned_tier_colors()
        pinned = _tier_color_cache
        missing = (not pinned) or bool(required - pinned.keys())
        if missing and time.monotonic() >= _tier_color_retry_at:
            fetched = _fetch_cngist_tier_colors()
            added = False
            for key, color in fetched.items():
                if key not in pinned:
                    pinned[key] = color
                    added = True
            if added:
                _write_pinned_tier_colors(pinned)
                _tier_color_retry_at = 0.0
            else:
                _tier_color_retry_at = time.monotonic() + 5 * _MINUTE
        result = dict(_FALLBACK_TIER_COLORS)
        result.update(pinned)
        return result


def goldenberry_icon_path():
    """在线获取金草莓像素图标并固定到插件数据目录。"""
    global _berry_icon_retry_at
    path = os.path.join(config.plugin_data_dir, 'goldenberry.png')
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        return path
    with _berry_icon_lock:
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
        if time.monotonic() < _berry_icon_retry_at:
            return ''
        response = _http('https://goldberries.net/icons/goldenberry-8x.png', timeout=_TIMEOUT)
        content = response.get('content', b'')
        if response.get('status') == 200 and response.get('ok') and isinstance(content, (bytes, bytearray)) and content.startswith(b'\x89PNG\r\n\x1a\n'):
            try:
                utils.ensure_folder(os.path.dirname(path))
                temp = path + '.tmp'
                with open(temp, 'wb') as handle:
                    handle.write(content)
                os.replace(temp, path)
                _berry_icon_retry_at = 0.0
                return path
            except OSError:
                pass
        _berry_icon_retry_at = time.monotonic() + 5 * _MINUTE
        return ''
