# -*- encoding: utf-8 -*-
"""金榜、难图榜（Hardlist）及在线榜的跨站匹配与消息编排。"""

from collections import ChainMap, Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import math
import re
import threading
import unicodedata
from urllib.parse import quote, urljoin, urlsplit

from . import config, function, golden_clients as clients, message_custom, render, tier, utils


ALIASES = {
    'gb': 'gb', 'gist': 'gb', '金榜': 'gb',
    'hist': 'hist', 'hardlist': 'hist', '难图': 'hist', '难图榜': 'hist', '历史': 'hist',
    'hisy': 'hisy', '国外难图': 'hisy', '国外难图榜': 'hisy', '国外历史': 'hisy',
    'cnhist': 'cnhist', 'histcn': 'cnhist', '国内难图': 'cnhist', '国内难图榜': 'cnhist', '国内历史': 'cnhist',
    'online': 'online', '在线': 'online',
}
HISTORY_SOURCES = {'hist': ('hisy', 'cnhist'), 'hisy': ('hisy',), 'cnhist': ('cnhist',)}
HOSTS = {'gb': 'https://goldberries.net', 'gist': 'https://cngist.com',
         'hisy': 'https://www.hardclears.com', 'cnhist': 'https://bbs.celemiao.com'}
_SUFFIX = re.compile(r'\s*(?:\[\s*(?:f?c|v?\d+(?:\.\d+)+)\s*\]|\(\s*(?:f?c|v?\d+(?:\.\d+)+)\s*\))$', re.I)
# Hisy 给合集子图加 `[SJ]`/`[SSC24]` 前缀，CNHist 偶有 `{wip}`；去前缀版本作为别名参与跨站匹配。
_PREFIX_TAG = re.compile(r'^\s*(?:\[[^\]\s]{1,16}\]|【[^】\s]{1,16}】|\{[^}\s]{1,16}\})\s*(?=\S)')
# Hisy 写 `(Pride Ending)`，CNHist 写 `(Pride)`。
_ENDING_TAG = re.compile(r'\s+ending(\s*[)\]])\s*$', re.I)
_CLEAR_TAG = re.compile(r'[\[(]\s*(f?c)\s*[\])]\s*$', re.I)
_GREEK = re.compile(r'[\u0370-\u03ff\u1f00-\u1fff]+')
_GREEK_TO_LATIN = str.maketrans({
    'α': 'a', 'β': 'b', 'γ': 'g', 'δ': 'd', 'ε': 'e', 'ζ': 'z', 'η': 'e', 'θ': 'th',
    'ι': 'i', 'κ': 'k', 'λ': 'l', 'μ': 'm', 'ν': 'n', 'ξ': 'x', 'ο': 'o', 'π': 'p',
    'ρ': 'r', 'σ': 's', 'ς': 's', 'τ': 't', 'υ': 'u', 'φ': 'ph', 'χ': 'ch', 'ψ': 'ps', 'ω': 'o',
})
_HIST_SOURCES = frozenset(('hisy', 'cnhist'))
_YEAR = re.compile(r'\b(?:19|20)[0-9]{2}\b')
_WORD_RE = re.compile(r'[^\W_]+', re.UNICODE)
_CTRL_OR_SPACE_RE = re.compile(r'[\x00-\x20\s]')
_GB_MOD_URL_RE = re.compile(r'^https?://(?:www\.)?gamebanana\.com/mods/([0-9]{1,12})/?$', re.I)
_MOD_ID_PATH_RE = re.compile(r'/mods/([0-9]{1,12})/?', re.I)
_NUM_RE = re.compile(r'[0-9]{1,12}')
_SLUG_RE = re.compile(r'[\w][\w.-]{0,119}')
_QUALIFIER_RE = re.compile(r'\s+by\s+|[|｜]', re.I)
_DOMESTIC_CLEAR_RE = re.compile(r'\s*\[\s*f?c\s*\]\s*$', re.I)

_INDEX_LOCK = threading.Lock()
_index_cache = None
# 按数据源对象身份缓存已构造的 Entry 元组；仅单源刷新时避免全量重建 19,670 条 Entry。
_source_entry_cache = {}
_DERIVED_CACHE_LOCK = threading.Lock()
_online_lookup_cache = (None, None)
_gb_tag_names_cache = (None, None)
_player_index_cache = []


def obj(value):
    return value if isinstance(value, dict) else {}


def records(value, key=None):
    if key is not None and isinstance(value, dict):
        value = value.get(key)
    return (item for item in value if isinstance(item, dict)) if isinstance(value, list) else iter(())


def text(value):
    if value is None:
        return ''
    if type(value) is str:
        return value.strip()
    return str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ''


def url(value):
    value = text(value)
    if not value or _CTRL_OR_SPACE_RE.search(value):
        return ''
    try:
        parts = urlsplit(value)
        return value if parts.scheme in ('https', 'http') and parts.hostname and not parts.username else ''
    except ValueError:
        return ''


def mod_id(value):
    raw = text(value)
    if not raw:
        return None
    # 绝大多数数据都是标准 https://gamebanana.com/mods/<id>，单次正则直出跳过 urlsplit。
    fast = _GB_MOD_URL_RE.match(raw)
    if fast is not None:
        return int(fast[1])
    if not url(raw):
        return None
    parts = urlsplit(raw)
    if parts.hostname not in ('gamebanana.com', 'www.gamebanana.com'):
        return None
    match = _MOD_ID_PATH_RE.fullmatch(parts.path)
    return int(match[1]) if match else None


def mod_url(number):
    return f'https://gamebanana.com/mods/{number}'


def number(value):
    raw = text(value)
    return int(raw) if _NUM_RE.fullmatch(raw) else None


def site_link(source, route, identifier):
    return f'{HOSTS[source]}/{route}/{quote(text(identifier), safe="")}'


def tokens(value):
    raw = text(value)
    if not raw:
        return ()
    # ASCII 文本本身已是 NFKC 且 lower 与 casefold 等价，跳过高开销的 Unicode 归一化。
    title = raw.lower() if raw.isascii() else unicodedata.normalize('NFKC', raw).casefold()
    while title and title[-1] in ')]' and (match := _SUFFIX.search(title)) is not None:
        title = title[:match.start()]
    words = _WORD_RE.findall(title)
    if len(words) > 1 and words[0] in ('a', 'an', 'the'):
        words.pop(0)
    return tuple(words)


def normalize(value):
    return ''.join(tokens(value))


def _distance_at_most_two(left, right):
    """计算上限为 2 的编辑距离（>2 统一返回 3），采用无字典分配的 5 宽度带状 DP。"""
    m = len(left)
    n = len(right)
    diff = n - m
    if diff < -2 or diff > 2:
        return 3
    if left == right:
        return 0
    if m == 0:
        return n
    if n == 0:
        return m
    # 鸽巢下界：编辑距离 <= 2 时，前 3 个字符中必有至少 1 个落在目标串偏移 <=2 的前缀窗口内；后缀同理。
    if m >= 3:
        r_head = right[:5]
        if left[0] not in r_head[:3] and left[1] not in r_head[:4] and left[2] not in r_head:
            return 3
    if m >= 6:
        r_tail = right[-5:]
        if left[-1] not in r_tail[-3:] and left[-2] not in r_tail[-4:] and left[-3] not in r_tail:
            return 3

    # d_m2..d_p2 依次表示当前行偏移 k = j - i ∈ {-2, -1, 0, +1, +2} 对应的编辑距离。
    d_m2 = 3
    d_m1 = 3
    d_0 = 0
    d_p1 = 1 if n >= 1 else 3
    d_p2 = 2 if n >= 2 else 3
    for i in range(1, m + 1):
        ch = left[i - 1]
        j = i - 2
        if j < 0:
            n_m2 = 3
        elif j == 0:
            n_m2 = 2
        elif j <= n:
            cost = d_m2 if ch == right[j - 1] else d_m2 + 1
            up = d_m1 + 1
            n_m2 = cost if cost < up else up
        else:
            n_m2 = 3

        j = i - 1
        if j == 0:
            n_m1 = 1
        elif j <= n:
            cost = d_m1 if ch == right[j - 1] else d_m1 + 1
            up = d_0 + 1
            ins = n_m2 + 1
            n_m1 = cost if cost < up else up
            if ins < n_m1:
                n_m1 = ins
        else:
            n_m1 = 3

        j = i
        if j <= n:
            cost = d_0 if ch == right[j - 1] else d_0 + 1
            up = d_p1 + 1
            ins = n_m1 + 1
            n_0 = cost if cost < up else up
            if ins < n_0:
                n_0 = ins
        else:
            n_0 = 3

        j = i + 1
        if j <= n:
            cost = d_p1 if ch == right[j - 1] else d_p1 + 1
            up = d_p2 + 1
            ins = n_0 + 1
            n_p1 = cost if cost < up else up
            if ins < n_p1:
                n_p1 = ins
        else:
            n_p1 = 3

        j = i + 2
        if j <= n:
            cost = d_p2 if ch == right[j - 1] else d_p2 + 1
            ins = n_p1 + 1
            n_p2 = cost if cost < ins else ins
        else:
            n_p2 = 3

        if n_m2 > 2 and n_m1 > 2 and n_0 > 2 and n_p1 > 2 and n_p2 > 2:
            return 3
        d_m2, d_m1, d_0, d_p1, d_p2 = n_m2, n_m1, n_0, n_p1, n_p2

    if diff == -2:
        result = d_m2
    elif diff == -1:
        result = d_m1
    elif diff == 0:
        result = d_0
    elif diff == 1:
        result = d_p1
    else:
        result = d_p2
    return result if result <= 2 else 3


def title_score(query, query_words, title, title_words):
    if not query or not title:
        return 0
    if query == title:
        return 100
    score = 0
    len_query = len(query)
    len_title = len(title)
    position = title.find(query)
    if position == 0:
        score = 90 - (len_title - len_query)
    elif position > 0:
        cand = 80 - position
        if cand > score:
            score = cand
    if len_title < len_query and title in query and score < 70:
        score = 70
    if len(query_words) > 1:
        for word in query_words:
            if word not in title_words:
                break
        else:
            if score < 75:
                score = 75
    if score >= 55:
        return score
    max_dist = 2 if len_query > 2 else len_query - 1
    if max_dist > 0 and abs(len_query - len_title) <= max_dist:
        distance = _distance_at_most_two(query, title)
        if distance <= max_dist:
            dist_score = 60 - 5 * distance
            if dist_score > score:
                score = dist_score
    return score if score > 0 else 0


@dataclass(frozen=True)
class Entry:
    source: str
    key: str
    name: str
    author: str
    year: str
    gamebanana_id: int | None
    titles: tuple
    raw: dict
    campaign: str = ''
    campaign_titles: tuple = ()
    author_norm: str = ''
    title_keys: frozenset = frozenset()

    @property
    def primary(self):
        return self.titles[0][0]


def _greek_alias(value):
    # 仅对希腊字母段做拉丁转写（如 `Αβαδδών-City` -> `abaddon-City`），不影响原名与其他文字。
    if not _GREEK.search(value):
        return ''
    return _GREEK.sub(
        lambda match: ''.join(
            ch for ch in unicodedata.normalize('NFKD', match[0]) if unicodedata.category(ch) != 'Mn'
        ).casefold().translate(_GREEK_TO_LATIN),
        value,
    )


def _campaign_meta(source, campaign):
    camp_obj = obj(campaign)
    if not camp_obj:
        return '', ()
    if source == 'gist':
        camp_en = text(camp_obj.get('name'))
        camp_cn = text(camp_obj.get('cnName'))
        camp_name = ' / '.join(filter(None, (camp_en, camp_cn if camp_cn != camp_en else '')))
        camp_aliases = camp_obj.get('searchAliases')
        camp_names = (camp_obj.get('name'), camp_obj.get('cnName'), camp_obj.get('shortName'),
                      *(camp_aliases if isinstance(camp_aliases, list) else ()))
    else:
        camp_name = text(camp_obj.get('name'))
        camp_names = (camp_obj.get('name'),)
    campaign_titles = tuple(dict.fromkeys((''.join(words), words) for name in camp_names if (words := tokens(name))))
    return camp_name, campaign_titles


def _entry(source, raw, campaign=None, *, _camp_meta=None):
    if source == 'hisy':
        key = raw.get('slug')
        author = obj(raw.get('creator')).get('name')
        link = raw.get('gamebananaUrl')
    elif source == 'cnhist':
        key = raw.get('slug')
        author = raw.get('author')
        link = raw.get('publishUrl')
    elif source == 'gb':
        key = raw.get('id')
        author = raw.get('author_gb_name') or obj(campaign).get('author_gb_name')
        link = raw.get('url') or obj(campaign).get('url')
    elif source == 'gist':
        key = raw.get('id')
        author = raw.get('author') or obj(campaign).get('author')
        link = raw.get('url') if mod_id(raw.get('url')) else obj(campaign).get('gameBananaUrl')
    else:
        key = raw.get('weg_id')
        author = raw.get('author')
        link = raw.get('page_url')
    key_text = text(key)
    if not key_text:
        return None
    aliases = raw.get('searchAliases')
    base_names = (raw.get('name'), raw.get('cnName'), *(aliases if isinstance(aliases, list) else ()))
    names = list(base_names)
    for item in base_names:
        if isinstance(item, str) and item:
            if _PREFIX_TAG.match(item):
                names.append(_PREFIX_TAG.sub('', item))
    if source in _HIST_SOURCES:
        for item in list(names):
            if isinstance(item, str) and _ENDING_TAG.search(item):
                names.append(_ENDING_TAG.sub(r'\1', item))
    for item in list(names):
        if isinstance(item, str) and not item.isascii():
            alias = _greek_alias(item)
            if alias:
                names.append(alias)
    titles = tuple(dict.fromkeys((''.join(words), words) for name in names if (words := tokens(name))))
    if not titles:
        return None
    if _camp_meta is not None:
        camp_name, campaign_titles = _camp_meta
    else:
        camp_name, campaign_titles = _campaign_meta(source, campaign)
    date = text(raw.get('releaseDate') or raw.get('date_created') or raw.get('createdAt'))
    if not date and (created := number(raw.get('created_at'))) and created < 10_000_000_000:
        date = datetime.fromtimestamp(created, timezone.utc).strftime('%Y')
    year = _YEAR.search(date) if date else None
    author_text = text(author)
    return Entry(
        source,
        key_text,
        text(raw.get('name') or raw.get('cnName')),
        author_text,
        year[0] if year else '',
        mod_id(link),
        titles,
        raw,
        camp_name,
        campaign_titles,
        normalize(author_text) if author_text else '',
        frozenset(title for title, _ in titles),
    )


def _word_matches(q_word, target_words):
    q_len = len(q_word)
    if q_len < 3:
        return q_word in target_words
    for t_word in target_words:
        if q_word == t_word or t_word.startswith(q_word) or (len(t_word) >= 3 and q_word.startswith(t_word)):
            return True
    return False


def _campaign_score(rem_query, rem_words, camp, camp_words):
    if len(camp) <= 2 and camp.isascii():
        if rem_query == camp:
            return 100
        return 90 if camp in rem_words else 0
    score = title_score(rem_query, rem_words, camp, camp_words)
    if rem_words:
        hits = 0
        long_hit = False
        for word in rem_words:
            if _word_matches(word, camp_words):
                hits += 1
                if len(word) >= 3:
                    long_hit = True
        if hits == len(rem_words):
            score = max(score, 75 + min(15, round(15 * hits / max(1, len(camp_words)))))
        elif hits > 0 and long_hit:
            score = max(score, 45 + round(25 * hits / max(len(rem_words), len(camp_words))))
    return score


def _cached_title_score(query, words, title, title_words, cache):
    if cache is None:
        return title_score(query, words, title, title_words)
    w_key = words if isinstance(words, tuple) else tuple(words)
    tw_key = title_words if isinstance(title_words, tuple) else tuple(title_words)
    key = (query, w_key, title, tw_key)
    val = cache.get(key)
    if val is None:
        val = title_score(query, w_key, title, tw_key)
        cache[key] = val
    return val


def _cached_campaign_score(query, words, camp, camp_words, cache):
    if cache is None:
        return _campaign_score(query, words, camp, camp_words)
    w_key = words if isinstance(words, tuple) else tuple(words)
    cw_key = camp_words if isinstance(camp_words, tuple) else tuple(camp_words)
    key = (query, w_key, camp, cw_key)
    val = cache.get(key)
    if val is None:
        val = _campaign_score(query, w_key, camp, cw_key)
        cache[key] = val
    return val


def _score_entry(
    entry,
    query,
    words,
    author,
    year,
    *,
    extra_words=(),
    strict_author=True,
    _camp_qual_cache=None,
    _camp_pure_cache=None,
    _check_multi_words=True,
    _ts_cache=None,
    _camp_score_cache=None,
):
    entry_author = entry.author_norm
    author_match = bool(author and entry_author and author in entry_author)
    camp_qualifier = 0
    if author and not strict_author and entry.campaign_titles:
        camp_titles = entry.campaign_titles
        if _camp_qual_cache is not None and camp_titles in _camp_qual_cache:
            camp_qualifier = _camp_qual_cache[camp_titles]
        else:
            q_extra = extra_words or (author,)
            camp_qualifier = max(
                _campaign_score(author, q_extra, camp, camp_words)
                for camp, camp_words in camp_titles
            )
            if _camp_qual_cache is not None:
                _camp_qual_cache[camp_titles] = camp_qualifier
    if strict_author:
        if author and entry_author and not author_match:
            return 0
    elif author and not author_match and camp_qualifier < 70:
        return 0
    if year and entry.year and year != entry.year:
        return 0
    base_map = 0
    exact_title = False
    for title, title_words in entry.titles:
        if query == title:
            base_map = 100
            exact_title = True
            break
        s = _cached_title_score(query, words, title, title_words, _ts_cache)
        if s > base_map:
            base_map = s
    score = 125 if exact_title else base_map
    if score < 125 and entry.campaign_titles:
        camp_titles = entry.campaign_titles
        len_query = len(query)
        has_multi_words = _check_multi_words and len(words) >= 2
        for title, title_words in entry.titles:
            if has_multi_words:
                map_words = []
                raw_rem = []
                for word in words:
                    if _word_matches(word, title_words):
                        map_words.append(word)
                    else:
                        raw_rem.append(word)
                if map_words and raw_rem:
                    rem_words = [word for word in raw_rem if word not in ('a', 'an', 'the')] or raw_rem
                    part_map = _cached_title_score(''.join(map_words), tuple(map_words), title, title_words, _ts_cache)
                    if part_map > 0:
                        rem_query = ''.join(rem_words)
                        rem_tuple = tuple(rem_words)
                        rem_len = len(rem_words)
                        for camp, camp_words in camp_titles:
                            camp_best = _cached_campaign_score(
                                rem_query, rem_tuple, camp, camp_words, _camp_score_cache,
                            )
                            hits = sum(1 for word in rem_words if _word_matches(word, camp_words))
                            if camp_best >= 70 or hits == rem_len:
                                cand = 80 + (part_map + camp_best) // 5
                                if cand > score:
                                    score = cand
                            elif camp_best >= 50:
                                cand = 85 + round(15 * hits / max(rem_len, len(camp_words)))
                                if cand > score:
                                    score = cand
            len_title = len(title)
            if len_title < len_query and (len_title >= 2 or ord(title[0]) > 127):
                pos = query.find(title)
                if pos >= 0:
                    rem = query[:pos] + query[pos + len_title:]
                    if rem:
                        rem_tuple = (rem,)
                        camp_best = max(_cached_title_score(rem, rem_tuple, camp, camp_words, _ts_cache)
                                        for camp, camp_words in camp_titles)
                        if camp_best >= 70:
                            cand = 80 + (100 + camp_best) // 5
                            if cand > score:
                                score = cand
        if score < 55:
            if _camp_pure_cache is not None and camp_titles in _camp_pure_cache:
                pure_camp = _camp_pure_cache[camp_titles]
            else:
                pure_camp = max(title_score(query, words, camp, camp_words) for camp, camp_words in camp_titles)
                if _camp_pure_cache is not None:
                    _camp_pure_cache[camp_titles] = pure_camp
            if pure_camp >= 75 and score < 40:
                score = 40
    if entry_author:
        if author_match:
            if score:
                score += 10
        elif query.endswith(entry_author) and len(query) > len(entry_author):
            short = query[:-len(entry_author)]
            if short in entry.title_keys and score < 120:
                score = 120
    if score and camp_qualifier >= 70:
        score += 10
    if score and year and entry.year == year:
        score += 8
    return score


def _clear_tag(name):
    # 难图站把 Clear / Full Clear 拆成 `[C]`/`[FC]` 两条；无标记返回 None。
    match = _CLEAR_TAG.search(name)
    return match[1].casefold() if match else None


def _same_hist_map(left, right):
    """两个难图站之间的同图判定：作者名常写法不同或挂合集账号，同一 mod 下同名即同图。"""
    if left.gamebanana_id and left.gamebanana_id == right.gamebanana_id:
        return True
    # 合集子图与单独发布版 mod 号不同，靠同作者 + 合集前缀确认。
    return bool(left.author and left.author_norm == right.author_norm
                and (_PREFIX_TAG.match(left.name) or _PREFIX_TAG.match(right.name)))


def _same_map(left, right):
    if left.source == right.source:
        return left.key == right.key
    left_keys = left.title_keys or frozenset(x[0] for x in left.titles)
    right_keys = right.title_keys or frozenset(x[0] for x in right.titles)
    if {left.source, right.source} == _HIST_SOURCES:
        # 无标记条目视作普通通关（[C]），只配无标记或 [C]，不配 [FC]。
        if (_clear_tag(left.name) or 'c') != (_clear_tag(right.name) or 'c'):
            return False
        if (left_keys & right_keys) and _same_hist_map(left, right):
            return True
    if left.gamebanana_id and right.gamebanana_id and left.gamebanana_id != right.gamebanana_id:
        return False
    same_mod = left.gamebanana_id and left.gamebanana_id == right.gamebanana_id
    same_author = bool(left.author and right.author and left.author_norm == right.author_norm)
    same_title = left.primary == right.primary
    if not same_title:
        if not (same_mod or same_author):
            return False
        if not (left_keys & right_keys):
            return False
    if left.author and right.author and not same_author:
        # WEGFan 是投稿者，不能拿图包发布账号与单图作者比对。
        if not (same_mod and 'weg' in (left.source, right.source)):
            return False
    return bool(same_mod) or not (left.year and right.year and abs(int(left.year) - int(right.year)) > 1)


class TitleIndex:
    def __init__(self, entries, *, _by_source=None):
        entries_tuple = tuple(entries)
        self.entries = entries_tuple
        by_name = defaultdict(list)
        by_mod = defaultdict(list)
        by_key = {}
        need_source = _by_source is None
        by_source_lists = defaultdict(list) if need_source else None
        for entry in entries_tuple:
            titles = entry.titles
            if len(titles) == 1:
                by_name[titles[0][0]].append(entry)
            else:
                for name in entry.title_keys or {t for t, _ in titles}:
                    by_name[name].append(entry)
            gb_id = entry.gamebanana_id
            if gb_id is not None:
                by_mod[gb_id].append(entry)
            by_key[entry.source, entry.key] = entry
            if need_source:
                by_source_lists[entry.source].append(entry)
        self.by_name = by_name
        self.by_mod = by_mod
        self.by_key = by_key
        self.by_source = _by_source if not need_source else {
            src: tuple(items) for src, items in by_source_lists.items()
        }
        self._camp_word_index = None

    def _get_camp_word_index(self):
        """惰性构建带图包条目的 3 字符词前缀倒排表，用于无损加速多词图包组合匹配。"""
        idx = self._camp_word_index
        if idx is not None:
            return idx
        built = defaultdict(list)
        for entry in self.entries:
            if not entry.campaign_titles:
                continue
            keys = set()
            for _, title_words in entry.titles:
                for word in title_words:
                    keys.add(word if len(word) < 3 else word[:3])
            for key in keys:
                built[key].append(entry)
        self._camp_word_index = built
        return built

    def related(self, anchor, source):
        if anchor.source == source:
            return anchor
        matches = {}
        for name, _ in anchor.titles:
            for candidate in self.by_name.get(name, ()):
                if candidate.source == source and _same_map(anchor, candidate):
                    matches[candidate.key] = candidate
        if len(matches) > 1:
            strong = [x for x in matches.values() if (anchor.gamebanana_id and x.gamebanana_id == anchor.gamebanana_id)
                      or (anchor.author and x.author_norm == anchor.author_norm)]
            return strong[0] if len(strong) == 1 else None
        if not matches and source == 'weg' and anchor.gamebanana_id is not None:
            # 有独立发布页的子图可按 mod ID 直连；图包 URL 不当作该子图页面。
            direct = mod_id(anchor.raw.get('url') or anchor.raw.get('publishUrl') or anchor.raw.get('gamebananaUrl'))
            if direct == anchor.gamebanana_id:
                return next((x for x in self.by_mod.get(direct, ()) if x.source == 'weg'), None)
        return next(iter(matches.values()), None)


class _MergedTitleIndex:
    """增量覆盖视图：合并少量在线搜索条目时避免复制并重建 19,670 条 TitleIndex。"""

    def __init__(self, base, extra_entries):
        self._base = base
        overrides = {}
        extra_by_name = defaultdict(list)
        extra_by_mod = defaultdict(list)
        for entry in extra_entries:
            overrides[entry.source, entry.key] = entry
        for entry in overrides.values():
            seen_names = set()
            for name, _ in entry.titles:
                if name not in seen_names:
                    seen_names.add(name)
                    extra_by_name[name].append(entry)
            if entry.gamebanana_id is not None:
                extra_by_mod[entry.gamebanana_id].append(entry)
        self._overrides = overrides
        self._extra_by_name = extra_by_name
        self._extra_by_mod = extra_by_mod
        self.by_key = ChainMap(overrides, base.by_key)
        self._entries_cache = None
        self._by_mod_cache = None

    @property
    def entries(self):
        if self._entries_cache is None:
            overrides = self._overrides
            merged = [e for e in self._base.entries if (e.source, e.key) not in overrides]
            merged.extend(overrides.values())
            self._entries_cache = tuple(merged)
        return self._entries_cache

    @property
    def by_mod(self):
        if self._by_mod_cache is None:
            overrides = self._overrides
            merged = defaultdict(list)
            for gb_id, items in self._base.by_mod.items():
                kept = [e for e in items if (e.source, e.key) not in overrides]
                if kept:
                    merged[gb_id] = kept
            for gb_id, items in self._extra_by_mod.items():
                merged[gb_id] = list(merged.get(gb_id, ())) + list(items)
            self._by_mod_cache = merged
        return self._by_mod_cache

    def related(self, anchor, source):
        if anchor.source == source:
            return anchor
        overrides = self._overrides
        matches = {}
        for name, _ in anchor.titles:
            for candidate in self._base.by_name.get(name, ()):
                if candidate.source == source and (candidate.source, candidate.key) not in overrides:
                    if _same_map(anchor, candidate):
                        matches[candidate.key] = candidate
            for candidate in self._extra_by_name.get(name, ()):
                if candidate.source == source and _same_map(anchor, candidate):
                    matches[candidate.key] = candidate
        if len(matches) > 1:
            strong = [x for x in matches.values() if (anchor.gamebanana_id and x.gamebanana_id == anchor.gamebanana_id)
                      or (anchor.author and x.author_norm == anchor.author_norm)]
            return strong[0] if len(strong) == 1 else None
        if not matches and source == 'weg' and anchor.gamebanana_id is not None:
            direct = mod_id(anchor.raw.get('url') or anchor.raw.get('publishUrl') or anchor.raw.get('gamebananaUrl'))
            if direct == anchor.gamebanana_id:
                for candidate in self._extra_by_mod.get(direct, ()):
                    if candidate.source == 'weg':
                        return candidate
                for candidate in self._base.by_mod.get(direct, ()):
                    if candidate.source == 'weg' and (candidate.source, candidate.key) not in overrides:
                        return candidate
        return next(iter(matches.values()), None)


def _parse_rank_query(query):
    qualifier_match = _QUALIFIER_RE.search(query)
    if qualifier_match:
        title = query[:qualifier_match.start()]
        extra = query[qualifier_match.end():]
        strict_author = qualifier_match.group(0).strip().lower() == 'by'
    else:
        title, extra, strict_author = query, '', True
    year = _YEAR.search(extra) if extra else None
    extra_clean = _YEAR.sub('', extra) if extra else ''
    author = normalize(extra_clean) if extra_clean else ''
    extra_words = tokens(extra_clean) if extra_clean else ()
    words = tokens(title)
    combined = ''.join(words)
    return combined, words, author, year[0] if year else '', extra_words, strict_author


def _select_ranked_entries(scored, sources):
    source_rank = {source: idx for idx, source in enumerate(sources)}
    scored.sort(key=lambda x: (-x[0], source_rank[x[1].source], not x[1].author, x[1].name.casefold(), x[1].key))
    best = []
    for score, entry in scored:
        if best and ((len(best) == 1 and best[0][0] - score >= 8) or best[0][0] - score >= 20):
            break
        if any(_same_map(entry, previous) for _, previous in best):
            continue
        # 没有作者/发布页的跨站同名条目不能成为额外一票。
        if not entry.author and not entry.gamebanana_id and any(x.primary == entry.primary for _, x in best):
            if any(x.source != entry.source and x.primary == entry.primary for _, x in best):
                continue
        best.append((score, entry))
        if len(best) == 10:
            break
    return [entry for _, entry in best]


def _score_index_entries(index, query, sources):
    combined, words, author, year_str, extra_words, strict_author = _parse_rank_query(query)
    camp_qual_cache = {}
    camp_pure_cache = {}
    ts_cache = {}
    camp_score_cache = {}
    ctx = (combined, words, author, year_str, extra_words, strict_author, camp_qual_cache, camp_pure_cache)
    if not combined:
        return [], ctx

    source_set = set(sources)
    scored = []
    by_source = getattr(index, 'by_source', None)
    if by_source is not None:
        entries_iter = (entry for src in sources for entry in by_source.get(src, ()))
    else:
        entries_iter = (entry for entry in index.entries if entry.source in source_set)
    for entry in entries_iter:
        score = _score_entry(
            entry, combined, words, author, year_str,
            extra_words=extra_words, strict_author=strict_author,
            _camp_qual_cache=camp_qual_cache, _camp_pure_cache=camp_pure_cache,
            _ts_cache=ts_cache, _camp_score_cache=camp_score_cache,
        )
        if score:
            scored.append((score, entry))
    return scored, ctx


def rank_maps(index, query, sources):
    """返回唯一地图或最多十个歧义候选（两排五列）；不把同包不同地图当作同名图。"""
    scored, _ctx = _score_index_entries(index, query, sources)
    return _select_ranked_entries(scored, sources)


def _weg_index():
    """直接复用 function 的单次加载内存索引，不再在 golden 模块重复读盘与常驻第二份副本。"""
    result = function.load_index(allow_fetch=False)
    data = result.get('data') if isinstance(result, dict) else None
    return data if isinstance(data, dict) else {}


def _cached_source_entries(source_name, snapshot, builder):
    cached = _source_entry_cache.get(source_name)
    if cached is not None and cached[0] is snapshot:
        return cached[1]
    built = tuple(entry for entry in builder() if entry is not None)
    _source_entry_cache[source_name] = (snapshot, built)
    return built


def get_index():
    global _index_cache
    with _INDEX_LOCK:
        snapshots = (_weg_index().get('items'), clients.gb_maps(), clients.gist_catalog(),
                     clients.hisy_maps(), clients.cnhist_maps())
        if _index_cache and all(x is y for x, y in zip(snapshots, _index_cache[0])):
            return _index_cache[1]
        weg, gb, gist, hisy, cn = snapshots

        def build_gb():
            camp_meta_cache = {}
            out = []
            for x in records(gb, 'maps'):
                camp = obj(x.get('campaign'))
                cid = camp.get('id') if camp else None
                if cid is not None:
                    meta = camp_meta_cache.get(cid)
                    if meta is None:
                        meta = _campaign_meta('gb', camp)
                        camp_meta_cache[cid] = meta
                else:
                    meta = _campaign_meta('gb', camp) if camp else ('', ())
                entry = _entry('gb', x, camp, _camp_meta=meta)
                if entry is not None:
                    out.append(entry)
            return out

        def build_gist():
            campaigns = {}
            camp_meta_cache = {}
            for c in records(gist, 'campaigns'):
                cid = text(c.get('id'))
                campaigns[cid] = c
                camp_meta_cache[cid] = _campaign_meta('gist', c)
            out = []
            for x in records(gist, 'maps'):
                cid = text(x.get('campaignId'))
                camp = campaigns.get(cid)
                meta = camp_meta_cache.get(cid, ('', ()))
                entry = _entry('gist', x, camp, _camp_meta=meta)
                if entry is not None:
                    out.append(entry)
            return out

        gb_entries = _cached_source_entries('gb', gb, build_gb)
        gist_entries = _cached_source_entries('gist', gist, build_gist)
        hisy_entries = _cached_source_entries(
            'hisy', hisy, lambda: (_entry('hisy', x) for x in records(hisy, 'maps')),
        )
        cn_entries = _cached_source_entries(
            'cnhist', cn, lambda: (_entry('cnhist', x) for x in records(cn, 'maps')),
        )
        weg_entries = _cached_source_entries(
            'weg',
            weg,
            lambda: (_entry('weg', x) for x in records(weg) if text(x.get('item_type', 'Mod')).casefold() == 'mod'),
        )
        by_source = {
            'gb': gb_entries,
            'gist': gist_entries,
            'hisy': hisy_entries,
            'cnhist': cn_entries,
            'weg': weg_entries,
        }
        index = TitleIndex((*gb_entries, *gist_entries, *hisy_entries, *cn_entries, *weg_entries), _by_source=by_source)
        _index_cache = snapshots, index
        return index


def _live_maps(title):
    return [entry for raw in records(clients.gb_search(title), 'maps')
            if (entry := _entry('gb', raw, obj(raw.get('campaign')))) is not None]


def parse_argument(argument):
    parsed = utils.parse_command(argument, allow_no_prefix=True, ignore_case=True)
    command = parsed['command_name']
    if command in ('id', '编号'):
        return 'id', parsed['command_argument'].strip()
    if command in ('player', '玩家'):
        return 'player', parsed['command_argument'].strip()
    return 'title', argument.strip()


def parse_id(argument):
    if (numeric := number(argument)) is not None:
        return 'number', numeric
    if (gamebanana := mod_id(argument)) is not None:
        return 'mod', gamebanana
    if url(argument):
        parts = urlsplit(argument)
        path = parts.path.rstrip('/').split('/')
        host = parts.hostname.removeprefix('www.')
        for source, base in HOSTS.items():
            if host != urlsplit(base).hostname.removeprefix('www.') or len(path) != 3:
                continue
            if source in ('hisy', 'cnhist') and path[1] == 'maps':
                return source, path[2]
            if source in ('gb', 'gist') and path[1] == 'map' and (site_id := number(path[2])) is not None:
                return source, site_id
        if host == 'bbs.celemiao.com' and len(path) == 4 and path[1:3] == ['hist', 'maps']:
            return 'cnhist', path[3]
    if _SLUG_RE.fullmatch(argument):
        return 'slug', argument
    return '', None


# goldberries 前端的 GV 枚举：完整主类别及常用变体。
_COLLECTIBLES = {
    '0': '金草莓', '1': '银草莓', '2': '草莓', '3': '月莓', '4': '飞行金草莓', '7': '水晶心',
    '5': '铂金草莓', '6': '磁带', '10': '竞速草莓', '13': '特殊草莓', '14': '其它',
}
_COLLECTIBLE_VARIANTS = {
    ('2', '9'): '蓝莓', ('3', '14'): '软盘', ('4', '3'): '飞行银草莓', ('7', '1'): '红心', ('7', '2'): '黄心',
    ('14', '1'): '钥匙', ('14', '3'): '山顶宝石',
}


def collectibles(rows):
    counts = Counter()
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, (tuple, list)) or len(row) != 5:
            continue
        kind, variant, note, count, _global = map(text, row)
        if not kind:
            continue
        label = _COLLECTIBLE_VARIANTS.get((kind, variant)) or _COLLECTIBLES.get(kind, '其它')
        if note:
            label = f'{label}（{note}）'
        counts[label] += 1 if not count else (number(count) or 0)
    return ' · '.join(f'{label} ×{count}' for label, count in counts.items() if count)


def _detail_key(entry):
    return f'clst:cell:{entry.key}' if entry else ''


def _weg_link(entry):
    return f'{config.wegfan_origin}/submissions/detail/{quote(entry.key, safe="")}/{quote(entry.name, safe="")}'


def _gb_tag_names(dictionary):
    """按标签字典对象身份缓存扁平查找表，避免每次展示卡片重复遍历。"""
    global _gb_tag_names_cache
    with _DERIVED_CACHE_LOCK:
        if _gb_tag_names_cache[0] is dictionary:
            return _gb_tag_names_cache[1]
    names = {}
    for category in records(dictionary, 'categories'):
        for tag in records(category, 'tags'):
            for value in records(tag, 'values'):
                names[text(value.get('id'))] = (text(category.get('name')), text(tag.get('short') or tag.get('name')),
                                                text(value.get('name')))
    with _DERIVED_CACHE_LOCK:
        _gb_tag_names_cache = (dictionary, names)
    return names


def _gb_tag_groups(challenges, cache_only):
    ids = [x['id'] for x in challenges if number(x.get('id')) is not None]
    if not ids:
        return {}
    if cache_only:
        clients.schedule_gb_tags(ids)
    dictionary = clients.gb_tag_dict()
    if not dictionary:
        return {}
    names = _gb_tag_names(dictionary)
    groups = defaultdict(lambda: defaultdict(list))
    counts = records(clients.gb_tag_counts(ids, cache_only=cache_only), 'counts')
    for item in sorted(counts, key=lambda x: -(number(x.get('count')) or 0)):
        labels = names.get(text(item.get('tag_value_id')))
        if labels:
            category, tag, label = labels
            negative = '-' if number(item.get('negative')) else ''
            groups[text(item.get('challenge_id'))][category].append(f'{negative}{tag} {label} ×{item.get("count", 0)}')
    order = ('Meta', 'Gameplay', 'Misc')
    return {key: {category: entries[category] for category in (*order, *entries) if category in entries}
            for key, entries in groups.items()}


def _make_golden_card(index, gb, anchor, *, tags_cache_only=False):
    gb = obj(gb)
    campaign = obj(gb.get('campaign'))
    if gb and (resolved := _entry('gb', gb, campaign)):
        anchor = resolved
    if not anchor:
        return {}
    gist = index.related(anchor, 'gist')
    weg = index.related(anchor, 'weg')
    if not gb and not gist:
        return {}
    gist_indexes = obj(clients.gist_indexes()) if gist else {}
    domestic_maps = gist_indexes.get('challenges_by_map', {})
    gist_campaign = obj(gist_indexes.get('campaigns_by_id', {}).get(number(gist.raw.get('campaignId')))) if gist else {}
    campaign_name = text(campaign.get('name') or gist_campaign.get('name'))
    chinese = text(gist_campaign.get('cnName'))
    if chinese and chinese != campaign_name:
        campaign_name = ' / '.join(filter(None, (campaign_name, chinese)))
    challenges = list(records(gb, 'challenges'))
    tags = _gb_tag_groups(challenges, tags_cache_only) if challenges else {}

    def foreign_name(challenge):
        """段名：label 优先；单挑战图的 Golden Berry 之类不重复显示。"""
        label = text(challenge.get('label'))
        if label:
            return label
        objective = text(obj(challenge.get('objective')).get('name'))
        return '' if objective in ('', 'Golden Berry') else objective

    def sort_key(raw, tier_value):
        """按 Tier 数值降序；未定档等无档位的排最后。"""
        number = tier.tier_number(tier_value)
        return (number is None, -(number or 0))

    def domestic_name(challenge):
        """国内挑战名已含段号，去掉末尾的 [C]/[FC]，纯 C/FC 不显示。"""
        name = _DOMESTIC_CLEAR_RE.sub('', text(challenge.get('name'))).strip()
        return '' if name.upper() in ('', 'C', 'FC') else name

    foreign_src = sorted(
        [x for x in challenges if not x.get('is_rejected')],
        key=lambda x: sort_key(x, obj(x.get('difficulty')).get('sort')),
    )
    domestic_src = sorted(
        domestic_maps.get(number(gist.key), ()) if gist else (),
        key=lambda x: sort_key(x, x.get('tier')),
    )
    foreign = [{
        'tier': tier.format_gb_tier(obj(x.get('difficulty')).get('sort')),
        'type': 'FC' if x.get('requires_fc') else 'C',
        'count': len({player for run in records(x, 'submissions') if run.get('is_verified')
                      and (player := number(run.get('player_id')) or -(number(run.get('id')) or 0))}),
        'name': foreign_name(x),
        'likes': number(x.get('likes')),
        'tags': tags.get(text(x.get('id')), {}),
    } for x in foreign_src]
    domestic = [{
        'tier': tier.format_gist_tier(x.get('tier')),
        'type': 'FC' if text(x.get('type')).upper() == 'FC' else 'C',
        'count': number(x.get('clearCount')) or 0,
        'name': domestic_name(x),
    } for x in domestic_src]
    if not foreign and not domestic:
        return {}
    links = []
    if weg:
        links.append(('地图链接', _weg_link(weg)))
    if number(gb.get('id')) is not None and foreign:
        links.append(('GB链接', site_link('gb', 'map', gb['id'])))
    if gist and domestic:
        links.append(('gist链接', site_link('gist', 'map', gist.key)))
    card_mod_id = (mod_id(gb.get('url')) or mod_id(campaign.get('url'))
                   or (mod_id(gist.raw.get('url')) if gist else 0)
                   or mod_id(gist_campaign.get('gameBananaUrl')))
    return {
        'title': text(gb.get('name')) or anchor.name,
        'mod_url': (url(gb.get('url')) or url(campaign.get('url')) or
                    (url(gist.raw.get('url')) if gist else '') or url(gist_campaign.get('gameBananaUrl'))),
        'mod_id': card_mod_id,
        'campaign': campaign_name,
        'author': text(gb.get('author_gb_name')) or (weg.author if weg else '') or anchor.author,
        'collectibles': collectibles(gb.get('collectibles')),
        'golden_changes': text(gb.get('golden_changes')),
        'gb': foreign, 'gist': domestic, 'links': links,
        # 有 GameBanana id 就点按钮直接等价 .clst id <id>，否则退回 WEGFan 详情。
        'detail': f'clst:id:{card_mod_id}' if card_mod_id else _detail_key(weg),
    }


def _pack_card(index, campaign, gamebanana, *, cache_only):
    key = number(campaign.get('id'))
    if key is None:
        return {}
    detail = obj(clients.gb_campaign(key, cache_only=cache_only))
    count = number(campaign.get('map_count'))
    if isinstance(detail.get('maps'), list):
        count = len(detail['maps'])
    if count is None:
        # 纯数字直查已用掉 map + campaign 两次额度；目录索引按同一图包计数。
        count = sum(1 for x in index.entries if x.source == 'gb' and
                    number(x.raw.get('campaign_id') or obj(x.raw.get('campaign')).get('id')) == key) or None
    if count is None and cache_only:
        clients.schedule_gb_campaign(key)
    weg = next((x for x in index.by_mod.get(gamebanana, ()) if x.source == 'weg'), None)
    icon = text(detail.get('icon_url') or campaign.get('icon_url'))
    return {
        'pack': True, 'title': text(campaign.get('name')), 'author': text(campaign.get('author_gb_name')),
        'map_count': count if count is not None else '暂不可用',
        'cover': url(urljoin(HOSTS['gb'], icon)) if icon else '',
        'links': [('GB图包', site_link('gb', 'campaign', key))], 'detail': _detail_key(weg),
    }


def _golden_for_entry(index, anchor, *, searched=False):
    related = index.related(anchor, 'gb')
    gb = clients.gb_map(related.key) if related else None
    return _make_golden_card(index, gb, anchor, tags_cache_only=searched)


def _golden_id(index, kind, key):
    if kind in ('gb', 'number'):
        gb, status = clients.gb_map_result(key)
        if gb:
            return 'golden', _make_golden_card(index, gb, None)
        if status != 404:
            return 'unavailable', {}
        if kind == 'gb':
            return 'golden', {}
    if kind == 'gist':
        anchor = index.by_key.get(('gist', str(key)))
        return 'golden', _golden_for_entry(index, anchor) if anchor else {}
    if kind not in ('mod', 'number'):
        return 'golden', {}
    remote = clients.gb_campaign_by_gb_url(mod_url(key))
    packs = list(records(remote, 'campaigns'))
    if remote is None:
        indexed = {}
        for entry in index.by_mod.get(key, ()):
            campaign = obj(entry.raw.get('campaign')) if entry.source == 'gb' else {}
            if mod_id(campaign.get('url')) == key and (pack_id := number(campaign.get('id'))) is not None:
                indexed[pack_id] = campaign
        packs = list(indexed.values())
    if len(packs) == 1:
        return 'golden', _pack_card(index, packs[0], key, cache_only=kind == 'number')
    matches = index.by_mod.get(key, ())
    weg = next((x for x in matches if x.source == 'weg'), None)
    if weg:
        return 'weg', weg
    local = [x for x in matches if x.source == 'gist']
    return 'golden', _make_golden_card(index, None, local[0]) if len(local) == 1 else {}


def _get_player_index(people_list):
    """按玩家列表对象身份缓存精确名/归一化名映射，将 O(N) 线性扫描降为 O(1) 哈希查表。"""
    length = len(people_list)
    with _DERIVED_CACHE_LOCK:
        for cached_obj, cached_len, by_folded, by_norm in _player_index_cache:
            if cached_obj is people_list and cached_len == length:
                return by_folded, by_norm
    by_folded = defaultdict(list)
    by_norm = defaultdict(list)
    for item in people_list:
        if not isinstance(item, dict):
            continue
        raw_name = text(item.get('name'))
        folded_name = raw_name.lower() if raw_name.isascii() else unicodedata.normalize('NFKC', raw_name).casefold()
        by_folded[folded_name].append(item)
        norm_name = normalize(raw_name)
        if norm_name:
            by_norm[norm_name].append(item)
    with _DERIVED_CACHE_LOCK:
        _player_index_cache[:] = [
            entry for entry in _player_index_cache if entry[0] is not people_list
        ][-3:]
        _player_index_cache.append((people_list, length, by_folded, by_norm))
    return by_folded, by_norm


def _find_player(people, query):
    if people is None:
        return {}
    folded = (
        query.lower() if isinstance(query, str) and query.isascii()
        else unicodedata.normalize('NFKC', query).casefold()
    )
    key = normalize(query)
    if isinstance(people, list):
        by_folded, by_norm = _get_player_index(people)
        exact = by_folded.get(folded)
        if exact and len(exact) == 1:
            return exact[0]
        if key:
            aliases = by_norm.get(key)
            if aliases and len(aliases) == 1:
                return aliases[0]
        return {}
    people = list(people)
    exact = [x for x in people if unicodedata.normalize('NFKC', text(x.get('name'))).casefold() == folded]
    if len(exact) == 1:
        return exact[0]
    aliases = [x for x in people if key and normalize(x.get('name')) == key]
    return aliases[0] if len(aliases) == 1 else {}


def _gb_player_section(stats, submissions):
    result = {}
    if (score := stats.get('weighted_score')) is not None:
        result['加权分'] = text(score)
    if (count := number(stats.get('total_count'))) is not None:
        result['地图数'] = count
    highest = []
    difficulty_tiers = {text(x.get('id')): x.get('sort') for x in records(clients.gb_difficulties(), 'difficulties')}
    for run in records(submissions, 'submissions'):
        if not run.get('is_verified') or run.get('is_obsolete'):
            continue
        challenge = obj(run.get('challenge'))
        difficulty = obj(challenge.get('difficulty'))
        difficulty_tiers[text(difficulty.get('id'))] = difficulty.get('sort')
        name = text(obj(challenge.get('map')).get('name') or obj(challenge.get('campaign')).get('name'))
        if name:
            sort_value = difficulty.get('sort')
            highest.append((tier.tier_number(sort_value) or 0, sort_value,
                            'FC' if challenge.get('requires_fc') else 'C', name))
    if highest:
        top = sorted(set(highest), key=lambda x: (-x[0], x[2], x[3]))[:3]
        result['最难'] = [(tier.format_gb_tier(sort_value), kind, name) for _, sort_value, kind, name in top]
    counts = [(number(difficulty_tiers.get(text(key))) or 0, number(value) or 0)
              for key, value in obj(stats.get('count_by_difficulty')).items() if text(key) in difficulty_tiers]
    if counts:
        by_tier = Counter()
        for level, count in counts:
            by_tier[level] += count
        result['分档'] = ' · '.join(
            f'{tier.format_gb_tier(t)}×{count}' for t, count in sorted(by_tier.items(), reverse=True)
        )
    return result


def _gist_player_section(player):
    indexes = obj(clients.gist_indexes())
    runs = indexes.get('submissions_by_player', {}).get(number(player.get('id')), ())
    challenges = indexes.get('challenges_by_id', {})
    maps = indexes.get('maps_by_id', {})
    campaigns = indexes.get('campaigns_by_id', {})
    highest = []
    for run in runs:
        challenge = obj(challenges.get(number(run.get('challengeId'))))
        course = obj(maps.get(number(challenge.get('mapId'))))
        if not course:
            course = obj(campaigns.get(number(challenge.get('campaignId'))))
        if course:
            level = challenge.get('tier')
            kind = text(challenge.get('type') or challenge.get('name'))
            highest.append((tier.tier_number(level) or 0, tier.format_gist_tier(level), kind,
                            text(course.get('cnName') or course.get('name'))))
    result = {'记录': len(runs)}
    if highest:
        _, formatted, kind, name = max(highest)
        result['最难'] = [(formatted, kind, name)]
    if live := url(player.get('bilibiliUrl')):
        result['B 站'] = live
    return result


def _record_list(value, key=None):
    if key is not None and isinstance(value, dict):
        value = value.get(key)
    return value if isinstance(value, list) else ()


def golden_player(query):
    gb = _find_player(_record_list(clients.gb_player_all(), 'players'), query)
    gist = _find_player(_record_list(clients.gist_catalog(), 'players'), query)
    sections = {}
    links = []
    if gb and (key := number(gb.get('id'))) is not None:
        result = _gb_player_section(obj(clients.gb_player_stats(key)), clients.gb_player_submissions(key))
        if result:
            sections['GB'] = result
            links.append(('GB玩家', site_link('gb', 'player', key)))
    if gist and (key := number(gist.get('id'))) is not None:
        sections['Gist'] = _gist_player_section(gist)
        links.append(('gist玩家', site_link('gist', 'player', key)))
    return {'title': text(gb.get('name') or gist.get('name')) or query, 'sections': sections, 'links': links}


_HIST_LABELS = {'hisy': 'Hisy', 'cnhist': 'CNHist'}
_HISY_CLEAR = {'CLEAR': 'Clear', 'CLEAR_VIDEO': 'Clear',
               'FULL_CLEAR': 'Full Clear', 'FULL_CLEAR_VIDEO': 'Full Clear', 'CLEAR_GB': 'Clear (Golden)'}
_HIST_COUNTS = ('Clear', 'Full Clear', 'Clear (Golden)')


def _finite(value):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _cn_kind(run):
    return 'Full Clear' if run.get('tagFc') else ('Clear (Golden)' if run.get('tagGoldenBerry') else 'Clear')


def _stars(value):
    stars = _finite(value)
    return f'{stars:g}★' if stars is not None else ''


def _hist_map_data(payload):
    return obj(obj(payload).get('map')) or obj(payload)


def hisy_section(payload):
    course = _hist_map_data(payload)
    runs = [run for run in records(course, 'runs') if run.get('verifiedStatus') == 'VERIFIED']
    if 'runs' not in course:
        runs = [run for run in records(payload, 'runs') if run.get('verifiedStatus') == 'VERIFIED']
    opinions = [value for run in runs if (value := _finite(run.get('difficultyOpinion'))) is not None]
    difficulty = _stars(course.get('stars'))
    if opinions:
        difficulty += f' ({sum(opinions) / len(opinions):.2f}★)'
    result = {'难度': difficulty}
    counts = Counter(_HISY_CLEAR.get(text(run.get('type'))) for run in runs)
    if 'runs' in course or (isinstance(payload, dict) and 'runs' in payload):
        result.update((label, counts[label]) for label in _HIST_COUNTS)
    return result


def cnhist_section(payload):
    course = _hist_map_data(payload)
    sub_tier = {'upper': '上位', 'lower': '下位'}.get(text(course.get('subTier')), '')
    result = {'难度': _stars(course.get('stars')) + sub_tier}
    up, down = number(course.get('upCount')) or 0, number(course.get('downCount')) or 0
    if votes := up + down:
        result['推荐度'] = f'{up / votes:.0%} ({up}/{votes})'
    if (rated := _stars(course.get('avgDifficultyRating'))):
        result['玩家评价难度'] = rated
    if 'runs' in payload:
        counts = Counter(_cn_kind(run) for run in records(payload, 'runs'))
        result.update((name, counts[name]) for name in _HIST_COUNTS)
        total = number(obj(payload.get('runsPagination')).get('total'))
        if total is not None and total > sum(counts.values()):
            result['统计范围'] = f'仅已取回的 {sum(counts.values())}/{total} 条记录'
    return result


def _history_card(index, mode, anchor=None, identifier=None, *, hide_detail=False):
    sources = HISTORY_SOURCES[mode]
    loaded = {}
    stale = False
    for source in sources:
        local = index.related(anchor, source) if anchor else None
        key = local.key if local else identifier
        if not key:
            continue
        if source == 'hisy':
            data = clients.hisy_map(key)
        else:
            data, stale = clients.cnhist_map_result(key)
        course = _hist_map_data(data)
        if not course.get('name'):
            continue
        entry = _entry(source, course)
        reference = anchor or (next(iter(loaded.values()))[0] if loaded else None)
        if not entry or (reference and not local and not _same_map(reference, entry)):
            continue
        loaded[source] = (entry, data)
    if not loaded:
        return {}, stale
    first, _payload = next(iter(loaded.values()))
    link = ''
    author = ''
    sections = {}
    links = []
    for source, (entry, data) in loaded.items():
        link = link or url(entry.raw.get('gamebananaUrl') or entry.raw.get('publishUrl'))
        author = author or entry.author
        sections[_HIST_LABELS[source]] = hisy_section(data) if source == 'hisy' else cnhist_section(data)
        route = 'maps' if source == 'hisy' else 'hist/maps'
        links.append(('Hisy链接' if source == 'hisy' else 'CNHist', site_link(source, route, entry.key)))
    if link:
        links.insert(0, ('Mod链接', link))
    weg = index.related(first, 'weg')
    show_detail = not hide_detail and (weg or len(loaded) > 1)
    return {
        'title': first.name, 'mod_url': link, 'mod_id': mod_id(link) or '', 'author': author,
        'sections': sections, 'links': links,
        'only': _HIST_LABELS[first.source] if mode == 'hist' and len(loaded) == 1 else '',
        'detail': f'clst:hist:detail:{first.source}:{first.key}' if show_detail else '',
        'notice': message_custom.golden_stale if stale else '',
    }, stale


def _history_ids(index, mode, kind, key):
    sources = HISTORY_SOURCES[mode]
    if kind == 'mod':
        return [x for x in index.by_mod.get(key, ()) if x.source in sources]
    for source in sources:
        if kind in (source, 'slug') and (entry := index.by_key.get((source, str(key)))):
            return [entry]
    if kind == 'number':
        return [x for x in index.entries if x.source in sources and number(x.raw.get('id')) == key]
    return []


def _hist_player_section(rows, source):
    top = []
    counts = Counter()
    for row in rows:
        if source == 'hisy':
            if row.get('verifiedStatus') != 'VERIFIED':
                continue
            kind = _HISY_CLEAR.get(text(row.get('type')))
            course = obj(row.get('map'))
        else:
            kind = _cn_kind(row)
            course = obj(row.get('map')) or row
        if not kind:
            continue
        counts[kind] += 1
        level = _finite(course.get('stars')) or 0
        name = text(course.get('name') or course.get('mapName') or course.get('slug'))
        if name:
            top.append((level, name, kind))
    result = {'记录': sum(counts.values())}
    if top:
        result['最难'] = [
            (f'{level:g}★', kind, name) for level, name, kind in sorted(set(top), reverse=True)[:3]
        ]
    result.update((label, counts[label]) for label in _HIST_COUNTS)
    return result


def hist_player(mode, query):
    sections = {}
    links = []
    title = query
    stale = False
    sources = HISTORY_SOURCES[mode]
    player_id = number(query)
    hisy_cache_only = False
    if 'cnhist' in sources and player_id is None:
        # 名字直查 CNHist 需要「用户名 → ID → 记录」；Hisy 冷查询不能变成第三次请求。
        data, stale = clients.cnhist_user_result(query, cache_only=mode == 'hist')
        player_id = number(obj(obj(data).get('data')).get('id'))
        if mode == 'hist' and player_id is None:
            data, stale = clients.cnhist_user_result(query)
            player_id = number(obj(obj(data).get('data')).get('id'))
            hisy_cache_only = player_id is not None
    if 'hisy' in sources:
        data = obj(clients.hisy_player(query, cache_only=hisy_cache_only))
        if handle := text(data.get('playerHandle')):
            title = handle
            sections['Hisy'] = _hist_player_section(records(data, 'runs'), 'hisy')
            links.append(('Hisy链接', site_link('hisy', 'players', handle)))
        elif hisy_cache_only:
            clients.schedule_hisy_player(query)
    if 'cnhist' in sources and player_id is not None:
        data, detail_stale = clients.cnhist_player_result(player_id)
        stale = stale or detail_stale
        player = obj(obj(data).get('player'))
        if name := text(player.get('username') or player.get('name')):
            title = name if not sections else title
            sections['CNHist'] = _hist_player_section(records(data, 'maps'), 'cnhist')
            if stale:
                sections['CNHist']['状态'] = message_custom.golden_stale
            links.append(('CNHist', site_link('cnhist', 'hist/players', player_id)))
    return {'title': title, 'sections': sections, 'links': links}, stale


_ONLINE_ACTIVITY_ORDER = {'带金': 0, '练习': 1, '推图': 2}


def _online_path(campaign, course):
    return ' > '.join(filter(None, (text(campaign), text(course))))


def _online_tier(level, prefix=''):
    # 保持对外旧签名兼容的同时返回混合档位与颜色键。
    del prefix
    label, _color_key, rank = tier.format_mixed_tier(level)
    return label, rank


def _gist_online_lookup():
    global _online_lookup_cache
    indexes = obj(clients.gist_indexes(cache_only=True))
    if not indexes:
        return None
    with _DERIVED_CACHE_LOCK:
        if _online_lookup_cache[0] is indexes:
            return _online_lookup_cache[1]
    maps_by_id = indexes.get('maps_by_id', {})
    campaigns_by_id = indexes.get('campaigns_by_id', {})
    maps_by_norm = defaultdict(list)
    for item in maps_by_id.values():
        for alias in (item.get('name'), item.get('cnName'), *(item.get('searchAliases') or ())):
            key = normalize(alias)
            if key:
                maps_by_norm[key].append(item)
    campaigns_by_url = {}
    campaigns_by_norm = defaultdict(list)
    for camp in campaigns_by_id.values():
        gb_url = url(camp.get('gameBananaUrl'))
        if gb_url:
            campaigns_by_url[gb_url.rstrip('/')] = camp
        for alias in (camp.get('name'), camp.get('cnName'), camp.get('shortName'), *(camp.get('searchAliases') or ())):
            key = normalize(alias)
            if key:
                campaigns_by_norm[key].append(camp)
    lookup = {
        'campaigns_by_id': campaigns_by_id,
        'challenges_by_map': indexes.get('challenges_by_map', {}),
        'multi_by_campaign': indexes.get('multi_challenges_by_campaign', {}),
        'maps_by_norm': maps_by_norm,
        'campaigns_by_url': campaigns_by_url,
        'campaigns_by_norm': campaigns_by_norm,
    }
    with _DERIVED_CACHE_LOCK:
        _online_lookup_cache = (indexes, lookup)
    return lookup


def _match_gb_to_gist(lookup, campaign, course, map_name, label, requires_fc):
    if not lookup:
        return '', '', None
    camp_url = url(campaign.get('url')).rstrip('/')
    camp_name = text(campaign.get('name'))
    campaigns_by_id = lookup['campaigns_by_id']
    matched_camp = lookup['campaigns_by_url'].get(camp_url) if camp_url else None
    if not matched_camp and camp_name:
        cands = lookup['campaigns_by_norm'].get(normalize(camp_name), ())
        if len(cands) == 1:
            matched_camp = cands[0]

    course_name = text(course.get('name') or map_name)
    matched_map = None
    if course_name:
        cands = lookup['maps_by_norm'].get(normalize(course_name), [])
        if matched_camp:
            same_camp = [m for m in cands if m.get('campaignId') == matched_camp.get('id')]
            if len(same_camp) == 1:
                matched_map = same_camp[0]
        if not matched_map and len(cands) == 1:
            matched_map = cands[0]

    cn_camp = ''
    cn_map = ''
    cn_tier = None
    if matched_map:
        camp_row = obj(campaigns_by_id.get(matched_map.get('campaignId')))
        cn_camp = text(camp_row.get('cnName') or camp_row.get('name'))
        cn_map = text(matched_map.get('cnName') or matched_map.get('name'))
        challenges = lookup['challenges_by_map'].get(matched_map.get('id'), ())
        cn_tier = _pick_cn_challenge_tier(challenges, label, requires_fc) or matched_map.get('primaryTier')
    elif matched_camp:
        cn_camp = text(matched_camp.get('cnName') or matched_camp.get('name'))
        cn_map = cn_camp
        challenges = lookup['multi_by_campaign'].get(matched_camp.get('id'), ())
        cn_tier = _pick_cn_challenge_tier(challenges, label, requires_fc)
    return cn_camp, cn_map, cn_tier


def _pick_cn_challenge_tier(challenges, label, requires_fc):
    if not challenges:
        return None
    if label:
        nl = normalize(label)
        matched = [c for c in challenges if nl and nl in normalize(c.get('name'))]
        if matched:
            return matched[0].get('tier')
    main = [
        c for c in challenges
        if 'silver' not in text(c.get('type')).casefold()
        and 'silver' not in text(c.get('name')).casefold()
    ]
    pool = main or list(challenges)
    if requires_fc:
        for c in pool:
            if 'fc' in text(c.get('type')).casefold():
                return c.get('tier')
    return pool[0].get('tier')


def _online_cn(payload):
    for row in records(payload, 'players'):
        if not (name := text(row.get('playerName'))):
            continue
        state = text(row.get('activity')).casefold()
        activity = '带金' if row.get('holdingGolden') or state == 'golden' else '练习'
        if state in ('push', 'progress', 'progression', 'pushmap', 'pushing', 'hist', 'clearing') and activity != '带金':
            activity = '推图'
        level = row.get('tier')
        badge, color_key, order = tier.format_mixed_tier(level, stars=_finite(row.get('histStars')))
        challenge = text(row.get('challengeName'))
        pos = number(row.get('position'))
        total = number(row.get('routeLength'))
        room = text(row.get('room'))
        if not room and pos is not None:
            room = f'{pos}/{total}' if total is not None else str(pos)
        yield {
            'source': 'CN',
            'name': name,
            'activity': activity,
            'path': _online_path(
                row.get('campaignCnName') or row.get('campaignName'),
                row.get('mapCnName') or row.get('mapName'),
            ),
            'challenge': challenge,
            'challenge_label': '推测挑战' if challenge else '',
            'tier': badge,
            'tier_key': color_key,
            'rank': order,
            'room': room,
            'progress_current': pos,
            'progress_total': total,
            'live_url': url(row.get('liveUrl')),
        }


def _online_gb(payload, lookup=None):
    for row in records(payload, 'players'):
        name = text(obj(row.get('player')).get('name'))
        if not name or row.get('is_online') is False:
            continue
        statuses = list(records(row, 'statuses'))
        if not statuses:
            continue
        latest = max(reversed(statuses), key=lambda x: function.parse_wegfan_time(x.get('date')))
        challenge = obj(latest.get('challenge'))
        course = obj(challenge.get('map'))
        campaign = obj(course.get('campaign')) or obj(challenge.get('campaign'))
        gb_diff = obj(challenge.get('difficulty')).get('sort')
        label = text(challenge.get('label'))
        requires_fc = bool(challenge.get('requires_fc'))
        cn_camp = cn_map = ''
        cn_tier = None
        if challenge:
            cn_camp, cn_map, cn_tier = _match_gb_to_gist(
                lookup, campaign, course, latest.get('map_name'), label, requires_fc,
            )
        badge, color_key, order = tier.format_mixed_tier(cn_tier, gb_diff)
        room_num, max_room = number(latest.get('room_number')), number(latest.get('max_room_number'))
        room = (f'{room_num}/{max_room}' if max_room is not None else str(room_num)) if room_num is not None else None
        obj_name = text(obj(challenge.get('objective')).get('name'))
        parts = []
        if obj_name and obj_name != 'Golden Berry':
            parts.append(obj_name)
        if label:
            parts.append(label)
        if challenge:
            parts.append('FC' if requires_fc else 'C')
        description = ' '.join(parts)
        camp_display = cn_camp or text(campaign.get('name'))
        map_display = cn_map or text(course.get('name') or latest.get('map_name'))
        yield {
            'source': 'GB',
            'name': name,
            'activity': '带金' if latest.get('in_golden_run') else ('练习' if challenge else '推图'),
            'path': _online_path(camp_display, map_display),
            'challenge': description,
            'challenge_label': '挑战' if description else '',
            'tier': badge,
            'tier_key': color_key,
            'rank': order,
            'room': room,
            'progress_current': room_num,
            'progress_total': max_room,
            'live_url': url(row.get('stream_url')),
        }


def online_players(include_gb):
    domestic = clients.gist_online()
    foreign = clients.gb_online() if include_gb else None
    if domestic is None and foreign is None:
        return None, ''
    lookup = _gist_online_lookup() if foreign is not None else None
    players = [*_online_cn(domestic), *_online_gb(foreign, lookup=lookup)]
    players.sort(key=lambda x: (_ONLINE_ACTIVITY_ORDER[x['activity']], -x['rank'], x['name'], x['source']))
    unavailable = '国内' if domestic is None else ('国外' if include_gb and foreign is None else '')
    return players, f'{unavailable}金榜暂不可用' if unavailable else ''


def online_argument(argument):
    words = argument.casefold().split()
    if any(word in ('help', '帮助') for word in words):
        return 'help'
    include_gb = bool(words and words[0] in ('all', '全部'))
    if include_gb:
        words.pop(0)
    page = number(words[0]) if len(words) == 1 else None
    if words and not page:
        return None
    return include_gb, page or 1


def send_online(event, include_gb, page):
    if page == 'help':
        return _send(
            event,
            lambda _data: render.render_help_topic('online'),
            lambda _data: message_custom.help_topic_text('online'),
            None,
        )
    players, notice = online_players(include_gb)
    if players is None:
        return utils.reply_message(event, message_custom.golden_unavailable)
    arguments = {'include_gb': include_gb, 'page': page,
                 'updated_at': datetime.now(timezone(timedelta(hours=8))).strftime('%H:%M:%S'), 'notice': notice}
    if page == 'jump':
        from .render import cmd_input
        pages = max(1, (len(players) + 9) // 10)
        command = '/clst online all' if include_gb else '/clst online'
        if utils.can_send_markdown(event):
            text_md = f'请输入页码 1 至 {pages}：{cmd_input(f"{command} ", "填写页码")}'
            if utils.reply_markdown(event, text_md):
                return None
        return utils.reply_message(event, f'发送 {command} <页码>，页码范围 1 至 {pages}。')
    png_bytes = render.render_online_image(players, **arguments)
    if png_bytes:
        image_ref = utils.save_online_image(png_bytes)
        if image_ref:
            if utils.can_send_markdown(event):
                board = render.render_online_keyboard(len(players), include_gb=include_gb, page=page)
                if utils.reply_markdown(event, '{{online_card}}', board, images={'online_card': image_ref}):
                    return None
            if utils.reply_image_only(event, image_ref):
                return None
    return utils.reply_long_text(event, render.format_online_page(players, **arguments))


def _send(event, render_card, format_card, data, *, images=None, **options):
    if utils.can_send_markdown(event):
        body, keyboard = render_card(data, **options)
        if utils.reply_markdown(event, body, keyboard, images=images):
            return None
    return utils.reply_long_text(event, format_card(data, **options))


def _send_map(event, card):
    pack = card.get('pack', False)
    images = {'golden_cover': card['cover']} if pack and card.get('cover') else None
    return _send(event, render.render_golden_card, render.format_golden_card, card, pack=pack, images=images)


def _send_history(event, card, stale=False):
    if not card:
        notice = message_custom.golden_unavailable if stale else message_custom.golden_no_map
        return utils.reply_message(event, notice)
    return _send(event, render.render_hist_card, render.format_hist_card, card)


def _resolve_golden(index, query):
    sources = ('gb', 'gist', 'weg')
    base_scored, q_ctx = _score_index_entries(index, query, sources)
    ranked = _select_ranked_entries(list(base_scored), sources)
    if ranked and index.related(ranked[0], 'gb'):
        return index, ranked, False
    remote = _live_maps(_QUALIFIER_RE.split(query, maxsplit=1)[0].strip())
    if remote:
        # 仅对少量实时搜索结果评分并与既有候选增量合并，无需复制重建 19,670 条 TitleIndex。
        merged_index = _MergedTitleIndex(index, remote)
        override_keys = set(merged_index._overrides.keys())
        combined_scored = [
            pair for pair in base_scored if (pair[1].source, pair[1].key) not in override_keys
        ]
        combined_q, words, author, year_str, extra_words, strict_author, camp_qual_cache, camp_pure_cache = q_ctx
        source_set = set(sources)
        for entry in merged_index._overrides.values():
            if entry.source not in source_set:
                continue
            score = _score_entry(
                entry, combined_q, words, author, year_str,
                extra_words=extra_words, strict_author=strict_author,
                _camp_qual_cache=camp_qual_cache, _camp_pure_cache=camp_pure_cache,
            )
            if score:
                combined_scored.append((score, entry))
        index = merged_index
        ranked = _select_ranked_entries(combined_scored, sources)
    # WEGFan 只补充链接和基础信息，不把未收录到任一金榜的图当作可选项。
    ranked = [entry for entry in ranked if entry.source != 'weg' or
              index.related(entry, 'gb') or index.related(entry, 'gist')]
    return index, ranked, True


def _unique_entries(entries):
    unique = []
    for entry in entries:
        if not any(_same_map(entry, prior) for prior in unique):
            unique.append(entry)
        if len(unique) == 5:
            break
    return unique


def reply_for_entry(event, mode, entry, *, index=None, searched=False):
    if index is None:
        index = get_index()
    if mode == 'gb':
        return _send_map(event, _golden_for_entry(index, entry, searched=searched))
    return _send_history(event, *_history_card(index, mode, entry))


def detail(event, source, key, reply_weg):
    index = get_index()
    entry = index.by_key.get((source, key))
    if source == 'weg':
        if entry:
            return reply_weg(event, entry.raw)
        return utils.reply_message(event, message_custom.golden_no_map)
    if entry and (weg := index.related(entry, 'weg')):
        return reply_weg(event, weg.raw)
    return _send_history(event, *_history_card(index, source, entry, key, hide_detail=True))


def _send_topic_help(event, mode):
    topic = 'golden' if mode == 'gb' else 'hist'
    return _send(
        event,
        lambda _data: render.render_help_topic(topic),
        lambda _data: message_custom.help_topic_text(topic),
        None,
    )


def _resolve_history(index, mode, query):
    sources = HISTORY_SOURCES[mode]
    ranked = rank_maps(index, query, sources)
    if ranked:
        return ranked
    # 难图榜仅含英文名，直接未命中时借用 gist/gb/weg 的中文译名与别名桥接。
    bridged = []
    for entry in rank_maps(index, query, (*sources, 'gist', 'gb', 'weg')):
        if entry.source in sources:
            target = entry
        else:
            target = next((rel for src in sources if (rel := index.related(entry, src)) is not None), None)
        if target and not any(_same_map(target, prior) for prior in bridged):
            bridged.append(target)
        if len(bridged) == 10:
            break
    return bridged


def _with_campaigns(index, entries):
    enriched = []
    for entry in entries:
        campaign = entry.campaign
        if entry.source != 'gist':
            gist = index.related(entry, 'gist')
            if gist and gist.campaign:
                campaign = gist.campaign
            elif not campaign and (gb := index.related(entry, 'gb')) and gb.campaign:
                campaign = gb.campaign
        enriched.append(replace(entry, campaign=campaign) if campaign != entry.campaign else entry)
    return enriched


def run(event, mode, argument, show_candidates, reply_weg):
    if mode == 'online':
        parsed = online_argument(argument)
        if parsed is None:
            return utils.reply_message(event, '用法：.clst 在线 [全部] [页码] / .clst online [all] [页码]')
        if parsed == 'help':
            return send_online(event, False, 'help')
        return send_online(event, *parsed)
    if not text(argument):
        return _send_topic_help(event, mode)
    operation, query = parse_argument(argument)
    if not query:
        target = '编号或链接' if operation == 'id' else '玩家名称'
        return utils.reply_message(event, f'用法：.clst {mode} {operation} <{target}>')
    if operation == 'player':
        card, stale = (golden_player(query), False) if mode == 'gb' else hist_player(mode, query)
        if not card['sections']:
            message = message_custom.golden_unavailable if stale else message_custom.golden_no_player
            return utils.reply_message(event, message)
        return _send(event, render.render_golden_player, render.format_golden_player, card)
    index = get_index()
    if operation == 'id':
        kind, key = parse_id(query)
        if mode == 'gb':
            result, card = _golden_id(index, kind, key)
            if result == 'weg':
                return reply_weg(event, card.raw)
            if result == 'unavailable':
                return utils.reply_message(event, message_custom.golden_unavailable)
            if card:
                return _send_map(event, card)
        else:
            entries = _unique_entries(_history_ids(index, mode, kind, key))
            if len(entries) > 1:
                return show_candidates(event, mode, _with_campaigns(index, entries))
            entry = entries[0] if entries else None
            slug = key if kind in (*HISTORY_SOURCES[mode], 'slug') else None
            if entry or slug:
                return _send_history(event, *_history_card(index, mode, entry, slug))
        return utils.reply_message(event, f'{message_custom.golden_no_map}（id：{utils.op_escape(query)}）')
    if mode == 'gb':
        index, entries, searched = _resolve_golden(index, query)
    else:
        entries, searched = _resolve_history(index, mode, query), False
    if len(entries) > 1:
        return show_candidates(event, mode, _with_campaigns(index, entries))
    if entries:
        return reply_for_entry(event, mode, entries[0], index=index, searched=searched)
    return utils.reply_message(event, message_custom.golden_no_map)
