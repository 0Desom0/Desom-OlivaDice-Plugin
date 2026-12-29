"""QQ 头像与 QQ 官方机器人 OpenID 头像内存核对：MD5 比对、base64 预览与默认占位图防误判。"""

import base64
import hashlib
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

_AVATAR_UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/120.0.0.0 Safari/537.36'
)

# 已知腾讯默认回落占位头像 MD5（40px），运行期还会按 appid 动态探测补充。
KNOWN_FALLBACK_MD5S = frozenset({'acef72340ac0e914090bd35799f5594e'})

_CACHE_TTL_SECONDS = 300
_CACHE_MAX_ITEMS = 256
_PROBE_OPENID = '00000000000000000000000000000000'


def is_valid_qq(value):
    text = str(value or '').strip()
    return text.isdigit() and 5 <= len(text) <= 12


def qq_avatar_url(qq_number, size=40):
    return f'https://q1.qlogo.cn/g?b=qq&nk={str(qq_number).strip()}&s={int(size)}'


def official_avatar_url(appid, openid, size=40):
    return f'https://q.qlogo.cn/qqapp/{str(appid).strip()}/{str(openid).strip()}/{int(size)}'


def _detect_mime(raw: bytes):
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if raw.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if raw.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if len(raw) >= 12 and raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        return 'image/webp'
    return None


def _get_proxies():
    core = sys.modules.get('OlivaDiceCore')
    web_tool = getattr(core, 'webTool', None)
    getter = getattr(web_tool, 'get_system_proxy', None)
    if callable(getter):
        try:
            return getter()
        except Exception:
            return None
    return None


def default_fetch_bytes(url, timeout=8):
    """内存拉取头像字节流，不落盘；优先复用 requests + Core 系统代理，缺失时回退 urllib。"""
    headers = {'User-Agent': _AVATAR_UA}
    try:
        import requests

        resp = requests.get(url, headers=headers, timeout=timeout, proxies=_get_proxies())
        if resp.status_code != 200:
            return None, f'HTTP {resp.status_code}'
        return resp.content, None
    except ImportError:
        pass
    except Exception as exc:
        return None, f'网络异常: {type(exc).__name__}'

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if getattr(resp, 'status', 200) != 200:
                return None, f'HTTP {getattr(resp, "status", "error")}'
            return resp.read(2 * 1024 * 1024), None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, f'网络异常: {type(exc).__name__}'


class AvatarVerifier:
    """带 TTL 内存缓存与默认占位图拦截的头像比对器。"""

    def __init__(self, *, fetcher=None, batch_delay=0.15):
        self._fetcher = fetcher or default_fetch_bytes
        self._batch_delay = max(0.0, float(batch_delay))
        self._lock = threading.Lock()
        self._cache = OrderedDict()
        self._fallback_md5s = set(KNOWN_FALLBACK_MD5S)
        self._probed_appids = {}

    def _get_cached(self, url):
        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(url)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._cache.pop(url, None)
                return None
            self._cache.move_to_end(url)
            return dict(value)

    def _put_cached(self, url, value):
        with self._lock:
            self._cache[url] = (time.monotonic() + _CACHE_TTL_SECONDS, dict(value))
            self._cache.move_to_end(url)
            while len(self._cache) > _CACHE_MAX_ITEMS:
                self._cache.popitem(last=False)

    def _ensure_fallback_probe(self, appid):
        """对指定 appid 用非法全零 openid 探测一次默认回落图，防腾讯更换占位图导致误判。"""
        aid = str(appid or '').strip()
        if not aid:
            return
        now = time.monotonic()
        with self._lock:
            expires_at = self._probed_appids.get(aid, 0.0)
            if now < expires_at:
                return
            # 探测失败时短退避 60 秒，成功后再缓存 30 分钟，避免一次网络抖动锁死 30 分钟。
            self._probed_appids[aid] = now + 60
        raw, err = self._fetcher(official_avatar_url(aid, _PROBE_OPENID, size=40))
        if err is None and raw and len(raw) >= 32 and _detect_mime(raw) is not None:
            digest = hashlib.md5(raw).hexdigest()
            with self._lock:
                self._fallback_md5s.add(digest)
                self._probed_appids[aid] = time.monotonic() + 1800

    def fetch_avatar(self, url, *, probe_appid=None):
        if probe_appid:
            self._ensure_fallback_probe(probe_appid)
        cached = self._get_cached(url)
        if cached is not None:
            return cached
        raw, err = self._fetcher(url)
        if err is not None or not raw or len(raw) < 32:
            # 瞬时网络/HTTP 异常不写入 5 分钟长缓存，允许用户直接点击重试。
            return {
                'ok': False,
                'status': 'error',
                'md5': '',
                'is_fallback': False,
                'data_uri': '',
                'error': err or '头像响应为空或内容过短',
            }
        mime = _detect_mime(raw)
        if mime is None:
            return {
                'ok': False,
                'status': 'error',
                'md5': '',
                'is_fallback': False,
                'data_uri': '',
                'error': '返回内容不是有效图片',
            }
        digest = hashlib.md5(raw).hexdigest()
        with self._lock:
            is_fallback = digest in self._fallback_md5s
        b64 = base64.b64encode(raw).decode('ascii')
        result = {
            'ok': True,
            'status': 'fallback' if is_fallback else 'ok',
            'md5': digest,
            'is_fallback': is_fallback,
            'data_uri': f'data:{mime};base64,{b64}',
            'error': '命中腾讯默认占位头像，不可作为一致依据' if is_fallback else '',
        }
        self._put_cached(url, result)
        return result

    def resolve_target(self, target: dict):
        """解析并拉取核对目标（玩家 QQ 号，或新官 Bot openid + appid）。"""
        if not isinstance(target, dict):
            raise ValueError('核对目标参数无效')
        kind = str(target.get('kind') or 'qq').strip().lower()
        if kind == 'qq':
            qq = str(target.get('qq') or '').strip()
            if not is_valid_qq(qq):
                raise ValueError('请输入 5~12 位纯数字 QQ 号')
            info = self.fetch_avatar(qq_avatar_url(qq, size=40))
            info['kind'] = 'qq'
            info['label'] = f'QQ {qq}'
            return info
        if kind == 'openid':
            appid = str(target.get('appid') or '').strip()
            openid = str(target.get('openid') or '').strip()
            if not appid or not openid:
                raise ValueError('按新官 Bot OpenID 核对时，必须提供 appid 与 openid')
            info = self.fetch_avatar(official_avatar_url(appid, openid, size=40), probe_appid=appid)
            info['kind'] = 'openid'
            info['label'] = f'AppID {appid} / {openid[:10]}...'
            return info
        raise ValueError('核对目标类型只支持 qq 或 openid')

    def verify_one(self, target: dict, candidate: dict, *, preloaded_target=None):
        """比对目标头像与单个候选旧 OpenID 头像。"""
        target_info = preloaded_target if preloaded_target is not None else self.resolve_target(target)
        openid = str(candidate.get('openid') or '').strip()
        appid = str(candidate.get('appid') or '').strip()
        bot_hash = str(candidate.get('bot_hash') or '').strip()
        pc_hash = str(candidate.get('pc_hash') or '').strip()
        if not openid:
            cand_info = {
                'ok': False,
                'status': 'missing_openid',
                'md5': '',
                'is_fallback': False,
                'data_uri': '',
                'error': '该候选未关联明文 OpenID',
            }
        elif not appid:
            cand_info = {
                'ok': False,
                'status': 'missing_appid',
                'md5': '',
                'is_fallback': False,
                'data_uri': '',
                'error': '缺少旧官 Bot AppID，请在设置页补充 bot_hash -> AppID 映射后重试',
            }
        else:
            cand_info = self.fetch_avatar(official_avatar_url(appid, openid, size=40), probe_appid=appid)

        matched = (
            target_info['ok']
            and not target_info['is_fallback']
            and cand_info['ok']
            and not cand_info['is_fallback']
            and target_info['md5'] == cand_info['md5']
        )
        if matched:
            verdict = 'match'
            message = '头像 MD5 完全一致'
        elif not target_info['ok']:
            verdict = 'target_error'
            message = f'目标头像拉取失败：{target_info["error"]}'
        elif target_info['is_fallback']:
            verdict = 'fallback'
            message = '目标头像为默认占位图，无法判定一致'
        elif not cand_info['ok']:
            verdict = cand_info['status']
            message = cand_info['error']
        elif cand_info['is_fallback']:
            verdict = 'fallback'
            message = '候选旧号返回默认占位头像（可能已封禁或无头像），不可判定一致'
        else:
            verdict = 'mismatch'
            message = '头像 MD5 不一致'

        return {
            'pc_hash': pc_hash,
            'openid': openid,
            'appid': appid,
            'bot_hash': bot_hash,
            'matched': matched,
            'verdict': verdict,
            'message': message,
            'target': target_info,
            'candidate': cand_info,
        }

    def verify_batch(self, target: dict, candidates: list, *, max_items=10):
        """串行批量核对最多 max_items 个候选，避免并发突刺触发图床风控。"""
        if not isinstance(candidates, list) or not candidates:
            raise ValueError('候选项列表不能为空')
        limited = candidates[:max(1, min(int(max_items), 10))]
        target_info = self.resolve_target(target)
        results = []
        for idx, cand in enumerate(limited):
            if not isinstance(cand, dict):
                continue
            results.append(self.verify_one(target, cand, preloaded_target=target_info))
            if idx + 1 < len(limited) and self._batch_delay > 0:
                time.sleep(self._batch_delay)
        return {
            'target': target_info,
            'checked': len(results),
            'matched_count': sum(1 for item in results if item['matched']),
            'results': results,
        }
