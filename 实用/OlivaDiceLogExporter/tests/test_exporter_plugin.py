"""OlivaDiceLogExporter 全链路单元测试：解析、索引、DOC 转换、导出、防竞态落盘、上传与 WebUI 桥接。"""

from __future__ import annotations

import base64
import datetime
import io
import json
import sys
import types
import zipfile
from pathlib import Path
from unittest import mock

import pytest

PLUGIN_PARENT = Path(__file__).resolve().parents[1]
if str(PLUGIN_PARENT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_PARENT))

from OlivaDiceLogExporter import (  # noqa: E402
    bridge,
    config_store,
    doc_converter,
    exporter,
    log_index,
    log_parser,
    main,
    uploader,
)


def _sample_jsonl() -> str:
    rows = [
        {'type': 'log_total_duration', 'total_time': 3665},
        {},
        {
            'time': 1768716515,
            'type': 'reply',
            'message_id': '100',
            'message_ref_idx': 'REFIDX_001',
            'deleted': False,
            'dect': {'host_id': 'guild_1', 'group_id': '984561811', 'user_id': '121096913'},
            'sender': {'id': 750974449, 'name': '天穹·岚将'},
            'message': '开始记录战报 [归墟] (UUID: 7a2940f4-79ce-45c8-b97a-afc4811c0fda)',
        },
        {
            'time': 1768716520,
            'type': 'reply',
            'message_id': '101',
            'message_ref_idx': None,
            'deleted': False,
            'dect': {'host_id': None, 'group_id': '984561811', 'user_id': '121096913'},
            'sender': {'id': 750974449, 'name': '天穹·岚将'},
            'message': '[白狐]掷骰：力量*2#11 = 15 成功',
        },
        {
            'time': 1768716521,
            'type': 'recv',
            'message_id': '101',
            'message_ref_idx': None,
            'deleted': False,
            'dect': {'host_id': None, 'group_id': '984561811', 'user_id': '121096913'},
            'sender': {'id': '121096913', 'name': '白狐'},
            'message': '*“哼~这点福利~咱倒是可以特批哦~”\n- 2026/01/18：测试列表转义',
        },
        {
            'time': 1768716525,
            'type': 'recv',
            'message_id': '102',
            'deleted': True,
            'dect': {'host_id': None, 'group_id': '984561811', 'user_id': '121096913'},
            'sender': {'id': '121096913', 'name': '白狐'},
            'message': '这条撤回了',
        },
        {
            'time': 1768716530,
            'type': 'recv',
            'message_id': '103',
            'deleted': False,
            'dect': {'host_id': None, 'group_id': '984561811', 'user_id': '90000000000000000001VIRTUALID'},
            'sender': {
                'id': '90000000000000000001VIRTUALID',
                'name': '合并转发角色',
                'id_type': 'forward_virtual',
                'source_id': '121096913',
            },
            'message': '[CQ:at,qq=121096913] 看图 [CQ:image,file=a.jpg,url=https://example.com/a.jpg] &#91;ok&#93;',
        },
        {
            'time': 1768716540,
            'type': 'reply_private',
            'message_id': '104',
            'deleted': False,
            'dect': {'host_id': None, 'group_id': '984561811', 'user_id': '121096913'},
            'sender': {'id': 750974449, 'name': '天穹·岚将'},
            'message': '暗骰结果：1D100=1 大成功',
        },
        {
            'time': 1768716550,
            'type': 'send_group',
            'message_id': '105',
            'deleted': False,
            'dect': {'host_id': None, 'group_id': '984561811', 'user_id': None},
            'sender': {'id': '750974449', 'name': 'Bot'},
            'message': '主动播报消息',
        },
        {
            'time': 1768716560,
            'type': 'recv',
            'message_id': '106',
            'deleted': False,
            'dect': {'host_id': None, 'group_id': '984561811', 'user_id': '121096913'},
            'sender': {'id': '121096913', 'name': '白狐'},
            'message': '（这是一句场外吐槽）',
        },
    ]
    return '\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n'


def test_parse_filename_with_underscores_and_legacy():
    uid = '7a2940f4-79ce-45c8-b97a-afc4811c0fda'
    assert log_parser.parse_log_filename(f'log_{uid}_个人活动34_归墟.olivadicelog') == (
        uid,
        '个人活动34_归墟',
        '.olivadicelog',
    )
    assert log_parser.parse_log_filename(f'log_{uid}.olivadicelog') == (uid, 'default', '.olivadicelog')
    assert log_parser.parse_log_filename('普通名字.doc') == ('', '普通名字', '.doc')


def test_parse_olivadicelog_3054_full_schema_and_markdown_export():
    uid = '7a2940f4-79ce-45c8-b97a-afc4811c0fda'
    parsed = log_parser.parse_olivadicelog_text(
        _sample_jsonl(),
        filename=f'log_{uid}_个人活动34_归墟.olivadicelog',
    )
    assert parsed['uuid'] == uid
    assert parsed['log_name'] == '个人活动34_归墟'
    assert parsed['duration_sec'] == 3665
    assert parsed['deleted_count'] == 1
    assert parsed['has_virtual_id'] is True
    assert parsed['has_private_reply'] is True
    assert parsed['warnings'] == []
    assert 'guild_1' in parsed['host_ids']

    # 附加统计数据
    parsed['stats'] = log_parser.normalize_status_data(
        {'u1': {'id': '121096913', '人物卡': {'白狐': {'成功': {'侦查': 3}, '失败': {'潜行': 1}}}}},
        speaker_name_map={'121096913': '白狐'},
    )

    md, meta = exporter.render_markdown(parsed, config_store.default_export_options())
    assert meta['exported_count'] == 7
    # Frontmatter 与标题
    assert md.startswith('---\ntitle: "个人活动34_归墟"')
    assert 'duration: "1h1m5s"' in md
    assert '## 2026-01-18' in md
    # 行首 * 已剥离，但骰点公式中的 力量*2#11 未被误删
    assert '力量*2#11' in md
    # 波浪号、行首列表已被精准转义
    assert '\\~这点福利\\~' in md or '\\~' in md
    assert '\\- 2026/01/18：测试列表转义' in md
    # CQ 码已智能渲染与反转义
    assert '@白狐' in md
    assert '![a.jpg](https://example.com/a.jpg)' in md
    assert '[ok]' in md
    # 同 message_id 的 recv 已纠序排在 reply 之前
    assert md.index('测试列表转义') < md.index('力量*2#11')
    # 检定统计表存在
    assert '## 检定统计' in md
    assert '| 白狐 | 白狐 | 3 | 1 | 75.0% |' in md
    # 撤回消息已过滤
    assert '这条撤回了' not in md


def test_custom_template_fixes_sender_id_and_utf8_chinese():
    parsed = log_parser.parse_olivadicelog_text(_sample_jsonl(), filename='test.olivadicelog')
    opts = config_store.default_export_options()
    opts['format'] = 'custom'
    opts['custom_template'] = (
        '时间：{formatted_time} | 发送者={sender.name}({sender.id}) '
        '触发={dect.user_id} ref={message_ref_idx}\\n{message}'
    )
    txt, _ = exporter.render_txt(parsed, opts)
    # 骰娘回复必须用 sender.id (750974449)，而不是 dect.user_id (121096913)
    assert '时间：2026-01-18' in txt
    assert '发送者=天穹·岚将(750974449) 触发=121096913 ref=REFIDX_001' in txt
    # send_group 中 dect.user_id 为 None，不出现 None，且 sender.id 正确
    assert '发送者=Bot(750974449) 触发= ref=' in txt


def test_doc_converter_fixes_white_text_virtual_id_img_and_br():
    html = """Mime-Version: 1.0
<!DOCTYPE html>
<html><head><style>
.log_child_id_3520767439{ color: #008080 ; }
.log_child_id_90000000000000000001VIRTUALID{ color: #FF1493 ; }
.log_child_id_ABC_OPENID{ color: #228B22 ; }
</style></head><body>
<div class="log_child_id_3520767439">
  <span class="log_child_time" style="color:white;">2026-01-18 14:08:35</span>
  <span class="log_child_content">
    <span style="color:white;">&lt;Fronia芙萝妮娅&gt;</span>
    <span contenteditable="true">第一行<br>第二行'''
        '<img class="suitableImage" src="https://example.com/pic.png" alt="插图"></span>'
        '''
  </span>
</div>
<div class="log_child_id_90000000000000000001VIRTUALID">
  <span class="log_child_content">
    <span style="">&lt;转发角色&gt;</span>
    <span contenteditable="true">虚拟ID消息</span>
  </span>
</div>
<div class="log_child_id_ABC_OPENID">
  <span class="log_child_content">
    <span style="">&lt;官Bot用户&gt;</span>
    <span contenteditable="true">跨平台消息</span>
  </span>
</div>
</body></html>"""
    parsed = doc_converter.parse_logrender_doc_bytes(html.encode('utf-8'), filename='测试归墟.doc')
    assert parsed['total_entries'] == 3
    # 白字隐身已修正为 CSS 角色色 #008080
    assert parsed['entries'][0]['color'] == '#008080'
    # <br> 和 <img> 均被保留
    assert '\n' in parsed['entries'][0]['message']
    assert 'https://example.com/pic.png' in parsed['entries'][0]['message']
    # VIRTUALID 和非数字 OpenID 完整保留且拿到 CSS 颜色
    assert parsed['entries'][1]['sender']['id'] == '90000000000000000001VIRTUALID'
    assert parsed['entries'][1]['color'] == '#FF1493'
    assert parsed['entries'][2]['sender']['id'] == 'ABC_OPENID'
    assert parsed['entries'][2]['color'] == '#228B22'
    # 缺失时间保持 None，不填入 datetime.now()
    assert parsed['entries'][1]['time'] is None

    # 真正的 .docx ZIP 包给出友好提示
    with pytest.raises(ValueError, match='标准压缩 Word'):
        doc_converter.parse_logrender_doc_bytes(b'PK\x03\x04fake_docx', filename='real.docx')


def test_flexible_time_range_granularity():
    s_yr, e_yr = log_index.parse_flexible_time_range(range_text='2026')
    assert datetime.datetime.fromtimestamp(s_yr) == datetime.datetime(2026, 1, 1, 0, 0, 0)
    assert datetime.datetime.fromtimestamp(e_yr) == datetime.datetime(2026, 12, 31, 23, 59, 59)

    s_mo, e_mo = log_index.parse_flexible_time_range(range_text='2026-02')
    assert datetime.datetime.fromtimestamp(s_mo) == datetime.datetime(2026, 2, 1, 0, 0, 0)
    assert datetime.datetime.fromtimestamp(e_mo) == datetime.datetime(2026, 2, 28, 23, 59, 59)

    s_day, e_day = log_index.parse_flexible_time_range(range_text='2026-01-18')
    assert datetime.datetime.fromtimestamp(s_day) == datetime.datetime(2026, 1, 18, 0, 0, 0)
    assert datetime.datetime.fromtimestamp(e_day) == datetime.datetime(2026, 1, 18, 23, 59, 59)

    s_sec, e_sec = log_index.parse_flexible_time_range(
        start_text='2026-01-18 14:08:35',
        end_text='2026-01-18 14:09:10',
    )
    assert e_sec - s_sec == 35

    s_rng, e_rng = log_index.parse_flexible_time_range(range_text='2026-01 ~ 2026-03')
    assert datetime.datetime.fromtimestamp(s_rng) == datetime.datetime(2026, 1, 1, 0, 0, 0)
    assert datetime.datetime.fromtimestamp(e_rng) == datetime.datetime(2026, 3, 31, 23, 59, 59)


def test_log_index_search_and_merge(tmp_path: Path):
    uid1 = '11111111-1111-4111-8111-111111111111'
    uid2 = '22222222-2222-4222-8222-222222222222'
    f1 = tmp_path / f'log_{uid1}_个人活动34_归墟.olivadicelog'
    f2 = tmp_path / f'log_{uid2}_乌撒的猫.olivadicelog'
    f1.write_text(_sample_jsonl(), encoding='utf-8')
    f2.write_text(
        json.dumps(
            {
                'time': 1763366704,
                'type': 'recv',
                'message_id': '200',
                'deleted': False,
                'dect': {'host_id': None, 'group_id': '10001', 'user_id': '42'},
                'sender': {'id': '42', 'name': '猫猫'},
                'message': '喵',
            },
            ensure_ascii=False,
        )
        + '\n',
        encoding='utf-8',
    )

    mgr = log_index.LogIndexManager()
    res_uid = mgr.search(tmp_path, uuid_query='11111111')
    assert res_uid['total'] == 1
    assert res_uid['items'][0]['log_name'] == '个人活动34_归墟'

    res_name = mgr.search(tmp_path, name_query='乌撒')
    assert res_name['total'] == 1
    assert res_name['items'][0]['uuid'] == uid2

    res_time = mgr.search(tmp_path, time_range='2026-01')
    assert res_time['total'] == 1
    assert res_time['items'][0]['uuid'] == uid1

    # 合并排序与去重
    p1 = log_parser.parse_olivadicelog_text(f1.read_text(encoding='utf-8'), filename=f1.name)
    p2 = log_parser.parse_olivadicelog_text(f2.read_text(encoding='utf-8'), filename=f2.name)
    merged = log_parser.merge_parsed_logs([p1, p2, p2], dedupe=True, merged_name='合集')
    assert merged['log_name'] == '合集'
    assert merged['entries'][0]['sender']['name'] == '猫猫'
    # p2 被传入两次，因 message_id=200 去重后仅保留 1 条
    assert sum(1 for e in merged['entries'] if e['message_id'] == '200') == 1
    raw_jsonl = log_parser.serialize_olivadicelog(merged).decode('utf-8')
    assert '"type": "log_total_duration"' in raw_jsonl


def test_trpglog_atomic_write_and_race_guards(tmp_path: Path):
    uid = '33333333-3333-4333-8333-333333333333'
    src = tmp_path / f'log_{uid}_测试团.olivadicelog'
    src.write_text(_sample_jsonl(), encoding='utf-8')

    # 1. 正常原子落盘覆盖
    res = exporter.generate_and_write_trpglog_safe(src, log_uuid=uid)
    assert res['written'] is True
    trpg = src.with_suffix('.trpglog')
    assert trpg.is_file()
    trpg_text = trpg.read_text(encoding='utf-8')
    assert '天穹·岚将(750974449)' in trpg_text
    assert '这条撤回了' not in trpg_text

    # 2. OlivaDiceLogger 正在 .log end（logEndingLock=True）时礼让跳过落盘
    fake_core = types.SimpleNamespace(
        userConfig=types.SimpleNamespace(
            dictUserConfigData={
                'g1': {
                    'b1': {
                        'userType': 'group',
                        'configNote': {'logEndingLock': True, 'logNameDict': {'测试团': uid}},
                    }
                }
            }
        )
    )
    with mock.patch.dict(sys.modules, {'OlivaDiceCore': fake_core}):
        res_locked = exporter.generate_and_write_trpglog_safe(src, log_uuid=uid)
        assert res_locked['written'] is False
        assert res_locked['reason'] == 'ending_locked'
        assert len(res_locked['bytes']) > 0

    # 3. 模拟 Windows PermissionError 持久占用时安全清理临时文件且返回 file_busy
    with mock.patch('os.replace', side_effect=PermissionError('busy')):
        res_busy = exporter.generate_and_write_trpglog_safe(src, log_uuid=uid, replace_retries=2)
        assert res_busy['written'] is False
        assert res_busy['reason'] == 'file_busy'
    assert not list(tmp_path.glob('*.tmp'))


def test_uploader_multi_targets_and_freecell_links():
    calls = []

    def fake_http(method, url, *, files, data, headers, timeout, proxies):
        calls.append((method, url, data, headers))
        if 'fail.example' in url:
            return 503, 'service unavailable'
        if 'custom.example' in url:
            return 200, json.dumps({'data': {'download_url': 'https://cdn.example/logs/test.trpglog'}})
        return 200, 'OK'

    targets = config_store.default_upload_targets() + [
        {
            'id': 'custom_ok',
            'name': '自建站',
            'enabled': True,
            'upload_url': 'https://custom.example/upload',
            'method': 'POST',
            'file_field': 'file',
            'name_field': 'name',
            'extra_fields': {'token': 'abc'},
            'headers': {'X-Test': '1'},
            'response_url_path': 'data.download_url',
            'timeout_sec': 10,
            'retry_count': 1,
            'use_system_proxy': False,
            'viewer_links': [
                {
                    'label': 'Freecell 直链导入',
                    'template': (
                        'https://freecellraid.github.io/Freecell-log-studio/'
                        '#source=url&url={encoded_response_url}&format=standard-adapter'
                    ),
                }
            ],
        },
        {
            'id': 'custom_fail',
            'name': '故障站',
            'enabled': True,
            'upload_url': 'https://fail.example/upload',
            'method': 'POST',
            'file_field': 'file',
            'name_field': 'name',
            'extra_fields': {},
            'headers': {},
            'response_url_path': '',
            'timeout_sec': 10,
            'retry_count': 1,
            'use_system_proxy': False,
            'viewer_links': [],
        },
    ]

    uid = '7a2940f4-79ce-45c8-b97a-afc4811c0fda'
    res = uploader.upload_to_targets(
        b'hello trpglog',
        upload_name=f'log_{uid}_归墟',
        log_uuid=uid,
        log_name='归墟',
        targets=targets,
        http_request=fake_http,
    )
    assert res['success_count'] == 2
    assert res['fail_count'] == 1
    official_links = res['results'][0]['viewer_links']
    assert len(official_links) == 2
    assert official_links[0]['url'].startswith('https://logrender.dice.center/#2-log_')
    assert official_links[1]['url'].startswith(
        'https://freecellraid.github.io/Freecell-log-studio/#source=oliva&id=log_'
    )
    custom_links = res['results'][1]['viewer_links']
    assert 'source=url&url=https%3A%2F%2Fcdn.example%2Flogs%2Ftest.trpglog' in custom_links[0]['url']


def test_bridge_chunked_upload_download_and_menu_set_block(tmp_path: Path):
    log_dir = tmp_path / 'logs'
    log_dir.mkdir()
    uid = '44444444-4444-4444-8444-444444444444'
    (log_dir / f'log_{uid}_演练.olivadicelog').write_text(_sample_jsonl(), encoding='utf-8')

    store = config_store.ConfigStore(tmp_path / 'data')
    idx = log_index.LogIndexManager()
    br = bridge.ExporterBridge(store, idx, live_dir_resolver=lambda: log_dir)
    main._set_runtime_for_test(store, idx, br, sync_webui=True)

    # 分块上传本地 .doc 并分块下载 .md
    doc_raw = (
        '<style>.log_child_id_1{color:#0284C7;}</style>'
        '<div class="log_child_id_1"><span class="log_child_time">2026-01-18 12:00:00</span>'
        '<span class="log_child_content"><span>&lt;小芙&gt;</span>'
        '<span contenteditable="true">测试转换</span></span></div>'
    ).encode()
    ctx = {'session': 'sess-1', 'request_id': 'req-1'}
    st = br.dispatch(None, bridge.EVENT_UPLOAD_START, {'name': 'demo.doc', 'size': len(doc_raw), 'kind': 'doc'}, ctx)
    br.dispatch(
        None,
        bridge.EVENT_UPLOAD_CHUNK,
        {'transfer_id': st['transfer_id'], 'offset': 0, 'data': base64.b64encode(doc_raw).decode('ascii')},
        ctx,
    )
    fin = br.dispatch(None, bridge.EVENT_UPLOAD_FINISH, {'transfer_id': st['transfer_id']}, ctx)
    dl = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {'action': 'download_export', 'uploaded_ids': [fin['file_id']], 'options': {'format': 'md'}},
        ctx,
    )
    chunk = br.dispatch(
        None,
        bridge.EVENT_DOWNLOAD_CHUNK,
        {'transfer_id': dl['download']['transfer_id'], 'offset': 0},
        ctx,
    )
    assert chunk['done'] is True
    md_out = base64.b64decode(chunk['data']).decode('utf-8')
    assert '测试转换' in md_out

    # 批量导出 ZIP
    zip_res = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {
            'action': 'batch_export_zip',
            'source_id': 'live',
            'rel_paths': [f'log_{uid}_演练.olivadicelog'],
            'uploaded_ids': [fin['file_id']],
            'options': {'format': 'md'},
        },
        ctx,
    )
    zchunk = br.dispatch(
        None,
        bridge.EVENT_DOWNLOAD_CHUNK,
        {'transfer_id': zip_res['download']['transfer_id'], 'offset': 0},
        ctx,
    )
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(zchunk['data'])), 'r') as zf:
        assert len(zf.namelist()) == 2

    # 验证 Event.menu 的异步路径会先调用 set_block(True) 再回包
    replies = []
    blocked = []

    class FakeEvent:
        def __init__(self):
            self.data = types.SimpleNamespace(
                namespace='OlivaDiceLogExporter',
                webui={'request_id': 'r-async', 'session': 's1'},
                event=bridge.EVENT_REQUEST,
                payload={'action': 'bootstrap'},
            )

        def set_block(self, val):
            blocked.append(val)

        def send(self, target, req_id, resp):
            replies.append((target, req_id, resp))

    main._set_runtime_for_test(store, idx, br, sync_webui=False)
    ev = FakeEvent()
    main.Event.menu(ev, None)
    main._shutdown_webui_pool()
    # 等待线程池中任务完成
    import time as _t

    deadline = _t.monotonic() + 3.0
    while not replies and _t.monotonic() < deadline:
        _t.sleep(0.02)
    assert blocked == [True]
    assert len(replies) == 1
    assert replies[0][0] == 'webui'
    assert replies[0][1] == 'r-async'
    assert replies[0][2]['ok'] is True
    assert replies[0][2]['result']['version'] == '1.0.0'


def test_real_user_samples_if_present():
    sample_dir = Path(r'C:\Users\Administrator\Documents\log相关')
    if not sample_dir.is_dir():
        pytest.skip('本机样例目录不存在')
    # 验证真实 .doc 不会再出现 color: white 隐身字
    doc_file = sample_dir / '个人活动36-温存.doc'
    if doc_file.is_file():
        parsed = doc_converter.parse_logrender_doc_bytes(doc_file.read_bytes(), filename=doc_file.name)
        md, _ = exporter.render_markdown(parsed, config_store.default_export_options())
        assert 'color: white' not in md.lower()
        assert parsed['total_entries'] > 100

    # 验证真实 .olivadicelog 能完整解析且无报错
    oliva_file = sample_dir / 'merged_logs' / 'log_c5005023-6a66-4bf7-acf1-1f4703821fe5_乌撒的猫.olivadicelog'
    if oliva_file.is_file():
        parsed = log_parser.parse_olivadicelog_text(oliva_file.read_text(encoding='utf-8'), filename=oliva_file.name)
        assert parsed['warnings'] == []
        assert parsed['has_private_reply'] is True
        md, _ = exporter.render_markdown(parsed, config_store.default_export_options())
        assert '乌撒的猫' in md


def test_concurrent_logger_3055_and_exporter_trpglog_race(tmp_path: Path):
    """压测 OlivaDiceLogger 3.0.55 releaseLogFile 与本插件并发生成同一份 .trpglog，验证零损坏且零残留临时文件。"""
    import importlib.util
    import threading

    logger_src = Path(r'C:\Users\Administrator\projects\pr-work\OlivaDiceLogger\OlivaDiceLogger\logger.py')
    if not logger_src.is_file():
        pytest.skip('本地未找到 OlivaDiceLogger 源码')

    fake_core = types.ModuleType('OlivaDiceCore')
    fake_core.webTool = types.SimpleNamespace(get_system_proxy=lambda: None)
    fake_pkg = types.ModuleType('OlivaDiceLogger')
    fake_pkg.data = types.SimpleNamespace(
        dataPath=str(tmp_path),
        dataLogPath='/logger',
        dataLogUpload='http://127.0.0.1/mock',
    )
    (tmp_path / 'logger').mkdir()
    uid = '55555555-5555-4555-8555-555555555555'
    log_name = f'log_{uid}_并发压测'
    oliva_file = tmp_path / 'logger' / f'{log_name}.olivadicelog'
    oliva_file.write_text(_sample_jsonl(), encoding='utf-8')

    spec = importlib.util.spec_from_file_location('OlivaDiceLogger.logger', str(logger_src))
    logger_mod = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {'OlivaDiceCore': fake_core, 'OlivaDiceLogger': fake_pkg}):
        spec.loader.exec_module(logger_mod)
        fake_pkg.logger = logger_mod

        errors: list[Exception] = []

        def run_logger():
            try:
                for i in range(15):
                    assert logger_mod.releaseLogFile(log_name, total_duration=100 + i) is True
            except Exception as exc:
                errors.append(exc)

        def run_exporter():
            try:
                for _ in range(15):
                    res = exporter.generate_and_write_trpglog_safe(oliva_file, log_uuid=uid)
                    assert len(res['bytes']) > 0
            except Exception as exc:
                errors.append(exc)

        t1 = threading.Thread(target=run_logger)
        t2 = threading.Thread(target=run_exporter)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        assert errors == []
        trpg = oliva_file.with_suffix('.trpglog')
        assert trpg.is_file()
        final_text = trpg.read_text(encoding='utf-8')
        assert '天穹·岚将(750974449)' in final_text
        assert '这条撤回了' not in final_text
        assert not list((tmp_path / 'logger').glob('*.tmp'))
