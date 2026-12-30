"""多格式日志导出引擎：优化 Markdown、纯文本/自定义模板、防竞态原子 .trpglog 生成与批量 ZIP 打包。"""

from __future__ import annotations

import hashlib
import io
import os
import re
import secrets
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

from . import config_store, doc_converter, log_parser

LEADING_RP_SYMBOL_RE = re.compile(r'^[#*＃＊]+')
MD_LINE_PREFIX_RE = re.compile(r'^(\s*)(#{1,6}\s+|[-*+]\s+|>\s+|\d+\.\s+|(?:[-*_]\s*){3,}$)')
MD_PAIRED_TILDE_RE = re.compile(r'~([^~\n]+)~')
MD_PAIRED_STAR_RE = re.compile(r'\*([^*\n]+)\*')
MD_PAIRED_UNDER_RE = re.compile(r'(?<!\w)_([^_\n]+)_(?!\w)')
MD_ANGLE_TAG_RE = re.compile(r'<([a-zA-Z/!?][^>\n]*)>')
TEMPLATE_VAR_RE = re.compile(r'\{([a-zA-Z0-9_.]+)\}')

# 过亮或过暗导致在浅色/深色模式下隐身的颜色集合
UNSAFE_LIGHT_DARK_COLORS = frozenset({
    'white',
    '#fff',
    '#ffffff',
    'black',
    '#000',
    '#000000',
    'silver',
    '#c0c0c0',
    'transparent',
})

_TRPGLOG_WRITE_LOCKS: dict[str, threading.RLock] = {}
_TRPGLOG_LOCK_GUARD = threading.Lock()


def _get_trpglog_write_lock(path: Path):
    """优先与 OlivaDiceLogger 3.0.55+ 共享每文件可重入 IO 锁，旧版则回落本插件局部 RLock。"""
    mod = sys.modules.get('OlivaDiceLogger')
    logger_mod = getattr(mod, 'logger', None) if mod is not None else None
    getter = getattr(logger_mod, 'get_logger_io_lock', None)
    if callable(getter):
        try:
            return getter(str(path))
        except Exception:
            pass
    key = os.path.normcase(os.path.abspath(str(path)))
    with _TRPGLOG_LOCK_GUARD:
        lock = _TRPGLOG_WRITE_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _TRPGLOG_WRITE_LOCKS[key] = lock
        return lock


def sanitize_filename(name: str, fallback: str = 'export') -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', '_', (name or '').strip()).strip(' .')
    return cleaned[:160] or fallback


def _safe_escape_template_controls(template: str) -> str:
    """安全展开常见控制转义（\\n / \\t / \\r），绝不使用 unicode_escape 破坏 UTF-8 中文。"""
    out: list[str] = []
    i = 0
    n = len(template)
    while i < n:
        ch = template[i]
        if ch == '\\' and i + 1 < n:
            nxt = template[i + 1]
            if nxt == 'n':
                out.append('\n')
                i += 2
                continue
            if nxt == 't':
                out.append('\t')
                i += 2
                continue
            if nxt == 'r':
                out.append('\r')
                i += 2
                continue
            if nxt == '\\':
                out.append('\\')
                i += 2
                continue
        out.append(ch)
        i += 1
    return ''.join(out)


def _strip_leading_rp_prefix(text: str) -> str:
    lines = text.splitlines()
    return '\n'.join(LEADING_RP_SYMBOL_RE.sub('', line) for line in lines)


def escape_markdown_line(line: str) -> str:
    """精准转义易误触发 Markdown 结构的字符，保留中文引号与普通文本自然可读。"""
    if not line:
        return line
    # 保护行内合法图片语法 ![alt](url) 不被破坏
    placeholders: list[str] = []

    def _stash_img(m: re.Match[str]) -> str:
        idx = len(placeholders)
        placeholders.append(m.group(0))
        return f'\x00IMG{idx}\x00'

    protected = re.sub(r'!\[[^\]]*\]\(https?://[^)\s]+\)', _stash_img, line)

    # 行首列表、标题、引用、分割线
    m = MD_LINE_PREFIX_RE.match(protected)
    if m:
        indent, token = m.group(1), m.group(2)
        if re.match(r'^\d+\.\s+$', token):
            num_part, rest = token.split('.', 1)
            protected = f'{indent}{num_part}\\.{rest}{protected[m.end():]}'
        else:
            protected = f'{indent}\\{token}{protected[m.end():]}'

    # 避免 ~娇喘~ 变下标/删除线、*动作* 或 _英文_ 变斜体、尖括号变 HTML 标签
    protected = MD_ANGLE_TAG_RE.sub(lambda m: f'&lt;{m.group(1)}&gt;', protected)
    protected = MD_PAIRED_TILDE_RE.sub(lambda m: f'\\~{m.group(1)}\\~', protected)
    protected = MD_PAIRED_STAR_RE.sub(lambda m: f'\\*{m.group(1)}\\*', protected)
    protected = MD_PAIRED_UNDER_RE.sub(lambda m: f'\\_{m.group(1)}\\_', protected)

    for idx, original in enumerate(placeholders):
        protected = protected.replace(f'\x00IMG{idx}\x00', original)
    return protected


def _escape_html_text(text: str) -> str:
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _pick_safe_color(speaker_key: str, raw_color: str, palette: list[str], assigned: dict[str, str]) -> str:
    if speaker_key in assigned:
        return assigned[speaker_key]
    candidate = (raw_color or '').strip()
    if candidate and candidate.lower().replace(' ', '') not in UNSAFE_LIGHT_DARK_COLORS:
        if not doc_converter.is_hidden_color(candidate):
            assigned[speaker_key] = candidate
            return candidate
    pal = palette or config_store.DEFAULT_PALETTE
    digest = hashlib.sha256(speaker_key.encode('utf-8')).digest()
    chosen = pal[int.from_bytes(digest[:4], 'big') % len(pal)]
    assigned[speaker_key] = chosen
    return chosen


def _format_entry_time(entry: dict[str, Any], time_format: int) -> str:
    if time_format <= 0:
        return ''
    ts = entry.get('time')
    if ts is not None:
        fmt = '%H:%M:%S' if time_format == 1 else '%Y-%m-%d %H:%M:%S'
        return log_parser.format_timestamp(ts, fmt)
    raw_t = (entry.get('time_raw') or '').strip()
    if not raw_t:
        return ''
    if time_format == 1 and ' ' in raw_t:
        return raw_t.split()[-1]
    return raw_t


def _resolve_display_id(sender: dict[str, Any], virtual_id_mode: str) -> str:
    sid = str(sender.get('id') or '')
    is_virtual = bool(sender.get('is_virtual'))
    if not is_virtual:
        return sid
    if virtual_id_mode == 'hide':
        return ''
    if virtual_id_mode == 'source':
        return str(sender.get('source_id') or '')
    return sid


def _canonical_account_id(sid: str, source_id: str, is_virtual: bool) -> str:
    """提取发言人对应的真实账号 ID（合并转发虚拟角色优先回落到 source_id）。"""
    if is_virtual and source_id:
        return source_id
    if sid and not sid.endswith('VIRTUALID'):
        return sid
    return ''


def _expand_speaker_overrides(
    parsed_log: dict[str, Any],
    opts: dict[str, Any],
    overrides: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """启用同号改名联动时，将同一 QQ号/OpenID（含合并转发 source_id）下的改名自动同步到全部关联角色。"""
    if not overrides or not opts.get('link_same_account_name'):
        return overrides

    merged: dict[str, dict[str, Any]] = {
        str(k): dict(v) for k, v in overrides.items() if isinstance(v, dict)
    }
    account_names: dict[str, str] = {}

    speakers = parsed_log.get('speakers') or []
    # 优先采用非虚拟主发言人的显式改名
    for spk in speakers:
        if spk.get('is_virtual'):
            continue
        sid = str(spk.get('id') or '')
        spk_key = str(spk.get('key') or sid)
        ov = merged.get(spk_key) or (merged.get(sid) if sid else None) or {}
        name_val = str(ov.get('name') or '').strip()
        if sid and name_val:
            account_names[sid] = name_val

    # 若仅虚拟角色设置了改名，则反向回填给对应 source_id
    for spk in speakers:
        if not spk.get('is_virtual'):
            continue
        sid = str(spk.get('id') or '')
        source_id = str(spk.get('source_id') or '')
        spk_key = str(spk.get('key') or sid)
        ov = merged.get(spk_key) or (merged.get(sid) if sid else None) or {}
        name_val = str(ov.get('name') or '').strip()
        if source_id and name_val:
            account_names.setdefault(source_id, name_val)

    # 兼容队列批量导出：当前日志无主发言人但 overrides 里带了该账号 ID 的改名
    for k, ov in merged.items():
        name_val = str(ov.get('name') or '').strip()
        if name_val and not k.endswith('VIRTUALID') and not k.startswith('name:'):
            account_names.setdefault(k, name_val)

    if not account_names:
        return merged

    for spk in speakers:
        sid = str(spk.get('id') or '')
        source_id = str(spk.get('source_id') or '')
        is_virtual = bool(spk.get('is_virtual'))
        acct_id = _canonical_account_id(sid, source_id, is_virtual)
        if not acct_id or acct_id not in account_names:
            continue
        spk_key = str(spk.get('key') or sid)
        if not spk_key:
            continue
        cur = merged.setdefault(spk_key, {})
        if not str(cur.get('name') or '').strip():
            cur['name'] = account_names[acct_id]

    return merged


def _build_speaker_tables(
    parsed_log: dict[str, Any],
    opts: dict[str, Any],
    overrides: dict[str, dict[str, Any]],
) -> tuple[dict[str, str], dict[str, str], dict[str, str], set[str]]:
    """O(S) 预构建发言人昵称表、默认色表、最终安全色表与隐藏集合，避免 50w+ 条日志内层重复计算。"""
    name_map: dict[str, str] = {}
    speaker_default_colors: dict[str, str] = {}
    assigned_colors: dict[str, str] = {}
    hidden_keys: set[str] = set()
    palette = opts['palette']

    for spk in parsed_log.get('speakers') or []:
        sid = str(spk.get('id') or '')
        spk_key = str(spk.get('key') or sid)
        ov = overrides.get(spk_key) or (overrides.get(sid) if sid else None) or {}
        if ov.get('hidden'):
            if spk_key:
                hidden_keys.add(spk_key)
            if sid:
                hidden_keys.add(sid)
        final_name = str(ov.get('name') or spk.get('name') or '')
        if sid and final_name:
            name_map[sid] = final_name
        if spk_key and spk.get('color'):
            speaker_default_colors[spk_key] = str(spk['color'])
        if spk_key:
            raw_color = str(ov.get('color') or spk.get('color') or '')
            _pick_safe_color(spk_key, raw_color, palette, assigned_colors)

    for k, ov in overrides.items():
        if isinstance(ov, dict) and ov.get('hidden'):
            hidden_keys.add(str(k))

    return name_map, speaker_default_colors, assigned_colors, hidden_keys


def _materialize_entries(
    raw_entries: list[dict[str, Any]],
    opts: dict[str, Any],
    *,
    overrides: dict[str, dict[str, Any]],
    name_map: dict[str, str],
    speaker_default_colors: dict[str, str],
    assigned_colors: dict[str, str],
) -> list[dict[str, Any]]:
    """仅对需要的条目切片（如单页 100 条或全量下载）执行时间格式化、CQ 渲染与字段拼装。"""
    palette = opts['palette']
    is_md = opts['format'] == 'md'
    cq_mode = opts['cq_mode']
    strip_rp = opts['strip_rp_prefix']
    time_fmt = opts['time_format']
    vid_mode = opts['virtual_id_mode']
    ooc_mode = opts['ooc_mode']

    ts_cache_sec: int | None = None
    ts_cache_time_text = ''
    ts_cache_date_key = ''
    prepared: list[dict[str, Any]] = []

    for entry in raw_entries:
        ts = entry.get('time')
        if ts is not None:
            sec = int(ts)
            if sec == ts_cache_sec:
                time_text = ts_cache_time_text
                date_key = ts_cache_date_key
            else:
                time_text = _format_entry_time(entry, time_fmt)
                date_key = log_parser.format_timestamp(ts, '%Y-%m-%d')
                ts_cache_sec = sec
                ts_cache_time_text = time_text
                ts_cache_date_key = date_key
        else:
            time_text = _format_entry_time(entry, time_fmt)
            date_key = ''

        sender = entry.get('sender') or {}
        sid = str(sender.get('id') or '')
        sname = str(sender.get('name') or 'N/A')
        spk_key = sid or f'name:{sname}'
        ov = overrides.get(spk_key) or (overrides.get(sid) if sid else None) or {}

        display_name = str(ov.get('name') or sname)
        is_bot = bool(ov['is_bot']) if 'is_bot' in ov else bool(entry.get('is_bot'))
        color = assigned_colors.get(spk_key)
        if color is None:
            raw_color = str(ov.get('color') or entry.get('color') or speaker_default_colors.get(spk_key, ''))
            color = _pick_safe_color(spk_key, raw_color, palette, assigned_colors)

        msg_text = log_parser.render_cq_message(
            str(entry.get('message') or ''),
            mode=cq_mode,
            is_markdown=is_md,
            name_map=name_map,
        )
        if strip_rp:
            msg_text = _strip_leading_rp_prefix(msg_text)
        msg_text = msg_text.strip()
        if not msg_text:
            continue

        ooc = log_parser.is_ooc_message(msg_text) if ooc_mode != 'keep' else False
        if ooc and ooc_mode == 'hide':
            continue

        prepared.append(
            {
                'entry': entry,
                'time': ts,
                'time_text': time_text,
                'date_key': date_key,
                'speaker_key': spk_key,
                'speaker_id': sid,
                'display_id': _resolve_display_id(sender, vid_mode),
                'display_name': display_name,
                'color': color,
                'is_bot': is_bot,
                'is_ooc': ooc,
                'is_deleted': bool(entry.get('deleted')),
                'is_private_reply': entry.get('type') == 'reply_private',
                'is_log_control': log_parser.is_log_control_entry(entry),
                'message': msg_text,
            }
        )

    return prepared


def _filter_entries_fast(
    parsed_log: dict[str, Any],
    opts: dict[str, Any],
    *,
    time_slice: tuple[float | None, float | None] | None = None,
    overrides: dict[str, dict[str, Any]],
    name_map: dict[str, str],
    hidden_keys: set[str],
) -> list[dict[str, Any]]:
    """50w+ 条日志零字典分配快速过滤：仅保留原始 entry 引用，延迟格式化到单页渲染阶段。"""
    entries = parsed_log.get('entries') or []
    if opts['reorder_reply_pair']:
        entries = log_parser.reorder_reply_pairs(entries)

    slice_start, slice_end = time_slice if time_slice else (None, None)
    has_slice = slice_start is not None or slice_end is not None
    skip_deleted = opts['skip_deleted']
    inc_private = opts['include_private_reply']
    hide_control = opts['hide_log_control']
    cq_mode = opts['cq_mode']
    strip_rp = opts['strip_rp_prefix']
    hide_ooc = opts['ooc_mode'] == 'hide'
    has_hidden = bool(hidden_keys)
    is_md = opts['format'] == 'md'
    leading_check_chars = ' \t\r\n#*＃＊' if strip_rp else ' \t\r\n'
    check_cq_strip = cq_mode == 'strip'

    kept: list[dict[str, Any]] = []
    for entry in entries:
        if skip_deleted and entry.get('deleted'):
            continue
        if not inc_private and entry.get('type') == 'reply_private':
            continue
        if has_slice:
            ts = entry.get('time')
            if ts is not None:
                if slice_start is not None and ts < slice_start:
                    continue
                if slice_end is not None and ts > slice_end:
                    continue
        if has_hidden:
            sender = entry.get('sender') or {}
            sid = str(sender.get('id') or '')
            spk_key = sid or f"name:{sender.get('name') or 'N/A'}"
            if spk_key in hidden_keys or (sid and sid in hidden_keys):
                continue
        if hide_control and log_parser.is_log_control_entry(entry):
            continue

        raw_msg = entry.get('message')
        if not raw_msg:
            continue
        if not isinstance(raw_msg, str):
            raw_msg = str(raw_msg)
            if not raw_msg:
                continue

        if check_cq_strip or hide_ooc:
            msg_text = log_parser.render_cq_message(raw_msg, mode=cq_mode, is_markdown=is_md, name_map=name_map)
            if strip_rp:
                msg_text = _strip_leading_rp_prefix(msg_text)
            msg_text = msg_text.strip()
            if not msg_text:
                continue
            if hide_ooc and log_parser.is_ooc_message(msg_text):
                continue
        elif raw_msg[0] in leading_check_chars:
            # 绝大多数正常发言首字符非空白/RP 符号，直接零开销放行；仅首字符命中时确认剥离后非空
            candidate = _strip_leading_rp_prefix(raw_msg) if strip_rp else raw_msg
            if not candidate.strip():
                continue

        kept.append(entry)

    return kept


def _prepare_entries(
    parsed_log: dict[str, Any],
    options: dict[str, Any],
    *,
    time_slice: tuple[float | None, float | None] | None = None,
    speaker_overrides: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str]]:
    """按过滤条件、时间切片、纠序与角色微调预处理待导出条目（供全量导出复用）。"""
    opts = config_store.normalize_export_options(options)
    overrides = _expand_speaker_overrides(parsed_log, opts, speaker_overrides or {})
    name_map, speaker_default_colors, assigned_colors, hidden_keys = _build_speaker_tables(
        parsed_log, opts, overrides
    )
    kept = _filter_entries_fast(
        parsed_log,
        opts,
        time_slice=time_slice,
        overrides=overrides,
        name_map=name_map,
        hidden_keys=hidden_keys,
    )
    prepared = _materialize_entries(
        kept,
        opts,
        overrides=overrides,
        name_map=name_map,
        speaker_default_colors=speaker_default_colors,
        assigned_colors=assigned_colors,
    )
    return prepared, assigned_colors, name_map


def _yaml_quote(value: str) -> str:
    escaped = value.replace('\\', '\\\\').replace('"', '\\"')
    return f'"{escaped}"'


def _speaker_css_class(speaker_key: str) -> str:
    digest = hashlib.sha1(speaker_key.encode('utf-8')).hexdigest()[:8]
    return f'od-spk-{digest}'


def _render_md_speaker_header(item: dict[str, Any], opts: dict[str, Any]) -> str:
    name_label = item['display_name']
    if opts['show_id'] and item['display_id']:
        name_label = f"{name_label} ({item['display_id']})"
    prefix = '🎲 ' if item['is_bot'] else ''
    if item['is_private_reply']:
        prefix = '🔒 ' + prefix

    color_mode = opts['md_color_mode']
    if color_mode == 'inline':
        name_html = f'<span style="color: {item["color"]};">{_escape_html_text(prefix + name_label)}</span>'
        header = f'**{name_html}**'
    elif color_mode == 'style_block':
        cls = _speaker_css_class(item['speaker_key'])
        name_html = f'<span class="{cls}">{_escape_html_text(prefix + name_label)}</span>'
        header = f'**{name_html}**'
    else:
        header = f'**{escape_markdown_line(prefix + name_label)}**'

    if item['time_text']:
        header = f'{header} `{item["time_text"]}`'
    if item['is_deleted']:
        header = f'{header} `已撤回`'
    return header


def _render_md_stats_table(stats: dict[str, Any]) -> list[str]:
    rows = stats.get('rows') or []
    if not rows:
        return []
    summary_line = (
        f'> 总检定：**{stats["total_checks"]}** 次 ｜ 成功：**{stats["total_success"]}**'
        f' ｜ 失败：**{stats["total_fail"]}** ｜ 综合成功率：**{stats["success_rate"]}%**'
    )
    lines = [
        '---',
        '',
        '## 检定统计',
        '',
        summary_line,
        '',
        '| 角色 / 人物卡 | 玩家 | 成功 | 失败 | 成功率 | 技能明细 |',
        '| :--- | :--- | ---: | ---: | ---: | :--- |',
    ]
    for r in rows:
        succ_parts = [f'{k}×{v}' for k, v in (r.get('success_skills') or {}).items()]
        fail_parts = [f'{k}×{v}' for k, v in (r.get('fail_skills') or {}).items()]
        detail_bits: list[str] = []
        if succ_parts:
            detail_bits.append('成: ' + ', '.join(succ_parts))
        if fail_parts:
            detail_bits.append('败: ' + ', '.join(fail_parts))
        detail = escape_markdown_line(' / '.join(detail_bits)).replace('|', '\\|') or '—'
        pc = escape_markdown_line(r['pc_name']).replace('|', '\\|')
        uname = escape_markdown_line(r['user_name']).replace('|', '\\|')
        lines.append(
            f'| {pc} | {uname} | {r["success_count"]} | {r["fail_count"]} | {r["success_rate"]}% | {detail} |'
        )
    return lines


def _render_markdown_items(
    parsed_log: dict[str, Any],
    opts: dict[str, Any],
    items: list[dict[str, Any]],
    *,
    total_filtered: int,
    seen_spks: dict[str, dict[str, str]],
    first_ts: float | None,
    last_ts: float | None,
    is_sliced: bool,
    include_header: bool = True,
    include_stats: bool = True,
    initial_prev_date: str = '',
    initial_prev_ts: float | None = None,
) -> str:
    """对给定切片 items 渲染 Markdown（供全量导出与 O(page_size) 分页预览复用）。"""
    title = parsed_log.get('log_name') or 'untitled'
    log_uuid = parsed_log.get('uuid') or ''
    if is_sliced and first_ts is not None and last_ts is not None and last_ts >= first_ts:
        duration_text = log_parser.format_duration(last_ts - first_ts)
    else:
        duration_text = log_parser.format_duration(parsed_log.get('duration_sec') or 0)
    start_str = log_parser.format_timestamp(first_ts)
    end_str = log_parser.format_timestamp(last_ts)

    out: list[str] = []

    if include_header:
        if opts['md_frontmatter']:
            out.append('---')
            out.append(f'title: {_yaml_quote(title)}')
            if log_uuid:
                out.append(f'uuid: {_yaml_quote(log_uuid)}')
            if duration_text and duration_text != '0s':
                out.append(f'duration: {_yaml_quote(duration_text)}')
            if start_str:
                out.append(f'start_time: {_yaml_quote(start_str)}')
            if end_str:
                out.append(f'end_time: {_yaml_quote(end_str)}')
            if parsed_log.get('group_ids'):
                grp_yaml = ', '.join(_yaml_quote(g) for g in parsed_log['group_ids'])
                out.append(f'groups: [{grp_yaml}]')
            if seen_spks:
                p_yaml = ', '.join(_yaml_quote(s['name']) for s in seen_spks.values())
                out.append(f'participants: [{p_yaml}]')
            out.append(f'message_count: {total_filtered}')
            out.append('---')
            out.append('')

        if opts['md_color_mode'] == 'style_block' and seen_spks:
            out.append('<style>')
            for s in seen_spks.values():
                out.append(f'.{_speaker_css_class(s["key"])} {{ color: {s["color"]}; }}')
            out.append('</style>')
            out.append('')

        if opts['md_header_summary']:
            out.append(f'# {escape_markdown_line(title)}')
            out.append('')
            meta_parts: list[str] = []
            if log_uuid:
                meta_parts.append(f'**UUID**：`{log_uuid}`')
            if duration_text and duration_text != '0s':
                meta_parts.append(f'**总时长**：{duration_text}')
            if start_str and end_str:
                meta_parts.append(f'**记录时段**：{start_str} ~ {end_str}')
            elif start_str:
                meta_parts.append(f'**记录时间**：{start_str}')
            meta_parts.append(f'**条目数**：{total_filtered}')
            out.append('> ' + ' ｜ '.join(meta_parts))
            if seen_spks:
                legend_parts: list[str] = []
                for s in seen_spks.values():
                    if opts['md_color_mode'] == 'inline':
                        legend_parts.append(
                            f'<span style="color: {s["color"]};">● {_escape_html_text(s["name"])}</span>'
                        )
                    elif opts['md_color_mode'] == 'style_block':
                        cls = _speaker_css_class(s['key'])
                        legend_parts.append(f'<span class="{cls}">● {_escape_html_text(s["name"])}</span>')
                    else:
                        legend_parts.append(escape_markdown_line(s['name']))
                out.append('> **出场角色**：' + '　'.join(legend_parts))
            out.append('')

    gap_sec = opts['md_section_by_gap_minutes'] * 60 if opts['md_section_by_gap_minutes'] > 0 else 0
    prev_date = initial_prev_date
    prev_ts: float | None = initial_prev_ts
    blocks: list[dict[str, Any]] = []

    for it in items:
        date_changed = bool(opts['md_section_by_date'] and it['date_key'] and it['date_key'] != prev_date)
        gap_break = bool(
            not date_changed
            and gap_sec > 0
            and prev_ts is not None
            and it['time'] is not None
            and (it['time'] - prev_ts) >= gap_sec
        )
        control_break = bool(it['is_log_control'] and blocks and not blocks[-1]['is_log_control'])

        can_merge = (
            opts['merge_same_user']
            and bool(blocks)
            and not date_changed
            and not gap_break
            and not control_break
            and blocks[-1]['speaker_key'] == it['speaker_key']
            and blocks[-1]['display_name'] == it['display_name']
            and blocks[-1]['is_bot'] == it['is_bot']
            and blocks[-1]['is_ooc'] == it['is_ooc']
            and blocks[-1]['is_deleted'] == it['is_deleted']
            and blocks[-1]['is_private_reply'] == it['is_private_reply']
        )

        if can_merge:
            blocks[-1]['items'].append(it)
        else:
            blocks.append(
                {
                    'date_heading': it['date_key'] if date_changed else '',
                    'divider': gap_break or control_break,
                    'speaker_key': it['speaker_key'],
                    'display_name': it['display_name'],
                    'is_bot': it['is_bot'],
                    'is_ooc': it['is_ooc'],
                    'is_deleted': it['is_deleted'],
                    'is_private_reply': it['is_private_reply'],
                    'is_log_control': it['is_log_control'],
                    'items': [it],
                }
            )
        if it['date_key']:
            prev_date = it['date_key']
        if it['time'] is not None:
            prev_ts = it['time']

    line_join = '  \n' if opts['md_hard_breaks'] else '\n\n'

    for blk in blocks:
        if blk['date_heading']:
            out.append(f'## {blk["date_heading"]}')
            out.append('')
        elif blk['divider']:
            out.append('---')
            out.append('')

        head_item = blk['items'][0]
        header = _render_md_speaker_header(head_item, opts)
        body_lines: list[str] = []
        for sub in blk['items']:
            for raw_ln in sub['message'].splitlines():
                txt = escape_markdown_line(raw_ln) if opts['md_escape_syntax'] else raw_ln
                if blk['is_deleted']:
                    txt = f'~~{txt}~~'
                elif blk['is_ooc'] and opts['ooc_mode'] == 'dim':
                    txt = f'*{txt}*'
                body_lines.append(txt)

        use_quote = (blk['is_bot'] and opts['md_dice_style'] in ('blockquote', 'callout')) or (
            blk['is_ooc'] and opts['ooc_mode'] == 'dim'
        )
        if blk['is_bot'] and opts['md_dice_style'] == 'callout':
            out.append(f'> [!note] {header}')
            for bl in body_lines:
                out.append(f'> {bl}  ' if opts['md_hard_breaks'] else f'> {bl}')
            out.append('')
        elif use_quote:
            out.append(f'> {header}  ' if opts['md_hard_breaks'] else f'> {header}')
            for idx_bl, bl in enumerate(body_lines):
                suffix = '  ' if (opts['md_hard_breaks'] and idx_bl < len(body_lines) - 1) else ''
                out.append(f'> {bl}{suffix}')
            out.append('')
        else:
            out.append(header)
            out.append('')
            out.append(line_join.join(body_lines))
            out.append('')

    if opts['md_include_stats'] and include_stats and isinstance(parsed_log.get('stats'), dict):
        stats_lines = _render_md_stats_table(parsed_log['stats'])
        if stats_lines:
            out.extend(stats_lines)
            out.append('')

    return re.sub(r'\n{3,}', '\n\n', '\n'.join(out)).strip() + '\n'


def render_markdown(
    parsed_log: dict[str, Any],
    options: dict[str, Any] | None = None,
    *,
    time_slice: tuple[float | None, float | None] | None = None,
    speaker_overrides: dict[str, dict[str, Any]] | None = None,
    max_entries: int | None = None,
) -> tuple[str, dict[str, Any]]:
    """渲染优化后的 Markdown 文本，返回 (markdown_text, render_meta)。"""
    opts = config_store.normalize_export_options(options)
    opts['format'] = 'md'
    items, assigned_colors, _ = _prepare_entries(
        parsed_log, opts, time_slice=time_slice, speaker_overrides=speaker_overrides
    )
    total_filtered = len(items)
    truncated = False
    if max_entries is not None and len(items) > max_entries:
        items = items[:max_entries]
        truncated = True

    first_ts = items[0]['time'] if items and items[0]['time'] is not None else parsed_log.get('first_time')
    last_ts = items[-1]['time'] if items and items[-1]['time'] is not None else parsed_log.get('last_time')
    is_sliced = bool(time_slice and (time_slice[0] is not None or time_slice[1] is not None))

    seen_spks: dict[str, dict[str, str]] = {}
    for it in items:
        if it['speaker_key'] not in seen_spks:
            seen_spks[it['speaker_key']] = {
                'key': it['speaker_key'],
                'name': it['display_name'],
                'color': it['color'],
            }

    text = _render_markdown_items(
        parsed_log,
        opts,
        items,
        total_filtered=total_filtered,
        seen_spks=seen_spks,
        first_ts=first_ts,
        last_ts=last_ts,
        is_sliced=is_sliced,
        include_header=True,
        include_stats=not truncated,
    )
    return text, {
        'exported_count': total_filtered,
        'preview_truncated': truncated,
        'speaker_colors': assigned_colors,
        'speaker_class_colors': {_speaker_css_class(k): v for k, v in assigned_colors.items()},
    }


def _lookup_dotted_field(mapping: dict[str, Any], key: str) -> str:
    if key in mapping:
        val = mapping[key]
        return '' if val is None else str(val)
    if '.' in key:
        curr: Any = mapping
        for part in key.split('.'):
            if isinstance(curr, dict) and part in curr:
                curr = curr[part]
            else:
                return ''
        return '' if curr is None else str(curr)
    return ''


def _render_txt_items(items: list[dict[str, Any]], opts: dict[str, Any]) -> str:
    is_custom = opts['format'] == 'custom'
    out: list[str] = []
    if is_custom:
        tpl = _safe_escape_template_controls(opts['custom_template'])
        for it in items:
            raw_entry = it['entry']
            sender = raw_entry.get('sender') or {}
            dect = raw_entry.get('dect') or {}
            formatted_t = it['time_text'] or log_parser.format_timestamp(it['time'])
            ctx: dict[str, Any] = {
                'time': '' if it['time'] is None else int(it['time']),
                'formatted_time': formatted_t,
                'type': raw_entry.get('type', 'recv'),
                'message_id': raw_entry.get('message_id', ''),
                'message_ref_idx': raw_entry.get('message_ref_idx', ''),
                'deleted': raw_entry.get('deleted', False),
                'message': it['message'],
                'name': it['display_name'],
                'id': it['display_id'] or it['speaker_id'],
                'user_id': dect.get('user_id') or '',
                'group_id': dect.get('group_id') or '',
                'host_id': dect.get('host_id') or '',
                'source_id': sender.get('source_id') or '',
                'id_type': sender.get('id_type') or '',
                'sender': {
                    'id': it['display_id'] or it['speaker_id'],
                    'name': it['display_name'],
                    'source_id': sender.get('source_id') or '',
                    'id_type': sender.get('id_type') or '',
                },
                'dect': {
                    'host_id': dect.get('host_id') or '',
                    'group_id': dect.get('group_id') or '',
                    'user_id': dect.get('user_id') or '',
                },
            }
            rendered = TEMPLATE_VAR_RE.sub(lambda m, row=ctx: _lookup_dotted_field(row, m.group(1)), tpl)
            out.append(rendered)
        text = '\n'.join(out)
        if text and not text.endswith('\n'):
            text += '\n'
        return text

    prev_key = ''
    prev_name = ''
    for idx, it in enumerate(items):
        same_user = (
            opts['merge_same_user']
            and idx > 0
            and it['speaker_key'] == prev_key
            and it['display_name'] == prev_name
        )
        name_part = (
            f"{it['display_name']}({it['display_id']})"
            if (opts['show_id'] and it['display_id'])
            else it['display_name']
        )
        if opts['txt_style'] == 'log':
            parts: list[str] = []
            if it['time_text']:
                parts.append(f'[{it["time_text"]}]')
            if not same_user:
                parts.append(f'<{name_part}>')
            parts.append(it['message'])
            out.append(' '.join(parts))
        else:
            if not same_user:
                if idx > 0:
                    out.append('')
                head_parts = [name_part]
                if it['time_text']:
                    head_parts.append(it['time_text'])
                out.append(' '.join(head_parts))
            out.append(it['message'])
        prev_key = it['speaker_key']
        prev_name = it['display_name']
    return ('\n'.join(out).strip() + '\n') if out else ''


def render_txt(
    parsed_log: dict[str, Any],
    options: dict[str, Any] | None = None,
    *,
    time_slice: tuple[float | None, float | None] | None = None,
    speaker_overrides: dict[str, dict[str, Any]] | None = None,
    max_entries: int | None = None,
) -> tuple[str, dict[str, Any]]:
    """渲染纯文本 TXT（QQ 格式 / Log 格式）或自定义字段模板，修复旧版串号与中文转义乱码。"""
    opts = config_store.normalize_export_options(options)
    items, assigned_colors, _ = _prepare_entries(
        parsed_log, opts, time_slice=time_slice, speaker_overrides=speaker_overrides
    )
    total_filtered = len(items)
    truncated = False
    if max_entries is not None and len(items) > max_entries:
        items = items[:max_entries]
        truncated = True

    text = _render_txt_items(items, opts)
    return text, {
        'exported_count': total_filtered,
        'preview_truncated': truncated,
        'speaker_colors': assigned_colors,
    }


def render_trpglog(
    parsed_log: dict[str, Any],
    *,
    time_slice: tuple[float | None, float | None] | None = None,
    max_entries: int | None = None,
) -> tuple[str, dict[str, Any]]:
    """按 OlivaDiceLogger.logger.releaseLogFile 标准生成 .trpglog 文本（跳过已撤回与总时长行）。"""
    slice_start, slice_end = time_slice if time_slice else (None, None)
    chunks: list[str] = []
    exported = 0
    truncated = False

    for entry in parsed_log.get('entries') or []:
        if entry.get('deleted'):
            continue
        ts = entry.get('time')
        if slice_start is not None and ts is not None and ts < slice_start:
            continue
        if slice_end is not None and ts is not None and ts > slice_end:
            continue
        exported += 1
        if max_entries is not None and exported > max_entries:
            truncated = True
            continue
        sender = entry.get('sender') or {}
        sname = str(sender.get('name', 'N/A'))
        sid = str(sender.get('id', -1))
        t_str = (
            log_parser.format_timestamp(ts, '%Y-%m-%d %H:%M:%S')
            if ts is not None
            else (entry.get('time_raw') or '')
        )
        msg = str(entry.get('message', ''))
        chunks.append(f'{sname}({sid}) {t_str}\n{msg}\n')

    return ''.join(chunks), {
        'exported_count': exported,
        'preview_truncated': truncated,
        'speaker_colors': {},
    }


def is_logger_ending_locked(log_uuid: str) -> bool:
    """检查同进程内 OlivaDiceLogger 是否正在对该 UUID 执行 .log end（logEndingLock == True）。"""
    if not log_uuid:
        return False
    core_mod = sys.modules.get('OlivaDiceCore')
    user_cfg = getattr(core_mod, 'userConfig', None) if core_mod is not None else None
    data = getattr(user_cfg, 'dictUserConfigData', None)
    if not isinstance(data, dict):
        return False
    try:
        for bot_map in list(data.values()):
            if not isinstance(bot_map, dict):
                continue
            for cfg in list(bot_map.values()):
                if not isinstance(cfg, dict) or cfg.get('userType') != 'group':
                    continue
                note = cfg.get('configNote')
                if not isinstance(note, dict) or not note.get('logEndingLock'):
                    continue
                name_dict = note.get('logNameDict')
                if isinstance(name_dict, dict) and log_uuid in name_dict.values():
                    return True
    except Exception:
        return False
    return False


def generate_and_write_trpglog_safe(
    source_olivadicelog_path: Path,
    *,
    log_uuid: str = '',
    max_stale_rounds: int = 2,
    replace_retries: int = 5,
) -> dict[str, Any]:
    """生成标准 .trpglog 并直接原子落盘覆盖，具备四层防 OlivaDiceLogger 同文件竞态机制。"""
    trpg_path = source_olivadicelog_path.with_suffix('.trpglog')
    uid = log_uuid or log_parser.parse_log_filename(source_olivadicelog_path.name)[0]

    def _snapshot_and_render() -> tuple[bytes, dict[str, Any], tuple[int, int], int | None]:
        src_st = source_olivadicelog_path.stat()
        dst_mtime = trpg_path.stat().st_mtime_ns if trpg_path.is_file() else None
        raw = log_parser.safe_read_olivadicelog_bytes(source_olivadicelog_path)
        parsed = log_parser.parse_olivadicelog_text(
            raw.decode('utf-8', errors='replace'),
            filename=source_olivadicelog_path.name,
            uuid_hint=uid,
            source_path=str(source_olivadicelog_path),
        )
        trpg_text, meta = render_trpglog(parsed)
        return trpg_text.encode('utf-8'), meta, (src_st.st_mtime_ns, src_st.st_size), dst_mtime

    # 1. 若 Logger 正在执行 .log end，优先礼让不覆盖本地 .trpglog，仅返回内存快照供下载/上传
    if is_logger_ending_locked(uid):
        content_bytes, meta, _, _ = _snapshot_and_render()
        return {
            'bytes': content_bytes,
            'meta': meta,
            'trpglog_path': str(trpg_path),
            'written': False,
            'reason': 'ending_locked',
            'notice': (
                '检测到 OlivaDiceLogger 正在对该日志执行 .log end 收尾，'
                '已避开覆盖本地 .trpglog（本次下载/上传仍正常完成）'
            ),
        }

    lock = _get_trpglog_write_lock(trpg_path)
    content_bytes = b''
    meta: dict[str, Any] = {}
    for _round in range(max(1, max_stale_rounds)):
        # 先在 trpglog 写锁之外读取源 .olivadicelog，避免与 OlivaDiceLogger 发生跨文件嵌套锁顺序反转
        content_bytes, meta, src_sig, dst_mtime_before = _snapshot_and_render()

        stale_retry = False
        with lock:
            tmp_path = trpg_path.parent / (
                f'.{trpg_path.name}.{os.getpid()}.{threading.get_ident()}.{secrets.token_hex(4)}.tmp'
            )
            try:
                try:
                    with open(tmp_path, 'wb') as f:
                        f.write(content_bytes)
                        f.flush()
                        os.fsync(f.fileno())
                except OSError as exc:
                    return {
                        'bytes': content_bytes,
                        'meta': meta,
                        'trpglog_path': str(trpg_path),
                        'written': False,
                        'reason': 'write_failed',
                        'notice': f'目标目录无法写入 .trpglog（{exc}），本次已改用内存结果完成操作',
                    }

                for attempt in range(max(1, replace_retries)):
                    if is_logger_ending_locked(uid):
                        return {
                            'bytes': content_bytes,
                            'meta': meta,
                            'trpglog_path': str(trpg_path),
                            'written': False,
                            'reason': 'ending_locked',
                            'notice': '写入前检测到 OlivaDiceLogger 进入 .log end 收尾，已保留 Logger 写入结果',
                        }
                    # 乐观并发核对：源文件变化则重读一轮；目标被 Logger 抢先更新则放弃旧快照覆写
                    cur_src_st = source_olivadicelog_path.stat()
                    if (cur_src_st.st_mtime_ns, cur_src_st.st_size) != src_sig:
                        stale_retry = True
                        break
                    cur_dst_mtime = trpg_path.stat().st_mtime_ns if trpg_path.is_file() else None
                    if cur_dst_mtime is not None and (
                        dst_mtime_before is None or cur_dst_mtime > dst_mtime_before
                    ):
                        return {
                            'bytes': content_bytes,
                            'meta': meta,
                            'trpglog_path': str(trpg_path),
                            'written': False,
                            'reason': 'logger_newer',
                            'notice': (
                                '检测到 OlivaDiceLogger 刚刚并发生成了更新版 .trpglog，'
                                '已保留最新版本避免旧快照回覆盖'
                            ),
                        }
                    try:
                        os.replace(tmp_path, trpg_path)
                        return {
                            'bytes': content_bytes,
                            'meta': meta,
                            'trpglog_path': str(trpg_path),
                            'written': True,
                            'reason': 'ok',
                            'notice': '',
                        }
                    except PermissionError:
                        # Windows 下 Logger 正在读写句柄时短退避重试，绝不撞崩 Logger
                        if attempt < replace_retries - 1:
                            time.sleep(0.08 * (attempt + 1))
                        else:
                            return {
                                'bytes': content_bytes,
                                'meta': meta,
                                'trpglog_path': str(trpg_path),
                                'written': False,
                                'reason': 'file_busy',
                                'notice': (
                                    '本地 .trpglog 正被 OlivaDiceLogger 占用，'
                                    '已放弃本次落盘覆盖（下载/上传不受影响）'
                                ),
                            }
            finally:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass

        if not stale_retry:
            break

    return {
        'bytes': content_bytes,
        'meta': meta,
        'trpglog_path': str(trpg_path),
        'written': False,
        'reason': 'source_busy',
        'notice': '源日志正在高频写入，本次已返回最新内存快照，未覆盖本地 .trpglog',
    }


def suggest_export_filename(parsed_log: dict[str, Any], options: dict[str, Any]) -> str:
    opts = config_store.normalize_export_options(options)
    fmt = opts['format']
    base_name = sanitize_filename(parsed_log.get('log_name') or 'export')
    suffix = '_output' if opts['add_output_suffix'] else ''
    if fmt == 'trpglog':
        uid = parsed_log.get('uuid') or ''
        return f'log_{uid}_{base_name}.trpglog' if uid else f'{base_name}{suffix}.trpglog'
    if fmt in ('txt', 'custom'):
        return f'{base_name}{suffix}.txt'
    return f'{base_name}{suffix}.md'


def _find_edge_timestamps(entries: list[dict[str, Any]], fallback_first: float | None, fallback_last: float | None):
    first_ts = None
    for e in entries:
        ts = e.get('time')
        if ts is not None:
            first_ts = ts
            break
    last_ts = None
    for e in reversed(entries):
        ts = e.get('time')
        if ts is not None:
            last_ts = ts
            break
    return (
        first_ts if first_ts is not None else fallback_first,
        last_ts if last_ts is not None else fallback_last,
    )


def build_export_plan(
    parsed_log: dict[str, Any],
    options: dict[str, Any] | None = None,
    *,
    time_slice: tuple[float | None, float | None] | None = None,
    speaker_overrides: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """预处理并缓存轻量导出计划（仅保留引用切片，延迟格式化到单页），适配 50w+ 条日志毫秒级翻页。"""
    opts = config_store.normalize_export_options(options)
    overrides = _expand_speaker_overrides(parsed_log, opts, speaker_overrides or {})
    fmt = opts['format']
    filename = suggest_export_filename(parsed_log, opts)
    is_sliced = bool(time_slice and (time_slice[0] is not None or time_slice[1] is not None))

    if fmt == 'trpglog':
        slice_start, slice_end = time_slice if time_slice else (None, None)
        has_slice = slice_start is not None or slice_end is not None
        raw_items: list[dict[str, Any]] = []
        for entry in parsed_log.get('entries') or []:
            if entry.get('deleted'):
                continue
            if has_slice:
                ts = entry.get('time')
                if ts is not None:
                    if slice_start is not None and ts < slice_start:
                        continue
                    if slice_end is not None and ts > slice_end:
                        continue
            raw_items.append(entry)
        first_ts, last_ts = _find_edge_timestamps(raw_items, parsed_log.get('first_time'), parsed_log.get('last_time'))
        return {
            'format': 'trpglog',
            'parsed_log': parsed_log,
            'options': opts,
            'overrides': {},
            'name_map': {},
            'speaker_default_colors': {},
            'filename': filename,
            'is_sliced': is_sliced,
            'raw_items': raw_items,
            'assigned_colors': {},
            'speaker_class_colors': {},
            'seen_spks': {},
            'first_ts': first_ts,
            'last_ts': last_ts,
        }

    name_map, speaker_default_colors, assigned_colors, hidden_keys = _build_speaker_tables(
        parsed_log, opts, overrides
    )
    kept_raw = _filter_entries_fast(
        parsed_log,
        opts,
        time_slice=time_slice,
        overrides=overrides,
        name_map=name_map,
        hidden_keys=hidden_keys,
    )
    first_ts, last_ts = _find_edge_timestamps(kept_raw, parsed_log.get('first_time'), parsed_log.get('last_time'))

    # O(S) 构建首页图例与 Frontmatter 参与者列表（仅在时间切片时扫一遍 kept_raw 去重）
    seen_spks: dict[str, dict[str, str]] = {}
    if not is_sliced:
        for spk in parsed_log.get('speakers') or []:
            if opts['skip_deleted'] and int(spk.get('count') or 0) <= 0:
                continue
            spk_key = str(spk.get('key') or spk.get('id') or '')
            sid = str(spk.get('id') or '')
            if not spk_key or spk_key in hidden_keys or (sid and sid in hidden_keys):
                continue
            ov = overrides.get(spk_key) or (overrides.get(sid) if sid else None) or {}
            disp = str(ov.get('name') or spk.get('name') or 'N/A')
            color = assigned_colors.get(spk_key, config_store.DEFAULT_PALETTE[0])
            seen_spks[spk_key] = {'key': spk_key, 'name': disp, 'color': color}
    else:
        for entry in kept_raw:
            sender = entry.get('sender') or {}
            sid = str(sender.get('id') or '')
            sname = str(sender.get('name') or 'N/A')
            spk_key = sid or f'name:{sname}'
            if spk_key not in seen_spks:
                ov = overrides.get(spk_key) or (overrides.get(sid) if sid else None) or {}
                disp = str(ov.get('name') or sname)
                color = assigned_colors.get(spk_key) or _pick_safe_color(
                    spk_key,
                    str(ov.get('color') or entry.get('color') or speaker_default_colors.get(spk_key, '')),
                    opts['palette'],
                    assigned_colors,
                )
                seen_spks[spk_key] = {'key': spk_key, 'name': disp, 'color': color}

    return {
        'format': fmt,
        'parsed_log': parsed_log,
        'options': opts,
        'overrides': overrides,
        'name_map': name_map,
        'speaker_default_colors': speaker_default_colors,
        'filename': filename,
        'is_sliced': is_sliced,
        'raw_items': kept_raw,
        'assigned_colors': assigned_colors,
        'speaker_class_colors': {_speaker_css_class(k): v for k, v in assigned_colors.items()},
        'seen_spks': seen_spks,
        'first_ts': first_ts,
        'last_ts': last_ts,
    }


def render_export_page(
    plan: dict[str, Any],
    *,
    page: int = 1,
    page_size: int = 100,
) -> tuple[str, str, dict[str, Any]]:
    """按页号对轻量计划做 O(page_size) 惰性物化与渲染，50w+ 条日志单页翻页耗时毫秒级。"""
    raw_items = plan['raw_items']
    total = len(raw_items)
    size = max(10, min(1000, int(page_size or 100)))
    total_pages = max(1, (total + size - 1) // size)
    cur_page = max(1, min(int(page or 1), total_pages))
    start = (cur_page - 1) * size
    end = min(total, start + size)
    raw_slice = raw_items[start:end]
    fmt = plan['format']

    if fmt == 'trpglog':
        chunks: list[str] = []
        ts_cache_sec: int | None = None
        ts_cache_str = ''
        for entry in raw_slice:
            sender = entry.get('sender') or {}
            sname = str(sender.get('name', 'N/A'))
            sid = str(sender.get('id', -1))
            ts = entry.get('time')
            if ts is not None:
                sec = int(ts)
                if sec == ts_cache_sec:
                    t_str = ts_cache_str
                else:
                    t_str = log_parser.format_timestamp(ts, '%Y-%m-%d %H:%M:%S')
                    ts_cache_sec = sec
                    ts_cache_str = t_str
            else:
                t_str = entry.get('time_raw') or ''
            msg = str(entry.get('message', ''))
            chunks.append(f'{sname}({sid}) {t_str}\n{msg}\n')
        text = ''.join(chunks)
    else:
        page_items = _materialize_entries(
            raw_slice,
            plan['options'],
            overrides=plan['overrides'],
            name_map=plan['name_map'],
            speaker_default_colors=plan['speaker_default_colors'],
            assigned_colors=plan['assigned_colors'],
        )
        if fmt in ('txt', 'custom'):
            text = _render_txt_items(page_items, plan['options'])
        else:
            prev_date = ''
            prev_ts: float | None = None
            if start > 0:
                prev_raw = raw_items[start - 1]
                prev_ts = prev_raw.get('time')
                if prev_ts is not None:
                    prev_date = log_parser.format_timestamp(prev_ts, '%Y-%m-%d')
            text = _render_markdown_items(
                plan['parsed_log'],
                plan['options'],
                page_items,
                total_filtered=total,
                seen_spks=plan['seen_spks'],
                first_ts=plan['first_ts'],
                last_ts=plan['last_ts'],
                is_sliced=plan['is_sliced'],
                include_header=(cur_page == 1),
                include_stats=(cur_page == total_pages),
                initial_prev_date=prev_date,
                initial_prev_ts=prev_ts,
            )

    return text, plan['filename'], {
        'exported_count': total,
        'page': cur_page,
        'page_size': size,
        'total_pages': total_pages,
        'range_start': start + 1 if total > 0 else 0,
        'range_end': end,
        'preview_truncated': total_pages > 1,
        'speaker_colors': plan['assigned_colors'],
        'speaker_class_colors': plan['speaker_class_colors'],
    }


def export_parsed_log(
    parsed_log: dict[str, Any],
    options: dict[str, Any] | None = None,
    *,
    time_slice: tuple[float | None, float | None] | None = None,
    speaker_overrides: dict[str, dict[str, Any]] | None = None,
    max_entries: int | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """统一导出分发，返回 (content_text, suggested_filename, meta)。"""
    opts = config_store.normalize_export_options(options)
    fmt = opts['format']
    fname = suggest_export_filename(parsed_log, opts)

    if fmt == 'trpglog':
        text, meta = render_trpglog(parsed_log, time_slice=time_slice, max_entries=max_entries)
        return text, fname, meta

    if fmt in ('txt', 'custom'):
        text, meta = render_txt(
            parsed_log, opts, time_slice=time_slice, speaker_overrides=speaker_overrides, max_entries=max_entries
        )
        return text, fname, meta

    text, meta = render_markdown(
        parsed_log, opts, time_slice=time_slice, speaker_overrides=speaker_overrides, max_entries=max_entries
    )
    return text, fname, meta


def build_zip_bundle(files: list[tuple[str, bytes]]) -> bytes:
    """将多份导出文件打包为内存 ZIP（自动处理重名防覆盖）。"""
    buf = io.BytesIO()
    used_names: dict[str, int] = {}
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for raw_name, raw_bytes in files:
            safe_name = sanitize_filename(raw_name, fallback='file.txt')
            stem, ext = os.path.splitext(safe_name)
            key = safe_name.lower()
            if key in used_names:
                used_names[key] += 1
                final_name = f'{stem}_{used_names[key]}{ext}'
            else:
                used_names[key] = 1
                final_name = safe_name
            zf.writestr(final_name, raw_bytes)
    return buf.getvalue()
