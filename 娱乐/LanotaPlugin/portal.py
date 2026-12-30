# -*- encoding: utf-8 -*-
"""Lanota Portal 登录、数据读取和用户卡片渲染。"""

from __future__ import annotations

import base64
from collections import OrderedDict
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import Future
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import config
from . import china_grpc
from . import function
from . import utils

try:
    import requests
    from requests.adapters import HTTPAdapter

    REQUESTS_AVAILABLE = True
except Exception:
    requests = None
    HTTPAdapter = None
    REQUESTS_AVAILABLE = False


# 国际服 Firebase 登录锁与国服 Token 锁分离，避免跨区登录互相阻塞。
portal_lock = threading.RLock()
china_portal_lock = threading.RLock()
portal_token: dict[str, Any] = {}
china_portal_token: dict[str, Any] = {}
render_context = threading.local()
compare_cache_lock = threading.RLock()
compare_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
compare_cache_ttl_seconds = 60
_COMPARE_CACHE_MAX_SIZE = 64
_COMPARE_CACHE_STALE_TTL_SECONDS = 1800.0
_http_session_lock = threading.Lock()
_http_session = None
_me_cache_lock = threading.Lock()
_me_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_ME_CACHE_TTL_SECONDS = 900.0
_browser_cache_lock = threading.Lock()
_browser_cache: dict[str, Any] = {'key': None, 'path': None, 'checked_at': 0.0}
_render_semaphore = threading.Semaphore(2)
_PAGE_KINDS = ('time', 'table', 'notes', 'report', 'ritmo')
_PAGE_LIMIT = 60
_SONG_CARD_CACHE_LIMIT = 120
# 调律诗篇长页含棉纸纹理与墨框，冷启动 headless 截图与裁底实测约 5~10 秒；
# 单页上限放到 16 秒（完成后立即返回，不空等），多页总预算在 pages.send 里另算。
_PAGE_TIMEOUT = 16.0
_page_cache_lock = threading.Lock()
_page_pending: dict[Path, Future] = {}
_song_card_cache_lock = threading.Lock()
_song_card_pending: dict[Path, Future] = {}
_CROP_LUT_3 = [0] * 4 + [255] * 252
_TRIM_L_LUT = [0] * 7 + [255] * 249
CHINA_FALLBACK_NOTICE = '现已切换备用 API，部分字段暂无法获取；如需查询完整信息请联系管理员更新 Token。'

REGION_ALIAS_MAP = {
    'global': 'global',
    'international': 'global',
    'intl': 'global',
    '国际服': 'global',
    'cn': 'china',
    'china': 'china',
    '中国': 'china',
    '中国服': 'china',
    '国服': 'china',
}


def _auth_file_path() -> str:
    return os.path.join(utils.get_plugin_data_dir(), 'portal_auth.json')


def _china_auth_file_path() -> str:
    return os.path.join(utils.get_plugin_data_dir(), 'portal_auth_china.json')


def _template_path(region: str = 'global', card_type: str = 'user') -> Path:
    normalized_region = normalize_region(region)
    if card_type == 'b30':
        file_name = config.lanota_portal_b30_template_file_name
    elif card_type == 'song':
        file_name = (
            config.lanota_portal_china_song_template_file_name
            if normalized_region == 'china'
            else config.lanota_portal_song_template_file_name
        )
    else:
        file_name = (
            config.lanota_portal_china_template_file_name
            if normalized_region == 'china'
            else config.lanota_portal_template_file_name
        )
    runtime_data_dir = Path(utils.get_plugin_data_dir()).resolve()
    candidates = [
        config.package_dir / 'Data' / file_name,
        config.package_dir / file_name,
        runtime_data_dir / file_name,
        runtime_data_dir / 'Data' / file_name,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    checked_paths = '\n'.join(f'- {candidate.resolve()}' for candidate in candidates)
    raise FileNotFoundError(
        f'未找到 Lanota {region_display_name(normalized_region)} HTML 卡片模板，已检查：\n{checked_paths}'
    )


def _load_page_templates() -> dict[str, str]:
    # OPK 在 init 后会清理解包目录；小型模板和共用样式/脚本在导入时一次读入。
    assets = config.asset_data_dir
    templates = {}
    try:
        css = (assets / 'lanota_portal_pages.css').read_text(encoding='utf-8')
        js = (assets / 'lanota_portal_pages.js').read_text(encoding='utf-8')
    except OSError as exc:
        utils.error_log(None, f'载入 Lanota 页面公共资源失败：{exc}')
        return templates
    for kind in _PAGE_KINDS:
        try:
            template = (assets / f'lanota_portal_{kind}.html').read_text(encoding='utf-8')
        except OSError as exc:
            utils.error_log(None, f'载入 Lanota {kind} 页面失败：{exc}')
            continue
        templates[kind] = template.replace('/*__PAGE_STYLE__*/', css).replace('/*__PAGE_SCRIPT__*/', js)
    return templates


def _load_card_templates() -> dict[tuple[str, str], str]:
    """在导入阶段预载全部 HTML 卡片模板，确保 OPK 清理临时解包目录后仍可渲染。"""
    assets = config.asset_data_dir
    mapping = {
        ('global', 'user'): config.lanota_portal_template_file_name,
        ('china', 'user'): config.lanota_portal_china_template_file_name,
        ('global', 'song'): config.lanota_portal_song_template_file_name,
        ('china', 'song'): config.lanota_portal_china_song_template_file_name,
        ('global', 'b30'): config.lanota_portal_b30_template_file_name,
        ('china', 'b30'): config.lanota_portal_b30_template_file_name,
    }
    loaded: dict[tuple[str, str], str] = {}
    file_cache: dict[str, str] = {}
    for key, file_name in mapping.items():
        if file_name not in file_cache:
            try:
                file_cache[file_name] = (assets / file_name).read_text(encoding='utf-8')
            except OSError:
                continue
        loaded[key] = file_cache[file_name]
    return loaded


_page_templates = _load_page_templates()
_card_templates = _load_card_templates()


def _load_ln_theme_assets() -> tuple[str, str]:
    """预载「调律诗篇」白天模式共享样式与装饰脚本，随模板一并常驻内存。"""
    try:
        css = (config.asset_data_dir / 'lanota_portal_theme.css').read_text(encoding='utf-8')
        js = (config.asset_data_dir / 'lanota_portal_theme.js').read_text(encoding='utf-8')
        return css, js
    except OSError as exc:
        utils.error_log(None, f'载入 Lanota 调律诗篇主题资源失败：{exc}')
        return '', ''


_ln_theme_css, _ln_theme_js = _load_ln_theme_assets()
# 主题/版式变更时递增，避免重载插件后复用旧样式的本地图片缓存。
TEMPLATE_STYLE_STAMP = 'ln-tune-light-v2'


def _get_http_session():
    global _http_session
    if not REQUESTS_AVAILABLE or requests is None:
        raise RuntimeError('缺少 requests 依赖。')
    with _http_session_lock:
        if _http_session is None:
            session = requests.Session()
            if HTTPAdapter is not None:
                adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16)
                session.mount('http://', adapter)
                session.mount('https://', adapter)
            _http_session = session
        return _http_session


def close() -> None:
    """释放 Portal HTTP 连接池与内存缓存。"""
    global _http_session
    with _http_session_lock:
        session = _http_session
        _http_session = None
    if session is not None:
        try:
            session.close()
        except Exception:
            pass
    with compare_cache_lock:
        compare_cache.clear()
    with _me_cache_lock:
        _me_cache.clear()


def _request_headers(token: str) -> dict[str, str]:
    return {'Authorization': f'Bearer {token}', 'Accept': 'application/json'}


def _request_json(method: str, url: str, **kwargs) -> dict[str, Any]:
    session = _get_http_session()
    response = session.request(
        method,
        url,
        timeout=(config.lanota_portal_connect_timeout_seconds, config.lanota_portal_timeout_seconds),
        **kwargs,
    )
    if response.status_code == 401:
        raise PermissionError('主力 API 登录已失效。')
    if response.status_code == 404:
        raise LookupError('没有找到对应的 Lanota 玩家。')
    try:
        data = response.json()
    except ValueError as exception_object:
        if response.ok:
            raise RuntimeError('主力 API 返回了无法解析的响应。') from exception_object
        response.raise_for_status()
        raise RuntimeError('主力 API 请求失败。') from exception_object
    if not response.ok:
        error_data = data.get('error', {}) if isinstance(data, dict) else {}
        error_message = error_data.get('message', '') if isinstance(error_data, dict) else ''
        if error_message == 'INVALID_LOGIN_CREDENTIALS':
            raise PermissionError('Lanota 主力 API 登录账号或密码不正确。')
        if error_message:
            raise RuntimeError(f'主力 API 请求失败：{error_message}')
        response.raise_for_status()
    if not isinstance(data, dict):
        raise RuntimeError('主力 API 返回了无法识别的数据。')
    return data


def _save_token_data(data: dict[str, Any]) -> None:
    # Token 文件仅保存到运行期数据目录，不进入源码仓库。
    utils.save_json_file(_auth_file_path(), data)


def _save_china_token_data(data: dict[str, Any]) -> bool:
    # 国服 Token 与国际服 Firebase Token 分开保存，避免跨区误用。
    return utils.save_json_file(_china_auth_file_path(), data)


def _password_config() -> tuple[str, str]:
    global_config = utils.load_global_config()
    email = str(global_config.get('lanota_portal_email', '') or '').strip()
    password = str(global_config.get('lanota_portal_password', '') or '')
    if not email or not password:
        config_path = os.path.abspath(utils.get_global_config_path())
        raise RuntimeError(f'尚未配置 Lanota 主力 API 登录账号或密码，请填写：{config_path}')
    return email, password


def _firebase_api_key() -> str:
    global_config = utils.load_global_config()
    api_key = str(global_config.get('lanota_portal_firebase_api_key', '') or '').strip()
    if not api_key:
        raise RuntimeError('尚未配置 Lanota 主力 API Firebase Web API Key。')
    return api_key


def _login() -> dict[str, Any]:
    email, password = _password_config()
    url = (
        'https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key='
        f'{_firebase_api_key()}'
    )
    data = _request_json(
        'POST',
        url,
        json={'email': email, 'password': password, 'returnSecureToken': True},
        headers={'Accept': 'application/json'},
    )
    token_data = {
        'id_token': data.get('idToken', ''),
        'refresh_token': data.get('refreshToken', ''),
        'expires_at': int(time.time()) + max(60, int(data.get('expiresIn', 3600)) - 120),
        'uid': data.get('localId', ''),
        'email': email,
    }
    if not token_data['id_token']:
        raise RuntimeError('Firebase 登录响应中没有 ID Token。')
    _save_token_data(token_data)
    return token_data


def _refresh_token(refresh_token: str, email: str) -> dict[str, Any]:
    url = f'https://securetoken.googleapis.com/v1/token?key={_firebase_api_key()}'
    session = _get_http_session()
    response = session.post(
        url,
        data={'grant_type': 'refresh_token', 'refresh_token': refresh_token},
        headers={'Accept': 'application/json'},
        timeout=(config.lanota_portal_connect_timeout_seconds, config.lanota_portal_timeout_seconds),
    )
    try:
        response.raise_for_status()
        data = response.json()
    except Exception as exception_object:
        raise PermissionError('Lanota 主力 API 登录会话刷新失败。') from exception_object
    token_data = {
        'id_token': data.get('id_token', ''),
        'refresh_token': data.get('refresh_token', refresh_token),
        'expires_at': int(time.time()) + max(60, int(data.get('expires_in', 3600)) - 120),
        'uid': data.get('user_id', ''),
        'email': email,
    }
    if not token_data['id_token']:
        raise RuntimeError('Token 刷新响应中没有 ID Token。')
    _save_token_data(token_data)
    return token_data


def get_id_token() -> str:
    """取得可用的 Portal Bearer Token。"""
    global portal_token
    with portal_lock:
        email, _password = _password_config()
        cached_email = str(portal_token.get('email', '') or '').casefold()
        if (
            portal_token.get('id_token')
            and cached_email == email.casefold()
            and int(portal_token.get('expires_at', 0)) > int(time.time())
        ):
            return str(portal_token['id_token'])
        saved = utils.read_json_file_cached(_auth_file_path(), {})
        saved_email = str(saved.get('email', '') or '').casefold() if isinstance(saved, dict) else ''
        if isinstance(saved, dict) and saved.get('id_token') and saved_email == email.casefold():
            portal_token = dict(saved)
            if int(saved.get('expires_at', 0)) > int(time.time()):
                return str(saved['id_token'])
            if saved.get('refresh_token'):
                try:
                    portal_token = _refresh_token(str(saved['refresh_token']), email)
                    return str(portal_token['id_token'])
                except Exception:
                    pass
        portal_token = _login()
        return str(portal_token['id_token'])


def normalize_region(region: Any) -> str:
    """把命令参数和旧绑定统一为 global/china。"""
    region_text = str(region or '').strip().casefold()
    return REGION_ALIAS_MAP.get(region_text, 'global')


def split_region_argument(argument: Any, greedy: bool = False) -> tuple[str | None, str]:
    """从命令参数开头提取区域别名；greedy=True 时不要求别名后存在空格。"""
    source = str(argument or '').strip()
    if not source:
        return None, ''
    parts = source.split(maxsplit=1)
    region = REGION_ALIAS_MAP.get(parts[0].casefold())
    if region is not None:
        return region, parts[1].strip() if len(parts) > 1 else ''
    if greedy:
        compare_source = source.casefold()
        for alias in sorted(REGION_ALIAS_MAP, key=len, reverse=True):
            if compare_source.startswith(alias):
                return REGION_ALIAS_MAP[alias], source[len(alias):].lstrip()
    return None, source


def region_display_name(region: Any) -> str:
    return '国服' if normalize_region(region) == 'china' else '国际服'


def credential_error_hint(exception_object: Exception, region: Any) -> str:
    """Portal 凭据失效时返回面向查询用户的管理员处理提示。"""
    if isinstance(exception_object, ChinaApiUnavailableError):
        return '国服主力 API 与备用 API 均不可用，请联系管理员更新 Token。'
    error_text = format_error(exception_object).casefold()
    credential_markers = ('token', '登录', '账号', '密码', '授权', 'credential')
    if not isinstance(exception_object, PermissionError) and not any(
        marker in error_text for marker in credential_markers
    ):
        return ''
    if normalize_region(region) == 'china':
        return '国服主力 API Token 可能已过期，请联系管理员更新 Token。'
    return '国际服登录失败，请联系管理员检查登录账号或密码配置。'


def _jwt_exp(token: str) -> int:
    try:
        payload_text = str(token).split('.')[1]
        payload_text += '=' * (-len(payload_text) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_text.encode('ascii')).decode('utf-8'))
        return int(payload.get('exp', 0))
    except Exception:
        return 0


def get_china_token() -> str:
    """读取尚未过期的国服 chinaToken；国服没有刷新接口。"""
    global china_portal_token
    with china_portal_lock:
        # 手机上传的新文件优先于内存缓存，通过 (mtime_ns, size) 缓存避免重复读盘且支持热更新。
        candidates = [utils.read_json_file_cached(_china_auth_file_path(), {}), china_portal_token]
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            token = str(candidate.get('china_token', '') or '').strip()
            expires_at = int(candidate.get('expires_at', 0) or _jwt_exp(token))
            if token and (not expires_at or expires_at > int(time.time()) + 30):
                china_portal_token = dict(candidate)
                china_portal_token['expires_at'] = expires_at
                return token
        china_portal_token = {}
    raise PermissionError('国服主力 API Token 不可用，请联系管理员更新 Token。')


def api_get(
    path: str,
    params: dict[str, Any] | None = None,
    region: str = 'global',
) -> dict[str, Any]:
    """请求 Portal API，遇到过期 Token 时自动重新登录一次。"""
    normalized_region = normalize_region(region)
    if normalized_region == 'china':
        url = f'{config.lanota_portal_china_api_base_url}/{path.lstrip("/")}'
        request_token = get_china_token()
        try:
            return _request_json('GET', url, params=params, headers=_request_headers(request_token))
        except PermissionError as exception_object:
            global china_portal_token
            with china_portal_lock:
                china_portal_token = {}
                saved = utils.read_json_file_cached(_china_auth_file_path(), {})
                saved_token = str(saved.get('china_token', '') or '') if isinstance(saved, dict) else ''
                # 只清除本次请求实际使用的旧 Token，不覆盖手机刚上传的新 Token。
                if saved_token == request_token:
                    _save_china_token_data({})
            raise PermissionError('国服主力 API Token 已失效，请联系管理员更新 Token。') from exception_object

    url = f'{config.lanota_portal_api_base_url}/{path.lstrip("/")}'
    try:
        return _request_json('GET', url, params=params, headers=_request_headers(get_id_token()))
    except PermissionError:
        global portal_token
        with portal_lock:
            portal_token = _login()
        return _request_json('GET', url, params=params, headers=_request_headers(str(portal_token['id_token'])))


def get_player(nano_id: str, region: str = 'global') -> dict[str, Any]:
    """读取公开玩家页所需的完整数据。"""
    clean_id = str(nano_id or '').strip()
    if not clean_id or len(clean_id) > 32 or not clean_id.isalnum():
        raise ValueError('好友码格式不正确。')
    normalized_region = normalize_region(region)
    try:
        data = api_get(f'player/{quote(clean_id, safe="")}', region=normalized_region)
    except Exception as portal_error:
        if normalized_region != 'china':
            raise
        data = _china_fallback_player(clean_id, portal_error)
    data['_portal_region'] = normalized_region
    return data


def _peek_token_fingerprint(normalized_region: str) -> str:
    """无副作用读取当前区域 Token 的摘要，用于缓存 /me 结果。"""
    token = ''
    if normalized_region == 'china':
        with china_portal_lock:
            saved = utils.read_json_file_cached(_china_auth_file_path(), {})
            if isinstance(saved, dict) and saved.get('china_token'):
                token = str(saved.get('china_token', '')).strip()
            elif china_portal_token.get('china_token'):
                token = str(china_portal_token.get('china_token', '')).strip()
    else:
        with portal_lock:
            if portal_token.get('id_token'):
                token = str(portal_token.get('id_token', '')).strip()
            else:
                saved = utils.read_json_file_cached(_auth_file_path(), {})
                if isinstance(saved, dict) and saved.get('id_token'):
                    token = str(saved.get('id_token', '')).strip()
    if not token:
        return ''
    return hashlib.blake2b(token.encode('utf-8'), digest_size=12).hexdigest()


def get_me(region: str = 'global') -> dict[str, Any]:
    normalized_region = normalize_region(region)
    token_fp = _peek_token_fingerprint(normalized_region)
    now_mono = time.monotonic()
    if token_fp:
        cache_key = (normalized_region, token_fp)
        with _me_cache_lock:
            cached = _me_cache.get(cache_key)
            if cached is not None and now_mono - cached[0] < _ME_CACHE_TTL_SECONDS:
                return dict(cached[1])
    data = api_get('me', region=normalized_region)
    post_fp = _peek_token_fingerprint(normalized_region) or token_fp
    if post_fp and isinstance(data, dict):
        with _me_cache_lock:
            if len(_me_cache) >= 16:
                _me_cache.pop(next(iter(_me_cache)), None)
            _me_cache[(normalized_region, post_fp)] = (time.monotonic(), dict(data))
    return data


def _read_user_info(plugin_event) -> dict[str, Any]:
    bot_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
    user_id = str(utils.get_sender_id_from_event(plugin_event) or '').strip()
    user_data = function.load_user_data_readonly(bot_hash)
    user_info = user_data.get(user_id, {})
    return user_info if isinstance(user_info, dict) else {}


def _user_data_and_info(plugin_event) -> tuple[str, str, dict[str, Any], dict[str, Any]]:
    bot_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
    user_id = str(utils.get_sender_id_from_event(plugin_event) or '').strip()
    user_data = function.load_user_data(bot_hash)
    user_info = user_data.setdefault(user_id, {})
    return bot_hash, user_id, user_info, user_data


def _normalize_binds(user_info: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw_binds = user_info.get('lanota_binds', {})
    binds = {
        region_name: dict(entry)
        for region_name, entry in raw_binds.items()
        if isinstance(entry, dict)
    } if isinstance(raw_binds, dict) else {}
    legacy_id = str(user_info.get('lanota_nano_id', '') or '').strip()
    legacy_region = normalize_region(user_info.get('lanota_region', 'global'))
    if legacy_id:
        legacy_entry = binds.setdefault(legacy_region, {})
        legacy_entry.setdefault('nano_id', legacy_id)
        legacy_entry.setdefault('username', user_info.get('lanota_username', ''))
    return binds


def _get_bound_nano_id_from_info(user_info: dict[str, Any], region: str | None = None) -> str:
    binds = _normalize_binds(user_info)
    if region is not None:
        normalized_region = normalize_region(region)
        entry = binds.get(normalized_region, {})
        return str(entry.get('nano_id', '') or '').strip()
    for preferred_region in ('global', 'china'):
        entry = binds.get(preferred_region, {})
        nano_id = str(entry.get('nano_id', '') or '').strip()
        if nano_id:
            return nano_id
    return ''


def _default_get_bound_nano_id(plugin_event, region: str | None = None) -> str:
    return _get_bound_nano_id_from_info(_read_user_info(plugin_event), region)


get_bound_nano_id = _default_get_bound_nano_id


def get_bound_regions(plugin_event) -> list[str]:
    """单次读取返回已绑定的区域列表（按国际服、国服顺序），兼容测试对 get_bound_nano_id 的替换。"""
    if get_bound_nano_id is not _default_get_bound_nano_id:
        return [region for region in ('global', 'china') if get_bound_nano_id(plugin_event, region)]
    user_info = _read_user_info(plugin_event)
    return [region for region in ('global', 'china') if _get_bound_nano_id_from_info(user_info, region)]


def fallback_notice(data: Any) -> str:
    """返回备用 API 成功时需要附带的降级说明。"""
    if isinstance(data, dict) and data.get('_api_fallback'):
        return str(data.get('_api_fallback_notice') or CHINA_FALLBACK_NOTICE)
    return ''


class ChinaApiUnavailableError(RuntimeError):
    """国服 Portal 与备用 API 均失败。"""

    def __init__(self, portal_error: Exception, fallback_error: Exception):
        self.portal_error = portal_error
        self.fallback_error = fallback_error
        super().__init__(
            f'国服主力 API 与备用 API 均不可用：{format_error(portal_error)}；'
            f'备用 API：{format_error(fallback_error)}'
        )


def _is_player_not_found(exception_object: Exception) -> bool:
    return isinstance(exception_object, (LookupError, china_grpc.ChinaPlayerNotFoundError))


def _china_fallback_player(nano_id: str, portal_error: Exception) -> dict[str, Any]:
    try:
        data = china_grpc.get_player(nano_id, timeout=config.lanota_portal_timeout_seconds)
    except Exception as fallback_error:
        # 任一接口明确完成验证并返回查无玩家时，应优先相信该业务结果。
        if _is_player_not_found(portal_error) or _is_player_not_found(fallback_error):
            raise LookupError('验证失败：没有找到对应玩家。') from fallback_error
        raise ChinaApiUnavailableError(portal_error, fallback_error) from fallback_error
    data['_portal_error'] = format_error(portal_error)
    return data


def _china_fallback_compare(nano_id: str, portal_error: Exception) -> dict[str, Any]:
    try:
        data = china_grpc.get_compare(nano_id, timeout=config.lanota_portal_timeout_seconds)
    except Exception as fallback_error:
        raise ChinaApiUnavailableError(portal_error, fallback_error) from fallback_error
    data['_portal_error'] = format_error(portal_error)
    return data


def get_bound_region(plugin_event) -> str:
    regions = get_bound_regions(plugin_event)
    return regions[0] if regions else ''


def _save_user_cache(plugin_event, region: str, nano_id: str, data: dict[str, Any]) -> None:
    bot_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
    user_id = str(utils.get_sender_id_from_event(plugin_event) or '').strip()

    def _mutate(user_data: dict[str, Any]) -> bool:
        user_info = user_data.get(user_id)
        if not isinstance(user_info, dict):
            user_info = {}
            user_data[user_id] = user_info
        cache = user_info.get('lanota_cache', {})
        if not isinstance(cache, dict):
            cache = {}
        cache[region] = {
            'nano_id': nano_id,
            'data': data,
            'saved_at': int(time.time()),
        }
        user_info['lanota_cache'] = cache
        return True

    saved, _ = function.update_user_data(bot_hash, _mutate)
    if not saved:
        utils.debug_log(None, '玩家资料缓存保存失败，请检查插件数据目录权限。')


def _load_user_cache(plugin_event, region: str, nano_id: str) -> dict[str, Any] | None:
    user_info = _read_user_info(plugin_event)
    cache = user_info.get('lanota_cache', {})
    if not isinstance(cache, dict):
        return None
    entry = cache.get(region, {})
    if not isinstance(entry, dict):
        return None
    if str(entry.get('nano_id', '') or '').strip() != nano_id or not entry.get('data'):
        return None
    return entry


def bind_nano_id(plugin_event, nano_id: str, region: str = 'global') -> tuple[bool, str]:
    clean_id = str(nano_id or '').strip()
    normalized_region = normalize_region(region)
    try:
        data = get_player(clean_id, region=normalized_region)
        player = data.get('player', {})
        if not isinstance(player, dict) or not player.get('nanoId'):
            raise RuntimeError('主力 API 返回的玩家资料不完整。')
        bot_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
        user_id = str(utils.get_sender_id_from_event(plugin_event) or '').strip()
        if not user_id:
            raise RuntimeError('无法取得当前消息发送者 ID。')
        now_ts = int(time.time())

        def _mutate(user_data: dict[str, Any]) -> bool:
            user_info = user_data.get(user_id)
            if not isinstance(user_info, dict):
                user_info = {}
                user_data[user_id] = user_info
            binds = _normalize_binds(user_info)
            binds[normalized_region] = {
                'nano_id': clean_id,
                'username': player.get('username', ''),
                'updated_at': now_ts,
            }
            user_info['lanota_binds'] = binds
            user_info['lanota_nano_id'] = clean_id
            user_info['lanota_region'] = normalized_region
            user_info['lanota_username'] = player.get('username', '')
            user_info['lanota_bind_updated_at'] = now_ts
            cache = user_info.get('lanota_cache', {})
            if isinstance(cache, dict):
                cache.pop(normalized_region, None)
                user_info['lanota_cache'] = cache
            return True

        saved, _ = function.update_user_data(bot_hash, _mutate)
        if not saved:
            raise OSError('好友码验证成功，但保存绑定失败，请检查插件数据目录权限。')
    except LookupError:
        return False, '验证失败：没有找到对应玩家。'
    except ChinaApiUnavailableError:
        return False, '国服主力 API 与备用 API 均不可用，请联系管理员更新 Token。'
    except Exception as exception_object:
        return False, format_error(exception_object)
    username = player.get('username') or '未知玩家'
    return True, f'绑定成功：{username}（{region_display_name(normalized_region)}）'


def unbind_nano_id(plugin_event, region: str = 'global') -> tuple[bool, str]:
    normalized_region = normalize_region(region)
    bot_hash = utils.get_bot_hash_from_event(plugin_event, use_linked=True)
    user_id = str(utils.get_sender_id_from_event(plugin_event) or '').strip()

    def _mutate(user_data: dict[str, Any]) -> tuple[bool, bool]:
        user_info = user_data.get(user_id)
        if not isinstance(user_info, dict):
            user_info = {}
            user_data[user_id] = user_info
        binds = _normalize_binds(user_info)
        if not str(binds.get(normalized_region, {}).get('nano_id', '') or '').strip():
            return False, False
        binds.pop(normalized_region, None)
        user_info['lanota_binds'] = binds
        cache = user_info.get('lanota_cache', {})
        if isinstance(cache, dict):
            cache.pop(normalized_region, None)
            user_info['lanota_cache'] = cache
        remaining = [(region_name, entry) for region_name, entry in binds.items() if isinstance(entry, dict)]
        if remaining:
            fallback_region, fallback_entry = remaining[0]
            user_info['lanota_nano_id'] = fallback_entry.get('nano_id', '')
            user_info['lanota_region'] = fallback_region
            user_info['lanota_username'] = fallback_entry.get('username', '')
        else:
            user_info.pop('lanota_nano_id', None)
            user_info.pop('lanota_region', None)
            user_info.pop('lanota_username', None)
            user_info.pop('lanota_bind_updated_at', None)
        return True, True

    saved, found = function.update_user_data(bot_hash, _mutate)
    if not found:
        return False, f'尚未绑定 {region_display_name(normalized_region)}好友码。'
    if not saved:
        return False, '解除绑定失败，请检查插件数据目录权限。'
    return True, f'已解除 {region_display_name(normalized_region)}好友码绑定。'


def get_user_data(plugin_event, region: str | None = None) -> tuple[dict[str, Any], str]:
    selected_region = normalize_region(region) if region else get_bound_region(plugin_event)
    if not selected_region:
        raise RuntimeError('尚未绑定 Lanota 好友码，请先使用 .la bind <好友码>。')
    nano_id = get_bound_nano_id(plugin_event, selected_region)
    if not nano_id:
        raise RuntimeError('尚未绑定 Lanota 好友码，请先使用 .la bind <好友码>。')
    return get_player(nano_id, region=selected_region), nano_id


def get_user_data_cached(
    plugin_event,
    region: str | None = None,
) -> tuple[dict[str, Any], str, Exception | None]:
    """网络优先获取玩家资料，失败时回退到该区最后一次成功缓存。"""
    selected_region = normalize_region(region) if region else get_bound_region(plugin_event)
    if not selected_region:
        raise RuntimeError('尚未绑定 Lanota 好友码，请先使用 .la bind <好友码>。')
    nano_id = get_bound_nano_id(plugin_event, selected_region)
    if not nano_id:
        raise RuntimeError('尚未绑定 Lanota 好友码，请先使用 .la bind <好友码>。')
    try:
        data = get_player(nano_id, region=selected_region)
        _save_user_cache(plugin_event, selected_region, nano_id, data)
        return data, nano_id, None
    except Exception as exception_object:
        cache = _load_user_cache(plugin_event, selected_region, nano_id)
        if cache:
            return cache['data'], nano_id, exception_object
        raise


def get_compare_data_cached(
    plugin_event,
    region: str | None = None,
) -> tuple[dict[str, Any], str, Exception | None]:
    """读取绑定玩家逐谱面成绩；一分钟内复用缓存，失败时回退到旧缓存。"""
    selected_region = normalize_region(region) if region else get_bound_region(plugin_event)
    if not selected_region:
        raise RuntimeError('尚未绑定 Lanota 好友码，请先使用 .la bind <好友码>。')
    nano_id = get_bound_nano_id(plugin_event, selected_region)
    if not nano_id:
        region_name = region_display_name(selected_region)
        prefix = 'cn ' if selected_region == 'china' else ''
        raise RuntimeError(f'尚未绑定 Lanota {region_name}好友码，请先使用 .la bind {prefix}<好友码>。')

    cache_key = f'{selected_region}|{nano_id.casefold()}'
    now_time = time.time()
    with compare_cache_lock:
        cached_entry = compare_cache.get(cache_key, {})
        cached_data = cached_entry.get('data') if isinstance(cached_entry, dict) else None
        saved_at = float(cached_entry.get('saved_at', 0) or 0) if isinstance(cached_entry, dict) else 0
        if isinstance(cached_data, dict) and now_time - saved_at <= compare_cache_ttl_seconds:
            if isinstance(compare_cache, OrderedDict):
                compare_cache.move_to_end(cache_key)
            return cached_data, nano_id, None

    try:
        try:
            data = api_get('compare', params={'friendNanoId': nano_id}, region=selected_region)
        except Exception as portal_error:
            if selected_region != 'china':
                raise
            data = _china_fallback_compare(nano_id, portal_error)
        data['_portal_region'] = selected_region
        with compare_cache_lock:
            # 清理超过陈旧保留期的条目并按 LRU 限制总容量，防止内存无限增长。
            stale_keys = [
                key
                for key, entry in list(compare_cache.items())
                if not isinstance(entry, dict)
                or now_time - float(entry.get('saved_at', 0) or 0) > _COMPARE_CACHE_STALE_TTL_SECONDS
            ]
            for stale_key in stale_keys:
                compare_cache.pop(stale_key, None)
            compare_cache[cache_key] = {'data': data, 'saved_at': now_time}
            if isinstance(compare_cache, OrderedDict):
                compare_cache.move_to_end(cache_key)
            while len(compare_cache) > _COMPARE_CACHE_MAX_SIZE:
                if isinstance(compare_cache, OrderedDict):
                    compare_cache.popitem(last=False)
                else:
                    compare_cache.pop(next(iter(compare_cache)), None)
        return data, nano_id, None
    except Exception as exception_object:
        if isinstance(cached_data, dict):
            return cached_data, nano_id, exception_object
        raise


def _difficulty_index(value: Any) -> int | None:
    difficulty_text = str(value if value is not None else '').strip().casefold()
    difficulty_map = {
        '0': 0,
        'whisper': 0,
        '1': 1,
        'acoustic': 1,
        '2': 2,
        'ultra': 2,
        '3': 3,
        'master': 3,
    }
    return difficulty_map.get(difficulty_text)


def _clear_display_name(value: Any) -> Any:
    clear_name_map = {
        '0': 'No Play',
        '1': 'Failed',
        '2': 'Tuned',
        '3': 'Purified',
        '4': 'All Combo',
        '5': 'Perfect Purified',
    }
    return clear_name_map.get(str(value), value)


def find_compare_song_scores(
    compare_data: dict[str, Any],
    official_songid: Any,
    chart_set: str = 'current',
) -> list[dict[str, Any]]:
    """从 compare 响应提取目标玩家指定歌曲的已游玩成绩。"""
    target_song_id = str(official_songid or '').strip().casefold()
    if not target_song_id:
        return []
    song_rows = compare_data.get('songs', [])
    if not isinstance(song_rows, list):
        return []

    result_by_difficulty: dict[int, dict[str, Any]] = {}
    missing_value = '暂无法获取' if compare_data.get('_api_fallback') else None
    for raw_row in song_rows:
        if not isinstance(raw_row, dict):
            continue
        row_song_id = str(raw_row.get('songId', '') or '').strip().casefold()
        if row_song_id != target_song_id:
            continue
        difficulty_index = _difficulty_index(raw_row.get('difficulty'))
        if difficulty_index is None:
            continue
        score = raw_row.get('friendScore')
        clear = raw_row.get('friendClear')
        rank = raw_row.get('friendRank')
        if score is None and clear is None and rank is None:
            continue
        result_by_difficulty[difficulty_index] = {
            'chartSet': chart_set,
            'difficulty': difficulty_index,
            'score': score,
            'clear': _clear_display_name(clear),
            'rank': rank if rank is not None else missing_value,
            # compare 接口不公开目标玩家的单谱 Rating 和判定明细。
            'singleRating': None,
            'harmony': missing_value,
            'tune': missing_value,
            'fail': missing_value,
        }
    return [result_by_difficulty[index] for index in sorted(result_by_difficulty)]


def _escape_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')


def _registry_browser_paths() -> list[str]:
    if os.name != 'nt':
        return []
    try:
        import winreg
    except Exception:
        return []

    result = []
    executable_names = ['msedge.exe', 'chrome.exe', 'chromium.exe', 'brave.exe']
    root_keys = [winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE]
    registry_views = [0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY]
    for executable_name in executable_names:
        sub_key = rf'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{executable_name}'
        for root_key in root_keys:
            for registry_view in registry_views:
                try:
                    with winreg.OpenKey(root_key, sub_key, 0, winreg.KEY_READ | registry_view) as key:
                        executable_path, _value_type = winreg.QueryValueEx(key, None)
                        result.append(str(executable_path))
                except OSError:
                    continue
    return result


def _expand_browser_candidate(candidate: str) -> list[str]:
    clean_path = os.path.expandvars(os.path.expanduser(str(candidate or '').strip().strip('"')))
    if not clean_path:
        return []
    if os.path.isdir(clean_path):
        executable_names = ['msedge.exe', 'chrome.exe', 'chromium.exe', 'brave.exe', 'headless_shell.exe']
        return [os.path.join(clean_path, executable_name) for executable_name in executable_names]
    return [clean_path]


def _browser_candidates() -> list[str]:
    global_config = utils.load_global_config()
    configured = str(global_config.get('lanota_portal_browser_path', '') or '').strip()
    program_files_x86 = os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')
    program_files = os.environ.get('ProgramFiles', r'C:\Program Files')
    local_app_data = os.environ.get('LOCALAPPDATA', '')
    raw_candidates = [
        configured,
        os.environ.get('LANOTA_BROWSER_PATH', ''),
        os.environ.get('EDGE_PATH', ''),
        os.environ.get('CHROME_PATH', ''),
    ]
    # 已指定可执行文件时无需扫描 PATH、注册表和所有 Playwright 目录。
    for candidate in raw_candidates:
        for path in _expand_browser_candidate(candidate):
            if os.path.isfile(path):
                return [path]
    for executable_name in [
        'msedge',
        'msedge.exe',
        'microsoft-edge',
        'google-chrome',
        'chrome',
        'chrome.exe',
        'chromium',
        'chromium.exe',
        'chromium-browser',
        'brave-browser',
        'brave.exe',
    ]:
        raw_candidates.append(shutil.which(executable_name) or '')
    raw_candidates.extend(_registry_browser_paths())

    common_paths = [
        os.path.join(program_files_x86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        os.path.join(program_files, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        os.path.join(local_app_data, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        os.path.join(program_files_x86, 'Microsoft', 'Edge Beta', 'Application', 'msedge.exe'),
        os.path.join(program_files_x86, 'Microsoft', 'Edge Dev', 'Application', 'msedge.exe'),
        os.path.join(local_app_data, 'Microsoft', 'Edge SxS', 'Application', 'msedge.exe'),
        os.path.join(program_files, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        os.path.join(program_files_x86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        os.path.join(local_app_data, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        os.path.join(program_files, 'Chromium', 'Application', 'chrome.exe'),
        os.path.join(local_app_data, 'Chromium', 'Application', 'chrome.exe'),
        os.path.join(program_files, 'BraveSoftware', 'Brave-Browser', 'Application', 'brave.exe'),
        os.path.join(local_app_data, 'BraveSoftware', 'Brave-Browser', 'Application', 'brave.exe'),
        '/usr/bin/microsoft-edge',
        '/usr/bin/google-chrome',
        '/usr/bin/chromium',
        '/usr/bin/chromium-browser',
        '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    ]
    raw_candidates.extend(common_paths)

    glob_roots = [
        Path(program_files_x86) / 'Microsoft' / 'EdgeCore',
        Path(program_files) / 'Microsoft' / 'EdgeCore',
    ]
    for glob_root in glob_roots:
        try:
            raw_candidates.extend(str(path) for path in sorted(glob_root.glob('*/msedge.exe'), reverse=True))
        except Exception:
            pass

    playwright_roots = [
        os.environ.get('PLAYWRIGHT_BROWSERS_PATH', ''),
        os.path.join(local_app_data, 'ms-playwright'),
        str(Path.home() / '.cache' / 'ms-playwright'),
    ]
    playwright_patterns = [
        'chromium-*/chrome-win/chrome.exe',
        'chromium-*/chrome-win64/chrome.exe',
        'chromium_headless_shell-*/chrome-headless-shell-win64/headless_shell.exe',
        'chromium_headless_shell-*/chrome-headless-shell-win/headless_shell.exe',
        'chromium-*/chrome-linux/chrome',
        'chromium_headless_shell-*/chrome-headless-shell-linux64/headless_shell',
    ]
    for playwright_root in playwright_roots:
        if not playwright_root:
            continue
        root_path = Path(playwright_root)
        for pattern in playwright_patterns:
            try:
                raw_candidates.extend(str(path) for path in sorted(root_path.glob(pattern), reverse=True))
            except Exception:
                pass

    candidates = []
    seen = set()
    for raw_candidate in raw_candidates:
        for candidate in _expand_browser_candidate(raw_candidate):
            normalized = os.path.normcase(os.path.abspath(candidate))
            if normalized in seen:
                continue
            seen.add(normalized)
            candidates.append(candidate)
    return candidates


def _find_browser() -> str | None:
    global_config = utils.load_global_config()
    cache_key = (
        str(global_config.get('lanota_portal_browser_path', '') or '').strip(),
        os.environ.get('LANOTA_BROWSER_PATH', ''),
        os.environ.get('EDGE_PATH', ''),
        os.environ.get('CHROME_PATH', ''),
    )
    now_mono = time.monotonic()
    with _browser_cache_lock:
        if _browser_cache['key'] == cache_key:
            cached_path = _browser_cache['path']
            if cached_path and os.path.isfile(cached_path):
                return cached_path
            if cached_path is None and now_mono - float(_browser_cache['checked_at']) < 60.0:
                return None

    found = None
    candidates = _browser_candidates()
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            found = os.path.abspath(candidate)
            break
    with _browser_cache_lock:
        _browser_cache['key'] = cache_key
        _browser_cache['path'] = found
        _browser_cache['checked_at'] = time.monotonic()
    return found


def browser_status_text() -> str:
    browser = _find_browser()
    if browser:
        return f'已自动检测浏览器：{browser}'
    config_path = os.path.abspath(utils.get_global_config_path())
    return (
        '未检测到 Edge、Chrome、Chromium、Brave 或 Playwright Chromium。\n'
        f'可在 {config_path} 中填写 lanota_portal_browser_path，支持填写浏览器 exe 或 Application 目录。\n'
        f'当前 Python：{sys.executable}'
    )


def _set_render_error(message: str) -> None:
    render_context.error = str(message or '').strip()


def render_status_text() -> str:
    status_text = browser_status_text()
    error_text = str(getattr(render_context, 'error', '') or '').strip()
    if not error_text:
        return status_text
    return f'{status_text}\n浏览器错误：{error_text}'


def _device_scale_factor() -> float:
    global_config = utils.load_global_config()
    try:
        scale_factor = float(
            global_config.get(
                'lanota_portal_device_scale_factor',
                config.lanota_portal_device_scale_factor,
            )
        )
    except (TypeError, ValueError):
        scale_factor = float(config.lanota_portal_device_scale_factor)
    # 低于 2 时文字和素材会被 Chromium 以 1x 光栅化，国服卡片会明显发糊。
    return max(2.0, min(3.0, scale_factor))


def _b30_screenshot_height(data: dict[str, Any]) -> int:
    """B30 初始窗口高度上界：实际输出仍按底部书页边框精确裁切，这里只需保证不截断。"""
    entries = data.get('entries', [])
    entry_list = entries if isinstance(entries, list) else []
    entry_count = len(entry_list)
    best_count = min(entry_count, 30)
    best_rows = math.ceil(best_count / 3) if best_count else 0
    has_runtime_data = bool(data.get('player') or data.get('metrics') or entry_list)
    overflow_count = 0
    for item in entry_list:
        if not isinstance(item, dict):
            continue
        try:
            rank_value = float(item.get('rank') or 0)
        except (TypeError, ValueError):
            rank_value = 0
        if item.get('overflow') or rank_value > 30:
            overflow_count += 1
    if has_runtime_data and overflow_count:
        overflow_rows = math.ceil(min(overflow_count, 3) / 3)
    elif not has_runtime_data:
        overflow_rows = 1
    else:
        overflow_rows = 0
    overflow_block = (22 + 42 + 40 + overflow_rows * 204) if overflow_rows else 0
    notice_text = str(data.get('notice', '') or '').strip()
    notice_lines = math.ceil(len(notice_text) / 60) if notice_text else 0
    notice_height = (28 + notice_lines * 22) if notice_lines else 0
    content_height = 640 + notice_height + best_rows * 204 + overflow_block
    maximum_height = int(config.lanota_portal_b30_screenshot_height)
    return max(700, min(maximum_height, content_height))


def _crop_song_image(image, scale_factor: float):
    """按书页底边裁掉卡片下方纯色外边距，并保留与顶部一致的边距（单通道亮度差快速计算）。"""
    from PIL import Image, ImageChops

    gray = image.convert('L')
    background = Image.new('L', gray.size, gray.getpixel((0, gray.height - 1)))
    difference = ImageChops.difference(gray, background)
    bounding_box = difference.point(_CROP_LUT_3).getbbox()
    if not bounding_box:
        return image, False
    bottom_padding = max(8, int(round(10.5 * scale_factor)))
    target_bottom = min(image.height, bounding_box[3] + bottom_padding)
    if target_bottom < image.height - 4:
        return image.crop((0, 0, image.width, target_bottom)), True
    return image, False


def _crop_song_card(path: Path, scale_factor: float) -> None:
    """按页面实际内容裁掉歌曲卡片底部空白，并保留稳定外边距。"""
    try:
        from PIL import Image

        with Image.open(path) as source_image:
            image = source_image.convert('RGB')
        cropped, did_crop = _crop_song_image(image, scale_factor)
        if did_crop:
            cropped.save(path, format='PNG', compress_level=1)
    except Exception as exception_object:
        utils.debug_log(None, f'歌曲卡片自适应裁切失败：{type(exception_object).__name__}: {exception_object}')


def _compress_rendered_card(
    path: Path,
    *,
    crop_song: bool = False,
    scale_factor: float = 2.0,
) -> Path:
    """保持截图像素尺寸不变，以 WebP (quality=85, method=2) 单遍压缩；歌曲卡片同步裁切避免二次 PNG 读写。"""
    output_path = path.with_suffix('.webp')
    cropped_image = None
    did_crop = False
    try:
        from PIL import Image

        with Image.open(path) as source_image:
            image = source_image.convert('RGB')
        if crop_song:
            try:
                image, did_crop = _crop_song_image(image, scale_factor)
                if did_crop:
                    cropped_image = image
            except Exception as exception_object:
                utils.debug_log(
                    None,
                    f'歌曲卡片自适应裁切失败：{type(exception_object).__name__}: {exception_object}',
                )
        image.save(
            output_path,
            format='WEBP',
            quality=85,
            method=2,
        )
        if not did_crop and output_path.stat().st_size >= path.stat().st_size:
            output_path.unlink(missing_ok=True)
            return path
        path.unlink(missing_ok=True)
        return output_path
    except Exception as exception_object:
        output_path.unlink(missing_ok=True)
        if cropped_image is not None:
            try:
                cropped_image.save(path, format='PNG', compress_level=1)
            except Exception:
                pass
        utils.debug_log(None, f'HTML 卡片图片压缩失败：{type(exception_object).__name__}: {exception_object}')
        return path


def _template_html(data: dict[str, Any], card_type: str = 'user') -> str:
    normalized_region = normalize_region(data.get('_portal_region', 'global'))
    if card_type in _PAGE_KINDS:
        if card_type not in _page_templates:
            raise FileNotFoundError(f'缺少 lanota_portal_{card_type}.html 或共用页面资源。')
        template = _page_templates[card_type]
    else:
        template = _card_templates.get((normalized_region, card_type))
        if template is None:
            template = _template_path(normalized_region, card_type).read_text(encoding='utf-8')
    template = template.replace('/*__LN_THEME_STYLE__*/', _ln_theme_css)
    template = template.replace('/*__LN_THEME_SCRIPT__*/', _ln_theme_js)
    placeholder = '/*__LANOTA_DATA__*/'
    if placeholder not in template:
        raise RuntimeError('Lanota HTML 卡片模板缺少数据占位符。')
    template_data = dict(data)
    template_data.pop('_portal_region', None)
    asset_base_url = (
        config.lanota_portal_china_asset_base_url
        if normalized_region == 'china'
        else config.lanota_portal_asset_base_url
    )
    # 兼容部署目录中遗留的 1.3.x 模板：把其中固定的国际服资源域名按当前区域替换。
    template = template.replace(config.lanota_portal_asset_base_url, asset_base_url)
    template_data['portalAssetBaseUrl'] = asset_base_url
    template_data['portalSourceLabel'] = (
        'GMZON LANOTA' if normalized_region == 'china' else 'NOXYGAMES LANOTA'
    )
    template_data['portalRegionName'] = region_display_name(normalized_region)
    if card_type == 'b30':
        utils.sync_b30_assets()
        template_data['b30AssetBaseUrl'] = Path(utils.get_b30_asset_dir()).resolve().as_uri()
    for portal_font_file_name in config.portal_font_file_name_list:
        runtime_font_path = Path(utils.get_portal_font_path(portal_font_file_name)).resolve()
        font_path = (
            runtime_font_path
            if runtime_font_path.is_file()
            else config.asset_data_dir / portal_font_file_name
        )
        template = template.replace(f'./{portal_font_file_name}', font_path.resolve().as_uri())
    if card_type in {'user', 'b30'}:
        player = dict(data.get('player', {}))
        player.pop('nanoId', None)
        template_data['player'] = player
    return template.replace(placeholder, f'window.__LANOTA_DATA__ = {_escape_json(template_data)};', 1)


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """终止超时浏览器及其全部子进程，避免 Windows 残留孤儿 Chromium 进程。"""
    if os.name == 'nt':
        try:
            subprocess.run(
                ['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def _run_browser_screenshot(
    command: list[str],
    timeout: float,
    stderr_log_path: Path | None,
) -> tuple[int, str]:
    """用 DEVNULL 或临时日志文件运行无头浏览器，避免 Windows PIPE 继承导致超时挂起。"""
    stderr_handle = None
    try:
        if stderr_log_path is not None:
            stderr_handle = open(stderr_log_path, 'wb')
        proc = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=stderr_handle if stderr_handle is not None else subprocess.DEVNULL,
        )
        try:
            returncode = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_process_tree(proc)
            raise
    finally:
        if stderr_handle is not None:
            try:
                stderr_handle.close()
            except Exception:
                pass
    detail = ''
    if stderr_log_path is not None and stderr_log_path.is_file():
        try:
            detail = stderr_log_path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            detail = ''
    return returncode, detail


def _render_card(
    data: dict[str, Any], card_type: str, output_prefix: str, *, page_path: Path | None = None,
    deadline: float | None = None,
) -> str | None:
    """共享 Chromium 截图流程；静态长页的临时目标和总时限由缓存层提供。"""
    _set_render_error('')
    browser = _find_browser()
    if not browser:
        _set_render_error('未找到可用的 Chromium 浏览器。')
        return None
    if page_path is None:
        function.cleanup_image_cache()
        output_dir = Path(utils.get_generate_image_dir()).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f'{output_prefix}_{uuid.uuid4().hex[:12]}.png'
    else:
        output_path = page_path
    html_path = Path(tempfile.gettempdir()) / f'lanota_portal_{uuid.uuid4().hex[:12]}.html'
    browser_data_dir = Path(tempfile.gettempdir()) / f'lanota_portal_browser_{uuid.uuid4().hex[:12]}'
    acquired = False
    succeeded = False
    try:
        if deadline is not None:
            wait_budget = deadline - time.monotonic() - 0.12
            if wait_budget <= 0 or not _render_semaphore.acquire(timeout=wait_budget):
                raise TimeoutError('等待浏览器渲染槽位超时。')
        else:
            _render_semaphore.acquire()
        acquired = True

        html_path.write_text(_template_html(data, card_type), encoding='utf-8')
        browser_data_dir.mkdir(parents=True, exist_ok=True)
        # 长页用原生像素并直接保留 PNG，避免对几百万像素的文字图做高成本 WebP 编码。
        # 长页也用 2x 光栅化：CSS 宽度不变，像素翻倍，手机上看不糊。
        scale_factor = _device_scale_factor()
        if page_path is not None:
            screenshot_height = _page_height(card_type, data)
        elif card_type == 'song':
            screenshot_height = config.lanota_portal_song_screenshot_height
        elif card_type == 'b30':
            screenshot_height = _b30_screenshot_height(data)
        else:
            screenshot_height = config.lanota_portal_screenshot_height
        if page_path is not None:
            screenshot_width = _page_width(card_type, data)
        else:
            screenshot_width = (
                config.lanota_portal_b30_screenshot_width
                if card_type == 'b30'
                else config.lanota_portal_screenshot_width
            )
        last_error = ''
        stderr_log_path = None if deadline is not None else browser_data_dir / 'stderr.log'
        for headless_mode in ['--headless=new', '--headless']:
            output_path.unlink(missing_ok=True)
            timeout = 45.0 if deadline is None else deadline - time.monotonic() - 0.12
            if timeout <= 0:
                raise TimeoutError('页面渲染超过预算时间。')
            command = [
                browser,
                headless_mode,
                '--disable-gpu',
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--high-dpi-support=1',
                f'--force-device-scale-factor={scale_factor:g}',
                '--hide-scrollbars',
                '--no-first-run',
                '--no-default-browser-check',
                '--disable-extensions',
                '--disable-background-networking',
                '--allow-file-access-from-files',
                '--run-all-compositor-stages-before-draw',
                '--virtual-time-budget=500' if deadline is not None else '--virtual-time-budget=8000',
                f'--window-size={screenshot_width},{screenshot_height}',
                f'--user-data-dir={browser_data_dir}',
                f'--screenshot={output_path}',
                html_path.resolve().as_uri(),
            ]
            if deadline is not None:
                command[2:2] = ['--disable-component-update', '--disable-sync', '--disable-crash-reporter',
                                '--disable-features=msEdgeOnRampFRE,msEdgeFirstRunExperience,Translate']
            try:
                returncode, stderr_text = _run_browser_screenshot(command, timeout, stderr_log_path)
            except subprocess.TimeoutExpired:
                if deadline is not None:
                    raise TimeoutError(f'{headless_mode} 截图未能在预算时间内完成。') from None
                last_error = f'{headless_mode} 启动超过 45 秒，已终止。'
                continue
            except Exception as exception_object:
                last_error = f'{headless_mode} 启动异常：{type(exception_object).__name__}: {exception_object}'
                continue
            if returncode == 0 and output_path.exists() and output_path.stat().st_size >= 1000:
                if page_path is not None:
                    _trim_page_bottom(output_path, padding=max(8, int(round(12.5 * scale_factor))))
                    succeeded = True
                    return str(page_path)
                final_path = _compress_rendered_card(
                    output_path,
                    crop_song=True,
                    scale_factor=scale_factor,
                )
                succeeded = True
                return str(final_path)
            detail = stderr_text.strip().replace('\r', ' ').replace('\n', ' ')
            if not detail:
                detail = '浏览器未生成有效 PNG 文件。'
            last_error = f'{headless_mode} 退出码 {returncode}：{detail[-800:]}'
        _set_render_error(last_error)
        utils.debug_log(None, f'HTML 卡片浏览器截图失败：{last_error}')
        return None
    except Exception as exception_object:
        error_text = f'{type(exception_object).__name__}: {exception_object}'
        _set_render_error(error_text)
        utils.debug_log(None, f'HTML 卡片渲染失败：{error_text}')
        return None
    finally:
        if not succeeded:
            try:
                output_path.unlink(missing_ok=True)
            except OSError:
                pass
        if acquired:
            _render_semaphore.release()
        try:
            html_path.unlink(missing_ok=True)
        except Exception:
            pass
        try:
            shutil.rmtree(browser_data_dir, ignore_errors=True)
        except Exception:
            pass


def _trim_page_bottom(path: Path, padding: int = 24) -> None:
    """用 C 层 ImageChops 截掉底部整片背景色，并用快速 PNG 压缩级别落盘。"""
    try:
        from PIL import Image, ImageChops
    except Exception:
        return
    try:
        with Image.open(path) as image:
            rgb = image.convert('RGB')
            width, height = rgb.size
            if width < 8 or height < 8:
                return
            gray = rgb.convert('L')
            background = Image.new('L', (width, height), gray.getpixel((width - 4, height - 4)))
            bbox = ImageChops.difference(gray, background).point(_TRIM_L_LUT).getbbox()
            if not bbox:
                return
            bottom = min(height, bbox[3] + padding)
            if bottom < height - 4:
                rgb.crop((0, 0, width, bottom)).save(path, format='PNG', compress_level=1)
    except Exception:
        return


# 调律诗篇书页内边距与墨框需要更充足的横向空间，避免窄栏折行。
_PAGE_WIDTHS = {'time': 920, 'table': 640, 'notes': 1040, 'ritmo': 680, 'report': 1180}


def _table_columns(row_count: int) -> int:
    if row_count > 80:
        return 3
    if row_count > 40:
        return 2
    return 1


def _table_effective_columns(data: dict[str, Any]) -> int:
    rows = data.get('rows') or []
    tiers = data.get('tiers') or []
    tier_count = len(tiers) if tiers else (1 if rows else 1)
    return min(_table_columns(len(rows)), max(1, tier_count))


def _page_width(kind: str, data: dict[str, Any]) -> int:
    if kind == 'table':
        # 定数页按有效栏数加宽：一栏 640、两栏 1040、三栏 1440。
        return {1: 640, 2: 1040, 3: 1440}[_table_effective_columns(data)]
    return int(_PAGE_WIDTHS.get(kind, config.lanota_portal_screenshot_width))


def _table_tallest_column_estimate(tiers, constant_mode: bool, column_count: int) -> float:
    """与 lanota_portal_table.html 完全一致的档位高度估算与切分点穷举，返回最高一栏估计高度。"""
    tier_list = list(tiers or [])
    if not tier_list:
        return 0.0

    def units_of(text: str) -> int:
        return sum(1 if ord(ch) < 768 else 2 for ch in text)

    cap_units = (32 if constant_mode else 23) * (1.05 if column_count == 2 else 1)
    heights = []
    for tier in tier_list:
        rows = tier.get('rows') or []
        body_h = 0.0
        for row in rows:
            units = units_of(f"{row.get('name', '')} {row.get('id', '')}")
            body_h += 29 + 20 * max(0, math.ceil(units / cap_units) - 1)
        heights.append(62 + body_h)

    cum = []
    running = 0.0
    for value in heights:
        running += value
        cum.append(running)

    def column_height(cuts) -> float:
        previous = 0.0
        tallest = 0.0
        for cut in [*cuts, len(tier_list)]:
            tallest = max(tallest, cum[cut - 1] - previous)
            previous = cum[cut - 1]
        return tallest

    best_cuts = []
    count = len(tier_list)
    if column_count == 2:
        for a in range(1, count):
            if not best_cuts or column_height([a]) < column_height(best_cuts):
                best_cuts = [a]
    elif column_count >= 3:
        best_score = float('inf')
        for a in range(1, count - 1):
            for b in range(a + 1, count):
                score = column_height([a, b])
                if score < best_score:
                    best_score = score
                    best_cuts = [a, b]

    return column_height(best_cuts)


def _page_height(kind: str, data: dict[str, Any]) -> int:
    """长页初始窗口高度上界：略高于真实排版高度，由 _trim_page_bottom 裁掉多余纯色底部。"""
    def lines(value, width):
        return sum(max(1, math.ceil(sum(1 if ord(ch) < 768 else 2 for ch in line) / (2 * width)))
                   for line in str(value).splitlines())

    def row_text(row) -> str:
        return f"{row.get('name', '')} #{row.get('id', '')} {row.get('chapter') or ''}"

    rows = data.get('rows', []) or []
    chrome = 275
    if kind == 'time':
        if data.get('mode') == 'all':
            body = sum(29 + 20 * max(0, lines(row_text(row), 16) - 1) for row in rows)
            height = chrome + 115 + (body * 1.14) / 2 + 70
        else:
            def time_height(entries):
                return 105 + sum(29 + 20 * max(0, lines(row_text(row), 14) - 1) for row in entries[:30]) + 30

            height = chrome + max(time_height(data.get('long') or []), time_height(data.get('short') or [])) + 30
    elif kind == 'table':
        cols = _table_effective_columns(data)
        tiers = data.get('tiers') or [{'rows': rows}]
        tallest = _table_tallest_column_estimate(tiers, data.get('groupBy') != 'level', cols)
        height = chrome + tallest * 1.18 + 80
    elif kind == 'ritmo':
        height = 660
    elif kind == 'notes':
        body = sum(29 + 20 * max(0, lines(row_text(row), 13) - 1) for row in rows[:50])
        height = chrome + 110 + (body * 1.15) / 2 + 80
    else:
        height = (chrome + 130 + 40 * max(0, lines(data.get('title', ''), 22) - 1)
                  + sum(38 + 22 * max(0, lines(row, 42) - 1) for row in rows[:40]) + 60)
    return max(360, min(12000, int(math.ceil(height))))


def _safe_lru_evict(directory: Path, pattern: str, limit: int, reserve: int = 1) -> None:
    """安全淘汰最旧缓存文件，容忍并发删改导致的 FileNotFoundError。"""
    entries: list[tuple[int, Path]] = []
    for path in directory.glob(pattern):
        try:
            entries.append((path.stat().st_mtime_ns, path))
        except OSError:
            continue
    entries.sort(key=lambda item: item[0])
    excess = len(entries) + reserve - limit
    if excess <= 0:
        return
    for _mtime_ns, oldest in entries[:excess]:
        try:
            oldest.unlink(missing_ok=True)
        except OSError:
            pass


def render_page(kind: str, data: dict[str, Any], data_mtime: Any) -> str | None:
    """返回已完整写入的 PNG 绝对路径；失败返回 None，由调用方生成原文字图。"""
    deadline = time.monotonic() + _PAGE_TIMEOUT
    if kind not in _PAGE_KINDS:
        raise ValueError(f'未知页面类型：{kind}')
    try:
        key = json.dumps([kind, data, data_mtime], ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        digest = hashlib.blake2b(key.encode('utf-8'), digest_size=20).hexdigest()
        is_report = kind == 'report'
        if is_report:
            # 一次性报告写到 generate_image/，不污染或淘汰 portal_cache/ 中可复用的长页。
            directory = Path(utils.get_generate_image_dir()).resolve()
            target = directory / f'lanota_report_{digest}.png'
        else:
            directory = Path(utils.get_plugin_data_dir()).resolve() / 'portal_cache'
            target = directory / f'{kind}_{digest}.png'
        with _page_cache_lock:
            try:
                os.utime(target, None)  # mtime 记录最近使用时间，进程重启后仍可按 LRU 淘汰。
                return str(target)
            except FileNotFoundError:
                pass
            flight = _page_pending.get(target)
            if flight is None:
                _page_pending[target] = Future()
        if flight is not None:
            return flight.result(timeout=max(0, deadline - time.monotonic()))
        result = None
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if is_report:
                function.cleanup_image_cache()
            with tempfile.TemporaryDirectory(dir=directory) as staging:
                pending = Path(staging) / 'page.png'
                if not _render_card(data, kind, kind, page_path=pending, deadline=deadline):
                    raise RuntimeError(render_context.error)
                if time.monotonic() >= deadline:
                    raise TimeoutError('页面渲染超过 %g 秒预算。' % _PAGE_TIMEOUT)
                with _page_cache_lock:
                    if not is_report:
                        _safe_lru_evict(directory, '*.png', _PAGE_LIMIT)
                    os.utime(pending, None)
                    pending.replace(target)
                    result = str(target)
            return result
        finally:
            with _page_cache_lock:
                _page_pending.pop(target).set_result(result)
    except Exception as exc:
        reason = str(exc) or type(exc).__name__
        _set_render_error(reason)
        utils.error_log(utils.runtime_proc, f'lanota_portal_{kind} 页面失败，回退文字图：{reason}')
        return None


def render_player_card(data: dict[str, Any]) -> str | None:
    """使用 Portal 用户 HTML 模板截图。"""
    return _render_card(data, 'user', 'lanota_portal_user')


def _song_card_cover_stamp(song: dict[str, Any]) -> Any:
    try:
        from . import crawler

        paths = crawler.get_cached_cover_paths(song)
        return [utils.get_file_stamp(path) for path in paths]
    except Exception:
        return None


def render_song_card(data: dict[str, Any]) -> str | None:
    """使用歌曲/查分 HTML 模板截图；静态歌曲卡 (infoMode=False) 在 portal_cache/ 复用。"""
    is_static = (
        isinstance(data, dict)
        and not data.get('infoMode')
        and not data.get('player')
        and not data.get('scores')
        and not str(data.get('notice', '') or '').strip()
    )
    if not is_static:
        return _render_card(data, 'song', 'lanota_portal_song')

    song = data.get('song') if isinstance(data.get('song'), dict) else {}
    song_id = str(song.get('id') or song.get('chapter') or song.get('official_songid') or '')
    region = normalize_region(data.get('_portal_region', 'global'))
    cache_payload = [
        'song_card',
        TEMPLATE_STYLE_STAMP,
        song_id,
        region,
        utils.get_file_stamp(utils.get_song_list_path()),
        utils.get_file_stamp(utils.get_song_table_path()),
        _song_card_cover_stamp(song),
        song,
    ]
    key = json.dumps(cache_payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    digest = hashlib.blake2b(key.encode('utf-8'), digest_size=20).hexdigest()
    directory = Path(utils.get_plugin_data_dir()).resolve() / 'portal_cache'
    target = directory / f'song_{digest}.webp'

    with _song_card_cache_lock:
        try:
            os.utime(target, None)
            return str(target)
        except FileNotFoundError:
            pass
        flight = _song_card_pending.get(target)
        if flight is None:
            _song_card_pending[target] = Future()
    if flight is not None:
        return flight.result(timeout=60.0)

    result = None
    try:
        rendered = _render_card(data, 'song', 'lanota_portal_song')
        if not rendered:
            return None
        rendered_path = Path(rendered)
        if rendered_path.suffix.lower() != '.webp':
            # WebP 回退 PNG 时直接返回原路径，不混入 portal_cache/*.png 的长页 LRU。
            result = str(rendered_path)
            return result
        directory.mkdir(parents=True, exist_ok=True)
        with _song_card_cache_lock:
            _safe_lru_evict(directory, 'song_*.webp', _SONG_CARD_CACHE_LIMIT)
            os.utime(rendered_path, None)
            shutil.move(str(rendered_path), str(target))
            result = str(target)
        return result
    finally:
        with _song_card_cache_lock:
            _song_card_pending.pop(target).set_result(result)


def render_b30_card(data: dict[str, Any]) -> str | None:
    """使用 B30 HTML 模板截图。"""
    return _render_card(data, 'b30', 'lanota_portal_b30')


def build_fallback_text(data: dict[str, Any]) -> str:
    player = data.get('player', {})
    stats = data.get('stats', {})
    clear_counts = stats.get('clearCounts', {})
    rank_counts = stats.get('rankCounts', {})
    region_name = region_display_name(data.get('_portal_region', 'global'))
    text = (
        f'玩家：{player.get("username") or "未知玩家"}（{region_name}）\n'
        f'Rating：{player.get("rating", "未知")}\n'
        f'总分：{player.get("totalScore", "未知")}\n'
        f'已游玩谱面：{stats.get("totalSongsPlayed", 0)}\n'
        f'通关：Tuned {clear_counts.get("2", 0)} / Purified {clear_counts.get("3", 0)} / '
        f'All Combo {clear_counts.get("4", 0)} / Perfect Purified {clear_counts.get("5", 0)}\n'
        f'Rank：L {rank_counts.get("L", 0)} / S {rank_counts.get("S", 0)} / '
        f'A {rank_counts.get("A", 0)} / B {rank_counts.get("B", 0)} / '
        f'C {rank_counts.get("C", 0)} / D {rank_counts.get("D", 0)}'
    )
    notice = fallback_notice(data)
    return f'{text}\n{notice}' if notice else text


def format_error(exception_object: Exception) -> str:
    message = str(exception_object).strip()
    return message or f'主力 API 请求失败：{type(exception_object).__name__}'
