"""直播弹幕词频提取与纯 Pillow 词云。"""

import re
import warnings
from collections import Counter, defaultdict
from collections.abc import Sized
from datetime import datetime
from functools import cache
from math import fsum, log1p, sqrt
from pathlib import Path
from unicodedata import normalize

from . import capabilities
from . import render_base as rb
from . import store

try:
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message=r'pkg_resources is deprecated as an API.*', category=UserWarning)
        warnings.filterwarnings('ignore', message=r'.*pkg_resources.*', category=DeprecationWarning)
        import jieba
except ImportError:
    jieba = None

# 参考 StarBot：清洗直播表情与拉长语，按单观众的刷屏程度对并列词排序。
_CJK = '\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002ee5f\U0002f800-\U0002fa1f\U00030000-\U000323af'
_CHUNKS = re.compile(fr'[{_CJK}]+|[a-z0-9]+')
_NOISE = re.compile(fr'[^a-z0-9{_CJK}]+')
_EMOTE = re.compile(r'\[[^\[\]\r\n]*\]')
_EMOJI = re.compile(
    r'[#*0-9][\ufe0e\ufe0f]?\u20e3|[\u203c\u2049\u2122\u2139\u24c2\u3297\u3299]|[\U0001f000-\U0001faff]'
)
_URL = re.compile(
    r'(?:https?://|ftp://|www\.|(?<![a-z0-9.-])(?:[a-z0-9-]+\.)+(?:com|cn|net|org|tv|io)(?![a-z0-9.-]))'
    r"[a-z0-9:/?#[\]@!$&'()*+,;=.%_~-]*"
)
_REPEATS = (
    (re.compile('哈{3,}'), '哈哈'),
    (re.compile(r'(?<![a-z0-9])23{3,}(?![a-z0-9])'), '2333'),
    (re.compile(r'(?<![a-z0-9])6{3,}(?![a-z0-9])'), '666'),
    (re.compile('草{2,}'), '草'),
    (re.compile(r'(?<![a-z0-9])w{3,}(?![a-z0-9])'), 'www'),
)
_NUMERIC_MEMES = frozenset('88 233 2333 555 666 777 888 999 886 9494 114514'.split())
_STOPWORDS = frozenset('''
    这个 那个 这些 那些 这样 那样 什么 怎么 为什么 一个 一下 一些 一点 时候
    我们 你们 他们 她们 它们 这里 那里 现在 就是 然后 以及 还是 已经 比较
    不是 这么 那么 所以 因为 如果 但是 不过 还有 可能 应该 可以 能够 其实
    的了 的是 的人 的话 了吧 的吗 了吗 吗呢 呢吧
    the an and or for to of is it in on was are be with this that you your there here
'''.split())
_JIEBA_BLOCK = re.compile(r'[\u4e00-\u9fd5a-z0-9]+')


def _clean(text):
    text = normalize('NFKC', _EMOJI.sub(' ', text)).lower()
    text = _NOISE.sub(' ', _URL.sub(' ', _EMOTE.sub(' ', text))).strip()
    for pattern, replacement in _REPEATS:
        text = pattern.sub(replacement, text)
    return text


def _dictionary(words):
    return {word for text in words if isinstance(text, str) and (word := _clean(text))}


def _custom_matcher(words):
    # 正向最大匹配：位置相同时先取长词，英文热词不切进更长的英文单词。
    alternatives = []
    for word in sorted(words, key=lambda word: (-len(word), word)):
        left = r'(?<![a-z0-9])' if word[0].isascii() else ''
        right = r'(?![a-z0-9])' if word[-1].isascii() else ''
        alternatives.append(f'{left}{re.escape(word)}{right}')
    return re.compile('|'.join(alternatives)) if alternatives else None


def _parts(text, matcher):
    end = 0
    if matcher is not None:
        for match in matcher.finditer(text):
            if match.start() > end:
                yield text[end:match.start()], False
            yield match[0], True
            end = match.end()
    if end < len(text):
        yield text[end:], False


def _is_term(word):
    return word == '草' or (len(word) >= 2 and (not word.isdigit() or word in _NUMERIC_MEMES))


def _builtin_terms(text, excluded):
    for match in _CHUNKS.finditer(text):
        chunk = match[0]
        if chunk in excluded:
            continue
        if _is_term(chunk) and (chunk.isascii() or len(chunk) <= 6):
            yield chunk, True
        if not chunk.isascii():
            for width in range(2, min(4, len(chunk) - 1) + 1):
                for start in range(len(chunk) - width + 1):
                    yield chunk[start:start + width], False


def _viewer(row):
    uid = str(row.get('uid') or '')
    # 匿名弹幕共用一个反刷屏权重桶，不影响命中条数。
    return uid.lstrip('0') if uid.isascii() and uid.isdigit() else ''


def _weight(count):
    return count if count <= 3 else 3 + log1p(count - 3)


def extract_terms(danmu_rows, *, stopwords=(), custom_words=()):
    """返回 (按命中条数排序的词/命中条数/并列权重, 清洗后非空弹幕数, 分词引擎)。"""
    excluded = _STOPWORDS | _dictionary(stopwords)
    custom = _dictionary(custom_words)
    tokenizer = jieba.Tokenizer() if jieba is not None else None
    forced = custom
    if tokenizer is not None:
        forced = set()
        for word in sorted(custom):
            if _JIEBA_BLOCK.fullmatch(word):
                tokenizer.add_word(word)
            else:
                # 短语或扩展汉字超出 jieba 的分词块时，单独保留整条热词。
                forced.add(word)
    matcher = _custom_matcher(forced)

    by_word = defaultdict(Counter)
    exact_words = set()
    analyzed = 0
    for row in danmu_rows:
        text = row.get('text')
        if not isinstance(text, str) or not (text := _clean(text)):
            continue
        analyzed += 1
        viewer = _viewer(row)
        present = set()
        for part, explicit in _parts(text, matcher):
            if part.strip() in excluded:
                continue
            if explicit:
                candidates = ((part, True),)
            elif tokenizer is None:
                candidates = _builtin_terms(part, excluded)
            else:
                candidates = ((word, True) for word in tokenizer.cut(part) if word in custom or _is_term(word))
            for word, exact in candidates:
                if word in excluded:
                    continue
                present.add(word)
                if exact:
                    exact_words.add(word)
        # 同一条弹幕重复出现只算一次；观众桶只用于相同命中数的反刷屏排序。
        for word in present:
            by_word[word][viewer] += 1

    raw = {word: sum(viewers.values()) for word, viewers in by_word.items()}
    phrases = {word for word, count in raw.items() if count >= 2 and word not in exact_words}
    # 高频候选中，短片段只随同一长片段出现时，展示更完整的短语。
    redundant = set()
    for phrase in (exact_words | phrases) - custom:
        if phrase.isascii() or raw[phrase] < 2:
            continue
        for width in range(2, min(4, len(phrase) - 1) + 1):
            for start in range(len(phrase) - width + 1):
                shorter = phrase[start:start + width]
                if shorter in phrases and raw[shorter] == raw[phrase]:
                    redundant.add(shorter)
    terms = [(word, raw[word], fsum(_weight(count) for count in by_word[word].values()))
             for word in exact_words | (phrases - redundant)]
    # 原始命中条数决定优先级；反刷屏权重仅用于并列时排序。
    terms.sort(key=lambda item: (-item[1], -item[2], item[0]))
    return terms, analyzed, 'builtin' if tokenizer is None else 'jieba'


_WIDTH, _HEIGHT = 960, 700
_PLOT_LEFT, _PLOT_TOP = 64, 180
_CELL = 4
_COLS, _ROWS = 208, 95
_INK = '#25354a'
_MUTED = '#536781'
_PLOT_BG = '#f4f7fb'
_OUTLINE = '#d9e4ef'
_COLORS = ('#aa315a', '#17668d', '#6e4b9d', '#146b62', '#315995', '#984723', '#254768')
_OPAQUE = (0,) + (255,) * 255
# 最大的几个词先撑开横向版面；其余词再从版面中心向外寻找空隙。
_FOCI = ((50, 50), (25, 42), (75, 58), (76, 29), (24, 71), (45, 25), (55, 75))
_TURNS = (0, 0, 0, -90, 90, 0, 0)


def _glyph_checker(font):
    try:
        missing = font.getmask('\U0010ffff')
        missing_size, missing_pixels = missing.size, bytes(missing)
    except UnicodeEncodeError:
        missing_size, missing_pixels = None, None

    @cache
    def supported(char):
        if char == ' ':
            return True
        try:
            mask = font.getmask(char)
        except UnicodeEncodeError:
            return False
        return (mask.getbbox() is not None
                and (mask.size != missing_size or bytes(mask) != missing_pixels))

    return supported


def _word_mask(word, size):
    font = rb.get_font(size, bold=True)
    x0, y0, x1, y1 = font.getbbox(word)
    width, height = x1 - x0, y1 - y0
    if min(width, height) <= 0 or max(width, height) > _COLS * _CELL or min(width, height) > _ROWS * _CELL:
        return None
    mask = rb.Image.new('L', (width, height))
    rb.draw_text(rb.ImageDraw.Draw(mask), (-x0, -y0), word, font, 255)
    bounds = mask.getbbox()
    return mask.crop(bounds) if bounds else None


def _free_columns(grid, top, strokes, columns):
    # 位 n 表示允许从列 n 起笔：每个笔画像素格并行淘汰与它相撞的起点。
    for y, offsets, _ in strokes:
        if taken := grid[top + y]:
            for x in offsets:
                columns &= ~(taken >> x)
                if not columns:
                    return 0
    return columns


def _reserve(grid, mask, focus):
    # 先将非零 alpha 转为 255，再缩成占用网格，保证最细的抗锯齿边缘也参与碰撞检测。
    width, height = ((side + _CELL - 1) // _CELL for side in mask.size)
    limit_x, limit_y = _COLS - width, _ROWS - height
    if limit_x < 0 or limit_y < 0:
        return None
    cells = mask.point(_OPAQUE).reduce(_CELL).tobytes()
    strokes = []
    for y in range(height):
        offsets = tuple(x for x, cell in enumerate(cells[y * width:(y + 1) * width]) if cell)
        if offsets:
            strokes.append((y, offsets, sum(1 << x for x in offsets)))
    strokes.sort(key=lambda row: -len(row[1]))

    cx = min(limit_x, max(0, _COLS * focus[0] // 100 - width // 2))
    cy = min(limit_y, max(0, _ROWS * focus[1] // 100 - height // 2))
    all_columns = (1 << (limit_x + 1)) - 1
    left_columns = (1 << (cx + 1)) - 1
    best, slot = float('inf'), None
    for distance in range(max(cy, limit_y - cy) + 1):
        # 距离按版面宽高归一化，横向和纵向都有相同比例的延展空间。
        dy = (distance * _COLS) ** 2
        if dy >= best:
            break
        for y in (cy - distance, cy + distance) if distance else (cy,):
            if not 0 <= y <= limit_y:
                continue
            if not (available := _free_columns(grid, y, strokes, all_columns)):
                continue
            left = (available & left_columns).bit_length() - 1
            right_bits = available >> cx
            right = cx + (right_bits & -right_bits).bit_length() - 1 if right_bits else None
            x = left if right is None or (left >= 0 and cx - left <= right - cx) else right
            score = ((x - cx) * _ROWS) ** 2 + dy
            if score < best:
                best, slot = score, (x, y)

    if slot is not None:
        x, y = slot
        for offset, _, bits in strokes:
            bits <<= x + 1
            padded = bits | (bits >> 1) | (bits >> 2)
            # 相邻三个网格行各留一格呼吸空间，空白不按整块矩形占用。
            for row in range(max(0, y + offset - 1), min(_ROWS, y + offset + 2)):
                grid[row] |= padded
    return slot


_BOX_W = _COLS * _CELL
_BOX_H = _ROWS * _CELL
_BOX_AREA = _BOX_W * _BOX_H
_MIN_FONT = 16.0
_MAX_FONT = 132.0
_PROBE_FONT = 48


def _unit_boxes(words):
    font = rb.get_font(_PROBE_FONT, bold=True)
    boxes = []
    for word in words:
        x0, y0, x1, y1 = font.getbbox(word)
        boxes.append((max(1, x1 - x0) / _PROBE_FONT, max(1, y1 - y0) / _PROBE_FONT))
    return boxes


def _filled_area(unit_boxes, ratios, min_size, span):
    total = 0.0
    for (uw, uh), ratio in zip(unit_boxes, ratios):
        size = min(_MAX_FONT, min_size + span * ratio)
        width = min(_BOX_W - 8, uw * size + 2 * _CELL)
        height = min(_BOX_H - 8, uh * size + 2 * _CELL)
        total += width * height
    return total


def _word_sizes(terms, word_limit, denominator):
    # 优先使用高频词；放不下时，只从紧随其后的词里找补位，不扫描全部词表。
    if not terms or word_limit < 1:
        return []
    denominator = max(1, denominator)
    pool = terms[:word_limit * 2]
    target = pool[:word_limit]
    lead_hits = max(1, target[0][1])
    lead_share = lead_hits / denominator
    ratios = [(max(0, hits) / denominator / lead_share) ** 0.72 for _, hits, _ in pool]

    base_spread = min(96.0, 20.0 + 100.0 * sqrt(lead_share))
    base_sizes = [_MIN_FONT + base_spread * ratio for ratio in ratios]

    # 词表过少（如冷清场次只分出几个词）时按弹幕占比克制缩放，不强行撑满整张大画布。
    sparse_blend = min(1.0, max(0.0, (len(terms) - 6) / 18.0))
    if sparse_blend <= 0.0:
        return [(word, round(size)) for (word, _, _), size in zip(pool, base_sizes)]

    unit_boxes = _unit_boxes([word for word, _, _ in target])
    target_ratios = ratios[:len(target)]
    target_area = 0.88 * _BOX_AREA * min(1.0, len(target) / 20.0)

    # 先放大头部跨度保持热词层次感，若仍留有明显余白再微抬最小字号铺满边角。
    min_size = _MIN_FONT
    lo, hi = 4.0, 260.0
    if _filled_area(unit_boxes, target_ratios, min_size, lo) >= target_area:
        span = lo
    else:
        for _ in range(20):
            mid = (lo + hi) / 2
            if _filled_area(unit_boxes, target_ratios, min_size, mid) < target_area:
                lo = mid
            else:
                hi = mid
        span = (lo + hi) / 2

    if _filled_area(unit_boxes, target_ratios, min_size, span) < target_area * 0.92:
        flo, fhi = _MIN_FONT, 22.0
        for _ in range(10):
            fmid = (flo + fhi) / 2
            if _filled_area(unit_boxes, target_ratios, fmid, span) < target_area:
                flo = fmid
            else:
                fhi = fmid
        min_size = (flo + fhi) / 2

    sized = []
    for (word, _, _), base_size, ratio in zip(pool, base_sizes, ratios):
        filled = min(_MAX_FONT, min_size + span * ratio)
        sized.append((word, round(base_size + sparse_blend * (filled - base_size))))
    return sized


def _draw_words(image, terms, word_limit, denominator):
    grid = [0] * _ROWS
    placed = 0
    last_size = None
    for index, (word, desired) in enumerate(_word_sizes(terms, word_limit, denominator)):
        if last_size is not None:
            desired = min(desired, last_size)
        focus = _FOCI[index] if index < len(_FOCI) else _FOCI[0]
        turn = _TURNS[index % len(_TURNS)]
        vertical = turn or (90 if index % 2 else -90)
        turns = (turn, 0, -turn) if turn else (0, vertical, -vertical)
        for size in dict.fromkeys((desired, max(16, desired * 7 // 8), max(16, desired * 3 // 4),
                                  max(16, desired * 4 // 7), 16)):
            if (mask := _word_mask(word, size)) is None:
                continue
            for angle in turns:
                oriented = mask.rotate(angle, expand=True) if angle else mask
                if (slot := _reserve(grid, oriented, focus)) is not None:
                    break
            else:
                continue
            x, y = slot
            left, top = _PLOT_LEFT + x * _CELL, _PLOT_TOP + y * _CELL
            box = (left, top, left + oriented.width, top + oriented.height)
            image.paste(_COLORS[placed % len(_COLORS)], box, oriented)
            placed += 1
            # 放不下的大词可以缩小，但不能让后续低命中词反超。
            last_size = size
            if placed >= word_limit:
                return placed
            break
    return placed


def _stamp(timestamp):
    if timestamp is None:
        return ''
    try:
        return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M')
    except (OSError, OverflowError, ValueError):
        return ''


def _draw_header(draw, detail, analyzed, engine, supports, chinese):
    small = rb.get_font(15, bold=True)
    accent = _COLORS[0]
    draw.ellipse((48, 41, 57, 50), fill=accent)
    rb.draw_text(draw, (66, 36), 'BILIBILI  /  LIVE ANALYTICS', small, accent)
    rb.draw_text(draw, (46, 58), '弹幕词云' if chinese else 'Danmu Word Cloud', rb.get_font(40, bold=True), _INK)

    medium = rb.get_font(18, bold=True)
    name = ' '.join((detail.get('uname') or '').split())
    name = ''.join(char for char in name if supports(char)).strip()
    x = 48
    if label := rb.wrap_text(draw, name, medium, 230, max_lines=1):
        rb.draw_text(draw, (x, 115), label[0], medium, _INK)
        x += round(rb.text_width(draw, label[0], medium)) + 20
    start, end = _stamp(detail.get('start_at')), _stamp(detail.get('end_at'))
    if start:
        end = end or ('至今' if chinese else 'NOW')
        rb.draw_text(draw, (x, 116), f'{start}  –  {end}', medium, _MUTED)

    rb.draw_rounded_rect(draw, (652, 38, 912, 107), radius=16, fill=_PLOT_BG, outline=_OUTLINE)
    draw.line((782, 51, 782, 93), fill=_OUTLINE, width=1)
    rb.draw_text(draw, (670, 49), '分析弹幕' if chinese else 'MESSAGES', small, _MUTED)
    rb.draw_text(draw, (800, 49), '分词引擎' if chinese else 'TOKENIZER', small, _MUTED)
    rb.draw_text(draw, (670, 73), f'{analyzed:,}', medium, _INK)
    engine_title = '内置分词' if chinese and engine == 'builtin' else engine
    rb.draw_text(draw, (800, 73), engine_title, medium, _INK)


def _draw_footer(draw, terms, denominator, chinese):
    font = rb.get_font(17, bold=True)
    title = 'TOP 5 热词' if chinese else 'TOP 5  /  MESSAGE HITS'
    rb.draw_text(draw, (48, 595), title, font, _INK)
    note = (f'字号按弹幕占比 · 基数 {denominator:,} 条' if chinese
            else f'SIZE BY MESSAGE SHARE  /  BASE {denominator:,}')
    small = rb.get_font(14, bold=True)
    rb.draw_text(draw, (912 - rb.text_width(draw, note, small), 597), note, small, _MUTED)
    for index, (word, count, _) in enumerate(terms[:5]):
        left = 48 + 174 * index
        right = left + 166
        rb.draw_rounded_rect(draw, (left, 627, right, 660), radius=16, fill=_PLOT_BG, outline=_OUTLINE)
        raw = f'{count:,} 条' if chinese else f'{count:,} msgs'
        count_x = right - 12 - rb.text_width(draw, raw, small)
        label = rb.wrap_text(draw, word, font, count_x - left - 22, max_lines=1)
        if label:
            rb.draw_text(draw, (left + 12, 632), label[0], font, _INK)
        rb.draw_text(draw, (count_x, 635), raw, small, _COLORS[index])


def render_wordcloud(detail, *, word_limit=80, stopwords=(), custom_words=(), archive_dir=None) -> Path | None:
    """生成 960 × 700 弹幕词云；没有可展示的词时返回 None。"""
    if rb.Image is None or not capabilities.can('wordcloud') or not isinstance(detail, dict) or word_limit < 1:
        return None
    rows = detail.get('danmu_rows', ())
    if not isinstance(rows, Sized):
        rows = tuple(rows)
    terms, analyzed, engine = extract_terms(rows, stopwords=stopwords, custom_words=custom_words)
    if not terms:
        return None
    total = detail.get('danmu')
    # 留存语料可能少于总弹幕；若总数缺失或小于语料，按完整语料条数计。
    denominator = max(len(rows), total) if isinstance(total, int) else len(rows)
    try:
        supports = _glyph_checker(rb.get_font(24, bold=True))
        visible = [term for term in terms if all(supports(char) for char in term[0])]
        if not visible:
            return None
        chinese = all(supports(char) for char in '弹幕词云至今分析分词引擎内置热字号按占比基数条')
        with rb.Image.new('RGB', (_WIDTH, _HEIGHT), '#ecf2f8') as image:
            draw = rb.ImageDraw.Draw(image)
            rb.draw_rounded_rect(draw, (20, 20, 939, 679), radius=28, fill='#ffffff')
            _draw_header(draw, detail, analyzed, engine, supports, chinese)
            rb.draw_rounded_rect(draw, (44, 162, 915, 576), radius=22, fill=_PLOT_BG, outline=_OUTLINE)
            for y in range(192, 558, 36):
                for x in range(73, 902, 36):
                    draw.ellipse((x, y, x + 1, y + 1), fill='#dce6f1')
            if not _draw_words(image, visible, word_limit, denominator):
                return None
            _draw_footer(draw, visible, denominator, chinese)
            return rb.save_generated_png(image, subdir='generated', prefix='wordcloud', archive_dir=archive_dir)
    except (OSError, ValueError) as error:
        store.log(None, f'弹幕词云绘制失败：{type(error).__name__}', level=3)
        return None
