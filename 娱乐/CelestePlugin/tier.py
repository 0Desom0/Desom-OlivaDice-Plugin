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
_SPECIAL = {'undetermined': '未定档', 'trivial': 'Trivial'}


def old_to_tier(old):
    """返回数字档、标准特例标识或 None。"""
    if type(old) is int:
        return old
    if not isinstance(old, str):
        return None
    text = old.strip().casefold()
    if text == '未定档':
        return 'undetermined'
    if text in _SPECIAL:
        return text
    if text in _OLD_CASEFOLD:
        return _OLD_CASEFOLD[text]
    negative = re.fullmatch(r'(ol|om|oh)t-([1-9][0-9]*)', text)
    try:
        if negative:
            return 21 + 3 * (int(negative[2]) - 1) + _NEGATIVE_GROUP.index(negative[1])
        if re.fullmatch(r't?-?[0-9]+', text):
            return int(text.removeprefix('t'))
    except ValueError:
        # Python 对超长数字字符串有限制；异常输入不应影响整张卡片。
        return None
    return None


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
