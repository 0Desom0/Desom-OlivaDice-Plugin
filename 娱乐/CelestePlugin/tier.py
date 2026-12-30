"""国内金榜旧档与数字 Tier 的纯函数换算。"""

import re


OLD_TO_TIER = {
    'omT-1': 22, 'olT-1': 21,
    'ohT0': 20, 'omT0': 19, 'olT0': 18, 'oT0.5': 17,
    'ohT1': 16, 'omT1': 15, 'olT1': 14,
    'ohT2': 13, 'omT2': 12, 'olT2': 11,
    'ohT3': 10, 'omT3': 9, 'olT3': 8,
    'oT4': 7, 'oT5': 6, 'oT6': 5, 'oT7': 4,
    'hSTD': 3, 'mSTD': 2, 'lSTD': 1,
}
TIER_TO_OLD = {tier: old for old, tier in OLD_TO_TIER.items()}

_OLD_CASEFOLD = {old.casefold(): tier for old, tier in OLD_TO_TIER.items()}
_NEGATIVE_GROUP = ('ol', 'om', 'oh')
_SPECIAL = {'undetermined': '未定档', 'untiered': '无意义', 'trivial': '无意义'}
_NEGATIVE_TIER_RE = re.compile(r'(ol|om|oh)t-([1-9][0-9]*)')
_NUMERIC_TIER_RE = re.compile(r't?-?[0-9]+')


def old_to_tier(old):
    """返回正整数档位、标准特例标识或 None。"""
    if type(old) is int:
        if old < 0:
            return 'undetermined'
        if old == 0:
            return 'untiered'
        return old
    if not isinstance(old, str):
        return None
    text = old.strip().casefold()
    if text in ('未定档', '未决定'):
        return 'undetermined'
    if text == '无意义':
        return 'untiered'
    if text in _SPECIAL:
        return text
    if text in _OLD_CASEFOLD:
        return _OLD_CASEFOLD[text]
    negative = _NEGATIVE_TIER_RE.fullmatch(text)
    try:
        if negative:
            return 21 + 3 * (int(negative[2]) - 1) + _NEGATIVE_GROUP.index(negative[1])
        if _NUMERIC_TIER_RE.fullmatch(text):
            value = int(text.removeprefix('t'))
            if value < 0:
                return 'undetermined'
            if value == 0:
                return 'untiered'
            return value
    except ValueError:
        # Python 对超长数字字符串有限制；异常输入不应影响整张卡片。
        return None
    return None


def parse_online_tier(value):
    """把在线榜的整数/字符串档位归一化为正整数或特例标识。"""
    return old_to_tier(value)


def format_mixed_tier(cn_tier=None, gb_tier=None, *, stars=None) -> tuple[str, str, int]:
    """生成在线榜右上角混合档位标签：(显示文案, 颜色键, 排序权值)。"""
    cn_val = parse_online_tier(cn_tier)
    gb_val = parse_online_tier(gb_tier)
    primary = cn_val if cn_val is not None else gb_val
    if type(primary) is int:
        color_key = f't{primary}'
        rank = primary
    elif primary == 'undetermined':
        color_key = 'undetermined'
        rank = -1
    elif primary in ('untiered', 'trivial'):
        color_key = 'trivial'
        rank = -2
    else:
        color_key = ''
        rank = -3

    if type(cn_val) is int and type(gb_val) is int and cn_val != gb_val:
        old = tier_to_old(cn_val)
        prefix = f'{old} / ' if old != f'T{cn_val}' else ''
        return f'{prefix}cnT{cn_val} / gbT{gb_val}', color_key, rank

    if cn_val is not None and gb_val is not None and _SPECIAL.get(cn_val, cn_val) != _SPECIAL.get(gb_val, gb_val):
        if type(cn_val) is int:
            old = tier_to_old(cn_val)
            cn_part = f'{old} / cnT{cn_val}' if old != f'T{cn_val}' else f'cnT{cn_val}'
        else:
            cn_part = f'cn{_SPECIAL.get(cn_val, cn_val)}'
        gb_part = f'gbT{gb_val}' if type(gb_val) is int else f'gb{_SPECIAL.get(gb_val, gb_val)}'
        return f'{cn_part} / {gb_part}', color_key, rank

    if type(primary) is int:
        old = tier_to_old(primary)
        label = f'{old} / T{primary}' if old != f'T{primary}' else f'T{primary}'
        return label, color_key, rank
    if primary in _SPECIAL:
        return _SPECIAL[primary], color_key, rank
    if stars is not None:
        return f'{stars:g}★', color_key, rank
    return '', color_key, rank


def tier_number(value) -> int | None:
    """仅返回可用于数值比较的 Tier。"""
    number = old_to_tier(value)
    return number if isinstance(number, int) else None


def tier_to_old(tier):
    """转换数字档；超出固定表的 -N 组按 low/mid/high 生成。"""
    number = old_to_tier(tier)
    if isinstance(number, int):
        if number >= 21:
            group, position = divmod(number - 21, 3)
            return f'{_NEGATIVE_GROUP[position]}T-{group + 1}'
        return TIER_TO_OLD.get(number, f'T{number}')
    return _SPECIAL.get(number, tier if isinstance(tier, str) else '')


def format_gist_tier(tier, dual=True):
    number = old_to_tier(tier)
    current = format_gb_tier(tier)
    if dual and isinstance(number, int):
        old = tier_to_old(number)
        if old != current:
            return f'{old}/{current}'
    return current


def format_gb_tier(tier):
    number = old_to_tier(tier)
    if isinstance(number, int):
        return f'T{number}'
    return _SPECIAL.get(number, tier if isinstance(tier, str) else '')
