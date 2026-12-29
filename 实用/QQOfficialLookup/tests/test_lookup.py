"""QQOfficialLookup 单元测试：覆盖备份避让、留档体积控制、冷盘索引、懒加载隔离、头像防误判、只读出码与 WebUI 契约。"""

import datetime
import hashlib
import json
import sqlite3
import sys
import types
from pathlib import Path

import pytest

# 允许直接从工程目录导入插件包
PLUGIN_PARENT = Path(__file__).resolve().parents[1]
if str(PLUGIN_PARENT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_PARENT))

from QQOfficialLookup import (  # noqa: E402
    avatar_verify,
    backup_guard,
    lookup_index,
    main,
    port_helper,
    union_store,
    webui_bridge,
)


def _write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def _make_sample_oliva_dir(root: Path):
    """构造贴近真实结构的 OlivaDice + qqguildv2 测试数据。"""
    oliva = root / 'OlivaDice'
    old_bot = 'bot_old_hash_001'
    new_bot = 'bot_new_hash_002'
    oid_alice = 'OPENID_ALICE_OLD'
    oid_alice_new = 'OPENID_ALICE_NEW'
    oid_bob = 'OPENID_BOB_OLD'
    qq_charlie = '123456789'

    ph_alice = lookup_index.compute_pc_hash(oid_alice, 'qqGuild')
    ph_bob = lookup_index.compute_pc_hash(oid_bob, 'qqGuild')
    ph_charlie = lookup_index.compute_pc_hash(qq_charlie, 'qq')
    ph_orphan = 'deadbeef000011112222333344445555'

    # 人物卡数据（Alice 有两张卡，含备注与锁卡群）
    _write_json(
        oliva / 'unity' / 'pcCard' / 'data' / ph_alice,
        {
            '艾莉丝': {'力量': 75, '侦查': 70, 'HP': 12, 'SAN': 65},
            '约翰': {'力量': 55, '图书馆使用': 80, 'HP': 11},
        },
    )
    _write_json(
        oliva / 'unity' / 'pcCard' / 'selection' / ph_alice,
        {'selection': '艾莉丝', 'lockList': {'GROUP_OPENID_001': '艾莉丝'}},
    )
    _write_json(
        oliva / 'unity' / 'pcCard' / 'template' / ph_alice,
        {
            '艾莉丝': {
                'template': 'COC7',
                'checkRules': 'default',
                'noteRecord': {'背景': '阿卡姆图书馆管理员'},
                'mappingRecord': {'手枪': '射击'},
            },
            '约翰': {'template': 'COC7'},
        },
    )
    # 故意写一份 hiy 文件验证检索与详情都不加载/展示 hiy
    _write_json(oliva / 'unity' / 'pcCard' / 'hiy' / ph_alice, {'艾莉丝': {'大成功': 9}})

    _write_json(oliva / 'unity' / 'pcCard' / 'data' / ph_bob, {'鲍勃': {'力量': 40, '侦查': 50}})
    _write_json(oliva / 'unity' / 'pcCard' / 'selection' / ph_bob, {'selection': '鲍勃'})
    _write_json(oliva / 'unity' / 'pcCard' / 'template' / ph_bob, {'鲍勃': {'template': 'DND5E'}})

    _write_json(oliva / 'unity' / 'pcCard' / 'data' / ph_charlie, {'查理': {'力量': 80, '侦查': 70}})
    _write_json(oliva / 'unity' / 'pcCard' / 'selection' / ph_charlie, {'selection': '查理'})

    _write_json(oliva / 'unity' / 'pcCard' / 'data' / ph_orphan, {'孤立卡': {'侦查': 88}})
    _write_json(oliva / 'unity' / 'pcCard' / 'selection' / ph_orphan, {'selection': '孤立卡'})

    # userConfig 明文 userId 记录
    def _user_hash(uid, plat):
        m = hashlib.new('md5')
        m.update(str(uid).encode('utf-8'))
        m.update(b'user')
        m.update(str(plat).encode('utf-8'))
        return m.hexdigest()

    _write_json(
        oliva / old_bot / 'user' / _user_hash(oid_alice, 'qqGuild'),
        {
            old_bot: {
                'userId': oid_alice,
                'userType': 'user',
                'platform': 'qqGuild',
                'lastHit': 1760000100,
                'configNote': {'userName': '小爱同学'},
            }
        },
    )
    _write_json(
        oliva / new_bot / 'user' / _user_hash(oid_alice_new, 'qqGuild'),
        {
            new_bot: {
                'userId': oid_alice_new,
                'userType': 'user',
                'platform': 'qqGuild',
                'lastHit': 1760000900,
                'configNote': {'userName': '小爱新号'},
            }
        },
    )
    _write_json(
        oliva / old_bot / 'user' / _user_hash(oid_bob, 'qqGuild'),
        {
            old_bot: {
                'userId': oid_bob,
                'userType': 'user',
                'platform': 'qqGuild',
                'lastHit': 1760000050,
                'configNote': {'userName': '鲍勃玩家'},
            }
        },
    )
    _write_json(
        oliva / 'bot_qq_onebot' / 'user' / _user_hash(qq_charlie, 'qq'),
        {
            'bot_qq_onebot': {
                'userId': qq_charlie,
                'userType': 'user',
                'platform': 'qq',
                'lastHit': 1760000010,
                'configNote': {'userName': '查理QQ'},
            }
        },
    )

    # qqguildv2.sqlite3 & bot_self.json
    qq_dir = root / 'qqGuildv2'
    qq_dir.mkdir(parents=True, exist_ok=True)
    qq_db = qq_dir / 'qqguildv2.sqlite3'
    conn = sqlite3.connect(str(qq_db))
    conn.executescript(
        """
        CREATE TABLE groups (
            bot_hash TEXT NOT NULL, group_openid TEXT NOT NULL,
            group_name TEXT, owner_openid TEXT, owner_union_openid TEXT,
            union_group_openid TEXT, last_seen_at INTEGER NOT NULL,
            state TEXT NOT NULL, members_state TEXT NOT NULL, updated_at INTEGER NOT NULL,
            PRIMARY KEY (bot_hash, group_openid)
        );
        CREATE TABLE members (
            bot_hash TEXT NOT NULL, group_openid TEXT NOT NULL, member_openid TEXT NOT NULL,
            username TEXT, member_role TEXT, bot INTEGER, joined_at TEXT, union_openid TEXT,
            member_nickname TEXT, updated_at INTEGER NOT NULL, source TEXT,
            PRIMARY KEY (bot_hash, group_openid, member_openid)
        );
        """
    )
    conn.execute(
        'INSERT INTO groups VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (
            old_bot, 'GROUP_OPENID_001', '阿卡姆跑团群', oid_alice,
            'UNION_ALICE_001', 'UG_001', 1760000100, 'active', 'complete', 1760000100,
        ),
    )
    conn.execute(
        'INSERT INTO members VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (
            old_bot, 'GROUP_OPENID_001', oid_alice, '小爱群昵称', 'owner',
            0, '', 'UNION_ALICE_001', '守秘人小爱', 1760000100, 'event',
        ),
    )
    conn.commit()
    conn.close()

    bot_self = qq_dir / 'bot_self.json'
    _write_json(bot_self, {old_bot: {'appid': '102000001', 'openid': 'SELF_OLD'}})

    return {
        'oliva_dir': oliva,
        'qq_sqlite': qq_db,
        'bot_self': bot_self,
        'old_bot': old_bot,
        'new_bot': new_bot,
        'oid_alice': oid_alice,
        'oid_alice_new': oid_alice_new,
        'oid_bob': oid_bob,
        'ph_alice': ph_alice,
        'ph_bob': ph_bob,
        'ph_charlie': ph_charlie,
        'ph_orphan': ph_orphan,
    }


def test_backup_guard_windows_and_lock():
    def cfg():
        return {'enabled': True, 'backup_time': '04:00:00', 'should_today': True}

    # 备份锁占用时始终 busy
    state_locked = backup_guard.get_backup_state(
        now=datetime.datetime(2026, 12, 29, 12, 0, 0),
        lock_probe=lambda: True,
        config_probe=cfg,
    )
    assert state_locked['busy'] is True
    assert state_locked['reason'] == 'archive_lock'

    # 备份前 60 秒进入预刷盘窗口（仍允许刷盘，busy=False）
    state_pre = backup_guard.get_backup_state(
        now=datetime.datetime(2026, 12, 29, 3, 59, 0),
        lock_probe=lambda: False,
        config_probe=cfg,
    )
    assert state_pre['busy'] is False
    assert state_pre['in_pre_flush'] is True

    # 备份时刻前后进入静默避让窗口（busy=True）
    state_quiet = backup_guard.get_backup_state(
        now=datetime.datetime(2026, 12, 29, 4, 0, 20),
        lock_probe=lambda: False,
        config_probe=cfg,
    )
    assert state_quiet['busy'] is True
    assert state_quiet['reason'] == 'backup_window'

    # 正常时段空闲
    state_idle = backup_guard.get_backup_state(
        now=datetime.datetime(2026, 12, 29, 14, 0, 0),
        lock_probe=lambda: False,
        config_probe=cfg,
    )
    assert state_idle['busy'] is False
    assert state_idle['reason'] == 'idle'


def test_union_store_backup_avoidance_dedupe_and_prune(tmp_path):
    locked = {'flag': True}
    db_path = tmp_path / 'data' / 'union_map.sqlite3'
    store = union_store.UnionStore(
        db_path=db_path,
        lock_probe=lambda: locked['flag'],
        config_probe=lambda: None,
    )

    # 备份锁占用期间不创建/不写入磁盘文件，但内存缓冲可正常采集与查询
    assert store.record_union('bot_a', 'oid_1', '', nickname='无union不存') is False
    assert store.record_union('bot_a', 'oid_1', 'union_1', nickname='玩家一', seen_at=1000) is True
    assert store.record_bot('bot_a', '102001', nickname='旧号') is True

    res_skip = store.flush()
    assert res_skip['flushed'] is False
    assert res_skip['skipped_reason'] == 'archive_lock'
    assert not db_path.exists()
    # 备份期查询依然能命中内存缓冲
    assert store.query_by_union('union_1')[0]['openid'] == 'oid_1'
    assert store.query_by_openid('oid_1')[0]['union_openid'] == 'union_1'

    # 备份释放后刷盘，且采用 DELETE 日志模式不残留 -wal/-shm 文件
    locked['flag'] = False
    res_ok = store.flush()
    assert res_ok['flushed'] is True
    assert res_ok['written_unions'] == 1
    assert db_path.is_file()
    assert not (db_path.parent / (db_path.name + '-wal')).exists()
    assert not (db_path.parent / (db_path.name + '-shm')).exists()

    # 剪枝按 retention_days 清理过期记录并支持手动 VACUUM
    store.record_union('bot_a', 'oid_old', 'union_old', seen_at=100)
    store.record_union('bot_a', 'oid_fresh', 'union_fresh', seen_at=2000000000)
    store.flush()
    store.update_settings({'retention_days': 30, 'max_records': 1000})
    pruned = store.prune(now=datetime.datetime.fromtimestamp(2000000100))
    assert pruned['pruned'] is True
    assert pruned['deleted_expired'] >= 2
    assert store.query_by_union('union_fresh')[0]['openid'] == 'oid_fresh'
    assert store.query_by_union('union_old') == []

    vac = store.vacuum()
    assert vac['after_bytes'] >= 0


def test_lookup_index_multicriteria_lazy_isolation_and_union(tmp_path, monkeypatch):
    env = _make_sample_oliva_dir(tmp_path)
    u_store = union_store.UnionStore(
        db_path=tmp_path / 'plugin_data' / 'union_map.sqlite3',
        lock_probe=lambda: False,
        config_probe=lambda: None,
    )
    # 登记新官 Bot 的 C2C union_openid（不在 qqguildv2.sqlite3 中）
    u_store.record_union(
        env['new_bot'], env['oid_alice_new'], 'UNION_ALICE_001',
        nickname='小爱C2C', seen_at=1760000900,
    )
    u_store.record_bot(env['new_bot'], '102000002', nickname='新官Bot')
    u_store.flush()

    # 注入一个带陷阱的假 LazyStore，确保刷新索引绝不触发冷加载 __getitem__
    class TrapLazyStore(dict):
        def isLoaded(self, key):
            return False

        def __getitem__(self, key):
            raise AssertionError('索引扫描不得触发 OlivaDiceCore LazyStore 冷加载！')

    fake_core = types.ModuleType('OlivaDiceCore')
    fake_core.pcCard = types.SimpleNamespace(
        dictPcCardData={'unity': TrapLazyStore({env['ph_alice']: None})},
        dictPcCardSelection={'unity': TrapLazyStore()},
        dictPcCardTemplate={'unity': TrapLazyStore()},
    )
    fake_core.pcCardData = types.SimpleNamespace(dictPcCardTemplateDefault={})
    monkeypatch.setitem(sys.modules, 'OlivaDiceCore', fake_core)

    src = lookup_index.DataSource(
        source_id='live',
        name='当前实例',
        oliva_dir=env['oliva_dir'],
        qq_sqlite_path=env['qq_sqlite'],
        bot_self_path=env['bot_self'],
        is_live=True,
    )
    mgr = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'cache', union_db=u_store)
    stats = mgr.refresh(src)
    assert stats['pc_user_count'] == 4
    assert stats['card_count'] == 5
    assert stats['mapped_pc_count'] == 3
    assert stats['unmapped_pc_count'] == 1

    # 1. 多卡联合命中 + 同义词技能筛选（STR>=70 应命中“力量=75”）
    res = mgr.search_cards(
        src,
        {
            'platform': 'qqGuild',
            'card_names': '艾莉丝 约翰',
            'card_name_mode': 'all',
            'skills': [{'name': 'STR', 'op': '>=', 'value': '70'}],
        },
    )
    assert res['total'] == 1
    assert res['items'][0]['openid'] == env['oid_alice']
    assert 'UNION_ALICE_001' in res['items'][0]['union_openids']

    # 2. 按锁卡群名反查
    res_group = mgr.search_cards(src, {'platform': 'qqGuild', 'group_query': '阿卡姆跑团群'})
    assert res_group['total'] == 1
    assert res_group['items'][0]['pc_hash'] == env['ph_alice']

    # 3. 平台过滤：默认 qqGuild 不包含 qq 平台的查理；切 all 时包含
    res_qq_only = mgr.search_cards(src, {'platform': 'qqGuild', 'card_names': '查理', 'only_mapped': True})
    assert res_qq_only['total'] == 0
    res_all = mgr.search_cards(src, {'platform': 'all', 'card_names': '查理'})
    assert res_all['total'] == 1
    assert res_all['items'][0]['openid'] == '123456789'

    # 4. 详情页包含完整卡与锁卡群名，且不包含 hiy
    detail = mgr.get_detail(src, env['ph_alice'])
    assert detail is not None
    assert detail['locks'][0]['group_name'] == '阿卡姆跑团群'
    assert all('hiy' not in card for card in detail['cards'])

    # 5. union_openid 双向互查：输入新官 Bot openid 反向查出旧官 Bot openid 及名下人物卡
    union_res = mgr.lookup_union(src, env['oid_alice_new'], mode='auto')
    assert union_res['resolved_union_openids'] == ['UNION_ALICE_001']
    by_oid = {item['openid']: item for item in union_res['items']}
    assert env['oid_alice'] in by_oid
    assert env['oid_alice_new'] in by_oid
    assert by_oid[env['oid_alice']]['has_cards'] is True
    assert by_oid[env['oid_alice']]['card_count'] == 2


def test_avatar_verify_match_mismatch_and_fallback_block():
    png_a = b'\x89PNG\r\n\x1a\n' + b'A' * 64
    png_b = b'\x89PNG\r\n\x1a\n' + b'B' * 64
    png_fallback = b'\x89PNG\r\n\x1a\n' + b'DEFAULT_PENGUIN' * 6

    urls = {
        avatar_verify.qq_avatar_url('100001', 40): (png_a, None),
        avatar_verify.qq_avatar_url('100002', 40): (png_fallback, None),
        avatar_verify.official_avatar_url('9001', 'OID_MATCH', 40): (png_a, None),
        avatar_verify.official_avatar_url('9001', 'OID_DIFF', 40): (png_b, None),
        avatar_verify.official_avatar_url('9001', 'OID_BANNED', 40): (png_fallback, None),
        avatar_verify.official_avatar_url('9001', avatar_verify._PROBE_OPENID, 40): (png_fallback, None),
    }

    verifier = avatar_verify.AvatarVerifier(fetcher=lambda u: urls.get(u, (None, 'HTTP 404')), batch_delay=0)

    r_match = verifier.verify_one(
        {'kind': 'qq', 'qq': '100001'},
        {'pc_hash': 'h1', 'openid': 'OID_MATCH', 'appid': '9001'},
    )
    assert r_match['matched'] is True
    assert r_match['verdict'] == 'match'
    assert r_match['target']['data_uri'].startswith('data:image/png;base64,')

    r_diff = verifier.verify_one(
        {'kind': 'qq', 'qq': '100001'},
        {'pc_hash': 'h2', 'openid': 'OID_DIFF', 'appid': '9001'},
    )
    assert r_diff['matched'] is False
    assert r_diff['verdict'] == 'mismatch'

    # 哪怕目标与旧号都命中默认企鹅占位图，也绝不能误判为一致！
    r_fb = verifier.verify_one(
        {'kind': 'qq', 'qq': '100002'},
        {'pc_hash': 'h3', 'openid': 'OID_BANNED', 'appid': '9001'},
    )
    assert r_fb['matched'] is False
    assert r_fb['verdict'] == 'fallback'

    batch = verifier.verify_batch(
        {'kind': 'qq', 'qq': '100001'},
        [
            {'pc_hash': 'h1', 'openid': 'OID_MATCH', 'appid': '9001'},
            {'pc_hash': 'h2', 'openid': 'OID_DIFF', 'appid': '9001'},
        ],
    )
    assert batch['checked'] == 2
    assert batch['matched_count'] == 1


def test_port_helper_readonly_same_and_odc_codes(tmp_path, monkeypatch):
    env = _make_sample_oliva_dir(tmp_path)
    live_src = lookup_index.DataSource(source_id='live', name='当前实例', oliva_dir=env['oliva_dir'], is_live=True)
    ext_src = lookup_index.DataSource(source_id='ext1', name='外部备份', oliva_dir=env['oliva_dir'], is_live=False)

    # 模拟 OlivaDiceCore.pcCardPorter 接口
    fake_codes = {}
    fake_porter = types.SimpleNamespace(
        dictPortCode=fake_codes,
        makePortCode=lambda ph, bh: fake_codes.setdefault('A1B2C3', {'pcHash': ph, 'expire': 9999999999}) and 'A1B2C3',
        encodeUser=lambda user, forceLiteral=True: json.dumps(user, ensure_ascii=False).encode('utf-8'),
        makeCodes=lambda payload, zdict, mode, gate: ['ODC1C测试码'],
    )
    fake_core = types.ModuleType('OlivaDiceCore')
    fake_core.pcCardPorter = fake_porter
    fake_core.console = types.SimpleNamespace(
        getConsoleSwitchByHash=lambda key, bh: 3600 if key == 'portCodeTTL' else 550
    )
    monkeypatch.setitem(sys.modules, 'OlivaDiceCore', fake_core)

    same = port_helper.generate_same_dice_code(live_src, env['ph_alice'], user_id=env['oid_alice'], platform='qqGuild')
    assert same['command'] == '.port pull A1B2C3'
    assert fake_codes['A1B2C3']['userId'] == env['oid_alice']

    # 外部只读源禁止同骰引继码，但允许生成 ODC 跨骰码
    with pytest.raises(ValueError):
        port_helper.generate_same_dice_code(ext_src, env['ph_alice'])

    odc = port_helper.generate_odc_codes(
        ext_src, env['ph_alice'], card_names=['艾莉丝'], source_user_id=env['oid_alice'],
    )
    assert odc['card_names'] == ['艾莉丝']
    assert odc['commands'] == ['.port in ODC1C测试码']
    assert '.port in ODC1C测试码' in odc['guide_text']

    st = port_helper.format_st_command('艾莉丝', {'力量': 75, '侦查': 70})
    assert st == '.st 力量75侦查70'


def test_event_menu_webui_contract_and_passive_capture(tmp_path):
    env = _make_sample_oliva_dir(tmp_path)
    u_store = union_store.UnionStore(
        db_path=tmp_path / 'data' / 'union_map.sqlite3',
        lock_probe=lambda: False,
        config_probe=lambda: None,
    )
    idx_mgr = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'cache', union_db=u_store)
    bridge = webui_bridge.LookupBridge(u_store, idx_mgr)
    main._set_runtime_for_test(u_store, idx_mgr, bridge)

    # 1. 旁路采集群消息绝不调用 reply / send
    called_send = []
    msg_event = types.SimpleNamespace(
        platform={'sdk': 'qqGuildv2_link', 'platform': 'qqGuild', 'model': 'default'},
        bot_info=types.SimpleNamespace(hash=env['new_bot'], id='102000002'),
        data=types.SimpleNamespace(
            sender={'nickname': '测试群友'},
            extend={
                'qq_event_data': {
                    'timestamp': '2026-12-29T12:00:00+08:00',
                    'author': {'member_openid': 'OID_MSG_1', 'union_openid': 'UNION_MSG_1', 'username': '群友甲'},
                    'mentions': [{'member_openid': 'OID_MSG_2', 'union_openid': 'UNION_MSG_2', 'username': '群友乙'}],
                }
            },
        ),
        reply=lambda *a, **kw: called_send.append(('reply', a)),
        send=lambda *a, **kw: called_send.append(('send', a)),
    )
    main.Event.group_message(msg_event, None)
    assert called_send == []
    assert u_store.query_by_union('UNION_MSG_1')[0]['openid'] == 'OID_MSG_1'
    assert u_store.query_by_union('UNION_MSG_2')[0]['openid'] == 'OID_MSG_2'

    # 2. WebUI Event.menu 校验命名空间并通过 send('webui', request_id, response) 回包
    replies = []
    webui_event = types.SimpleNamespace(
        data=types.SimpleNamespace(
            namespace='QQOfficialLookup',
            event='QQOfficialLookup_FlushUnion',
            payload={},
            webui={'request_id': 'req-42'},
        ),
        send=lambda kind, req_id, resp: replies.append((kind, req_id, resp)),
    )
    main.Event.menu(webui_event, None)
    assert len(replies) == 1
    assert replies[0][0] == 'webui'
    assert replies[0][1] == 'req-42'
    assert replies[0][2]['ok'] is True
    assert replies[0][2]['data']['written_unions'] == 2

    # 其他命名空间菜单事件必须静默忽略
    other_replies = []
    other_event = types.SimpleNamespace(
        data=types.SimpleNamespace(namespace='OtherPlugin', webui={'request_id': 'req-99'}),
        send=lambda *a: other_replies.append(a),
    )
    main.Event.menu(other_event, None)
    assert other_replies == []


def test_webui_index_is_single_file_self_contained():
    """OlivOS 沙箱 iframe 采用 SameSite=Strict + opaque origin，外链 CSS/JS 会 401/被拦，必须单文件内联。"""
    html = (PLUGIN_PARENT / 'QQOfficialLookup' / 'webui' / 'index.html').read_text(encoding='utf-8')
    assert '<style>' in html
    assert '<script>' in html
    assert '<link ' not in html.lower()
    assert '<script src=' not in html.lower()
    assert not (PLUGIN_PARENT / 'QQOfficialLookup' / 'webui' / 'assets').exists()


def test_menu_non_blocking_and_async_index_refresh(tmp_path):
    """验证 Event.menu 立即返回不阻塞 OlivOS 主循环，且大索引刷新在后台线程运行并汇报进度。"""
    import threading
    import time

    env = _make_sample_oliva_dir(tmp_path)
    u_store = union_store.UnionStore(
        db_path=tmp_path / 'data' / 'union_map.sqlite3',
        lock_probe=lambda: False,
        config_probe=lambda: None,
    )
    idx_mgr = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'cache', union_db=u_store)
    src = lookup_index.DataSource(
        source_id='live',
        name='当前实例',
        oliva_dir=env['oliva_dir'],
        qq_sqlite_path=env['qq_sqlite'],
        bot_self_path=env['bot_self'],
        is_live=True,
    )

    # 1. 后台异步刷新索引应立即返回并最终完成
    st = idx_mgr.start_refresh_async(src, full=True)
    assert st['source_id'] == 'live'
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        cur = idx_mgr.get_refresh_status('live')
        if not cur['running']:
            break
        time.sleep(0.02)
    done = idx_mgr.get_refresh_status('live')
    assert done['running'] is False
    assert done['phase'] == 'done'
    assert done['stats']['pc_user_count'] == 4

    # 1.5 验证后台刷新持写锁期间，只读查询（get_stats / search_cards）不会互锁阻塞
    lock_held = threading.Event()
    release_lock = threading.Event()

    def _hold_write_lock():
        with idx_mgr._source_lock('live'):
            lock_held.set()
            release_lock.wait(timeout=3.0)

    holder = threading.Thread(target=_hold_write_lock, daemon=True)
    holder.start()
    assert lock_held.wait(timeout=1.0) is True
    try:
        t_ro = time.monotonic()
        ro_stats = idx_mgr.get_stats(src, ensure_built=False)
        ro_search = idx_mgr.search_cards(src, {'platform': 'qqGuild', 'card_names': '艾莉丝'})
        assert (time.monotonic() - t_ro) < 0.5
        assert ro_stats['pc_user_count'] == 4
        assert ro_search['total'] == 1
    finally:
        release_lock.set()
        holder.join(timeout=2.0)

    # 2. 异步 Event.menu 遇到耗时操作必须立刻返回（< 50ms）且调用 set_block(True) 保护 namespace 不被后续插件覆写
    done_evt = threading.Event()
    replies = []
    blocked_state = {'blocked': False}

    class SlowBridge:
        def handle(self, proc, event_name, payload):
            time.sleep(0.15)
            return {'ok': True, 'data': {'echo': event_name}}

    main._set_runtime_for_test(u_store, idx_mgr, SlowBridge(), sync_webui=False)
    try:
        plugin_info = {'func_type': 'menu', 'namespace': 'QQOfficialLookup'}

        def _fake_send(kind, req_id, resp):
            # 模拟 OlivOS API.py:1440 的严格校验
            assert plugin_info['namespace'] == 'QQOfficialLookup'
            replies.append((kind, req_id, resp))
            done_evt.set()

        ev = types.SimpleNamespace(
            plugin_info=plugin_info,
            data=types.SimpleNamespace(
                namespace='QQOfficialLookup',
                event='QQOfficialLookup_SlowTest',
                payload={},
                webui={'request_id': 'req-async-1'},
            ),
            set_block=lambda enable=True: blocked_state.__setitem__('blocked', bool(enable)),
            send=_fake_send,
        )
        t0 = time.monotonic()
        main.Event.menu(ev, None)
        elapsed = time.monotonic() - t0
        assert elapsed < 0.1
        assert blocked_state['blocked'] is True
        # 模拟 OlivOS pluginAPI.run_plugin：仅当未 blocked 时才会覆写 namespace 给下一个插件
        if not blocked_state['blocked']:
            plugin_info['namespace'] = 'NextOtherPlugin'
        assert done_evt.wait(timeout=2.0) is True
        assert replies[0][2]['data']['echo'] == 'QQOfficialLookup_SlowTest'
    finally:
        main._shutdown_webui_pool()


def test_help_markdown_preloaded_for_opk_and_copy_id_label(tmp_path, monkeypatch):
    """验证 help.md 在导入期已预加载进内存（兼容 OPK 清理 plugin/tmp），且 WebUI 按钮已改为“复制 ID”。"""
    help_path = PLUGIN_PARENT / 'QQOfficialLookup' / 'help.md'
    assert help_path.is_file()
    raw_md = help_path.read_text(encoding='utf-8')
    assert len(raw_md) > 1000
    assert webui_bridge.HELP_MARKDOWN == raw_md

    # 模拟 OPK 清理 plugin/tmp/<namespace> 后，原 help.md 路径已不可读，仍应从内存正常返回帮助文档。
    monkeypatch.setattr(webui_bridge, 'HELP_FILE', tmp_path / 'deleted_help.md')
    u_store = union_store.UnionStore(
        db_path=tmp_path / 'data' / 'union_map.sqlite3',
        lock_probe=lambda: False,
        config_probe=lambda: None,
    )
    idx_mgr = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'cache', union_db=u_store)
    bridge = webui_bridge.LookupBridge(u_store, idx_mgr)
    main._set_runtime_for_test(u_store, idx_mgr, bridge, sync_webui=False)

    replies = []
    ev = types.SimpleNamespace(
        data=types.SimpleNamespace(
            namespace='QQOfficialLookup',
            event='QQOfficialLookup_GetHelp',
            payload={},
            webui={'request_id': 'req-help-1'},
        ),
        send=lambda kind, req_id, resp: replies.append((kind, req_id, resp)),
    )
    main.Event.menu(ev, None)
    assert len(replies) == 1
    assert replies[0][2]['ok'] is True
    assert replies[0][2]['data']['filename'] == 'help.md'
    assert replies[0][2]['data']['markdown'] == raw_md

    # 校验前端按钮文案已由“复制 OpenID”改为“复制 ID”，且包含帮助页入口。
    html = (PLUGIN_PARENT / 'QQOfficialLookup' / 'webui' / 'index.html').read_text(encoding='utf-8')
    assert '复制 OpenID' not in html
    assert html.count("text: '复制 ID'") == 2
    assert 'data-view="help"' in html
    assert 'QQOfficialLookup_GetHelp' in html
    assert '.innerHTML' not in html


def test_sourcery_audit_bug_regressions(tmp_path):
    """覆盖 Sourcery 级自检修复的真实 Bug：跨午夜备份窗、静默窗强刷建表、锁卡群不误命中卡名与头像错误不长缓存。"""
    # 1. backup_guard: 今日不备份但次日 00:00:00 是备份日，23:59:55 应进入静默窗口
    midnight_state = backup_guard.get_backup_state(
        now=datetime.datetime(2026, 12, 28, 23, 59, 55),
        lock_probe=lambda: False,
        config_probe=lambda: {
            'enabled': True,
            'backup_time': '00:00:00',
            'should_today': False,
            'next_backup_time': datetime.datetime(2026, 12, 29, 0, 0, 0),
        },
    )
    assert midnight_state['busy'] is True
    assert midnight_state['reason'] == 'backup_window'

    # 2. union_store: 静默窗口内启动（未持 _archiveLock），save 触发 flush(force=True) 不得报 no such table
    def _quiet_cfg():
        return {'enabled': True, 'backup_time': '04:00:00', 'should_today': True}

    db_path = tmp_path / 'quiet_init' / 'union_map.sqlite3'
    quiet_now = datetime.datetime(2026, 12, 29, 4, 0, 5)
    store = union_store.UnionStore(
        db_path=db_path,
        lock_probe=lambda: False,
        config_probe=_quiet_cfg,
    )
    store._initialized = False
    if db_path.exists():
        db_path.unlink()
    assert store.record_union('bot_q', 'oid_q', 'union_q', nickname='静默窗测试', seen_at=1760000000) is True
    res_skip = store.flush(force=False, now=quiet_now)
    assert res_skip['flushed'] is False
    assert not db_path.exists()
    res_force = store.flush(force=True, now=quiet_now)
    assert res_force['flushed'] is True
    assert res_force['written_unions'] == 1
    assert store.query_by_union('union_q')[0]['openid'] == 'oid_q'

    # 3. lookup_index: 锁卡群筛选不得误命中 lock_json 的卡名 value
    env = _make_sample_oliva_dir(tmp_path / 'idx_case')
    src = lookup_index.DataSource(
        source_id='live',
        name='当前实例',
        oliva_dir=env['oliva_dir'],
        qq_sqlite_path=env['qq_sqlite'],
        bot_self_path=env['bot_self'],
        is_live=True,
    )
    mgr = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'idx_cache', union_db=store)
    mgr.refresh(src)
    # 艾莉丝在 GROUP_OPENID_001（阿卡姆跑团群）锁了卡“艾莉丝”；按锁卡群搜卡名“艾莉丝”不应命中，按群名/群号才命中
    false_hit = mgr.search_cards(src, {'platform': 'qqGuild', 'group_query': '艾莉丝'})
    assert false_hit['total'] == 0
    real_hit_id = mgr.search_cards(src, {'platform': 'qqGuild', 'group_query': 'GROUP_OPENID_001'})
    real_hit_name = mgr.search_cards(src, {'platform': 'qqGuild', 'group_query': '阿卡姆跑团群'})
    assert real_hit_id['total'] == 1
    assert real_hit_name['total'] == 1

    # 3.5 lookup_index: 刷新中途失败时，未处理卡片不得被提前记入 scanned_files，下次增量刷新应补齐
    mgr_interrupted = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'idx_interrupted', union_db=store)
    orig_reindex = mgr_interrupted._reindex_pc_hash
    seen_calls = {'n': 0}

    def _boom_on_second(conn, pc_root, pc_hash):
        seen_calls['n'] += 1
        if seen_calls['n'] == 2:
            conn.commit()
            raise RuntimeError('simulated mid-refresh interruption')
        return orig_reindex(conn, pc_root, pc_hash)

    mgr_interrupted._reindex_pc_hash = _boom_on_second
    with pytest.raises(RuntimeError, match='simulated mid-refresh interruption'):
        mgr_interrupted.refresh(src)
    mgr_interrupted._reindex_pc_hash = orig_reindex
    recovered = mgr_interrupted.refresh(src)
    assert recovered['pc_user_count'] == 4
    assert recovered['card_count'] == 5

    # 4. avatar_verify: 瞬时网络异常不写入长缓存，紧接着重试应能成功
    png_ok = b'\x89PNG\r\n\x1a\n' + b'X' * 64
    calls = {'n': 0}

    def _flaky_fetcher(url):
        calls['n'] += 1
        if calls['n'] == 1:
            return None, '网络异常: TimeoutError'
        return png_ok, None

    verifier = avatar_verify.AvatarVerifier(fetcher=_flaky_fetcher, batch_delay=0)
    url = avatar_verify.qq_avatar_url('123456', 40)
    first = verifier.fetch_avatar(url)
    assert first['ok'] is False
    second = verifier.fetch_avatar(url)
    assert second['ok'] is True
    assert calls['n'] == 2


def test_perf_stats_meta_cache_batch_union_and_search_paging(tmp_path):
    """验证 meta.stats_json 缓存、批量 openid 查询、覆盖索引、分页缓存命中及 close() 干净收口。"""
    env = _make_sample_oliva_dir(tmp_path)
    u_store = union_store.UnionStore(
        db_path=tmp_path / 'data' / 'union_map.sqlite3',
        lock_probe=lambda: False,
        config_probe=lambda: None,
    )
    u_store.record_union(env['old_bot'], env['oid_alice'], 'UNION_ALICE_001', nickname='小爱', seen_at=1760000200)
    u_store.record_union(env['old_bot'], env['oid_bob'], 'UNION_BOB_001', nickname='鲍勃', seen_at=1760000300)
    u_store.flush()

    # 1. 验证 idx_union_by_openid 索引存在且 query_by_openids 一次查出多条
    conn_u = sqlite3.connect(str(tmp_path / 'data' / 'union_map.sqlite3'))
    idx_names = {r[0] for r in conn_u.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    conn_u.close()
    assert 'idx_union_by_openid' in idx_names
    batch_rows = u_store.query_by_openids([env['oid_alice'], env['oid_bob']])
    assert {r['openid'] for r in batch_rows} == {env['oid_alice'], env['oid_bob']}

    # 2. 刷新索引应写入 meta.stats_json 并建立覆盖索引
    src = lookup_index.DataSource(
        source_id='live',
        name='当前实例',
        oliva_dir=env['oliva_dir'],
        qq_sqlite_path=env['qq_sqlite'],
        bot_self_path=env['bot_self'],
        is_live=True,
    )
    mgr = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'cache', union_db=u_store)
    mgr.refresh(src)
    conn_i = sqlite3.connect(str(mgr.index_path(src)))
    i_indexes = {r[0] for r in conn_i.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    stats_row = conn_i.execute("SELECT value FROM meta WHERE key='stats_json'").fetchone()
    plan_card = [
        r[3]
        for r in conn_i.execute(
            'EXPLAIN QUERY PLAN SELECT pc_hash, card_name FROM pc_cards WHERE card_name_lower LIKE ?',
            ('%艾%',),
        )
    ]
    conn_i.close()
    assert 'idx_pc_cards_name_cover' in i_indexes
    assert 'idx_pc_cards_tpl_cover' in i_indexes
    assert 'idx_pc_cards_brief_cover' in i_indexes
    assert stats_row is not None
    assert any('COVERING INDEX' in p for p in plan_card)

    # 3. 新建实例（模拟重载）后 get_stats 应直接命中 stats_json，翻页命中 _search_cache
    mgr2 = lookup_index.LookupIndexManager(cache_dir=tmp_path / 'cache', union_db=u_store)
    st = mgr2.get_stats(src, ensure_built=False)
    assert st['pc_user_count'] == 4
    assert st['card_count'] == 5

    r1 = mgr2.search_cards(src, {'platform': 'all', 'page': 1, 'page_size': 5})
    assert r1['total'] == 4
    assert len(mgr2._search_cache) == 1
    r2 = mgr2.search_cards(src, {'platform': 'all', 'page': 1, 'page_size': 5})
    assert r2['total'] == 4
    assert [it['pc_hash'] for it in r2['items']] == [it['pc_hash'] for it in r1['items']]
    mgr2.close(wait_sec=1.0)
    assert mgr2._closed is True
    assert len(mgr2._search_cache) == 0
