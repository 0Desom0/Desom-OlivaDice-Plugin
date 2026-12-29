"""WebUI 请求桥接层：校验入参、聚合数据源、调度反查/头像核对/出码，并将回包严格控制在 1 MiB 以内。"""

import json
import os
from pathlib import Path

from . import avatar_verify, lookup_index, port_helper, union_store

APP_FILE = Path(__file__).with_name('app.json')
try:
    APP_VERSION = json.loads(APP_FILE.read_text(encoding='utf-8')).get('version', '1.0.0')
except (OSError, ValueError):
    APP_VERSION = '1.0.0'

# OPK 会在 init 与 init_after 之间删除 plugin/tmp/<namespace>，必须在模块导入期将帮助文档读入内存。
HELP_FILE = Path(__file__).with_name('help.md')
try:
    HELP_MARKDOWN = HELP_FILE.read_text(encoding='utf-8')
except OSError:
    HELP_MARKDOWN = '# 使用帮助\n\n未能读取内置帮助文档 `help.md`，请检查插件包文件是否完整。'


class LookupBridge:
    """无状态的 WebUI 事件分发器，持有存储、索引与头像校验器引用。"""

    def __init__(self, union_db: union_store.UnionStore, index_mgr: lookup_index.LookupIndexManager, verifier=None):
        self.union_db = union_db
        self.index_mgr = index_mgr
        self.verifier = verifier or avatar_verify.AvatarVerifier()

    def list_sources(self):
        live = lookup_index.build_live_source()
        sources = [live]
        for cfg in self.union_db.get_settings().get('external_sources', []):
            if isinstance(cfg, dict) and cfg.get('id') and cfg.get('oliva_dir'):
                sources.append(lookup_index.build_external_source(cfg))
        return sources

    def resolve_source(self, source_id):
        sid = str(source_id or 'live').strip() or 'live'
        for src in self.list_sources():
            if src.source_id == sid:
                return src
        raise ValueError(f'数据源不存在：{sid}')

    def _online_qq_bots(self, proc):
        bots = []
        bot_dict = getattr(proc, 'Proc_data', {}).get('bot_info_dict', {}) if proc is not None else {}
        if not isinstance(bot_dict, dict):
            return bots
        for bot_hash, info in bot_dict.items():
            platform = getattr(info, 'platform', {}) or {}
            if platform.get('sdk') != 'qqGuildv2_link':
                continue
            appid = str(getattr(info, 'id', '') or '').strip()
            bots.append({
                'bot_hash': str(bot_hash),
                'appid': appid,
                'label': f'QQ官方 ({appid or bot_hash[:8]})',
            })
        return bots

    def resolve_bot_appid_map(self, proc, source: lookup_index.DataSource):
        """按优先级汇总所有已知 bot_hash -> {appid, nickname, source}（手动补充表优先级最高）。"""
        merged = {}
        # 1. bot_self.json（OlivOS 官方持久化）
        for bh, aid in lookup_index.read_bot_self_appids(source.bot_self_path).items():
            merged[bh] = {'appid': aid, 'nickname': '', 'source': 'bot_self'}
        # 2. 外部备份源自带的 union_map.sqlite3
        if not source.is_live and source.union_db_path is not None:
            _, ext_bots = union_store.read_external_union_db(source.union_db_path)
            for bh, item in ext_bots.items():
                if item.get('appid'):
                    merged[bh] = {
                        'appid': str(item['appid']),
                        'nickname': str(item.get('nickname') or ''),
                        'source': 'external_union_db',
                    }
        # 3. 当前运行态在线官 Bot
        for bot in self._online_qq_bots(proc):
            if bot['appid']:
                merged[bot['bot_hash']] = {
                    'appid': bot['appid'],
                    'nickname': bot['label'],
                    'source': 'online',
                }
        # 4. 本插件持久化 bot_registry + manual_appids（手动补充优先级最高）
        for bh, item in self.union_db.get_all_bot_appids().items():
            if item.get('source') == 'manual' or bh not in merged:
                merged[bh] = item
        return merged

    def handle(self, proc, event_name, payload):
        data = payload if isinstance(payload, dict) else {}
        if event_name == 'QQOfficialLookup_Bootstrap':
            return self._bootstrap(proc, data)
        if event_name == 'QQOfficialLookup_SearchCards':
            return self._search_cards(proc, data)
        if event_name == 'QQOfficialLookup_CardDetail':
            return self._card_detail(proc, data)
        if event_name == 'QQOfficialLookup_LookupUnion':
            return self._lookup_union(proc, data)
        if event_name == 'QQOfficialLookup_VerifyAvatar':
            return self._verify_avatar(proc, data)
        if event_name == 'QQOfficialLookup_VerifyAvatarBatch':
            return self._verify_avatar_batch(proc, data)
        if event_name == 'QQOfficialLookup_GenerateSameCode':
            return self._generate_same_code(data)
        if event_name == 'QQOfficialLookup_GenerateOdcCode':
            return self._generate_odc_code(data)
        if event_name == 'QQOfficialLookup_RefreshIndex':
            return self._refresh_index(data)
        if event_name == 'QQOfficialLookup_RefreshStatus':
            return self._refresh_status(data)
        if event_name == 'QQOfficialLookup_SaveSettings':
            return self._save_settings(proc, data)
        if event_name == 'QQOfficialLookup_FlushUnion':
            return {'ok': True, 'data': self.union_db.flush()}
        if event_name == 'QQOfficialLookup_PruneUnion':
            return {'ok': True, 'data': self.union_db.prune()}
        if event_name == 'QQOfficialLookup_VacuumUnion':
            return {'ok': True, 'data': self.union_db.vacuum()}
        if event_name == 'QQOfficialLookup_GetHelp':
            return self._get_help()
        return {'ok': False, 'error': f'未知的 WebUI 事件：{event_name}'}

    def _get_help(self):
        return {
            'ok': True,
            'data': {
                'filename': 'help.md',
                'version': APP_VERSION,
                'markdown': HELP_MARKDOWN,
            },
        }

    def _bootstrap(self, proc, data):
        source = self.resolve_source(data.get('source_id'))
        sources_meta = [
            {
                'id': src.source_id,
                'name': src.name,
                'is_live': src.is_live,
                'oliva_dir': str(src.oliva_dir),
                'exists': src.oliva_dir.is_dir(),
                'qq_sqlite_exists': bool(src.qq_sqlite_path and src.qq_sqlite_path.is_file()),
            }
            for src in self.list_sources()
        ]
        # 仅在当前数据源存在时按需返回状态；首次不强行阻塞构建大目录（如果已有索引直接读）。
        index_stats = self.index_mgr.get_stats(source, ensure_built=False)
        appid_map = self.resolve_bot_appid_map(proc, source)
        return {
            'ok': True,
            'data': {
                'version': APP_VERSION,
                'source_id': source.source_id,
                'sources': sources_meta,
                'index_stats': index_stats,
                'refresh_status': self.index_mgr.get_refresh_status(source.source_id),
                'union_stats': self.union_db.stats(),
                'settings': self.union_db.get_settings(),
                'online_bots': self._online_qq_bots(proc),
                'bot_appids': appid_map,
                'core_port_available': port_helper.is_port_available(),
            },
        }

    def _search_cards(self, proc, data):
        source = self.resolve_source(data.get('source_id'))
        if not self.index_mgr.has_ready_index(source):
            # 首次查询时走后台建索引并立即返回，避免大型骰子数万文件把单次请求拖超时。
            refresh_status = self.index_mgr.start_refresh_async(source, full=False)
            return {
                'ok': True,
                'data': {
                    'building': True,
                    'refresh_status': refresh_status,
                    'total': 0,
                    'page': 1,
                    'page_size': 20,
                    'items': [],
                    'source_id': source.source_id,
                    'is_live': source.is_live,
                },
            }
        result = self.index_mgr.search_cards(source, data)
        appid_map = self.resolve_bot_appid_map(proc, source)
        for item in result['items']:
            resolved_appids = {}
            for bh in item.get('bot_hashes', ()):
                if bh in appid_map and appid_map[bh].get('appid'):
                    resolved_appids[bh] = appid_map[bh]['appid']
            item['bot_appids'] = resolved_appids
        result['building'] = False
        result['refresh_status'] = self.index_mgr.get_refresh_status(source.source_id)
        result['source_id'] = source.source_id
        result['is_live'] = source.is_live
        result['index_stats'] = self.index_mgr.get_stats(source, ensure_built=False)
        return {'ok': True, 'data': result}

    def _card_detail(self, proc, data):
        source = self.resolve_source(data.get('source_id'))
        if not self.index_mgr.has_ready_index(source):
            self.index_mgr.start_refresh_async(source, full=False)
            return {'ok': False, 'error': '检索索引正在后台首次构建中，请稍候片刻再查看详情'}
        pc_hash = str(data.get('pc_hash') or '').strip()
        appid_map = self.resolve_bot_appid_map(proc, source)
        detail = self.index_mgr.get_detail(source, pc_hash, bot_appid_map=appid_map)
        if detail is None:
            return {'ok': False, 'error': '未找到该 pcHash 对应的人物卡记录'}
        for card in detail['cards']:
            card['st_text'] = port_helper.format_st_command(card['name'], card['skills'])
        detail['core_port_available'] = port_helper.is_port_available()
        return {'ok': True, 'data': detail}

    def _lookup_union(self, proc, data):
        source = self.resolve_source(data.get('source_id'))
        query = str(data.get('query') or '').strip()
        mode = str(data.get('mode') or 'auto').strip().lower()
        if mode not in ('auto', 'union', 'openid'):
            mode = 'auto'
        appid_map = self.resolve_bot_appid_map(proc, source)
        result = self.index_mgr.lookup_union(source, query, mode=mode, bot_appid_map=appid_map)
        result['source_id'] = source.source_id
        result['is_live'] = source.is_live
        return {'ok': True, 'data': result}

    def _enrich_candidate_appid(self, proc, source, cand):
        item = dict(cand) if isinstance(cand, dict) else {}
        if not item.get('appid') and item.get('bot_hash'):
            appid_map = self.resolve_bot_appid_map(proc, source)
            item['appid'] = appid_map.get(str(item['bot_hash']), {}).get('appid', '')
        return item

    def _verify_avatar(self, proc, data):
        source = self.resolve_source(data.get('source_id'))
        target = data.get('target') or {}
        candidate = self._enrich_candidate_appid(proc, source, data.get('candidate') or {})
        result = self.verifier.verify_one(target, candidate)
        return {'ok': True, 'data': result}

    def _verify_avatar_batch(self, proc, data):
        source = self.resolve_source(data.get('source_id'))
        target = data.get('target') or {}
        raw_cands = data.get('candidates')
        if not isinstance(raw_cands, list) or not raw_cands:
            raise ValueError('候选项列表不能为空')
        appid_map = self.resolve_bot_appid_map(proc, source)
        enriched = []
        for cand in raw_cands[:10]:
            if not isinstance(cand, dict):
                continue
            item = dict(cand)
            if not item.get('appid') and item.get('bot_hash'):
                item['appid'] = appid_map.get(str(item['bot_hash']), {}).get('appid', '')
            enriched.append(item)
        result = self.verifier.verify_batch(target, enriched, max_items=10)
        return {'ok': True, 'data': result}

    def _generate_same_code(self, data):
        source = self.resolve_source(data.get('source_id'))
        pc_hash = str(data.get('pc_hash') or '').strip()
        if not pc_hash:
            raise ValueError('缺少 pc_hash')
        result = port_helper.generate_same_dice_code(
            source,
            pc_hash,
            bot_hash=str(data.get('bot_hash') or 'unity'),
            user_id=data.get('user_id'),
            platform=data.get('platform'),
        )
        return {'ok': True, 'data': result}

    def _generate_odc_code(self, data):
        source = self.resolve_source(data.get('source_id'))
        pc_hash = str(data.get('pc_hash') or '').strip()
        if not pc_hash:
            raise ValueError('缺少 pc_hash')
        card_names = data.get('card_names')
        if card_names is not None and not isinstance(card_names, list):
            raise ValueError('card_names 必须是字符串数组')
        result = port_helper.generate_odc_codes(
            source,
            pc_hash,
            card_names=[str(x) for x in card_names if str(x).strip()] if card_names else None,
            armor_mode=int(data.get('armor_mode') or 0),
            split_gate=data.get('split_gate'),
            bot_hash=str(data.get('bot_hash') or 'unity'),
            source_platform=data.get('platform'),
            source_user_id=data.get('user_id'),
        )
        return {'ok': True, 'data': result}

    def _refresh_index(self, data):
        source = self.resolve_source(data.get('source_id'))
        full = bool(data.get('full', False))
        status = self.index_mgr.start_refresh_async(source, full=full)
        return {'ok': True, 'data': status}

    def _refresh_status(self, data):
        source = self.resolve_source(data.get('source_id'))
        status = self.index_mgr.get_refresh_status(source.source_id)
        if not status['running'] and status.get('stats') is None:
            status['stats'] = self.index_mgr.get_stats(source, ensure_built=False)
        return {'ok': True, 'data': status}

    def _save_settings(self, proc, data):
        updates = data.get('settings') if isinstance(data.get('settings'), dict) else data
        # 校验外部目录路径存在性，提前给友好提示。
        if 'external_sources' in updates and isinstance(updates['external_sources'], list):
            for item in updates['external_sources']:
                if isinstance(item, dict) and item.get('oliva_dir'):
                    oliva_path = str(item['oliva_dir']).strip()
                    if oliva_path and not os.path.isdir(oliva_path):
                        raise ValueError(f'外部 OlivaDice 目录不存在：{oliva_path}')
        saved = self.union_db.update_settings(updates)
        source = self.resolve_source('live')
        return {
            'ok': True,
            'data': {
                'settings': saved,
                'bot_appids': self.resolve_bot_appid_map(proc, source),
                'sources': [
                    {
                        'id': src.source_id,
                        'name': src.name,
                        'is_live': src.is_live,
                        'oliva_dir': str(src.oliva_dir),
                        'exists': src.oliva_dir.is_dir(),
                        'qq_sqlite_exists': bool(src.qq_sqlite_path and src.qq_sqlite_path.is_file()),
                    }
                    for src in self.list_sources()
                ],
            },
        }
