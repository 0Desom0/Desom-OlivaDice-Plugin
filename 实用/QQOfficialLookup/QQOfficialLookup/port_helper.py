"""只读引继码生成与 .st 文本导出：绝不写入或改动 OlivaDiceCore 磁盘人物卡与用户配置。"""

import json
import sys
import time
from pathlib import Path

from . import lookup_index

KNOWN_TEMPLATE_KEYS = ('template', 'checkRules', 'enhanceList', 'mappingRecord', 'noteRecord')


def _porter():
    core = sys.modules.get('OlivaDiceCore')
    return getattr(core, 'pcCardPorter', None)


def is_port_available():
    porter = _porter()
    return porter is not None and callable(getattr(porter, 'makePortCode', None)) and callable(
        getattr(porter, 'encodeUser', None)
    )


def _safe_read_json(path: Path):
    if not path.is_file():
        return {}
    try:
        with open(path, encoding='utf-8') as stream:
            data = json.load(stream)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _read_card_dict_readonly(source: lookup_index.DataSource, pc_hash: str, kind: str):
    """冷卡直读磁盘，热卡读内存副本，绝不触发 LazyStore 冷加载。"""
    if source.is_live:
        core = sys.modules.get('OlivaDiceCore')
        pc_mod = getattr(core, 'pcCard', None)
        if pc_mod is not None:
            attr_map = {
                'data': 'dictPcCardData',
                'selection': 'dictPcCardSelection',
                'template': 'dictPcCardTemplate',
                'hiy': 'dictPcCardHiy',
                'mh': 'dictPcCardMH',
            }
            store_dict = getattr(pc_mod, attr_map[kind], None)
            store = store_dict.get('unity') if isinstance(store_dict, dict) else None
            if store is not None:
                is_loaded = getattr(store, 'isLoaded', None)
                if callable(is_loaded):
                    if is_loaded(pc_hash):
                        val = store.get(pc_hash)
                        return val if isinstance(val, dict) else {}
                elif pc_hash in store:
                    val = store.get(pc_hash)
                    return val if isinstance(val, dict) else {}
    return _safe_read_json(source.oliva_dir / 'unity' / 'pcCard' / kind / pc_hash)


def collect_user_bundle_readonly(source: lookup_index.DataSource, pc_hash: str, card_names=None):
    """按 pcCardPorter.collectUserData 同口径只读构造 user 数据包，兼容外部只读备份目录。"""
    data_all = _read_card_dict_readonly(source, pc_hash, 'data')
    tem_all = _read_card_dict_readonly(source, pc_hash, 'template')
    hiy_all = _read_card_dict_readonly(source, pc_hash, 'hiy')
    mh_all = _read_card_dict_readonly(source, pc_hash, 'mh')
    sel_all = _read_card_dict_readonly(source, pc_hash, 'selection')

    wanted = set(card_names) if card_names else None
    cards = {}
    for name, skills in data_all.items():
        if wanted is not None and name not in wanted:
            continue
        if not isinstance(skills, dict):
            continue
        ti = tem_all.get(name, {})
        if not isinstance(ti, dict):
            ti = {}
        int_skills = {}
        bad_skills = {}
        for k, v in skills.items():
            if type(v) is int:
                int_skills[k] = v
            elif type(v) is bool:
                int_skills[k] = int(v)
            else:
                bad_skills[k] = v
        extra = {k: v for k, v in ti.items() if k not in KNOWN_TEMPLATE_KEYS}
        if bad_skills:
            extra['__nonIntSkills'] = bad_skills
        hiy = hiy_all.get(name)
        if not isinstance(hiy, dict) or not hiy:
            hiy = None
        mh_entry = mh_all.get(name)
        mh = bool(mh_entry.get('status', False)) if isinstance(mh_entry, dict) else False
        cards[name] = {
            'skills': int_skills,
            'template': ti.get('template'),
            'checkRules': ti.get('checkRules'),
            'enhanceList': ti.get('enhanceList') if ti.get('enhanceList') else None,
            'mappingRecord': ti.get('mappingRecord') if ti.get('mappingRecord') else None,
            'noteRecord': ti.get('noteRecord') if ti.get('noteRecord') else None,
            'hiy': hiy,
            'mh': mh,
            'extra': extra if extra else None,
        }
    selection = sel_all.get('selection')
    lock_list = sel_all.get('lockList', {})
    if wanted is not None:
        if selection not in cards:
            selection = next(iter(cards), None)
        lock_list = {}
    return {
        'cards': cards,
        'selection': selection if selection in cards else None,
        'lockList': dict(lock_list) if isinstance(lock_list, dict) else {},
    }


def _ttl_seconds(bot_hash):
    core = sys.modules.get('OlivaDiceCore')
    console = getattr(core, 'console', None)
    getter = getattr(console, 'getConsoleSwitchByHash', None)
    if callable(getter):
        try:
            val = getter('portCodeTTL', bot_hash)
            if type(val) is int:
                return val
        except Exception:
            pass
    return 86400


def _split_gate(bot_hash):
    core = sys.modules.get('OlivaDiceCore')
    console = getattr(core, 'console', None)
    getter = getattr(console, 'getConsoleSwitchByHash', None)
    if callable(getter):
        try:
            val = getter('portSplitGate', bot_hash)
            if type(val) is int and val >= 100:
                return val
        except Exception:
            pass
    return 550


def _format_ttl(ttl):
    if ttl <= 0:
        return '永久'
    if ttl % 3600 == 0:
        return f'{ttl // 3600} 小时'
    if ttl % 60 == 0:
        return f'{ttl // 60} 分钟'
    return f'{ttl} 秒'


def generate_same_dice_code(
    source: lookup_index.DataSource,
    pc_hash: str,
    *,
    bot_hash='unity',
    user_id=None,
    platform=None,
):
    """仅限当前运行实例：在 OlivaDiceCore.pcCardPorter.dictPortCode 中登记 6 位一次性同骰引继码。"""
    if not source.is_live:
        raise ValueError('外部只读备份源不在当前运行实例中，无法使用同骰引继码，请改用 ODC 跨骰数据码')
    porter = _porter()
    if porter is None or not callable(getattr(porter, 'makePortCode', None)):
        raise RuntimeError('当前环境未加载支持 .port 的 OlivaDiceCore，无法生成同骰引继码')
    bundle = collect_user_bundle_readonly(source, pc_hash)
    if not bundle['cards']:
        raise ValueError('该账号名下没有任何可导出的人物卡')

    code = porter.makePortCode(pc_hash, bot_hash or 'unity')
    dict_port_code = getattr(porter, 'dictPortCode', None)
    if isinstance(dict_port_code, dict) and code in dict_port_code:
        if user_id:
            dict_port_code[code]['userId'] = str(user_id)
        if platform:
            dict_port_code[code]['platform'] = str(platform)
    ttl = _ttl_seconds(bot_hash or 'unity')
    return {
        'code': code,
        'command': f'.port pull {code}',
        'ttl_seconds': ttl,
        'ttl_text': _format_ttl(ttl),
        'card_count': len(bundle['cards']),
        'card_names': list(bundle['cards'].keys()),
    }


def generate_odc_codes(
    source: lookup_index.DataSource,
    pc_hash: str,
    *,
    card_names=None,
    armor_mode=0,
    split_gate=None,
    bot_hash='unity',
    source_platform=None,
    source_user_id=None,
):
    """当前实例与外部只读备份源均可用：纯内存生成 ODC 跨骰数据码与可直接下载的导入指引文本。"""
    porter = _porter()
    if porter is None or not callable(getattr(porter, 'encodeUser', None)):
        raise RuntimeError('当前环境未加载支持 ODC 编码的 OlivaDiceCore，无法生成跨骰数据码')
    bundle = collect_user_bundle_readonly(source, pc_hash, card_names=card_names)
    if not bundle['cards']:
        raise ValueError('未选中或未找到可导出的人物卡')
    mode = 1 if int(armor_mode or 0) == 1 else 0
    gate = int(split_gate) if split_gate is not None else _split_gate(bot_hash or 'unity')
    gate = max(120, min(gate, 10000))

    payload = porter.encodeUser(bundle, forceLiteral=True)
    codes = porter.makeCodes(payload, None, mode, gate)
    commands = [f'.port in {code}' for code in codes]
    export_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
    guide_lines = [
        'OlivaDice 跨骰引继码导入说明（由 QQOfficialLookup 只读生成）',
        '',
        f'来源数据源: {source.name}',
        f'来源平台: {source_platform or "未知"}',
        f'来源 OpenID/账号: {source_user_id or "未知"}',
        f'来源 pcHash: {pc_hash}',
        f'包含人物卡({len(bundle["cards"])}): {"、".join(bundle["cards"].keys())}',
        f'导出时间: {export_time}',
        '',
        '请将下方每一条 .port in ODC1... 完整复制并逐条发送给目标骰（分段顺序不限）。',
        '如需覆盖同名卡请改为 .port in force ODC1...；不恢复群锁定请改为 .port in nolock ODC1...。',
        '',
    ]
    total = len(commands)
    for idx, cmd in enumerate(commands, 1):
        guide_lines.extend([f'第{idx}/{total}段', cmd, ''])
    return {
        'codes': codes,
        'commands': commands,
        'part_count': total,
        'armor_mode': mode,
        'card_count': len(bundle['cards']),
        'card_names': list(bundle['cards'].keys()),
        'guide_filename': f'odc_{pc_hash[:8]}_{int(time.time())}.txt',
        'guide_text': '\n'.join(guide_lines).rstrip() + '\n',
    }


def format_st_command(card_name: str, skills: dict):
    """生成可直接发送给新骰的 .st 录卡文本。"""
    if not isinstance(skills, dict):
        return ''
    parts = []
    for k, v in skills.items():
        if not isinstance(k, str) or not k.strip():
            continue
        if isinstance(v, bool):
            val = int(v)
        elif isinstance(v, (int, float)):
            val = int(v) if float(v).is_integer() else v
        else:
            continue
        parts.append(f'{k}{val}')
    if not parts:
        return ''
    return '.st ' + ''.join(parts)
