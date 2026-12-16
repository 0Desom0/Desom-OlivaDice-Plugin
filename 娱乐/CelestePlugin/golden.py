# -*- encoding: utf-8 -*-
"""金榜、难图榜（Hardlist）及在线榜的跨站匹配与消息编排。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import math
import os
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
_INDEX_LOCK = threading.Lock()
_index_cache = None
_weg_file_stamp = None
_weg_file_data = {}


def obj(value):
    return value if isinstance(value, dict) else {}


def records(value, key=None):
    if key is not None and isinstance(value, dict):
        value = value.get(key)
    return (item for item in value if isinstance(item, dict)) if isinstance(value, list) else iter(())


def text(value):
    return str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ''


def url(value):
    value = text(value)
    if any(c.isspace() or ord(c) < 32 for c in value):
        return ''
    try:
        parts = urlsplit(value)
        return value if parts.scheme in ('https', 'http') and parts.hostname and not parts.username else ''
    except ValueError:
        return ''


def mod_id(value):
    if not url(value):
        return None
    parts = urlsplit(value)
    if parts.hostname not in ('gamebanana.com', 'www.gamebanana.com'):
        return None
    match = re.fullmatch(r'/mods/([0-9]{1,12})/?', parts.path, re.I)
    return int(match[1]) if match else None


def mod_url(number):
    return f'https://gamebanana.com/mods/{number}'


def number(value):
    raw = text(value)
    return int(raw) if re.fullmatch(r'[0-9]{1,12}', raw) else None


def site_link(source, route, identifier):
    return f'{HOSTS[source]}/{route}/{quote(text(identifier), safe="")}'


def tokens(value):
    title = unicodedata.normalize('NFKC', text(value)).casefold()
    while (match := _SUFFIX.search(title)) is not None:
        title = title[:match.start()]
    words = re.findall(r'[^\W_]+', title, re.UNICODE)
    if len(words) > 1 and words[0] in ('a', 'an', 'the'):
        words.pop(0)
    return tuple(words)


def normalize(value):
    return ''.join(tokens(value))


def _distance_at_most_two(left, right):
    if abs(len(left) - len(right)) > 2:
        return 3
    previous = {i: i for i in range(min(len(right), 2) + 1)}
    for i, char in enumerate(left, 1):
        current = {0: i} if i <= 2 else {}
        for j in range(max(1, i - 2), min(len(right), i + 2) + 1):
            current[j] = min(previous.get(j, 3) + 1, current.get(j - 1, 3) + 1,
                             previous.get(j - 1, 3) + (char != right[j - 1]))
        if min(current.values(), default=3) > 2:
            return 3
        previous = current
    return previous.get(len(right), 3)


def title_score(query, query_words, title, title_words):
    if not query or not title:
        return 0
    if query == title:
        return 100
    score = 0
    if title.startswith(query):
        score = 90 - (len(title) - len(query))
    position = title.find(query)
    if position > 0:
        score = max(score, 80 - position)
    if title in query:
        score = max(score, 70)
    if len(query_words) > 1 and all(word in title_words for word in query_words):
        score = max(score, 75)
    if score >= 55:
        return score
    distance = _distance_at_most_two(query, title)
    return max(score, 60 - 5 * distance) if distance <= min(2, len(query) - 1) else max(0, score)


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


def _entry(source, raw, campaign=None):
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
    aliases = raw.get('searchAliases')
    names = (raw.get('name'), raw.get('cnName'), *(aliases if isinstance(aliases, list) else ()))
    names = (*names, *(_PREFIX_TAG.sub('', x) for x in names if isinstance(x, str) and _PREFIX_TAG.match(x)))
    if source in _HIST_SOURCES:
        names = (*names, *(_ENDING_TAG.sub(r'\1', x) for x in names if isinstance(x, str) and _ENDING_TAG.search(x)))
    names = (*names, *(alias for x in names if isinstance(x, str) and (alias := _greek_alias(x))))
    titles = tuple(dict.fromkeys((''.join(words), words) for name in names if (words := tokens(name))))
    if not text(key) or not titles:
        return None
    camp_obj = obj(campaign)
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
    date = text(raw.get('releaseDate') or raw.get('date_created') or raw.get('createdAt'))
    if not date and (created := number(raw.get('created_at'))) and created < 10_000_000_000:
        date = datetime.fromtimestamp(created, timezone.utc).strftime('%Y')
    year = _YEAR.search(date)
    return Entry(source, text(key), text(raw.get('name') or raw.get('cnName')), text(author),
                 year[0] if year else '', mod_id(link), titles, raw, camp_name, campaign_titles)


def _word_matches(q_word, target_words):
    return any(
        q_word == t_word or (
            len(q_word) >= 3 and (t_word.startswith(q_word) or (len(t_word) >= 3 and q_word.startswith(t_word)))
        )
        for t_word in target_words
    )


def _campaign_score(rem_query, rem_words, camp, camp_words):
    if len(camp) <= 2 and camp.isascii():
        if rem_query == camp:
            return 100
        return 90 if camp in rem_words else 0
    score = title_score(rem_query, rem_words, camp, camp_words)
    if rem_words:
        hits = sum(1 for word in rem_words if _word_matches(word, camp_words))
        if hits == len(rem_words):
            score = max(score, 75 + min(15, round(15 * hits / max(1, len(camp_words)))))
        elif hits > 0 and any(len(word) >= 3 and _word_matches(word, camp_words) for word in rem_words):
            score = max(score, 45 + round(25 * hits / max(len(rem_words), len(camp_words))))
    return score


def _score_entry(entry, query, words, author, year, *, extra_words=(), strict_author=True):
    entry_author = normalize(entry.author)
    author_match = bool(author and entry_author and author in entry_author)
    camp_qualifier = 0
    if author and not strict_author and entry.campaign_titles:
        camp_qualifier = max(
            _campaign_score(author, extra_words or (author,), camp, camp_words)
            for camp, camp_words in entry.campaign_titles
        )
    if strict_author:
        if author and entry_author and not author_match:
            return 0
    elif author and not author_match and camp_qualifier < 70:
        return 0
    if year and entry.year and year != entry.year:
        return 0
    base_map = max(title_score(query, words, title, title_words) for title, title_words in entry.titles)
    score = 125 if base_map == 100 and any(query == title for title, _ in entry.titles) else base_map
    if score < 125 and entry.campaign_titles:
        for title, title_words in entry.titles:
            if len(words) >= 2:
                map_words = [word for word in words if _word_matches(word, title_words)]
                raw_rem = [word for word in words if not _word_matches(word, title_words)]
                rem_words = [word for word in raw_rem if word not in ('a', 'an', 'the')] or raw_rem
                if map_words and rem_words:
                    part_map = title_score(''.join(map_words), tuple(map_words), title, title_words)
                    if part_map > 0:
                        rem_query = ''.join(rem_words)
                        for camp, camp_words in entry.campaign_titles:
                            camp_best = _campaign_score(rem_query, tuple(rem_words), camp, camp_words)
                            hits = sum(1 for word in rem_words if _word_matches(word, camp_words))
                            if camp_best >= 70 or hits == len(rem_words):
                                score = max(score, 80 + (part_map + camp_best) // 5)
                            elif camp_best >= 50:
                                score = max(score, 85 + round(15 * hits / max(len(rem_words), len(camp_words))))
            if (len(title) >= 2 or ord(title[0]) > 127) and len(title) < len(query):
                pos = query.find(title)
                if pos >= 0:
                    rem = query[:pos] + query[pos + len(title):]
                    if rem:
                        camp_best = max(title_score(rem, (rem,), camp, camp_words)
                                        for camp, camp_words in entry.campaign_titles)
                        if camp_best >= 70:
                            score = max(score, 80 + (100 + camp_best) // 5)
        if score < 55:
            pure_camp = max(title_score(query, words, camp, camp_words) for camp, camp_words in entry.campaign_titles)
            if pure_camp >= 75:
                score = max(score, 40)
    if entry_author:
        if author_match:
            score += 10 if score else 0
        elif query.endswith(entry_author) and len(query) > len(entry_author):
            short = query[:-len(entry_author)]
            if any(short == title for title, _ in entry.titles):
                score = max(score, 120)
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
    return bool(left.author and normalize(left.author) == normalize(right.author)
                and (_PREFIX_TAG.match(left.name) or _PREFIX_TAG.match(right.name)))


def _same_map(left, right):
    if left.source == right.source:
        return left.key == right.key
    if {left.source, right.source} == _HIST_SOURCES:
        # 无标记条目视作普通通关（[C]），只配无标记或 [C]，不配 [FC]。
        if (_clear_tag(left.name) or 'c') != (_clear_tag(right.name) or 'c'):
            return False
        if {x[0] for x in left.titles} & {x[0] for x in right.titles} and _same_hist_map(left, right):
            return True
    if left.gamebanana_id and right.gamebanana_id and left.gamebanana_id != right.gamebanana_id:
        return False
    same_mod = left.gamebanana_id and left.gamebanana_id == right.gamebanana_id
    same_author = bool(left.author and right.author and normalize(left.author) == normalize(right.author))
    same_title = left.primary == right.primary
    if not same_title:
        if not (same_mod or same_author):
            return False
        if not ({x[0] for x in left.titles} & {x[0] for x in right.titles}):
            return False
    if left.author and right.author and not same_author:
        # WEGFan 是投稿者，不能拿图包发布账号与单图作者比对。
        if not (same_mod and 'weg' in (left.source, right.source)):
            return False
    return bool(same_mod) or not (left.year and right.year and abs(int(left.year) - int(right.year)) > 1)


class TitleIndex:
    def __init__(self, entries):
        self.entries = tuple(entries)
        self.by_name = defaultdict(list)
        self.by_mod = defaultdict(list)
        self.by_key = {}
        for entry in self.entries:
            for name in {title for title, _ in entry.titles}:
                self.by_name[name].append(entry)
            if entry.gamebanana_id is not None:
                self.by_mod[entry.gamebanana_id].append(entry)
            self.by_key[entry.source, entry.key] = entry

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
                      or (anchor.author and normalize(x.author) == normalize(anchor.author))]
            return strong[0] if len(strong) == 1 else None
        if not matches and source == 'weg' and anchor.gamebanana_id is not None:
            # 有独立发布页的子图可按 mod ID 直连；图包 URL 不当作该子图页面。
            direct = mod_id(anchor.raw.get('url') or anchor.raw.get('publishUrl') or anchor.raw.get('gamebananaUrl'))
            if direct == anchor.gamebanana_id:
                return next((x for x in self.by_mod.get(direct, ()) if x.source == 'weg'), None)
        return next(iter(matches.values()), None)


def rank_maps(index, query, sources):
    """返回唯一地图或最多十个歧义候选（两排五列）；不把同包不同地图当作同名图。"""
    qualifier_match = re.search(r'\s+by\s+|[|｜]', query, flags=re.I)
    if qualifier_match:
        title = query[:qualifier_match.start()]
        extra = query[qualifier_match.end():]
        strict_author = qualifier_match.group(0).strip().lower() == 'by'
    else:
        title, extra, strict_author = query, '', True
    year = _YEAR.search(extra) if extra else None
    extra_clean = _YEAR.sub('', extra)
    author = normalize(extra_clean)
    extra_words = tokens(extra_clean)
    words = tokens(title)
    combined = ''.join(words)
    scored = []
    for entry in index.entries:
        if entry.source not in sources:
            continue
        score = _score_entry(
            entry, combined, words, author, year[0] if year else '',
            extra_words=extra_words, strict_author=strict_author,
        )
        if score:
            scored.append((score, entry))
    scored.sort(key=lambda x: (-x[0], sources.index(x[1].source), not x[1].author, x[1].name.casefold(), x[1].key))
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


def _weg_index():
    global _weg_file_stamp, _weg_file_data
    if function.index_memory_cache.get('data'):
        return function.load_index()['data']
    # load_index() 冷启动无文件时会同步抓全库，新命令只读已落盘的索引。
    try:
        path = function.get_index_cache_path()
        stamp = path, os.stat(path).st_mtime_ns
    except OSError:
        return {}
    if stamp != _weg_file_stamp:
        _weg_file_data = function.prepare_index(utils.read_json_file(path, {}))
        _weg_file_stamp = stamp
    return _weg_file_data


def get_index():
    global _index_cache
    with _INDEX_LOCK:
        snapshots = (_weg_index().get('items'), clients.gb_maps(), clients.gist_catalog(),
                     clients.hisy_maps(), clients.cnhist_maps())
        if _index_cache and all(x is y for x, y in zip(snapshots, _index_cache[0])):
            return _index_cache[1]
        weg, gb, gist, hisy, cn = snapshots
        campaigns = {text(x.get('id')): x for x in records(gist, 'campaigns')}
        items = (
            (_entry('gb', x, obj(x.get('campaign'))) for x in records(gb, 'maps')),
            (_entry('gist', x, campaigns.get(text(x.get('campaignId')))) for x in records(gist, 'maps')),
            (_entry('hisy', x) for x in records(hisy, 'maps')),
            (_entry('cnhist', x) for x in records(cn, 'maps')),
            (_entry('weg', x) for x in records(weg) if text(x.get('item_type', 'Mod')).casefold() == 'mod'),
        )
        index = TitleIndex(entry for group in items for entry in group if entry is not None)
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
    if re.fullmatch(r'[\w][\w.-]{0,119}', argument):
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


def _gb_tag_groups(challenges, cache_only):
    ids = [x['id'] for x in challenges if number(x.get('id')) is not None]
    if not ids:
        return {}
    if cache_only:
        clients.schedule_gb_tags(ids)
    dictionary = clients.gb_tag_dict()
    if not dictionary:
        return {}
    names = {}
    for category in records(dictionary, 'categories'):
        for tag in records(category, 'tags'):
            for value in records(tag, 'values'):
                names[text(value.get('id'))] = (text(category.get('name')), text(tag.get('short') or tag.get('name')),
                                                text(value.get('name')))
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
        name = re.sub(r'\s*\[\s*f?c\s*\]\s*$', '', text(challenge.get('name')), flags=re.I).strip()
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


def _find_player(people, query):
    folded = unicodedata.normalize('NFKC', query).casefold()
    key = normalize(query)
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


def golden_player(query):
    gb = _find_player(records(clients.gb_player_all(), 'players'), query)
    gist = _find_player(records(clients.gist_catalog(), 'players'), query)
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
    indexes = obj(clients.gist_indexes(cache_only=True))
    if not indexes:
        return None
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
    return {
        'campaigns_by_id': campaigns_by_id,
        'challenges_by_map': indexes.get('challenges_by_map', {}),
        'multi_by_campaign': indexes.get('multi_challenges_by_campaign', {}),
        'maps_by_norm': maps_by_norm,
        'campaigns_by_url': campaigns_by_url,
        'campaigns_by_norm': campaigns_by_norm,
    }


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
    ranked = rank_maps(index, query, sources)
    if ranked and index.related(ranked[0], 'gb'):
        return index, ranked, False
    remote = _live_maps(re.split(r'\s+by\s+|[|｜]', query, maxsplit=1, flags=re.I)[0].strip())
    if remote:
        merged = {**index.by_key, **{(item.source, item.key): item for item in remote}}
        index = TitleIndex(merged.values())
        ranked = rank_maps(index, query, sources)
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
