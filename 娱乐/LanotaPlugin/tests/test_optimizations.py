# -*- encoding: utf-8 -*-
"""LanotaPlugin 性能优化、并发安全与兼容性回归测试。"""

import ast
import json
import math
import random
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import grpc
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from LanotaPlugin import b30, china_grpc, config, function  # noqa: E402
from LanotaPlugin import message, pages, portal, song_sync, utils  # noqa: E402

PLUGIN_DIR = Path(__file__).resolve().parents[1]


def _make_event(text: str = '', user_id: str = '1001', group_id: str = '2001', bot_hash: str = 'bot-opt'):
    return SimpleNamespace(
        data=SimpleNamespace(
            message=text, user_id=user_id, group_id=group_id, message_id='m1',
            sender={'name': 'Tester'}, extend={'chat_type': 'qq_group', 'chat_id': group_id},
        ),
        bot_info=SimpleNamespace(id='9001', hash=bot_hash),
        base_info={'self_id': '9001'},
        platform={'platform': 'qq', 'sdk': 'onebot'},
        plugin_info={'func_type': 'group_message' if group_id else 'private_message'},
        reply=Mock(),
        indeAPI=SimpleNamespace(),
    )


def test_fast_path_non_command_zero_disk_read(monkeypatch):
    monkeypatch.setattr(message, 'search_session_dict', {})
    monkeypatch.setattr(message, 'selection_cards', {})
    monkeypatch.setattr(utils, 'initialized', True)
    no_io = AssertionError('普通闲聊不应触发任何配置读取或磁盘 I/O')
    monkeypatch.setattr(utils, 'load_bot_config', Mock(side_effect=no_io))
    monkeypatch.setattr(utils, 'load_global_config', Mock(side_effect=no_io))
    monkeypatch.setattr(utils, 'is_group_disabled', Mock(side_effect=no_io))
    monkeypatch.setattr(utils, 'initialize_plugin', Mock(side_effect=no_io))
    monkeypatch.setattr(utils, 'read_json_file', Mock(side_effect=no_io))
    monkeypatch.setattr(utils, 'save_json_file', Mock(side_effect=no_io))

    for text in ('今天吃什么', '12345', '.r 1d100', '/help', '。jrrp', '［OP:at,id=1］你好'):
        assert message.handle_message(_make_event(text), None) is None

    # 存在活跃会话时，无前缀序号输入仍应进入会话处理（不因快筛误拦截）
    monkeypatch.setattr(message, 'search_session_dict', {})
    monkeypatch.setattr(utils, 'load_bot_config', Mock(return_value={'bot_enable_switch': True}))
    monkeypatch.setattr(utils, 'load_global_config', Mock(return_value={'global_enable_switch': True}))
    monkeypatch.setattr(utils, 'is_group_disabled', Mock(return_value=False))
    ev = _make_event('2')
    message.save_search_session(ev, [{'id': 1, 'title': 'A'}], None)
    handled = Mock(return_value=True)
    monkeypatch.setattr(message, 'handle_search_session_input', handled)
    message.handle_message(ev, None)
    handled.assert_called_once()


def test_load_song_data_cache_and_single_pass_sanitize(tmp_path, monkeypatch):
    song_file = tmp_path / 'song_list.json'
    clean_songs = [
        {'id': 1, 'title': 'Clean Alpha', 'artist': 'Composer A', 'chapter': '1-1', 'notes': {'master': 1200}},
        {'id': 2, 'title': 'Clean Beta', 'artist': 'Composer B', 'chapter': '1-2', 'notes': {'master': 1300}},
    ]
    song_file.write_text(json.dumps(clean_songs, ensure_ascii=False), encoding='utf-8')
    monkeypatch.setattr(utils, 'get_song_list_path', lambda: str(song_file))
    monkeypatch.setattr(function, '_song_cache', {'key': None, 'data': None}, raising=False)

    # 无 HTML 标记的数据单遍清洗直接返回原对象（零深拷贝）
    raw_loaded = json.loads(song_file.read_text(encoding='utf-8'))
    assert song_sync.sanitize_song_markup(raw_loaded) is raw_loaded
    dirty = [{'title': 'Hello <b>World</b> &amp; X'}]
    cleaned = song_sync.sanitize_song_markup(dirty)
    assert cleaned[0]['title'] == 'Hello World & X'

    spy = Mock(wraps=song_sync.sanitize_song_markup)
    monkeypatch.setattr(song_sync, 'sanitize_song_markup', spy)
    r1 = function.load_song_data()
    r2 = function.load_song_data()
    assert spy.call_count == 1
    assert r1 is r2

    # copy_data=True 返回隔离深拷贝，修改不影响缓存
    c1 = function.load_song_data(copy_data=True)
    c1[0]['title'] = 'MUTATED'
    assert function.load_song_data()[0]['title'] == 'Clean Alpha'

    # 文件大小/mtime 变化后自动失效重读
    time.sleep(0.01)
    clean_songs.append({'id': 3, 'title': 'New Gamma', 'chapter': '2-1'})
    song_file.write_text(json.dumps(clean_songs, ensure_ascii=False), encoding='utf-8')
    r3 = function.load_song_data()
    assert len(r3) == 3 and r3[2]['title'] == 'New Gamma'


def _brute_force_infer_score(single_rating, total, chart_constant):
    rating_value = b30._safe_float(single_rating)
    total_value = b30._safe_int(total)
    constant_value = b30._safe_float(chart_constant)
    if (
        rating_value is None or total_value is None or constant_value is None
        or rating_value < 0 or total_value <= 0 or constant_value <= 0
    ):
        return None
    target_hundredths = math.floor(rating_value * 100 + 1e-7)
    candidate_ex_scores = []
    for ex_score in range(2 * total_value + 1):
        candidate = b30._calculate_ex_rating(ex_score, total_value, constant_value)
        candidate_hundredths = math.floor(float(candidate['singleRatingExact']) * 100 + 1e-9)
        if candidate_hundredths == target_hundredths:
            candidate_ex_scores.append(ex_score)
    if not candidate_ex_scores:
        return None
    first_ex_score = candidate_ex_scores[0]
    last_ex_score = candidate_ex_scores[-1]
    inferred_ex_score = (first_ex_score + last_ex_score) // 2
    result = b30._calculate_ex_rating(inferred_ex_score, total_value, constant_value)
    first_result = b30._calculate_ex_rating(first_ex_score, total_value, constant_value)
    last_result = b30._calculate_ex_rating(last_ex_score, total_value, constant_value)
    result.update({
        'inferred': True,
        'singleRatingInput': target_hundredths / 100,
        'inferredScoreMin': first_result['score'],
        'inferredScoreMax': last_result['score'],
        'inferredAccuracyMin': first_result['scoreAccuracy'],
        'inferredAccuracyMax': last_result['scoreAccuracy'],
    })
    return result


def test_infer_score_bisect_exact_equivalence_and_speed():
    rng = random.Random(20261230)
    cases = []
    for total in (1, 2, 3, 10, 57, 233, 1010):
        constant = 12.0 + (total % 40) * 0.1
        for _ in range(14):
            ex = rng.randint(0, 2 * total)
            r = b30._calculate_ex_rating(ex, total, constant)
            rating = math.floor(float(r['singleRatingExact']) * 100) / 100
            cases.append((rating, total, round(constant, 2)))
        cases.extend([
            (0.0, total, round(constant, 2)),
            (30.0, total, round(constant, 2)),
            (15.55, total, 15.5),
            (12.34, total, 13.7),
            (-0.01, total, 15.0),
            (5.0, 0, 15.0),
        ])

    for case in cases:
        expected = _brute_force_infer_score(*case)
        actual = b30.infer_score_from_single_rating(*case)
        assert actual == expected, f'mismatch for {case}: expected={expected}, got={actual}'

    perf_cases = [(11.23, 233, 15.2), (14.88, 500, 14.8), (9.42, 1200, 13.5), (17.65, 2000, 15.9)]
    t0 = time.perf_counter()
    for i in range(600):
        c = perf_cases[i % len(perf_cases)]
        b30.infer_score_from_single_rating(*c)
    fast_elapsed = time.perf_counter() - t0

    t1 = time.perf_counter()
    for c in perf_cases[:2]:
        _brute_force_infer_score(*c)
    slow_elapsed = time.perf_counter() - t1
    # 二分版本单位耗时远低于暴力遍历（实测 ~150-250 倍提速，断言保守 50 倍裕度避免抖动误报）
    assert (fast_elapsed / 600) * 50 < (slow_elapsed / 2), (
        f'fast avg={(fast_elapsed / 600) * 1e3:.4f}ms vs brute avg={(slow_elapsed / 2) * 1e3:.4f}ms'
    )


def test_random_index_no_network(monkeypatch):
    monkeypatch.setattr('urllib.request.urlopen', Mock(side_effect=AssertionError('禁止联网')))
    monkeypatch.setattr('requests.get', Mock(side_effect=AssertionError('禁止联网')))
    values = [function.random_index(1000) for _ in range(500)]
    assert all(isinstance(v, int) and 0 <= v <= 1000 for v in values)
    assert len(set(values)) > 50
    assert function.random_index(0) == 0
    assert function.random_index(-5) == 0


def test_user_data_atomic_rmw_concurrency(tmp_path, monkeypatch):
    data_dir = tmp_path / 'data'
    monkeypatch.setattr(config, 'plugin_data_dir', str(data_dir))
    user_file = tmp_path / 'UserData.json'
    monkeypatch.setattr(utils, 'get_user_data_path', lambda bot_hash=None: str(user_file))
    monkeypatch.setattr(utils, 'ensure_user_data_file', lambda bot_hash=None: str(user_file))
    user_file.write_text('{"counter": 0}', encoding='utf-8')
    utils.invalidate_json_cache(str(user_file))

    errors = []

    def worker():
        try:
            for _ in range(20):
                function.update_user_data(None, lambda d: d.__setitem__('counter', int(d.get('counter', 0)) + 1))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10.0)

    assert errors == []
    assert json.loads(user_file.read_text(encoding='utf-8'))['counter'] == 160
    assert not list(tmp_path.glob('*.tmp'))
    # 清理缓存引用，避免影响后续测试
    utils.invalidate_json_cache(str(user_file))


def test_copy_seed_file_binary_no_json_corruption(tmp_path):
    seed = tmp_path / 'seed.ttf'
    target = tmp_path / 'out' / 'fonts.ttf'
    payload = b'\x00\x01\x00\x00' + b'\xab' * 8192
    seed.write_bytes(payload)

    utils.copy_seed_file(seed, str(target), {})
    assert target.read_bytes() == payload

    # 过小的非法二进制种子绝不落盘为 {} JSON
    bad_seed = tmp_path / 'tiny.ttf'
    bad_seed.write_bytes(b'tiny')
    bad_target = tmp_path / 'out2' / 'fonts.ttf'
    assert utils.copy_binary_seed_file(bad_seed, bad_target) is False
    assert not bad_target.exists()

    utils.copy_seed_file(bad_seed, str(bad_target), {})
    assert not bad_target.exists()


def test_pages_ritmo_cache_stability_and_report_non_eviction(tmp_path, monkeypatch):
    song_file = tmp_path / 'song_list.json'
    song_file.write_text('[{"title": "A"}]', encoding='utf-8')
    monkeypatch.setattr(utils, 'get_song_list_path', lambda: str(song_file))

    ritmo_v1 = pages.version('ritmo')
    time_v1 = pages.version('time')
    time.sleep(0.02)
    song_file.write_text('[{"title": "A"}, {"title": "B"}]', encoding='utf-8')
    assert pages.version('ritmo') == ritmo_v1
    assert pages.version('time') != time_v1

    # report 页渲染到 generate_image/，不写入也不淘汰 portal_cache/ 中的长页缓存
    plugin_data = tmp_path / 'plugin_data'
    gen_dir = tmp_path / 'gen_image'
    cache_dir = plugin_data / 'portal_cache'
    cache_dir.mkdir(parents=True)
    sentinels = []
    for i in range(3):
        p = cache_dir / f'table_{i}.png'
        p.write_bytes(b'keep-me')
        sentinels.append(p)

    monkeypatch.setattr(utils, 'get_plugin_data_dir', lambda: str(plugin_data))
    monkeypatch.setattr(utils, 'get_generate_image_dir', lambda: str(gen_dir))
    monkeypatch.setattr(function, 'cleanup_image_cache', lambda: None)

    def fake_render(data, _kind, _prefix, *, page_path, deadline):
        page_path.write_bytes(b'\x89PNG\r\n\x1a\nfake-report')
        return True

    monkeypatch.setattr(portal, '_render_card', fake_render)
    out_paths = []
    for i in range(4):
        result = portal.render_page('report', {'idx': i}, ['report-v1'])
        assert result is not None
        out_paths.append(Path(result))

    assert all(p.parent == gen_dir.resolve() and p.is_file() for p in out_paths)
    assert all(s.is_file() and s.read_bytes() == b'keep-me' for s in sentinels)
    assert not list(cache_dir.glob('report_*.png'))


class _FakeGrpcError(grpc.RpcError):
    def __init__(self, status_code):
        super().__init__(str(status_code))
        self._status = status_code

    def code(self):
        return self._status


def test_china_grpc_not_found_preserves_channel_and_transport_error_resets(monkeypatch):
    channel = Mock()
    rpc_callable = Mock()
    channel.unary_unary.return_value = rpc_callable
    monkeypatch.setattr(china_grpc, 'community_channel', channel)
    monkeypatch.setattr(china_grpc, 'GRPC_AVAILABLE', True)
    monkeypatch.setattr(china_grpc, 'grpc', grpc)
    monkeypatch.setattr(
        grpc, 'channel_ready_future',
        lambda ch: SimpleNamespace(result=lambda timeout=None: None),
    )

    # NOT_FOUND 属于正常业务错误：通道保留，抛 ChinaPlayerNotFoundError
    rpc_callable.side_effect = _FakeGrpcError(grpc.StatusCode.NOT_FOUND)
    with pytest.raises(china_grpc.ChinaPlayerNotFoundError):
        china_grpc._call('SearchPlayer', b'', 5)
    assert china_grpc.community_channel is channel
    channel.close.assert_not_called()

    # INVALID_ARGUMENT 同样不拆通道
    rpc_callable.side_effect = _FakeGrpcError(grpc.StatusCode.INVALID_ARGUMENT)
    with pytest.raises(china_grpc.ChinaGrpcError):
        china_grpc._call('SearchPlayer', b'', 5)
    assert china_grpc.community_channel is channel
    channel.close.assert_not_called()

    # UNAVAILABLE 传输异常：释放并重建通道引用
    rpc_callable.side_effect = _FakeGrpcError(grpc.StatusCode.UNAVAILABLE)
    with pytest.raises(china_grpc.ChinaGrpcError):
        china_grpc._call('SearchPlayer', b'', 5)
    assert china_grpc.community_channel is None
    channel.close.assert_called_once()


def test_message_and_runtime_python_311_ast_and_html_fonts_fix():
    for fp in PLUGIN_DIR.glob('*.py'):
        src = fp.read_bytes().decode('utf-8-sig')
        ast.parse(src, filename=str(fp), feature_version=(3, 11))

    html = (PLUGIN_DIR / 'Data' / 'lanota_portal_b30.html').read_text(encoding='utf-8')
    assert '      }\n      document.fonts.ready.then(() => {' in html.replace('\r\n', '\n')


def test_handle_save_cleanup_and_admin_single_flight(monkeypatch):
    monkeypatch.setattr(message, 'search_session_dict', {'k': {'updated_at': time.time()}})
    monkeypatch.setattr(message, 'selection_cards', {('k', 'r', 'c'): {'updated_at': time.time()}})
    with message.b30_cooldown_lock:
        message.b30_last_used['u'] = time.time()

    close_grpc = Mock()
    close_portal = Mock()
    monkeypatch.setattr(message.china_grpc, 'close_channel', close_grpc)
    monkeypatch.setattr(message.portal, 'close', close_portal)
    monkeypatch.setattr(utils, 'debug_log', Mock())

    message.handle_save(None, None)
    close_grpc.assert_called_once()
    close_portal.assert_called_once()
    assert message.search_session_dict == {}
    assert message.selection_cards == {}
    assert message.b30_last_used == {}

    # 非阻塞单飞锁：另一线程持锁时立即回复提示并跳过重型命令，绝不等待锁或执行爬虫
    monkeypatch.setattr(utils, 'sender_has_master_permission', lambda _: True)
    replies = []
    monkeypatch.setattr(message, 'reply_text', lambda _e, txt, *_a, **_k: replies.append(txt))
    run_full = Mock(side_effect=AssertionError('锁被占用时不应执行 run_full_check'))
    monkeypatch.setattr(message.crawler, 'run_full_check', run_full)

    assert message._admin_job_lock.acquire(timeout=1.0)
    t = None
    try:
        t = threading.Thread(target=lambda: message.handle_fullcheck(_make_event('/la fullcheck'), ''))
        t.start()
        t.join(timeout=3.0)
        assert not t.is_alive()
        assert run_full.call_count == 0
        assert any('正在执行' in r for r in replies)
    finally:
        message._admin_job_lock.release()
