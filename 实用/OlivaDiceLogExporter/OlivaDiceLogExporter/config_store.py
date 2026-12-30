"""持久化配置存储：管理导出预设、多上传目标、多跳转链接、外部归档目录与上传历史。"""

from __future__ import annotations

import copy
import json
import os
import secrets
import shutil
import threading
from pathlib import Path
from typing import Any

NAMESPACE = 'OlivaDiceLogExporter'
DEFAULT_DATA_DIR = Path('./plugin/data') / NAMESPACE
MAX_UPLOAD_HISTORY = 100

DEFAULT_PALETTE = [
    '#0284C7',  # 晴空蓝
    '#D63384',  # 莓果粉
    '#D97706',  # 琥珀橙
    '#16A34A',  # 翡翠绿
    '#7C3AED',  # 鸢尾紫
    '#0D9488',  # 青瓷绿
    '#DC2626',  # 绯红
    '#4F46E5',  # 靛蓝
    '#CA8A04',  # 姜黄
    '#0891B2',  # 湖青
    '#C026D3',  # 兰紫
    '#EA580C',  # 柿橙
    '#059669',  # 松绿
    '#2563EB',  # 宝蓝
]


def default_upload_targets() -> list[dict[str, Any]]:
    """构造默认青果官方上传目标，同时预置青果染色器与 Freecell Log Studio 双跳转链接。"""
    return [
        {
            'id': 'olivadice_official',
            'name': '青果官方日志站（默认）',
            'enabled': True,
            'upload_url': 'http://api.dice.center/dicelogger/',
            'method': 'POST',
            'file_field': 'file',
            'name_field': 'name',
            'extra_fields': {},
            'headers': {},
            'response_url_path': '',
            'timeout_sec': 60,
            'retry_count': 3,
            'use_system_proxy': True,
            'viewer_links': [
                {
                    'label': '青果在线日志渲染器',
                    'template': 'https://logrender.dice.center/#2-{encoded_name}',
                },
                {
                    'label': 'Freecell Log Studio',
                    'template': 'https://freecellraid.github.io/Freecell-log-studio/#source=oliva&id={encoded_name}',
                },
            ],
        }
    ]


def default_export_options() -> dict[str, Any]:
    return {
        'format': 'md',
        'md_color_mode': 'inline',
        'md_frontmatter': True,
        'md_header_summary': True,
        'md_section_by_date': True,
        'md_section_by_gap_minutes': 180,
        'md_hard_breaks': True,
        'md_escape_syntax': True,
        'md_dice_style': 'blockquote',
        'md_include_stats': True,
        'time_format': 2,
        'show_id': False,
        'virtual_id_mode': 'hide',
        'merge_same_user': True,
        'strip_rp_prefix': True,
        'skip_deleted': True,
        'include_private_reply': True,
        'hide_log_control': False,
        'ooc_mode': 'keep',
        'reorder_reply_pair': True,
        'cq_mode': 'smart',
        'txt_style': 'qq',
        'custom_template': '{sender.name}({sender.id}) {formatted_time}\\n{message}\\n',
        'add_output_suffix': False,
        'link_same_account_name': False,
        'palette': list(DEFAULT_PALETTE),
    }


def default_config() -> dict[str, Any]:
    return {
        'schema_version': 1,
        'theme': 'auto',
        'extra_sources': [],
        'export_defaults': default_export_options(),
        'upload_targets': default_upload_targets(),
        'global_viewer_links': [],
        'upload_history': [],
    }


def _clean_str(value: Any, default: str = '', max_len: int = 2048) -> str:
    if not isinstance(value, str):
        return default
    return value.strip()[:max_len]


def _clean_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _clean_str_dict(value: Any, max_items: int = 32) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, str] = {}
    for k, v in value.items():
        if len(result) >= max_items:
            break
        ks = _clean_str(str(k), max_len=128)
        if not ks:
            continue
        result[ks] = _clean_str(str(v), max_len=2048)
    return result


def normalize_viewer_links(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    links: list[dict[str, str]] = []
    for item in raw[:30]:
        if not isinstance(item, dict):
            continue
        template = _clean_str(item.get('template'), max_len=2048)
        if not template:
            continue
        label = _clean_str(item.get('label'), default='跳转查看', max_len=120) or '跳转查看'
        links.append({'label': label, 'template': template})
    return links


def normalize_upload_target(raw: Any, fallback_index: int = 0) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    upload_url = _clean_str(raw.get('upload_url'), max_len=2048)
    if not upload_url or not (upload_url.startswith('http://') or upload_url.startswith('https://')):
        return None
    target_id = _clean_str(raw.get('id'), max_len=80) or f'target_{fallback_index}_{secrets.token_hex(4)}'
    name = _clean_str(raw.get('name'), default=f'上传目标 {fallback_index + 1}', max_len=120)
    method = _clean_str(raw.get('method'), default='POST', max_len=16).upper()
    if method not in ('POST', 'PUT'):
        method = 'POST'
    return {
        'id': target_id,
        'name': name or f'上传目标 {fallback_index + 1}',
        'enabled': bool(raw.get('enabled', True)),
        'upload_url': upload_url,
        'method': method,
        'file_field': _clean_str(raw.get('file_field'), default='file', max_len=80) or 'file',
        'name_field': _clean_str(raw.get('name_field'), default='name', max_len=80),
        'extra_fields': _clean_str_dict(raw.get('extra_fields')),
        'headers': _clean_str_dict(raw.get('headers')),
        'response_url_path': _clean_str(raw.get('response_url_path'), default='', max_len=200),
        'timeout_sec': _clean_int(raw.get('timeout_sec'), 60, 3, 600),
        'retry_count': _clean_int(raw.get('retry_count'), 3, 1, 10),
        'use_system_proxy': bool(raw.get('use_system_proxy', True)),
        'viewer_links': normalize_viewer_links(raw.get('viewer_links')),
    }


def normalize_export_options(raw: Any) -> dict[str, Any]:
    base = default_export_options()
    if not isinstance(raw, dict):
        return base
    fmt = _clean_str(raw.get('format'), default=base['format'], max_len=20).lower()
    if fmt in ('md', 'txt', 'trpglog', 'custom'):
        base['format'] = fmt
    color_mode = _clean_str(raw.get('md_color_mode'), default=base['md_color_mode'], max_len=20).lower()
    if color_mode in ('inline', 'style_block', 'plain'):
        base['md_color_mode'] = color_mode
    dice_style = _clean_str(raw.get('md_dice_style'), default=base['md_dice_style'], max_len=20).lower()
    if dice_style in ('blockquote', 'callout', 'plain'):
        base['md_dice_style'] = dice_style
    vid_mode = _clean_str(raw.get('virtual_id_mode'), default=base['virtual_id_mode'], max_len=20).lower()
    if vid_mode in ('virtual', 'source', 'hide'):
        base['virtual_id_mode'] = vid_mode
    ooc_mode = _clean_str(raw.get('ooc_mode'), default=base['ooc_mode'], max_len=20).lower()
    if ooc_mode in ('keep', 'dim', 'hide'):
        base['ooc_mode'] = ooc_mode
    cq_mode = _clean_str(raw.get('cq_mode'), default=base['cq_mode'], max_len=20).lower()
    if cq_mode in ('smart', 'placeholder', 'raw', 'strip'):
        base['cq_mode'] = cq_mode
    txt_style = _clean_str(raw.get('txt_style'), default=base['txt_style'], max_len=20).lower()
    if txt_style in ('qq', 'log'):
        base['txt_style'] = txt_style

    base['time_format'] = _clean_int(raw.get('time_format'), base['time_format'], 0, 2)
    base['md_section_by_gap_minutes'] = _clean_int(
        raw.get('md_section_by_gap_minutes'), base['md_section_by_gap_minutes'], 0, 10080
    )

    for bool_key in (
        'md_frontmatter',
        'md_header_summary',
        'md_section_by_date',
        'md_hard_breaks',
        'md_escape_syntax',
        'md_include_stats',
        'show_id',
        'merge_same_user',
        'strip_rp_prefix',
        'skip_deleted',
        'include_private_reply',
        'hide_log_control',
        'reorder_reply_pair',
        'add_output_suffix',
        'link_same_account_name',
    ):
        if bool_key in raw:
            base[bool_key] = bool(raw[bool_key])

    if isinstance(raw.get('custom_template'), str) and raw['custom_template'].strip():
        base['custom_template'] = raw['custom_template'][:1000]

    palette = raw.get('palette')
    if isinstance(palette, list):
        cleaned = [c.strip() for c in palette if isinstance(c, str) and c.strip()][:32]
        if cleaned:
            base['palette'] = cleaned

    return base


def normalize_extra_sources(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    sources: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw[:32]):
        if not isinstance(item, dict):
            continue
        path_str = _clean_str(item.get('path'), max_len=1024)
        if not path_str:
            continue
        sid = _clean_str(item.get('id'), max_len=80) or f'ext_{idx + 1}'
        if sid == 'live' or sid in seen_ids:
            sid = f'ext_{idx + 1}_{secrets.token_hex(3)}'
        seen_ids.add(sid)
        name = _clean_str(item.get('name'), default=Path(path_str).name or sid, max_len=100)
        sources.append({'id': sid, 'name': name or sid, 'path': path_str})
    return sources


def normalize_config(raw: Any) -> dict[str, Any]:
    cfg = default_config()
    if not isinstance(raw, dict):
        return cfg

    theme = _clean_str(raw.get('theme'), default='auto', max_len=16).lower()
    if theme in ('auto', 'light', 'dark'):
        cfg['theme'] = theme

    cfg['extra_sources'] = normalize_extra_sources(raw.get('extra_sources'))
    cfg['export_defaults'] = normalize_export_options(raw.get('export_defaults'))

    if 'upload_targets' in raw and isinstance(raw['upload_targets'], list):
        targets: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for idx, item in enumerate(raw['upload_targets'][:30]):
            norm = normalize_upload_target(item, idx)
            if norm is None:
                continue
            if norm['id'] in seen_ids:
                norm['id'] = f"{norm['id']}_{secrets.token_hex(3)}"
            seen_ids.add(norm['id'])
            targets.append(norm)
        cfg['upload_targets'] = targets

    cfg['global_viewer_links'] = normalize_viewer_links(raw.get('global_viewer_links'))

    history = raw.get('upload_history')
    if isinstance(history, list):
        cfg['upload_history'] = [h for h in history if isinstance(h, dict)][:MAX_UPLOAD_HISTORY]

    return cfg


class ConfigStore:
    """线程安全的 JSON 配置存取器，支持原子写盘与 .bak 故障回退。"""

    def __init__(self, data_dir: Path | str | None = None):
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
        self.config_path = self.data_dir / 'config.json'
        self.backup_path = self.data_dir / 'config.json.bak'
        self._lock = threading.RLock()
        self._config: dict[str, Any] | None = None

    def load(self) -> dict[str, Any]:
        with self._lock:
            if self._config is not None:
                return copy.deepcopy(self._config)
            loaded = self._read_disk()
            self._config = normalize_config(loaded)
            return copy.deepcopy(self._config)

    def _read_disk(self) -> dict[str, Any] | None:
        for candidate in (self.config_path, self.backup_path):
            if not candidate.is_file():
                continue
            try:
                text = candidate.read_text(encoding='utf-8')
                data = json.loads(text)
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                continue
        return None

    def save(self, new_config: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            normalized = normalize_config(new_config)
            self._write_atomic(normalized)
            self._config = normalized
            return copy.deepcopy(normalized)

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            current = self.load()
            for key in ('theme', 'extra_sources', 'export_defaults', 'upload_targets', 'global_viewer_links'):
                if key in patch:
                    current[key] = patch[key]
            return self.save(current)

    def reset_upload_defaults(self) -> dict[str, Any]:
        with self._lock:
            current = self.load()
            current['upload_targets'] = default_upload_targets()
            return self.save(current)

    def append_upload_history(self, record: dict[str, Any]) -> list[dict[str, Any]]:
        with self._lock:
            current = self.load()
            history = current.get('upload_history', [])
            history.insert(0, copy.deepcopy(record))
            current['upload_history'] = history[:MAX_UPLOAD_HISTORY]
            saved = self.save(current)
            return saved['upload_history']

    def clear_upload_history(self) -> None:
        with self._lock:
            current = self.load()
            current['upload_history'] = []
            self.save(current)

    def _write_atomic(self, data: dict[str, Any]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.data_dir / f'.config.{os.getpid()}.{secrets.token_hex(4)}.tmp'
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        try:
            with open(tmp_path, 'w', encoding='utf-8') as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            if self.config_path.is_file():
                try:
                    shutil.copy2(self.config_path, self.backup_path)
                except OSError:
                    pass
            os.replace(tmp_path, self.config_path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
