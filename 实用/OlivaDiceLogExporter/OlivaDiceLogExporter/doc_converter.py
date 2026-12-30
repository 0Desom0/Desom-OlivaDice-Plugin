"""历史 logrender.dice.center 导出 .doc（MHTML/HTML）解析器（零第三方依赖，兼容精简运行时缺失 html.parser/_markupbase）。"""

from __future__ import annotations

import datetime
import re
from typing import Any

try:
    import html as html_lib
except ImportError:
    html_lib = None  # type: ignore[assignment]

try:
    from html.parser import HTMLParser as _StdHTMLParser
except ImportError:
    _StdHTMLParser = None  # type: ignore[assignment]

from . import log_parser

CSS_COLOR_RE = re.compile(r'\.log_child_id_([^\s{:,]+)\s*\{[^}]*?\bcolor\s*:\s*([^;}\n]+)', re.IGNORECASE | re.DOTALL)
STYLE_COLOR_RE = re.compile(r'(?:^|;)\s*color\s*:\s*([^;]+)', re.IGNORECASE)
NAME_WRAP_RE = re.compile(r'^<(.+)>$')
LOG_UUID_INLINE_RE = re.compile(
    r'UUID[:：\s]*([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})'
)
DURATION_INLINE_RE = re.compile(r'总时长[:：\s]*((?:\d+h)?(?:\d+m)?(?:\d+s))')
HIDDEN_COLORS = frozenset({
    'white',
    '#fff',
    '#ffffff',
    'rgb(255,255,255)',
    'rgba(255,255,255,0)',
    'transparent',
})


def is_hidden_color(color: str | None) -> bool:
    """判断颜色是否为 logrender 用于隐藏重复人名/时间的白色或透明色。"""
    if not color:
        return True
    norm = re.sub(r'\s+', '', color.strip().lower())
    return norm in HIDDEN_COLORS


def extract_color_from_style(style_attr: str | None) -> str:
    if not style_attr:
        return ''
    m = STYLE_COLOR_RE.search(style_attr)
    if not m:
        return ''
    color = re.sub(r'--darkreader.*', '', m.group(1), flags=re.IGNORECASE).strip()
    if is_hidden_color(color):
        return ''
    return color


def parse_css_colors(html_text: str) -> dict[str, str]:
    """解析 CSS 中 .log_child_id_<任意非空白ID>{ color: ... }，兼容数字 QQ、VIRTUALID、OpenID 与负数。"""
    color_map: dict[str, str] = {}
    for speaker_id, raw_color in CSS_COLOR_RE.findall(html_text):
        color = re.sub(r'--darkreader.*', '', raw_color, flags=re.IGNORECASE).strip()
        if color and not is_hidden_color(color):
            color_map[speaker_id.strip()] = color
    return color_map


def _parse_doc_timestamp(ts_text: str) -> float | None:
    s = (ts_text or '').strip()
    if not s:
        return None
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y/%m/%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y/%m/%d %H:%M'):
        try:
            return datetime.datetime.strptime(s, fmt).timestamp()
        except ValueError:
            continue
    return None


def _parse_duration_text(text: str) -> float:
    total = 0
    for val, unit in re.findall(r'(\d+)([hms])', text.lower()):
        num = int(val)
        if unit == 'h':
            total += num * 3600
        elif unit == 'm':
            total += num * 60
        elif unit == 's':
            total += num
    return float(total)


_FALLBACK_ENTITY_MAP = {
    'amp': '&',
    'lt': '<',
    'gt': '>',
    'quot': '"',
    'apos': "'",
    'nbsp': '\xa0',
}
_HTML_ENTITY_RE = re.compile(r'&(#x[0-9a-fA-F]+|#[0-9]+|[a-zA-Z][a-zA-Z0-9]*);')
_HTML_TOKEN_RE = re.compile(
    r'<!--.*?-->'
    r'|<!\[CDATA\[.*?\]\]>'
    r'|<!DOCTYPE[^>]*>'
    r'|<\?.*?\?>'
    r'|</\s*([a-zA-Z][a-zA-Z0-9:-]*)\s*>'
    r'|<\s*([a-zA-Z][a-zA-Z0-9:-]*)((?:\s+[^>\s"\'=]+(?:\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"\'=<>`]+))?)*)\s*(/?)>',
    re.DOTALL | re.IGNORECASE,
)
_HTML_ATTR_RE = re.compile(
    r'([^\s"\'=<>`/]+)(?:\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'=<>`]+)))?'
)


def _unescape_html(text: str) -> str:
    if html_lib is not None:
        return html_lib.unescape(text)

    def _repl(match: re.Match[str]) -> str:
        ent = match.group(1)
        if ent.startswith('#x') or ent.startswith('#X'):
            try:
                return chr(int(ent[2:], 16))
            except ValueError:
                return match.group(0)
        if ent.startswith('#'):
            try:
                return chr(int(ent[1:], 10))
            except ValueError:
                return match.group(0)
        return _FALLBACK_ENTITY_MAP.get(ent, match.group(0))

    return _HTML_ENTITY_RE.sub(_repl, text)


class _FallbackHTMLParser:
    """精简运行时缺失 stdlib html.parser/_markupbase 时的纯正则 HTML 解析回退实现。"""

    def __init__(self, *, convert_charrefs: bool = True) -> None:
        self._convert_charrefs = convert_charrefs

    def feed(self, data: str) -> None:
        pos = 0
        raw_end_re: re.Pattern[str] | None = None
        for match in _HTML_TOKEN_RE.finditer(data):
            start, end = match.span()
            if start < pos:
                continue
            if raw_end_re is not None:
                m_close = raw_end_re.search(data, pos)
                if m_close is None:
                    pos = len(data)
                    break
                close_tag = m_close.group(1).lower()
                self.handle_endtag(close_tag)
                pos = m_close.end()
                raw_end_re = None
                continue
            if start > pos:
                text = data[pos:start]
                if self._convert_charrefs:
                    text = _unescape_html(text)
                if text:
                    self.handle_data(text)
            pos = end
            end_tag = match.group(1)
            start_tag = match.group(2)
            if end_tag is not None:
                self.handle_endtag(end_tag.lower())
            elif start_tag is not None:
                attr_str = match.group(3) or ''
                self_closing = bool(match.group(4))
                attrs: list[tuple[str, str | None]] = []
                for am in _HTML_ATTR_RE.finditer(attr_str):
                    key = am.group(1).lower()
                    raw_val = am.group(2)
                    if raw_val is None:
                        raw_val = am.group(3)
                    if raw_val is None:
                        raw_val = am.group(4)
                    val = _unescape_html(raw_val) if (raw_val is not None and self._convert_charrefs) else raw_val
                    attrs.append((key, val))
                tag_lower = start_tag.lower()
                if self_closing:
                    self.handle_startendtag(tag_lower, attrs)
                else:
                    self.handle_starttag(tag_lower, attrs)
                    if tag_lower in ('script', 'style'):
                        raw_end_re = re.compile(rf'</\s*({tag_lower})\s*>', re.IGNORECASE)
        if raw_end_re is None and pos < len(data):
            tail = data[pos:]
            if self._convert_charrefs:
                tail = _unescape_html(tail)
            if tail:
                self.handle_data(tail)

    def close(self) -> None:
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        return None

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        return None

    def handle_data(self, data: str) -> None:
        return None

    def handle_endtag(self, tag: str) -> None:
        return None


_BaseHTMLParser = _StdHTMLParser if _StdHTMLParser is not None else _FallbackHTMLParser


class _LogRenderHTMLParser(_BaseHTMLParser):
    """提取 logrender 导出的 div.log_child_id_*，保留 <br> 换行与 <img> 图片，跳过白字隐藏色。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.records: list[dict[str, Any]] = []
        self._in_entry = False
        self._entry_depth = 0
        self._curr: dict[str, Any] | None = None

        self._in_time = False
        self._time_depth = 0
        self._time_buf: list[str] = []

        self._in_content = False
        self._content_depth = 0
        self._seen_name_span = False

        self._in_name = False
        self._name_depth = 0
        self._name_buf: list[str] = []

        self._in_msg = False
        self._msg_depth = 0
        self._msg_buf: list[str] = []
        self._msg_images: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or '') for k, v in attrs}
        classes = attr_map.get('class', '').split()

        if not self._in_entry and t == 'div':
            matched_id = None
            for cls in classes:
                if cls.startswith('log_child_id_'):
                    matched_id = cls[len('log_child_id_') :]
                    break
            if matched_id is not None:
                self._in_entry = True
                self._entry_depth = 1
                self._seen_name_span = False
                self._curr = {
                    'speaker_id': matched_id,
                    'time_text': '',
                    'time_color': '',
                    'name_text': '',
                    'name_color': '',
                    'message': '',
                    'images': [],
                }
                return

        if not self._in_entry or self._curr is None:
            return

        if t not in ('br', 'img', 'hr', 'meta', 'link', 'input'):
            self._entry_depth += 1

        if t == 'span' and 'log_child_time' in classes and not self._in_time:
            self._in_time = True
            self._time_depth = 1
            self._time_buf = []
            self._curr['time_color'] = extract_color_from_style(attr_map.get('style'))
            return
        if self._in_time and t not in ('br', 'img'):
            self._time_depth += 1

        if t == 'span' and 'log_child_content' in classes and not self._in_content:
            self._in_content = True
            self._content_depth = 1
            self._seen_name_span = False
            return

        if self._in_content:
            if t not in ('br', 'img', 'hr', 'input'):
                self._content_depth += 1

            if t == 'span' and not self._in_msg and attr_map.get('contenteditable', '').lower() == 'true':
                self._in_msg = True
                self._msg_depth = 1
                self._msg_buf = []
                self._msg_images = []
                return

            if t == 'span' and not self._in_name and not self._in_msg and not self._seen_name_span:
                self._in_name = True
                self._name_depth = 1
                self._seen_name_span = True
                self._name_buf = []
                self._curr['name_color'] = extract_color_from_style(attr_map.get('style'))
                return

            if self._in_name and t not in ('br', 'img'):
                self._name_depth += 1
            elif self._in_msg:
                if t == 'br':
                    self._msg_buf.append('\n')
                elif t == 'img':
                    src = attr_map.get('src', '').strip()
                    alt = attr_map.get('alt', '').strip() or '图片'
                    self._msg_images.append({'src': src, 'alt': alt})
                    if src:
                        self._msg_buf.append(f'[CQ:image,file={alt},url={src}]')
                    else:
                        self._msg_buf.append('[CQ:image,file=图片]')
                elif t not in ('hr', 'input'):
                    self._msg_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if not self._in_msg:
            return
        attr_map = {k.lower(): (v or '') for k, v in attrs}
        if t == 'br':
            self._msg_buf.append('\n')
        elif t == 'img':
            src = attr_map.get('src', '').strip()
            alt = attr_map.get('alt', '').strip() or '图片'
            self._msg_images.append({'src': src, 'alt': alt})
            if src:
                self._msg_buf.append(f'[CQ:image,file={alt},url={src}]')
            else:
                self._msg_buf.append('[CQ:image,file=图片]')

    def handle_data(self, data: str) -> None:
        if self._in_time:
            self._time_buf.append(data)
        elif self._in_name:
            self._name_buf.append(data)
        elif self._in_msg:
            self._msg_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if not self._in_entry or self._curr is None:
            return
        if t in ('br', 'img', 'hr', 'meta', 'link', 'input'):
            return

        if self._in_time:
            self._time_depth -= 1
            if self._time_depth <= 0:
                self._curr['time_text'] = ''.join(self._time_buf).strip()
                self._in_time = False

        if self._in_name:
            self._name_depth -= 1
            if self._name_depth <= 0:
                self._curr['name_text'] = ''.join(self._name_buf).strip()
                self._in_name = False

        if self._in_msg:
            self._msg_depth -= 1
            if self._msg_depth <= 0:
                raw_msg = ''.join(self._msg_buf).replace('\xa0', ' ')
                # 清理每行尾多余空白，保留正文内部换行
                cleaned_lines = [line.rstrip() for line in raw_msg.splitlines()]
                self._curr['message'] = '\n'.join(cleaned_lines).strip()
                self._curr['images'] = list(self._msg_images)
                self._in_msg = False

        if self._in_content:
            self._content_depth -= 1
            if self._content_depth <= 0:
                self._in_content = False

        self._entry_depth -= 1
        if self._entry_depth <= 0:
            if self._curr['name_text'] or self._curr['message']:
                self.records.append(self._curr)
            self._curr = None
            self._in_entry = False


def parse_logrender_doc_bytes(raw_bytes: bytes, *, filename: str = 'document.doc') -> dict[str, Any]:
    """解析 logrender.dice.center 导出的 .doc（MHTML/HTML）字节为统一 ParsedLog 结构。"""
    if raw_bytes.startswith(b'PK\x03\x04'):
        raise ValueError(
            f'文件 {filename} 是标准压缩 Word（.docx）文档，'
            '本工具专用于转换青果在线渲染器导出的 .doc / .html 日志文件。'
        )
    if raw_bytes.startswith(b'\xd0\xcf\x11\xe0'):
        raise ValueError(
            f'文件 {filename} 是二进制旧版 Word（OLE .doc）文档，请上传青果在线渲染器导出的 HTML 格式 .doc 文件。'
        )

    text = ''
    for enc in ('utf-8-sig', 'utf-8', 'gb18030'):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        text = raw_bytes.decode('utf-8', errors='replace')

    css_colors = parse_css_colors(text)
    parser = _LogRenderHTMLParser()
    parser.feed(text)
    parser.close()

    if not parser.records:
        raise ValueError(f'未在 {filename} 中识别到青果渲染器日志条目（div.log_child_id_*）。')

    _, log_name, _ = log_parser.parse_log_filename(filename)
    extracted_uuid = ''
    extracted_duration = 0.0
    first_time: float | None = None
    last_time: float | None = None
    entries: list[dict[str, Any]] = []
    speakers: dict[str, dict[str, Any]] = {}

    for idx, rec in enumerate(parser.records, start=1):
        speaker_id = rec['speaker_id']
        raw_name = _unescape_html(rec['name_text']).strip()
        m_name = NAME_WRAP_RE.match(raw_name)
        speaker_name = m_name.group(1).strip() if m_name else (raw_name or 'N/A')
        msg = rec['message']
        ts_text = rec['time_text']
        ts = _parse_doc_timestamp(ts_text)

        if not extracted_uuid:
            m_uuid = LOG_UUID_INLINE_RE.search(msg)
            if m_uuid:
                extracted_uuid = m_uuid.group(1)
        if extracted_duration <= 0:
            m_dur = DURATION_INLINE_RE.search(msg)
            if m_dur:
                extracted_duration = _parse_duration_text(m_dur.group(1))

        # 优先采用非白色的内联色，否则回退 CSS 角色映射色（彻底消除白字隐身）
        color = rec['name_color'] or css_colors.get(speaker_id, '')
        if is_hidden_color(color):
            color = ''

        if ts is not None:
            if first_time is None or ts < first_time:
                first_time = ts
            if last_time is None or ts > last_time:
                last_time = ts

        is_virtual = speaker_id.endswith('VIRTUALID')
        is_bot = bool(log_parser.LOG_CONTROL_RECEIPT_RE.match(msg))
        spk_key = speaker_id or f'name:{speaker_name}'
        if spk_key not in speakers:
            speakers[spk_key] = {
                'key': spk_key,
                'id': speaker_id,
                'name': speaker_name,
                'names': [speaker_name],
                'is_bot': is_bot,
                'is_virtual': is_virtual,
                'source_id': '',
                'count': 0,
                'color': color,
            }
        spk = speakers[spk_key]
        spk['count'] += 1
        if speaker_name not in spk['names']:
            spk['names'].append(speaker_name)
        if color and not spk['color']:
            spk['color'] = color

        entries.append(
            {
                'line_num': idx,
                'time': ts,
                'time_raw': ts_text,
                'type': 'reply' if is_bot else 'recv',
                'message_id': '',
                'message_ref_idx': '',
                'deleted': False,
                'dect': {'host_id': None, 'group_id': None, 'user_id': speaker_id or None},
                'sender': {
                    'id': speaker_id,
                    'name': speaker_name,
                    'id_type': 'forward_virtual' if is_virtual else '',
                    'source_id': '',
                    'is_virtual': is_virtual,
                },
                'is_bot': is_bot,
                'message': msg,
                'color': color,
                'raw': None,
            }
        )

    if extracted_duration <= 0 and first_time is not None and last_time is not None and last_time >= first_time:
        extracted_duration = last_time - first_time

    return {
        'source_kind': 'doc',
        'source_path': '',
        'filename': filename,
        'uuid': extracted_uuid,
        'log_name': log_name,
        'duration_sec': extracted_duration,
        'recorded_duration_sec': extracted_duration,
        'first_time': first_time,
        'last_time': last_time,
        'total_entries': len(entries),
        'active_entries': len(entries),
        'deleted_count': 0,
        'group_ids': [],
        'host_ids': [],
        'has_virtual_id': any(s['is_virtual'] for s in speakers.values()),
        'has_private_reply': False,
        'speakers': list(speakers.values()),
        'entries': entries,
        'warnings': [],
        'stats': None,
    }
