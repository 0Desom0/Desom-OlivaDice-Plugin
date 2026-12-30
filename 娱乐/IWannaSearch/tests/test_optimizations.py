# -*- encoding: utf-8 -*-
"""针对 IWannaSearch 性能优化与稳定性修复的回归测试。"""

import gzip
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

PLUGIN_DIR = Path(__file__).resolve().parents[1]
PACKAGE = '_iwanna_search_opt_test'


def _make_event(
    message_text: str,
    user_id: str = '10001',
    group_id: str = '20001',
    bot_hash: str = 'bot-opt',
    platform: str = 'qq',
    func_type: str = 'group_message',
    inde_api=None,
    extend=None,
):
    data = types.SimpleNamespace(
        user_id=user_id,
        group_id=group_id,
        host_id='',
        message_id='msg-1',
        message=message_text,
        sender={'name': 'Tester', 'role': 'member'},
        extend=extend if extend is not None else {},
    )
    event = types.SimpleNamespace(
        data=data,
        bot_info=types.SimpleNamespace(id='90001', hash=bot_hash),
        base_info={'self_id': '90001'},
        platform={'platform': platform},
        plugin_info={'func_type': func_type},
        indeAPI=inde_api,
        reply=Mock(return_value={'active': True}),
    )
    return event


class IWannaSearchOptimizationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules_patch = patch.dict(sys.modules, {'OlivOS': types.ModuleType('OlivOS')})
        cls.modules_patch.start()
        spec = importlib.util.spec_from_file_location(PACKAGE, PLUGIN_DIR / '__init__.py')
        package = importlib.util.module_from_spec(spec)
        sys.modules[PACKAGE] = package
        spec.loader.exec_module(package)
        cls.main = package.main
        cls.message = package.main.message
        cls.function = package.main.message.function
        cls.utils = package.main.utils
        cls.markdown = package.main.message.markdown
        cls.webui = package.main.webui
        cls.config = package.main.message.config

    @classmethod
    def tearDownClass(cls):
        cls.modules_patch.stop()

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix='iwanna-opt-test-')
        self.addCleanup(self.temp_dir.cleanup)
        self.data_dir = os.path.join(self.temp_dir.name, 'data')
        data_patch = patch.object(self.config, 'plugin_data_dir', self.data_dir)
        data_patch.start()
        self.addCleanup(data_patch.stop)
        self.utils.invalidate_json_cache()
        self.function.reset_stop_event()
        self.message.clear_expired_selection_sessions(force=True)
        with self.function._index_lock:
            self.function._index_cache.update({
                'path': '',
                'built_at': 0.0,
                'count': 0,
                'items': [],
                'loaded': False,
                'mtime_ns': 0,
                'size': 0,
                'generation': 0,
                'snapshot': None,
            })
        self.function._clear_query_cache()
        with self.function._async_refresh_lock:
            self.function._last_refresh_failed_at = 0.0

    def _build_temp_index(self, items):
        with patch.object(self.function, 'fetch_json', return_value={'success': True, 'results': items}):
            res = self.function.rebuild_index(base_url='https://fangame-archive.com', timeout_seconds=30)
        self.assertTrue(res['ok'])
        return res

    def test_fast_exit_non_command_zero_disk_io(self):
        """普通闲聊与非本插件命令必须在纯内存中直接返回，触发零次磁盘读写。"""
        with (
            patch.object(self.utils, 'ensure_runtime_storage_by_event', side_effect=AssertionError('不应初始化目录')),
            patch.object(self.utils, 'load_global_config', side_effect=AssertionError('不应读全局配置')),
            patch.object(self.utils, 'load_bot_config', side_effect=AssertionError('不应读 Bot 配置')),
            patch.object(self.utils, 'save_json_file', side_effect=AssertionError('不应写盘')),
        ):
            self.message.handle_message(_make_event('今天天气真不错'), None)
            self.message.handle_message(_make_event('12345'), None)
            self.message.handle_message(_make_event('.r 1d100'), None)
            self.message.handle_message(_make_event('/help'), None)
            self.message.handle_message(_make_event('[OP:reply,id=99] 随便聊聊'), None)
        self.assertFalse(os.path.exists(self.data_dir))

    def test_initialize_bot_storage_skips_redundant_writes_and_recovers_after_wipe(self):
        """initialize_bot_storage 首次建盘后不重复覆写 bot_config，目录清空后可自动恢复。"""
        self.utils.initialize_bot_storage('bot-init-1', bot_id='1001')
        bot_cfg_path = self.utils.get_bot_config_file_path('bot-init-1')
        self.assertTrue(os.path.isfile(bot_cfg_path))

        with patch.object(self.utils, 'save_bot_config', side_effect=AssertionError('不应无条件覆写 bot_config')):
            self.utils.initialize_bot_storage('bot-init-1', bot_id='1001')

        # 模拟单测清空 bot_config.json 后，再次调用可自动恢复
        os.remove(bot_cfg_path)
        self.utils.initialize_bot_storage('bot-init-1', bot_id='1001')
        self.assertTrue(os.path.isfile(bot_cfg_path))

    def test_json_cache_mtime_size_invalidation_and_atomic_write(self):
        """验证 JSON (mtime_ns, size) 缓存命中、隔离拷贝、变更失效及原子写盘清理。"""
        file_path = os.path.join(self.data_dir, 'cache_test.json')
        self.assertTrue(self.utils.save_json_file(file_path, {'a': 1, 'items': ['x']}))

        # 缓存命中后不应再次 open 文件；且修改返回值不会污染缓存
        with patch('builtins.open', side_effect=AssertionError('缓存命中不应触发读盘')):
            val1 = self.utils.read_json_file(file_path, {})
        self.assertEqual(val1, {'a': 1, 'items': ['x']})
        val1['a'] = 999
        val1['items'].append('mutated')
        with patch('builtins.open', side_effect=AssertionError('缓存命中不应触发读盘')):
            val2 = self.utils.read_json_file(file_path, {})
        self.assertEqual(val2, {'a': 1, 'items': ['x']})

        # 外部写入不同大小后缓存自动失效重读
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump({'a': 2, 'items': ['x', 'y', 'z']}, f)
        val3 = self.utils.read_json_file(file_path, {})
        self.assertEqual(val3, {'a': 2, 'items': ['x', 'y', 'z']})

        # 原子替换失败时临时文件被清理且原文件保持完整
        with patch('os.replace', side_effect=OSError('replace failed')):
            ok = self.utils.save_json_file(file_path, {'a': 3})
        self.assertFalse(ok)
        leftovers = [name for name in os.listdir(self.data_dir) if name.endswith('.tmp')]
        self.assertEqual(leftovers, [])
        self.assertEqual(self.utils.read_json_file(file_path, {}), {'a': 2, 'items': ['x', 'y', 'z']})

    def test_render_result_list_loads_configs_once_per_page(self):
        """render_result_list 整页渲染仅加载一次配置/回复词/变量，缓存命中时零次读盘。"""
        self.utils.initialize_bot_storage('bot-page', bot_id='1002')
        event = _make_event('.iw needle', bot_hash='bot-page')
        session = {
            'results': [{'id': str(i), 'title': f'Game {i}', 'rating': 8.0, 'difficulty': 50.0} for i in range(1, 21)],
            'count': 20,
            'page_size': 8,
            'page_index': 0,
        }
        self.utils.invalidate_json_cache()

        real_open = open
        open_count = 0

        def counting_open(*args, **kwargs):
            nonlocal open_count
            open_count += 1
            return real_open(*args, **kwargs)

        with patch('builtins.open', side_effect=counting_open):
            page1 = self.message.render_result_list(event, session, compact=True)
        self.assertIn('Game 1', page1)
        self.assertIn('Game 8', page1)
        self.assertLessEqual(open_count, 4)

        # 二次渲染全部命中 JSON 缓存，零次文件打开
        open_count = 0
        with patch('builtins.open', side_effect=counting_open):
            page2 = self.message.render_result_list(event, session, compact=True)
        self.assertEqual(page1, page2)
        self.assertEqual(open_count, 0)

    def test_index_is_stale_and_warm_async_never_block_parsing_large_index(self):
        """index_is_stale 与 warm_index_async 绝不在调用线程同步解析 iwanna_index.json。"""
        items = [{'id': 1, 'title': 'A', 'tags': ['needle']}]
        self._build_temp_index(items)
        index_path = self.function.get_index_path()
        meta_path = self.function.get_index_meta_path(index_path)
        self.assertTrue(os.path.isfile(meta_path))

        # 清空内存缓存，确保冷态检查
        with self.function._index_lock:
            self.function._index_cache.update({'loaded': False, 'path': '', 'snapshot': None})

        real_open = open

        def guard_index_open(path, *args, **kwargs):
            if os.path.normcase(os.path.abspath(str(path))) == os.path.normcase(os.path.abspath(index_path)):
                raise AssertionError('调用线程不应直接打开 iwanna_index.json')
            return real_open(path, *args, **kwargs)

        # 1. 有侧车元数据时不打开大索引
        with patch('builtins.open', side_effect=guard_index_open):
            self.assertFalse(self.function.index_is_stale())

        # 2. 删除侧车元数据后仍按 st_mtime 判断，不打开大索引
        os.remove(meta_path)
        with patch('builtins.open', side_effect=guard_index_open):
            self.assertFalse(self.function.index_is_stale())

        # 3. 修改 mtime 到 48 小时前，判定为过期且依然不打开大索引
        old_ts = time.time() - 48 * 3600
        os.utime(index_path, (old_ts, old_ts))
        with patch('builtins.open', side_effect=guard_index_open):
            self.assertTrue(self.function.index_is_stale())

        # 4. warm_index_async 在调用线程零磁盘读取，仅拉起后台线程
        started = threading.Event()
        orig_get = self.function._get_cached_or_disk_entry

        def tracked_get():
            started.set()
            return orig_get()

        with patch.object(self.function, '_get_cached_or_disk_entry', side_effect=tracked_get):
            self.function.warm_index_async()
            self.assertTrue(started.wait(timeout=3.0))
        # 等待后台预热结束
        deadline = time.time() + 3.0
        while self.function._warm_running and time.time() < deadline:
            time.sleep(0.01)
        with self.function._index_lock:
            self.assertTrue(self.function._index_cache['loaded'])
            self.assertIsNotNone(self.function._index_cache['snapshot'])

    def test_refresh_backoff_and_orphan_cleanup(self):
        """远端刷新失败后触发退避不反复打 API；孤儿临时文件按 6 小时阈值后台清理。"""
        call_count = 0

        def failing_rebuild():
            nonlocal call_count
            call_count += 1
            return {'ok': False, 'error': 'remote down', 'items': [], 'count': 0, 'built_at': 0}

        with (
            patch.object(self.function, 'index_is_stale', return_value=True),
            patch.object(self.function, 'rebuild_index', side_effect=failing_rebuild),
        ):
            self.function.maybe_refresh_index_async()
            deadline = time.time() + 3.0
            while self.function._async_refresh_running and time.time() < deadline:
                time.sleep(0.01)
            self.assertEqual(call_count, 1)

            # 退避期内再次调用不应重复触发
            self.function.maybe_refresh_index_async()
            time.sleep(0.05)
            self.assertEqual(call_count, 1)

        # 孤儿清理：旧文件删除，新文件保留
        cache_dir = os.path.join(self.data_dir, 'cache')
        dl_dir = os.path.join(self.data_dir, 'botA', 'storage', 'downloads')
        os.makedirs(cache_dir, exist_ok=True)
        os.makedirs(dl_dir, exist_ok=True)
        old_idx_tmp = os.path.join(cache_dir, 'iwanna_index_old.tmp')
        fresh_idx_tmp = os.path.join(cache_dir, 'iwanna_index_new.tmp')
        old_dl = os.path.join(dl_dir, 'iwanna_old.zip')
        fresh_dl = os.path.join(dl_dir, 'iwanna_new.zip')
        for p in (old_idx_tmp, fresh_idx_tmp, old_dl, fresh_dl):
            with open(p, 'w', encoding='utf-8') as f:
                f.write('x')
        old_ts = time.time() - 7 * 3600
        os.utime(old_idx_tmp, (old_ts, old_ts))
        os.utime(old_dl, (old_ts, old_ts))

        self.function.cleanup_orphan_files_async(max_age_seconds=6 * 3600)
        deadline = time.time() + 3.0
        while self.function._cleanup_running and time.time() < deadline:
            time.sleep(0.01)
        self.assertFalse(os.path.exists(old_idx_tmp))
        self.assertFalse(os.path.exists(old_dl))
        self.assertTrue(os.path.exists(fresh_idx_tmp))
        self.assertTrue(os.path.exists(fresh_dl))

    def test_compiled_snapshot_queries_stats_lru_and_concurrent_rebuild(self):
        """验证编译快照 O(1) by_id、倒排筛选、空随机、LRU 隔离、本地统计及重建期间不断服。"""
        items = [
            {
                'id': 101, 'title': 'Needle Alpha', 'creator': 'Alice',
                'tags': ['needle', 'avoidance'], 'engine': 'Godot',
                'release_date': '2021-05-01', 'rating': 9.0, 'difficulty': 80.0,
                'rating_count': 15, 'file_size': 5 * 1024 * 1024,
                'source': [{'type': 'wiki', 'id': 'w1'}],
            },
            {
                'id': 102, 'title': 'Avoid Beta', 'creator': 'Bob',
                'tags': ['avoidance'], 'engine': 'GameMaker 8',
                'release_date': '2022-08-10', 'rating': 9.0, 'difficulty': 60.0,
                'rating_count': 10, 'file_size': 12 * 1024 * 1024,
                'source': [{'type': 'df', 'id': 'd2'}],
            },
            {
                'id': 103, 'title': 'Unrated Gamma', 'creator': 'Carol',
                'tags': ['trap'], 'engine': None,
                'release_date': None, 'rating': None, 'difficulty': None,
                'rating_count': 0, 'file_size': None,
                'source': [],
            },
        ]
        self._build_temp_index(items)
        snap = self.function._index_cache['snapshot']
        self.assertIsNotNone(snap)
        self.assertEqual(snap.by_id['101'], 0)
        self.assertIn('avoidance', snap.by_tag)

        # O(1) ID 查询 & LRU 隔离防污染
        res1 = self.function.search_local_index({'id': '101'})
        self.assertEqual([x['id'] for x in res1['results']], [101])
        res1['results'][0]['title'] = 'MUTATED'
        res1['results'][0]['tags'].append('hacked')
        res2 = self.function.search_local_index({'id': '101'})
        self.assertEqual(res2['results'][0]['title'], 'Needle Alpha')
        self.assertEqual(res2['results'][0]['tags'], ['needle', 'avoidance'])

        # 稳定降序排序（同分 9.0 时保持 101 在 102 前，None 永远排最后）
        res_sort = self.function.search_local_index({'sort': 'rating', 'order': 'desc', 'limit': 0})
        self.assertEqual([x['id'] for x in res_sort['results']], [101, 102, 103])

        # 空过滤 O(k) 随机抽样
        res_rand = self.function.random_local_index(2, {})
        self.assertEqual(res_rand['count'], 3)
        self.assertEqual(len(res_rand['results']), 2)

        # 后台重建持锁期间，并发查询继续命中旧快照而不打远端 API
        self.assertTrue(self.function._index_build_lock.acquire(blocking=False))
        try:
            with patch.object(self.function, 'request_api_url', side_effect=AssertionError('重建期间不应打远端 API')):
                during_search = self.function.request_search({'tag': 'avoidance'}, 'https://fangame-archive.com', 10)
                during_random = self.function.random_games(
                    1, base_url='https://fangame-archive.com', timeout_seconds=10
                )
            self.assertTrue(during_search['ok'])
            self.assertEqual(during_search['count'], 2)
            self.assertTrue(during_random['ok'])
            self.assertEqual(len(during_random['results']), 1)
        finally:
            self.function._index_build_lock.release()

        # 预聚合本地统计接口不触发网络请求
        with patch.object(self.function, 'fetch_json', side_effect=AssertionError('统计命中本地快照不应打远端 API')):
            tags = self.function.fetch_tags('https://fangame-archive.com', 10)
            engines = self.function.fetch_engines('https://fangame-archive.com', 10)
            dates = self.function.fetch_release_dates('https://fangame-archive.com', 10)
            catalog = self.function.fetch_catalog_all('https://fangame-archive.com', 10, limit=1)
        self.assertEqual(tags['count'], 3)
        self.assertEqual(tags['tags'][0], {'tag': 'avoidance', 'count': 2})
        self.assertEqual(engines['count'], 2)
        self.assertEqual(dates['dated'], 2)
        self.assertEqual(dates['undated'], 1)
        self.assertEqual(dates['earliest'], '2021-05-01')
        self.assertEqual(dates['latest'], '2022-08-10')
        self.assertEqual(catalog['catalog_size'], 3)
        self.assertEqual(len(catalog['results']), 1)

        # 传入独立合成列表给 _filter_local_items 也能走回退路径正常工作
        synthetic = [{'id': 999, 'title': 'Custom Only', 'tags': ['solo']}]
        self.assertEqual(len(self.function._filter_local_items(synthetic, {'tag': 'solo'})), 1)

    def test_fetch_json_gzip_and_request_search_timeout_preserved(self):
        """验证 fetch_json 自动发送并解压 gzip，且 request_search 传 dict 时保留超时参数。"""
        payload = {'success': True, 'count': 1, 'results': [{'id': 7, 'title': 'Gzipped'}]}
        gz_bytes = gzip.compress(json.dumps(payload).encode('utf-8'))

        class FakeResponse(io.BytesIO):
            def __init__(self, body):
                super().__init__(body)
                self.headers = self

            def get(self, key, default=''):
                if key.lower() == 'content-encoding':
                    return 'gzip'
                return default

            def get_content_charset(self):
                return 'utf-8'

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        captured_req = {}

        def fake_urlopen(req, timeout=None):
            captured_req['accept_encoding'] = req.get_header('Accept-encoding')
            captured_req['timeout'] = timeout
            return FakeResponse(gz_bytes)

        with patch('urllib.request.urlopen', side_effect=fake_urlopen):
            data = self.function.fetch_json('https://fangame-archive.com/api/test', 25)
        self.assertEqual(captured_req['accept_encoding'], 'gzip')
        self.assertEqual(captured_req['timeout'], 25)
        self.assertEqual(data['results'][0]['title'], 'Gzipped')

        # request_search(dict, base_url, timeout_seconds) 不得把超时覆盖成 10
        with patch.object(
            self.function, 'request_api_url', return_value={'ok': True, 'results': [], 'count': 0}
        ) as mock_api:
            self.function.request_search({'q': 'needle'}, 'https://fangame-archive.com', 27)
        mock_api.assert_called_once()
        self.assertEqual(mock_api.call_args[0][1], 27)

        with patch.object(
            self.function, 'request_api_url', return_value={'ok': True, 'results': [], 'count': 0}
        ) as mock_api:
            self.function.request_search({'q': 'needle'}, base_url='https://fangame-archive.com', timeout_seconds=33)
        mock_api.assert_called_once()
        self.assertEqual(mock_api.call_args[0][1], 33)

    def test_single_flight_cold_index_load(self):
        """多线程冷加载本地索引时受单飞锁保护，磁盘仅被解析一次。"""
        self._build_temp_index([{'id': 1, 'title': 'One', 'tags': ['needle']}])
        with self.function._index_lock:
            self.function._index_cache.update({'loaded': False, 'path': '', 'snapshot': None})

        disk_reads = 0
        read_lock = threading.Lock()
        real_read = self.function._read_index_from_disk

        def slow_read(path):
            nonlocal disk_reads
            time.sleep(0.05)
            with read_lock:
                disk_reads += 1
            return real_read(path)

        results = []
        with patch.object(self.function, '_read_index_from_disk', side_effect=slow_read):
            threads = [
                threading.Thread(target=lambda: results.append(self.function.search_local_index({'id': '1'})))
                for _ in range(6)
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=5.0)
        self.assertEqual(disk_reads, 1)
        self.assertEqual(len(results), 6)
        self.assertTrue(all(r['ok'] and r['count'] == 1 for r in results))

    def test_async_index_update_non_blocking_when_slow(self):
        """慢速远端重建时 .iw index update 立即回报已开始后台更新，完成后补发通知。"""
        release_event = threading.Event()
        completion_event = threading.Event()
        replies = []

        def record_reply(_evt, txt, **_kw):
            replies.append(txt)
            if '更新完成' in txt:
                completion_event.set()

        def slow_fetch(_url, _timeout):
            release_event.wait(timeout=5.0)
            return {'success': True, 'results': [{'id': 1, 'title': 'SlowGame'}]}

        event = _make_event('.iw index update')
        with (
            patch.object(self.message, '_INDEX_UPDATE_FAST_WAIT_SECONDS', 0.05),
            patch.object(self.message, 'sender_has_master_permission', return_value=True),
            patch.object(self.utils, 'reply_message', side_effect=record_reply),
            patch.object(self.function, 'fetch_json', side_effect=slow_fetch),
        ):
            t0 = time.perf_counter()
            self.message.handle_iw_index(event, 'update')
            elapsed = time.perf_counter() - t0
            self.assertLess(elapsed, 0.5)
            self.assertTrue(any('后台更新' in r for r in replies))
            release_event.set()
            self.assertTrue(completion_event.wait(timeout=3.0))
        self.assertTrue(any('共 1 条游戏' in r for r in replies))

    def test_onebot_skips_cover_download_no_double_markdown_and_button_strips_markup(self):
        """OneBot 不下载封面、不重复尝试 Markdown、不刷 error_log；按钮回调纯文本清洗标记。"""
        onebot_event = _make_event('.iw id 1', platform='qq', inde_api=None)
        game = {
            'id': '1',
            'title': 'Test Game',
            'cover_url': 'https://example.com/cover.png',
            'url': 'https://example.com/1.zip',
            'page_url': 'https://fangame-archive.com/?game=1',
            'rating': 8.5,
            'difficulty': 70.0,
        }

        with (
            patch.object(self.utils, 'prepare_local_image', side_effect=AssertionError('OneBot 不应下载封面')),
            patch.object(self.utils, 'error_log', side_effect=AssertionError('非 Markdown 平台不应刷 error_log')),
            patch.object(self.markdown, 'reply_markdown', wraps=self.markdown.reply_markdown) as md_spy,
        ):
            self.message.send_game_detail(onebot_event, game, prefix_key='reply_search_result_prefix')
            # reply_detail 在入口即返回 False，utils.reply_message(try_markdown=False) 不再调用 reply_markdown
            self.assertEqual(md_spy.call_count, 0)
            onebot_event.reply.assert_called_once()

            # 列表页回退同样只尝试一次 reply_markdown
            session = {'results': [game, game], 'count': 2, 'page_size': 8, 'page_index': 0}
            self.message.reply_result_page(onebot_event, session)
            self.assertEqual(md_spy.call_count, 1)

        # button_click 纯文本回退必须发送洗掉 Markdown/LaTeX 的 plain_message
        sent_payloads = []
        btn_event = _make_event(
            '',
            platform='qqguild',
            func_type='button_click',
            extend={'event_id': 'evt-1', 'chat_type': 'qq_group', 'chat_id': 'G1'},
            inde_api=types.SimpleNamespace(
                send_message=lambda **kw: (sent_payloads.append(kw) or {'active': True})
            ),
        )
        self.utils.reply_message(
            btn_event,
            '**粗体** $\\textcolor{#4FC3F7}{8.8/10}$',
            try_markdown=False,
        )
        self.assertEqual(len(sent_payloads), 1)
        self.assertNotIn('**', sent_payloads[0]['message'])
        self.assertNotIn('textcolor', sent_payloads[0]['message'])
        self.assertIn('8.8/10', sent_payloads[0]['message'])

    def test_selection_session_thread_safety_and_caps(self):
        """验证 selection_session_dict 并发安全、300 会话上限淘汰与 200 条目截断。"""
        # 200 条目上限
        big_results = [{'id': str(i), 'title': f'G{i}'} for i in range(250)]
        ev0 = _make_event('.iw test', user_id='u-big')
        self.message.save_selection_session(ev0, big_results, 250, 8, 300)
        sess = self.message.get_valid_selection_session(ev0)
        self.assertEqual(len(sess['results']), 200)
        self.assertEqual(sess['count'], 250)

        # 并发写入超过 300 个会话，总量被严格限制在 _MAX_SELECTION_SESSIONS 内
        self.message.clear_expired_selection_sessions(force=True)
        errors = []

        def worker(start_idx):
            try:
                for uid in range(start_idx, start_idx + 70):
                    ev = _make_event('.iw x', user_id=str(uid))
                    self.message.save_selection_session(ev, [{'id': '1', 'title': 'A'}], 1, 8, 300)
                    _ = self.message.has_active_selection_session(ev)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(k * 100,)) for k in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)
        self.assertEqual(errors, [])
        self.assertLessEqual(len(self.message.selection_session_dict), self.message._MAX_SELECTION_SESSIONS)

    def test_webui_concurrency_sync_bounds_and_lock_free_reads(self):
        """验证 WebUI 保存/导入同步更新下载并发、校验范围对齐、导出不重算 state 且单次读覆盖层。"""
        bot_hash = 'a' * 32
        proc = types.SimpleNamespace(
            Proc_data={
                'bot_info_dict': {
                    bot_hash: types.SimpleNamespace(id=10001, name='测试Bot', platform={'platform': 'qq'})
                }
            },
            log=Mock(),
        )

        # save_global / import_global 同步调用 set_download_concurrency
        with patch.object(self.function, 'set_download_concurrency') as mock_set_conc:
            res = self.webui.dispatch(
                {
                    'action': 'save_global',
                    'bot_hash': bot_hash,
                    'global_enable_switch': True,
                    'global_debug_mode_switch': False,
                    'api_base_url': 'https://fangame-archive.com',
                    'api_timeout_seconds': 25,
                    'result_page_size': 12,
                    'selection_timeout_seconds': 180,
                    'max_download_concurrency': 17,
                },
                proc,
            )
            self.assertTrue(res['ok'])
            mock_set_conc.assert_called_with(17)

            res_imp = self.webui.dispatch(
                {
                    'action': 'import_global',
                    'bot_hash': bot_hash,
                    'confirm': True,
                    'data': {'max_download_concurrency': 23},
                },
                proc,
            )
            self.assertTrue(res_imp['ok'])
            mock_set_conc.assert_called_with(23)

        # 边界对齐：api_timeout_seconds < 3 或 > 60、selection_timeout_seconds < 30 应被拒绝
        base_global = {
            'action': 'save_global',
            'bot_hash': bot_hash,
            'global_enable_switch': True,
            'global_debug_mode_switch': False,
            'api_base_url': 'https://fangame-archive.com',
            'api_timeout_seconds': 12,
            'result_page_size': 8,
            'selection_timeout_seconds': 300,
            'max_download_concurrency': 5,
        }
        with self.assertRaises(ValueError):
            self.webui.dispatch(dict(base_global, api_timeout_seconds=2), proc)
        with self.assertRaises(ValueError):
            self.webui.dispatch(dict(base_global, api_timeout_seconds=61), proc)
        with self.assertRaises(ValueError):
            self.webui.dispatch(dict(base_global, selection_timeout_seconds=15), proc)

        # export_* 不重复构造完整 state
        exp_g = self.webui.dispatch({'action': 'export_global', 'bot_hash': bot_hash}, proc)
        self.assertTrue(exp_g['ok'])
        self.assertNotIn('state', exp_g)
        self.assertIn('data', exp_g)
        self.assertIn('filename', exp_g)

        # 只读 get_state 与 export_global 不受全局 file_lock 阻塞（另一线程持锁仍可返回）
        locked = threading.Event()
        release = threading.Event()

        def hold_global_lock():
            with self.utils.file_lock:
                locked.set()
                release.wait(timeout=5.0)

        holder = threading.Thread(target=hold_global_lock, daemon=True)
        holder.start()
        self.assertTrue(locked.wait(timeout=2.0))
        try:
            got_state = self.webui.dispatch({'action': 'get_state', 'bot_hash': bot_hash}, proc)
            self.assertTrue(got_state['ok'])
        finally:
            release.set()
            holder.join(timeout=2.0)

        # get_bot_message_custom_items 只读一次覆盖层
        with patch.object(
            self.utils, 'load_bot_message_custom_overlay', wraps=self.utils.load_bot_message_custom_overlay
        ) as spy:
            items = self.utils.get_bot_message_custom_items(bot_hash)
        self.assertGreater(len(items), 0)
        self.assertEqual(spy.call_count, 1)


if __name__ == '__main__':
    unittest.main()
