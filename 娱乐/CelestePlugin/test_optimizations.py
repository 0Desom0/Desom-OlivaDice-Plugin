# -*- encoding: utf-8 -*-
"""CelestePlugin 性能优化与生命周期回归测试。"""

import copy
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from CelestePlugin import config, function, golden  # noqa: E402
from CelestePlugin import golden_clients as clients  # noqa: E402
from CelestePlugin import message, utils  # noqa: E402


def _make_event(text: str, user_id: str = 'u-opt', group_id: str = 'g-opt'):
    return SimpleNamespace(
        data=SimpleNamespace(
            message=text, user_id=user_id, group_id=group_id, message_id='m-opt', extend={},
        ),
        bot_info=SimpleNamespace(id='90001', hash='b' * 32),
        base_info={'self_id': '90001'},
        platform={'platform': 'qq', 'sdk': 'onebot'},
        plugin_info={'func_type': 'group_message'},
    )


class CelesteOptimizationsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='celeste-opt-test-')
        self.addCleanup(self._tmp.cleanup)
        dir_patch = mock.patch.object(config, 'plugin_data_dir', self._tmp.name)
        dir_patch.start()
        self.addCleanup(dir_patch.stop)

        utils.reset_stop_event()
        self.addCleanup(utils.reset_stop_event)
        with message.selection_lock:
            saved_sessions = dict(message.selection_session_dict)
            message.selection_session_dict.clear()

        def restore_sessions():
            with message.selection_lock:
                message.selection_session_dict.clear()
                message.selection_session_dict.update(saved_sessions)

        self.addCleanup(restore_sessions)

        with function.cache_lock:
            saved_mem_index = function.index_memory_cache.copy()
            saved_refresh_state = function.index_refresh_state.copy()

        def restore_index_state():
            with function.cache_lock:
                function.index_memory_cache.clear()
                function.index_memory_cache.update(saved_mem_index)
                function.index_refresh_state.clear()
                function.index_refresh_state.update(saved_refresh_state)

        self.addCleanup(restore_index_state)

    def test_fast_exit_non_command_zero_disk_read(self):
        with message.selection_lock:
            message.selection_session_dict.clear()
        forbidden = AssertionError('普通闲聊不应触发磁盘读写或配置加载')
        with (
            mock.patch.object(utils, 'ensure_runtime_storage_by_event', side_effect=forbidden),
            mock.patch.object(utils, 'load_global_config', side_effect=forbidden),
            mock.patch.object(utils, 'load_bot_config', side_effect=forbidden),
            mock.patch.object(utils, 'is_group_disabled', side_effect=forbidden),
            mock.patch.object(utils, 'save_json_file', side_effect=forbidden),
            mock.patch.object(utils, 'read_json_file', side_effect=forbidden),
        ):
            for text in ('今天天气真不错', '12345', '.r 1d100', '/help', '[OP:reply,id=99] 随便聊聊', '.iw 1'):
                self.assertIsNone(message.handle_message(_make_event(text), None))

    def test_merge_index_items_no_change_zero_disk_io_and_incremental_no_rewrite(self):
        record = {'id': '101', 'item_type': 'Mod', 'updated_at': 1000, 'name': 'Test Mod'}
        key = 'mod:101'
        with function.cache_lock:
            function.index_memory_cache.clear()
            function.index_memory_cache.update({
                'data': {
                    'ok': True, 'items': [record], 'by_gamebanana_id': {key: record},
                    'watermark': 1000, 'fetched_at': 900,
                },
                'stamp': None,
            })
        with (
            mock.patch.object(utils, 'read_json_file', side_effect=AssertionError('不应读 12MB 索引')),
            mock.patch.object(utils, 'save_json_file', side_effect=AssertionError('不应写索引')),
        ):
            added = function.merge_index_items([dict(record)], watermark=1000)
        self.assertEqual(added, 0)

        # refresh_index_incremental 拉到与水位线一致的旧数据时，不改写索引文件
        raw_item = {'id': 'x', 'gameBananaId': 101, 'updateTime': '2026-01-01T00:00:00Z'}
        with (
            mock.patch.object(function, 'wegfan_get', return_value={'content': [raw_item], 'hasNextPage': False}),
            mock.patch.object(function, 'normalize_wegfan_item', return_value=dict(record)),
            mock.patch.object(function, 'load_index_meta', return_value={'watermark': 1000}),
            mock.patch.object(function, 'save_index_meta') as save_meta_spy,
            mock.patch.object(utils, 'save_json_file', wraps=utils.save_json_file) as save_json_spy,
        ):
            res = function.refresh_index_incremental(min_interval_seconds=0)
        self.assertTrue(res['ok'])
        self.assertEqual(res['added'], 0)
        save_meta_spy.assert_not_called()
        for call in save_json_spy.call_args_list:
            self.assertNotIn('wegfan_index.json', str(call.args[0]))

    def test_bulk_cache_immune_to_350_ephemeral_lru_inserts(self):
        sentinel = (('stamp', 1, 1), 12345, {'maps': list(range(100))})
        with clients._cache_lock:
            clients._bulk_cache['unit_test_bulk'] = sentinel
            clients._ephemeral_cache.clear()
        try:
            for i in range(350):
                clients._memory_put(('ephemeral_search', i), time.time(), {'idx': i})
            with clients._cache_lock:
                self.assertEqual(clients._bulk_cache.get('unit_test_bulk'), sentinel)
                self.assertLessEqual(len(clients._ephemeral_cache), clients._CACHE_LIMIT)
        finally:
            with clients._cache_lock:
                clients._bulk_cache.pop('unit_test_bulk', None)
                clients._ephemeral_cache.clear()

    def test_endless_compact_undo_stack_and_legacy_restore(self):
        state = function.new_endless_state(3, {'id': 1, 'name': 'Start Map'})
        for i in range(15):
            state = function.transition_endless(
                state, 'clear', next_map={'id': i + 2, 'name': f'Map {i + 2}'},
            )
        self.assertEqual(len(state['undo_stack']), 15)
        self.assertLess(len(json.dumps(state, ensure_ascii=False)), 20000)
        for frame in state['undo_stack']:
            self.assertIn('history_len', frame)
            self.assertNotIn('history', frame)
            self.assertNotIn('undo_stack', frame)

        # 连续撤销应与同过程的旧格式（含完整 history 的 undo_stack）恢复出的业务字段完全一致
        compact_state = copy.deepcopy(state)
        legacy_state = copy.deepcopy(state)
        legacy_stack = []
        for frame in state['undo_stack']:
            legacy_frame = copy.deepcopy(frame)
            legacy_frame['history'] = copy.deepcopy(state['history'][:frame['history_len']])
            legacy_frame.pop('history_len', None)
            legacy_stack.append(legacy_frame)
        legacy_state['undo_stack'] = legacy_stack

        for _ in range(5):
            compact_state = function.transition_endless(compact_state, 'undo')
            legacy_state = function.transition_endless(legacy_state, 'undo')
            c_cmp = {k: v for k, v in compact_state.items() if k not in ('updated_at', 'undo_stack')}
            l_cmp = {k: v for k, v in legacy_state.items() if k not in ('updated_at', 'undo_stack')}
            self.assertEqual(c_cmp, l_cmp)
            self.assertEqual(len(compact_state['undo_stack']), len(legacy_state['undo_stack']))

        # 直接塞入旧版完整 history 快照帧，undo 时原样恢复该 history
        legacy_frame = {
            'version': 2, 'status': 'active', 'clears': 7, 'skips': 2,
            'current_map': {'id': 9}, 'history': [{'result': 'clear', 'map': {'id': k}} for k in range(9)],
        }
        mixed = copy.deepcopy(state)
        mixed['undo_stack'] = [legacy_frame]
        undone = function.transition_endless(mixed, 'undo')
        self.assertEqual(undone['history'], legacy_frame['history'])
        self.assertEqual(undone['clears'], 7)

    def test_title_index_per_source_cache_and_rank_maps_exact_equivalence(self):
        gb_snap = {'maps': [
            {'id': 1, 'name': 'Farewell Remix', 'author_gb_name': 'Alice'},
            {'id': 2, 'name': '落日余晖', 'author_gb_name': 'Bob'},
        ]}
        gist_snap = {'maps': [{'id': 11, 'title': 'Farewell', 'author': 'Alice'}]}
        calls = {'gb': 0, 'gist': 0}

        def build_gb():
            calls['gb'] += 1
            return [golden._entry('gb', x, None) for x in gb_snap['maps']]

        def build_gist():
            calls['gist'] += 1
            return [golden._entry('gist', x, None) for x in gist_snap['maps']]

        with mock.patch.object(golden, '_source_entry_cache', {}):
            e_gb1 = golden._cached_source_entries('gb', gb_snap, build_gb)
            e_gb2 = golden._cached_source_entries('gb', gb_snap, build_gb)
            self.assertIs(e_gb1, e_gb2)
            self.assertEqual(calls['gb'], 1)

            e_gist = golden._cached_source_entries('gist', gist_snap, build_gist)
            entries = (*e_gb1, *e_gist)
            index = golden.TitleIndex(entries, _by_source={'gb': e_gb1, 'gist': e_gist})
            srcs = ('gb', 'gist')

            for q in ('farewell', 'farewell remix', '落日', '落日余晖 by bob', 'alice', 'farewel', 'remix alice'):
                opt = golden.rank_maps(index, q, srcs)
                # 无缓存暴力参考
                combined, words, author, year_str, extra_words, strict_author = golden._parse_rank_query(q)
                ref_scored = []
                for entry in index.entries:
                    if entry.source not in set(srcs):
                        continue
                    s = golden._score_entry(
                        entry, combined, words, author, year_str,
                        extra_words=extra_words, strict_author=strict_author,
                    )
                    if s:
                        ref_scored.append((s, entry))
                ref = golden._select_ranked_entries(ref_scored, srcs)
                self.assertEqual([(x.source, x.key) for x in opt], [(x.source, x.key) for x in ref])

            # 单源更新只重建该源，另一源缓存复用
            gb_snap2 = {'maps': gb_snap['maps'] + [{'id': 3, 'name': 'New Map', 'author_gb_name': 'C'}]}
            gb_new_entries = golden._cached_source_entries('gb', gb_snap2, build_gb)
            gb_again = golden._cached_source_entries('gb', gb_snap2, lambda: calls.__setitem__('gb', 999))
            self.assertEqual(calls['gb'], 2)
            self.assertIs(gb_new_entries, gb_again)
            self.assertIsNot(gb_new_entries, e_gb1)

    def test_tier_colors_fallback_no_scrape_loop_and_berry_nonblocking(self):
        saved_cache = clients._tier_color_cache
        clients._tier_color_cache = {'t1': '#7f8ee1'}
        try:
            with mock.patch.object(
                clients, '_fetch_cngist_tier_colors', side_effect=AssertionError('不应触发 cngist 抓站'),
            ):
                colors = clients.tier_colors(['undetermined', 'trivial'], allow_network=True)
                self.assertIn('undetermined', colors)
                self.assertIn('trivial', colors)
                self.assertEqual(colors['t1'], '#7f8ee1')

            # 前台渲染模式：未知新 Tier 键也不同步抓站
            with mock.patch.object(
                clients, '_fetch_cngist_tier_colors', side_effect=AssertionError('前台不应同步抓站'),
            ), mock.patch.object(clients, '_schedule_target') as sched_mock:
                clients.tier_colors(['unknown_future_tier_999'], allow_network=False)
            self.assertTrue(sched_mock.called)

            # 缺少 berry 图标时 allow_network=False 立即返回空串且不下载
            with mock.patch.object(clients, '_http', side_effect=AssertionError('不应同步下载图标')), (
                mock.patch.object(clients, '_schedule_target')
            ):
                self.assertEqual(clients.goldenberry_icon_path(allow_network=False), '')
        finally:
            clients._tier_color_cache = saved_cache

    def test_handle_save_releases_pool_session_and_sessions(self):
        pool = utils._get_cover_pool()
        self.assertIsNotNone(pool)
        fake_session = mock.Mock()
        with (
            mock.patch.object(function, '_http_session', fake_session),
            mock.patch.object(message, 'prewarm_started', True),
            mock.patch.object(message, 'golden_warm_started', True),
        ):
            with message.selection_lock:
                message.selection_session_dict['k'] = {'updated_at': time.time()}
            message.handle_save(None, None)

            self.assertTrue(utils.is_stopping())
            self.assertIsNone(utils._cover_pool)
            self.assertIsNone(function._http_session)
            fake_session.close.assert_called_once()
            self.assertFalse(message.prewarm_started)
            self.assertFalse(message.golden_warm_started)
            with message.selection_lock:
                self.assertEqual(len(message.selection_session_dict), 0)

        # 重载后再次使用可重建线程池与连接会话
        pool2 = utils._get_cover_pool()
        self.assertIsNotNone(pool2)
        utils.shutdown_cover_pool()
        utils.reset_stop_event()


if __name__ == '__main__':
    unittest.main()
