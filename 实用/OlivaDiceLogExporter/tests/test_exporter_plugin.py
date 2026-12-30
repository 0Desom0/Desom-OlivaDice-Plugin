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


def test_doc_converter_fallback_parser_without_stdlib_html_parser(monkeypatch):
    html = """<!DOCTYPE html>
<html><head><style>
.log_child_id_3520767439{ color: #008080 ; }
</style></head><body>
<div class="log_child_id_3520767439">
  <span class="log_child_time" style="color:white;">2026-01-18 14:08:35</span>
  <span class="log_child_content">
    <span style="color:white;">&lt;Fronia&amp;芙萝妮娅&gt;</span>
    <span contenteditable="true">第一行<br/>第二行 &quot;测试&quot;<img class="suitableImage" src="https://example.com/pic.png" alt="插图" /></span>
  </span>
</div>
</body></html>"""
    monkeypatch.setattr(doc_converter, '_StdHTMLParser', None)
    monkeypatch.setattr(doc_converter, 'html_lib', None)

    class _CompatParser(doc_converter._FallbackHTMLParser):
        pass

    # 验证直接以 _FallbackHTMLParser 为基类时行为与 stdlib HTMLParser 一致
    orig_bases = doc_converter._LogRenderHTMLParser.__bases__
    try:
        doc_converter._LogRenderHTMLParser.__bases__ = (doc_converter._FallbackHTMLParser,)
        parsed = doc_converter.parse_logrender_doc_bytes(html.encode('utf-8'), filename='fallback_test.doc')
    finally:
        doc_converter._LogRenderHTMLParser.__bases__ = orig_bases

    assert parsed['total_entries'] == 1
    entry = parsed['entries'][0]
    assert entry['sender']['name'] == 'Fronia&芙萝妮娅'
    assert entry['color'] == '#008080'
    assert '第一行\n第二行 "测试"' in entry['message']
    assert 'https://example.com/pic.png' in entry['message']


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
    assert replies[0][2]['result']['version'] == '1.0.3'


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


def test_trpglog_import_dual_merge_modes_and_queue_batch(tmp_path: Path):
    """验证 .trpglog 导入（含多行/括号昵称/虚拟ID/GB18030）、正常拼接与线性时间双合并模式及跨源队列批量导出。"""
    trpg_text = (
        '小芙(团长)(10086) 2026-01-18 10:00:00\n'
        '第一行开场\n'
        '（轻笑）这行不应被误判为发言头\n'
        '白狐(121096913) 2026-01-18 10:05:00\n'
        '第二条较晚的 trpglog 消息\n'
        '路人(90000000000000000001VIRTUALID) 2026-01-18 10:02:00\n'
        '穿插在中间时间的虚拟ID消息\n'
    )
    # GB18030 编码也能正常解码
    decoded = log_parser.decode_text_bytes(trpg_text.encode('gb18030'))
    parsed_trpg = log_parser.parse_trpglog_text(
        decoded,
        filename='log_7a2940f4-79ce-45c8-b97a-afc4811c0fda_外传.trpglog',
    )
    assert parsed_trpg['source_kind'] == 'trpglog'
    assert parsed_trpg['uuid'] == '7a2940f4-79ce-45c8-b97a-afc4811c0fda'
    assert parsed_trpg['log_name'] == '外传'
    assert parsed_trpg['total_entries'] == 3
    assert parsed_trpg['has_virtual_id'] is True
    assert parsed_trpg['entries'][0]['sender']['name'] == '小芙(团长)'
    assert parsed_trpg['entries'][0]['sender']['id'] == '10086'
    assert '（轻笑）这行不应被误判为发言头' in parsed_trpg['entries'][0]['message']

    # 创建一份时间更晚的磁盘 .olivadicelog，与上面的 .trpglog 放进同一个混合队列测试两种合并模式
    log_dir = tmp_path / 'logs'
    log_dir.mkdir()
    uid_srv = '66666666-6666-4666-8666-666666666666'
    t_mid = int(datetime.datetime(2026, 1, 18, 10, 3, 0).timestamp())
    srv_file = log_dir / f'log_{uid_srv}_主线.olivadicelog'
    srv_file.write_text(
        json.dumps(
            {
                'time': t_mid,
                'type': 'recv',
                'message_id': 'm-mid',
                'deleted': False,
                'dect': {'host_id': None, 'group_id': '1', 'user_id': '200'},
                'sender': {'id': '200', 'name': '主线角色'},
                'message': '主线 10:03 消息',
            },
            ensure_ascii=False,
        )
        + '\n',
        encoding='utf-8',
    )

    store = config_store.ConfigStore(tmp_path / 'data')
    idx = log_index.LogIndexManager()
    br = bridge.ExporterBridge(store, idx, live_dir_resolver=lambda: log_dir)
    ctx = {'session': 'sess-queue', 'request_id': 'r1'}

    raw_trpg = trpg_text.encode('utf-8')
    st = br.dispatch(
        None,
        bridge.EVENT_UPLOAD_START,
        {'name': '外传.trpglog', 'size': len(raw_trpg), 'kind': 'trpglog'},
        ctx,
    )
    br.dispatch(
        None,
        bridge.EVENT_UPLOAD_CHUNK,
        {'transfer_id': st['transfer_id'], 'offset': 0, 'data': base64.b64encode(raw_trpg).decode('ascii')},
        ctx,
    )
    fin = br.dispatch(None, bridge.EVENT_UPLOAD_FINISH, {'transfer_id': st['transfer_id']}, ctx)
    assert fin['summary']['source_kind'] == 'trpglog'
    assert fin['summary']['active_entries'] == 3

    queue_items = [
        {'kind': 'source', 'source_id': 'live', 'rel_path': srv_file.name},
        {'kind': 'uploaded', 'file_id': fin['file_id']},
    ]

    # 1) 正常合并（append）：严格保持队列顺序，主线 10:03 排在 外传 10:00 之前
    prev_append = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {
            'action': 'preview_export',
            'items': queue_items,
            'merge_mode': 'append',
            'options': {'format': 'txt', 'time_format': 2, 'merge_same_user': False},
            'page': 1,
            'page_size': 50,
        },
        ctx,
    )
    txt_append = prev_append['preview']
    assert txt_append.index('主线 10:03 消息') < txt_append.index('第一行开场')
    assert txt_append.index('第二条较晚的 trpglog 消息') < txt_append.index('穿插在中间时间的虚拟ID消息')

    # 2) 时间顺序合并（chronological）：完全按时间戳线性排序 10:00 -> 10:02 -> 10:03 -> 10:05
    prev_chrono = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {
            'action': 'preview_export',
            'items': queue_items,
            'merge_mode': 'chronological',
            'options': {'format': 'txt', 'time_format': 2, 'merge_same_user': False},
            'page': 1,
            'page_size': 50,
        },
        ctx,
    )
    txt_chrono = prev_chrono['preview']
    assert (
        txt_chrono.index('第一行开场')
        < txt_chrono.index('穿插在中间时间的虚拟ID消息')
        < txt_chrono.index('主线 10:03 消息')
        < txt_chrono.index('第二条较晚的 trpglog 消息')
    )

    # 3) 队列批量导出 ZIP：把工作台角色改名配置一起应用到队列每份日志
    zip_res = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {
            'action': 'batch_export_zip',
            'items': queue_items,
            'options': {'format': 'md'},
            'speaker_overrides': {'200': {'name': '改名后的主线'}},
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
        names = zf.namelist()
        assert len(names) == 2
        combined_text = '\n'.join(zf.read(n).decode('utf-8') for n in names)
        assert '改名后的主线' in combined_text
        assert '第一行开场' in combined_text


def test_500k_entries_paged_preview_and_merge_performance(tmp_path: Path):
    """50 万条超长日志性能压测：验证建计划、双模式合并与缓存分页跳转均在高性能预算内。"""
    import time as _t

    total = 500_000
    base_ts = 1768716500
    speakers_meta = [
        {'id': '1001', 'name': '白狐', 'id_type': '', 'source_id': '', 'is_virtual': False},
        {'id': '1002', 'name': '天穹·岚将', 'id_type': '', 'source_id': '', 'is_virtual': False},
        {'id': '1003', 'name': '小芙', 'id_type': '', 'source_id': '', 'is_virtual': False},
    ]
    dect_shared = {'host_id': None, 'group_id': '984561811', 'user_id': '1001'}

    entries = [
        {
            'line_num': i + 1,
            'time': base_ts + (i // 2),
            'type': 'reply' if (i % 5 == 4) else 'recv',
            'message_id': str(i + 1),
            'message_ref_idx': '',
            'deleted': False,
            'dect': dect_shared,
            'sender': speakers_meta[i % 3],
            'is_bot': (i % 5 == 4),
            'message': f'第{i + 1}条测试跑团发言内容',
            'color': '',
            'raw': None,
        }
        for i in range(total)
    ]
    parsed_big = {
        'source_kind': 'olivadicelog',
        'source_path': '',
        'filename': 'log_77777777-7777-4777-8777-777777777777_五十万条超长团.olivadicelog',
        'uuid': '77777777-7777-4777-8777-777777777777',
        'log_name': '五十万条超长团',
        'duration_sec': total // 2,
        'recorded_duration_sec': total // 2,
        'first_time': base_ts,
        'last_time': base_ts + (total // 2),
        'total_entries': total,
        'active_entries': total,
        'deleted_count': 0,
        'group_ids': ['984561811'],
        'host_ids': [],
        'has_virtual_id': False,
        'has_private_reply': False,
        'speakers': [
            {
                'key': s['id'],
                'id': s['id'],
                'name': s['name'],
                'names': [s['name']],
                'is_bot': False,
                'is_virtual': False,
                'source_id': '',
                'count': total // 3,
                'color': '',
            }
            for s in speakers_meta
        ],
        'entries': entries,
        'warnings': [],
        'stats': log_parser.normalize_status_data(
            {'u1': {'id': '1001', '人物卡': {'白狐': {'成功': {'侦查': 99}, '失败': {'潜行': 1}}}}},
            speaker_name_map={'1001': '白狐'},
        ),
    }

    # 1. 50 万条构建轻量导出计划 + 首/中/末页渲染耗时
    opts = config_store.default_export_options()
    t0 = _t.perf_counter()
    plan = exporter.build_export_plan(parsed_big, opts)
    t_plan = _t.perf_counter() - t0

    t1 = _t.perf_counter()
    md_p1, fname, meta1 = exporter.render_export_page(plan, page=1, page_size=100)
    t_p1 = _t.perf_counter() - t1

    t2 = _t.perf_counter()
    md_mid, _, meta_mid = exporter.render_export_page(plan, page=2500, page_size=100)
    t_mid = _t.perf_counter() - t2

    t3 = _t.perf_counter()
    md_last, _, meta_last = exporter.render_export_page(plan, page=5000, page_size=100)
    t_last = _t.perf_counter() - t3

    assert fname == '五十万条超长团.md'
    assert meta1['exported_count'] == total
    assert meta1['total_pages'] == 5000
    assert meta1['range_start'] == 1 and meta1['range_end'] == 100
    assert 'message_count: 500000' in md_p1
    assert '第1条测试跑团发言内容' in md_p1
    assert '第100条测试跑团发言内容' in md_p1
    assert '## 检定统计' not in md_p1

    assert meta_mid['page'] == 2500
    assert meta_mid['range_start'] == 249_901 and meta_mid['range_end'] == 250_000
    assert '第249901条测试跑团发言内容' in md_mid
    assert '第250000条测试跑团发言内容' in md_mid
    assert not md_mid.startswith('---\ntitle:')

    assert meta_last['page'] == 5000
    assert meta_last['range_start'] == 499_901 and meta_last['range_end'] == 500_000
    assert '第500000条测试跑团发言内容' in md_last
    assert '## 检定统计' in md_last

    # 2. 通过 Bridge 缓存验证 50 万条连续翻页耗时
    store = config_store.ConfigStore(tmp_path / 'data_500k')
    idx = log_index.LogIndexManager()
    br = bridge.ExporterBridge(store, idx, live_dir_resolver=lambda: tmp_path)
    br._uploaded_files['big500k'] = {
        'session': 's500k',
        'updated': _t.monotonic(),
        'name': parsed_big['filename'],
        'parsed': parsed_big,
    }
    ctx = {'session': 's500k', 'request_id': 'r-500k'}

    tb0 = _t.perf_counter()
    r1 = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {
            'action': 'preview_export',
            'items': [{'kind': 'uploaded', 'file_id': 'big500k'}],
            'options': opts,
            'page': 1,
            'page_size': 100,
            'include_summary': True,
        },
        ctx,
    )
    t_bridge_p1 = _t.perf_counter() - tb0

    tb1 = _t.perf_counter()
    r_jump = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {
            'action': 'preview_export',
            'items': [{'kind': 'uploaded', 'file_id': 'big500k'}],
            'options': opts,
            'page': 3750,
            'page_size': 100,
            'include_summary': False,
        },
        ctx,
    )
    t_bridge_jump = _t.perf_counter() - tb1

    assert r1['meta']['total_pages'] == 5000
    assert 'summary' in r1
    assert 'summary' not in r_jump
    assert r_jump['meta']['page'] == 3750
    assert '第374901条测试跑团发言内容' in r_jump['preview']

    # 3. 50 万条拆两半验证双模式合并（append / chronological）耗时
    half_a = dict(parsed_big, entries=entries[:250_000], total_entries=250_000, active_entries=250_000)
    half_b = dict(parsed_big, entries=entries[250_000:], total_entries=250_000, active_entries=250_000)
    tm0 = _t.perf_counter()
    merged_app = log_parser.merge_parsed_logs([half_b, half_a], dedupe=False, reorder_pairs=False, merge_mode='append')
    t_merge_append = _t.perf_counter() - tm0
    assert merged_app['entries'][0]['message'] == '第250001条测试跑团发言内容'
    assert merged_app['entries'][-1]['message'] == '第250000条测试跑团发言内容'

    tm1 = _t.perf_counter()
    merged_chr = log_parser.merge_parsed_logs(
        [half_b, half_a], dedupe=False, reorder_pairs=False, merge_mode='chronological'
    )
    t_merge_chrono = _t.perf_counter() - tm1
    assert merged_chr['entries'][0]['message'] == '第1条测试跑团发言内容'
    assert merged_chr['entries'][-1]['message'] == '第500000条测试跑团发言内容'

    print(
        f'\n[500k perf] build_plan={t_plan*1000:.1f}ms | '
        f'page1={t_p1*1000:.2f}ms | page2500={t_mid*1000:.2f}ms | page5000={t_last*1000:.2f}ms | '
        f'bridge_p1={t_bridge_p1*1000:.1f}ms | bridge_jump3750={t_bridge_jump*1000:.2f}ms | '
        f'merge_append={t_merge_append*1000:.1f}ms | merge_chrono={t_merge_chrono*1000:.1f}ms'
    )
    assert t_plan < 2.5
    assert t_p1 < 0.05
    assert t_mid < 0.05
    assert t_last < 0.05
    assert t_bridge_jump < 0.05


def test_persistent_sqlite_index_and_single_rtt_bootstrap(tmp_path: Path):
    """验证 SQLite 持久化索引在插件重载后免重扫、force_refresh 仅增量重扫改动文件、bootstrap 单 RTT 直出首屏。"""
    log_dir = tmp_path / 'logs'
    log_dir.mkdir()
    uid1 = '88888888-8888-4888-8888-888888888888'
    f1 = log_dir / f'log_{uid1}_缓存测试.olivadicelog'
    f1.write_text(_sample_jsonl(), encoding='utf-8')
    db_path = tmp_path / 'data' / 'index_cache.sqlite3'

    # 1. 首次扫描并落盘 SQLite（顺带覆盖空字符串 sender.id / group_id / host_id 与含花括号昵称边界）
    uid_edge = '88888888-8888-4888-8888-888888888889'
    f_edge = log_dir / f'log_{uid_edge}_空ID边界.olivadicelog'
    f_edge.write_text(
        '\n'.join(
            [
                json.dumps(
                    {
                        'time': 1768716510,
                        'type': 'recv',
                        'message_id': 'm-empty-id',
                        'deleted': False,
                        'dect': {'host_id': '', 'group_id': '', 'user_id': ''},
                        'sender': {'id': '', 'name': '空ID{花括号}角色'},
                        'message': '空ID测试正文',
                    },
                    ensure_ascii=False,
                ),
                json.dumps(
                    {
                        'time': 1768716520,
                        'type': 'recv',
                        'message_id': 'm-del-after',
                        'dect': {'host_id': None, 'group_id': '12345', 'user_id': '9'},
                        'sender': {'id': '9', 'name': '撤回角色'},
                        'message': '被撤回在末尾标记',
                        'deleted': True,
                    },
                    ensure_ascii=False,
                ),
            ]
        )
        + '\n',
        encoding='utf-8',
    )

    mgr1 = log_index.LogIndexManager(cache_db_path=db_path)
    res1 = mgr1.search(log_dir, page=1, page_size=30)
    assert res1['total'] == 2
    by_uid = {it['uuid']: it for it in res1['items']}
    assert by_uid[uid1]['active_lines'] == 7
    assert by_uid[uid_edge]['active_lines'] == 1
    assert by_uid[uid_edge]['deleted_lines'] == 1
    assert by_uid[uid_edge]['group_ids'] == ['12345']
    assert by_uid[uid_edge]['host_ids'] == []
    assert '空ID{花括号}角色' in by_uid[uid_edge]['speaker_names']
    mgr1.close()
    assert db_path.is_file()

    # 2. 模拟插件重载：新建 LogIndexManager，未改动文件绝不触发 _scan_single_olivadicelog（即使 force_refresh=True）
    mgr2 = log_index.LogIndexManager(cache_db_path=db_path)
    with mock.patch.object(
        log_index,
        '_scan_single_olivadicelog',
        side_effect=AssertionError('未变更文件不应重新扫描磁盘'),
    ):
        res2 = mgr2.search(log_dir, page=1, page_size=30, force_refresh=True)
        assert res2['total'] == 2
        by_uid2 = {it['uuid']: it for it in res2['items']}
        assert by_uid2[uid1]['active_lines'] == 7
        assert by_uid2[uid1]['log_name'] == '缓存测试'
        assert by_uid2[uid_edge]['active_lines'] == 1

    # 3. bootstrap 单 RTT 直出 initial_search
    store = config_store.ConfigStore(tmp_path / 'data')
    br = bridge.ExporterBridge(store, mgr2, live_dir_resolver=lambda: log_dir)
    boot = br.dispatch(
        None,
        bridge.EVENT_REQUEST,
        {'action': 'bootstrap', 'include_initial_search': True, 'page_size': 30},
        {'session': 's-boot', 'request_id': 'rb1'},
    )
    assert 'initial_search' in boot
    assert boot['initial_search']['total'] == 2
    assert {it['uuid'] for it in boot['initial_search']['items']} == {uid1, uid_edge}
    mgr2.close()


def test_index_keeps_all_speakers_and_upgrades_legacy_truncated_cache(tmp_path: Path):
    """验证列表索引保留全部发言人姓名（不截断前 12 位），且旧版截断缓存升级后会自动补全重扫。"""
    import sqlite3

    log_dir = tmp_path / 'logs'
    log_dir.mkdir()
    uid_pretty = '99999999-1111-4111-8111-111111111111'
    uid_compact = '99999999-2222-4222-8222-222222222222'
    f_pretty = log_dir / f'log_{uid_pretty}_大型多人团.olivadicelog'
    f_compact = log_dir / f'log_{uid_compact}_紧凑JSON多人团.olivadicelog'

    lines_pretty = [
        json.dumps(
            {
                'time': 1768716600 + i,
                'type': 'recv',
                'message_id': f'mp-{i}',
                'deleted': False,
                'dect': {'host_id': 'h1', 'group_id': '90001', 'user_id': str(1000 + i)},
                'sender': {'id': str(1000 + i), 'name': f'角色甲{i:02d}'},
                'message': f'发言 {i}',
            },
            ensure_ascii=False,
        )
        for i in range(1, 26)
    ]
    f_pretty.write_text('\n'.join(lines_pretty) + '\n', encoding='utf-8')

    lines_compact = [
        json.dumps(
            {
                'time': 1768717600 + i,
                'type': 'recv',
                'message_id': f'mc-{i}',
                'deleted': False,
                'dect': {'host_id': 'h2', 'group_id': '90002', 'user_id': str(2000 + i)},
                'sender': {'id': str(2000 + i), 'name': f'紧凑角色{i:02d}'},
                'message': f'紧凑发言 {i}',
            },
            ensure_ascii=False,
            separators=(',', ':'),
        )
        for i in range(1, 26)
    ]
    f_compact.write_text('\n'.join(lines_compact) + '\n', encoding='utf-8')

    db_path = tmp_path / 'data' / 'index_cache.sqlite3'
    mgr = log_index.LogIndexManager(cache_db_path=db_path)
    res_all = mgr.search(log_dir, page=1, page_size=30)
    by_uid = {it['uuid']: it for it in res_all['items']}
    assert by_uid[uid_pretty]['speaker_count'] == 25
    assert len(by_uid[uid_pretty]['speaker_names']) == 25
    assert '角色甲13' in by_uid[uid_pretty]['speaker_names']
    assert '角色甲25' in by_uid[uid_pretty]['speaker_names']
    assert by_uid[uid_compact]['speaker_count'] == 25
    assert len(by_uid[uid_compact]['speaker_names']) == 25
    assert '紧凑角色25' in by_uid[uid_compact]['speaker_names']

    # 第 13 位与第 25 位角色均可直接通过列表搜索命中
    hit_pretty = mgr.search(log_dir, name_query='角色甲25')
    assert [it['uuid'] for it in hit_pretty['items']] == [uid_pretty]
    hit_compact = mgr.search(log_dir, name_query='紧凑角色25')
    assert [it['uuid'] for it in hit_compact['items']] == [uid_compact]
    mgr.close()

    # 模拟旧版 SQLite 缓存：无 index_version 且 speaker_names 被截断为 12 位
    conn = sqlite3.connect(str(db_path))
    rows = conn.execute('SELECT norm_path, payload FROM file_index').fetchall()
    for norm_path, payload in rows:
        data = json.loads(payload)
        data.pop('index_version', None)
        data['speaker_names'] = data['speaker_names'][:12]
        conn.execute(
            'UPDATE file_index SET payload = ? WHERE norm_path = ?',
            (json.dumps(data, ensure_ascii=False, separators=(',', ':')), norm_path),
        )
    conn.commit()
    conn.close()

    # 重新加载后应自动识别旧版截断记录并补全全部 25 位角色
    mgr_upgraded = log_index.LogIndexManager(cache_db_path=db_path)
    hit_after_upgrade = mgr_upgraded.search(log_dir, name_query='角色甲25')
    assert [it['uuid'] for it in hit_after_upgrade['items']] == [uid_pretty]
    assert len(hit_after_upgrade['items'][0]['speaker_names']) == 25
    mgr_upgraded.close()


def test_same_account_multi_nicknames_index_and_virtual_rename_sync(tmp_path: Path):
    """验证同 QQ/OpenID 多曾用名在索引中全部保留，且导出启用同号改名联动时同步改名至合并转发虚拟角色。"""
    log_dir = tmp_path / 'logs'
    log_dir.mkdir()
    uid = 'aaaaaaaa-1111-4111-8111-111111111111'
    log_file = log_dir / f'log_{uid}_同号多曾用名.olivadicelog'
    raw_lines = [
        json.dumps(
            {
                'time': 1768718001,
                'type': 'recv',
                'message_id': 'm1',
                'deleted': False,
                'dect': {'host_id': 'h1', 'group_id': '10086', 'user_id': '20260001'},
                'sender': {'id': '20260001', 'name': '旧名片_张三'},
                'message': '第一句发言',
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                'time': 1768718010,
                'type': 'recv',
                'message_id': 'm2',
                'deleted': False,
                'dect': {'host_id': 'h1', 'group_id': '10086', 'user_id': '20260001'},
                'sender': {'id': '20260001', 'name': '新名片_李四'},
                'message': '改名片后的发言',
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                'time': 1768718020,
                'type': 'recv',
                'message_id': 'm3',
                'deleted': False,
                'dect': {'host_id': 'h1', 'group_id': '10086', 'user_id': '20260001'},
                'sender': {
                    'id': 'fwd001VIRTUALID',
                    'name': '转发里的张三',
                    'id_type': 'forward_virtual',
                    'source_id': '20260001',
                },
                'message': '合并转发里的同账号消息',
            },
            ensure_ascii=False,
        ),
    ]
    log_file.write_text('\n'.join(raw_lines) + '\n', encoding='utf-8')

    # 1. 列表索引：同 QQ 号的旧名片与新名片均应保留，且均可搜索命中
    mgr = log_index.LogIndexManager(cache_db_path=tmp_path / 'data' / 'idx.sqlite3')
    hit_old = mgr.search(log_dir, name_query='旧名片_张三')
    hit_new = mgr.search(log_dir, name_query='新名片_李四')
    assert [it['uuid'] for it in hit_old['items']] == [uid]
    assert [it['uuid'] for it in hit_new['items']] == [uid]
    names = hit_old['items'][0]['speaker_names']
    assert '旧名片_张三' in names
    assert '新名片_李四' in names
    assert '转发里的张三' in names
    mgr.close()

    # 2. 导出引擎：关闭联动时虚拟角色保留原名；开启联动时同一账号（含 source_id）统一改名
    parsed = log_parser.parse_olivadicelog_text(log_file.read_text(encoding='utf-8'), filename=log_file.name)
    overrides = {'20260001': {'name': '统一角色名_王五'}}

    md_unlinked, _ = exporter.render_markdown(
        parsed,
        options={'md_color_mode': 'plain', 'link_same_account_name': False},
        speaker_overrides=overrides,
    )
    assert '统一角色名_王五' in md_unlinked
    assert '旧名片_张三' not in md_unlinked
    assert '新名片_李四' not in md_unlinked
    assert '转发里的张三' in md_unlinked

    md_linked, _ = exporter.render_markdown(
        parsed,
        options={'md_color_mode': 'plain', 'link_same_account_name': True},
        speaker_overrides=overrides,
    )
    assert '统一角色名_王五' in md_linked
    assert '旧名片_张三' not in md_linked
    assert '新名片_李四' not in md_linked
    assert '转发里的张三' not in md_linked

    # 分页预览计划同样生效
    plan = exporter.build_export_plan(
        parsed,
        options={'format': 'txt', 'link_same_account_name': True},
        speaker_overrides=overrides,
    )
    page_text, _, _ = exporter.render_export_page(plan, page=1, page_size=50)
    assert '统一角色名_王五' in page_text
    assert '转发里的张三' not in page_text
