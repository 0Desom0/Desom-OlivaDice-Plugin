"""多地址 .trpglog 上传与多跳转链接渲染模块（默认预置青果官方与 Freecell Log Studio）。"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
from typing import Any

try:
    import requests as _requests
except Exception:
    _requests = None


def _get_system_proxies(use_proxy: bool) -> dict[str, str] | None:
    if not use_proxy:
        return {'http': '', 'https': ''}
    core_mod = sys.modules.get('OlivaDiceCore')
    web_tool = getattr(core_mod, 'webTool', None) if core_mod is not None else None
    getter = getattr(web_tool, 'get_system_proxy', None)
    if callable(getter):
        try:
            return getter()
        except Exception:
            return None
    return None


def extract_json_path(data: Any, path_expr: str) -> str:
    """按点分路径从自定义上传端返回的 JSON 提取动态 URL（例如 data.url）。"""
    expr = (path_expr or '').strip()
    if not expr or not isinstance(data, (dict, list)):
        return ''
    curr: Any = data
    for part in expr.split('.'):
        part = part.strip()
        if not part:
            continue
        if isinstance(curr, dict) and part in curr:
            curr = curr[part]
        elif isinstance(curr, list) and part.isdigit() and int(part) < len(curr):
            curr = curr[int(part)]
        else:
            return ''
    return curr.strip() if isinstance(curr, str) else ''


def render_viewer_links(
    target: dict[str, Any],
    *,
    upload_name: str,
    log_uuid: str,
    log_name: str,
    response_url: str = '',
    global_links: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """根据占位符拼装当前目标的全部跳转链接与全局跳转链接。"""
    encoded_name = urllib.parse.quote(upload_name, safe='')
    encoded_resp_url = urllib.parse.quote(response_url, safe='') if response_url else ''
    values = {
        'encoded_name': encoded_name,
        'raw_name': upload_name,
        'uuid': log_uuid,
        'log_name': log_name,
        'encoded_log_name': urllib.parse.quote(log_name, safe=''),
        'response_url': response_url,
        'encoded_response_url': encoded_resp_url,
    }

    combined = list(target.get('viewer_links') or []) + list(global_links or [])
    rendered: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for item in combined:
        if not isinstance(item, dict):
            continue
        tpl = str(item.get('template') or '').strip()
        label = str(item.get('label') or '打开链接').strip() or '打开链接'
        if not tpl:
            continue
        if ('{response_url}' in tpl or '{encoded_response_url}' in tpl) and not response_url:
            continue
        url = tpl
        for k, v in values.items():
            url = url.replace('{' + k + '}', v)
        if not (url.startswith('http://') or url.startswith('https://')):
            continue
        if url in seen_urls:
            continue
        seen_urls.add(url)
        rendered.append({'label': label, 'url': url})

    return rendered


def _default_http_request(
    method: str,
    url: str,
    *,
    files: dict[str, Any],
    data: dict[str, str],
    headers: dict[str, str],
    timeout: float,
    proxies: dict[str, str] | None,
) -> tuple[int, str]:
    if _requests is None:
        raise RuntimeError('当前 Python 环境缺少 requests 库，无法发起 HTTP 上传')
    resp = _requests.request(
        method,
        url,
        files=files,
        data=data,
        headers=headers or None,
        proxies=proxies,
        timeout=timeout,
        allow_redirects=False,
    )
    return int(resp.status_code), resp.text


def upload_to_single_target(
    trpglog_bytes: bytes,
    *,
    upload_name: str,
    log_uuid: str,
    log_name: str,
    target: dict[str, Any],
    global_links: list[dict[str, str]] | None = None,
    http_request=None,
) -> dict[str, Any]:
    """向单个上传目标推送 .trpglog（带指数退避重试与错误隔离）。"""
    requester = http_request or _default_http_request
    method = str(target.get('method') or 'POST').upper()
    url = str(target.get('upload_url') or '').strip()
    file_field = str(target.get('file_field') or 'file').strip() or 'file'
    name_field = str(target.get('name_field') or '').strip()
    extra_fields = dict(target.get('extra_fields') or {})
    headers = dict(target.get('headers') or {})
    timeout = float(target.get('timeout_sec') or 60)
    retries = max(1, int(target.get('retry_count') or 3))
    proxies = _get_system_proxies(bool(target.get('use_system_proxy', True)))

    form_data = dict(extra_fields)
    if name_field:
        form_data[name_field] = upload_name

    t0 = time.monotonic()
    last_error = ''
    status_code: int | None = None
    body_text = ''

    for attempt in range(retries):
        try:
            files_payload = {file_field: (f'{upload_name}.trpglog', trpglog_bytes, 'text/plain; charset=utf-8')}
            status_code, body_text = requester(
                method,
                url,
                files=files_payload,
                data=form_data,
                headers=headers,
                timeout=timeout,
                proxies=proxies,
            )
            if 200 <= status_code < 300:
                response_url = ''
                url_path = str(target.get('response_url_path') or '').strip()
                if url_path and body_text:
                    try:
                        parsed_json = json.loads(body_text)
                        response_url = extract_json_path(parsed_json, url_path)
                    except ValueError:
                        response_url = ''
                links = render_viewer_links(
                    target,
                    upload_name=upload_name,
                    log_uuid=log_uuid,
                    log_name=log_name,
                    response_url=response_url,
                    global_links=global_links,
                )
                return {
                    'target_id': target.get('id', ''),
                    'target_name': target.get('name', url),
                    'upload_url': url,
                    'ok': True,
                    'status_code': status_code,
                    'attempts': attempt + 1,
                    'elapsed_ms': int((time.monotonic() - t0) * 1000),
                    'response_url': response_url,
                    'viewer_links': links,
                    'error': '',
                }
            last_error = f'HTTP {status_code}: {body_text[:200].strip()}'
        except Exception as exc:
            last_error = str(exc)

        if attempt < retries - 1:
            time.sleep(min(4.0, float(2**attempt)))

    return {
        'target_id': target.get('id', ''),
        'target_name': target.get('name', url),
        'upload_url': url,
        'ok': False,
        'status_code': status_code,
        'attempts': retries,
        'elapsed_ms': int((time.monotonic() - t0) * 1000),
        'response_url': '',
        'viewer_links': [],
        'error': last_error or '上传失败',
    }


def upload_to_targets(
    trpglog_bytes: bytes,
    *,
    upload_name: str,
    log_uuid: str,
    log_name: str,
    targets: list[dict[str, Any]],
    global_links: list[dict[str, str]] | None = None,
    http_request=None,
) -> dict[str, Any]:
    """顺序向多个目标上传，单站失败不影响其余站点继续执行。"""
    if not targets:
        raise ValueError('请至少选择一个已启用的上传目标')

    results: list[dict[str, Any]] = []
    for tgt in targets:
        res = upload_to_single_target(
            trpglog_bytes,
            upload_name=upload_name,
            log_uuid=log_uuid,
            log_name=log_name,
            target=tgt,
            global_links=global_links,
            http_request=http_request,
        )
        results.append(res)

    success_count = sum(1 for r in results if r['ok'])
    return {
        'upload_name': upload_name,
        'log_uuid': log_uuid,
        'log_name': log_name,
        'success_count': success_count,
        'fail_count': len(results) - success_count,
        'results': results,
    }
