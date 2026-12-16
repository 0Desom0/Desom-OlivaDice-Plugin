# -*- encoding: utf-8 -*-

import copy
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import OlivaAIAgent


class MemoryBoundsTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_data_path = OlivaAIAgent.conf.dataPath
        self.old_conf = OlivaAIAgent.conf.gConf
        OlivaAIAgent.conf.dataPath = self.temp_dir.name
        OlivaAIAgent.conf.gConf = copy.deepcopy(OlivaAIAgent.conf.DEFAULT_CONF)
        os.makedirs(os.path.join(self.temp_dir.name, 'sessions'), exist_ok=True)
        os.makedirs(os.path.join(self.temp_dir.name, 'memory'), exist_ok=True)
        os.makedirs(os.path.join(self.temp_dir.name, 'ambient_history'), exist_ok=True)
        OlivaAIAgent.pacing.clear_peakup_cache()
        OlivaAIAgent.memory._sessions.clear()
        OlivaAIAgent.memory._dirty_sessions.clear()
        OlivaAIAgent.memory._memories.clear()
        OlivaAIAgent.memory._dirty_memories.clear()
        OlivaAIAgent.memory._memory_mtime.clear()
        OlivaAIAgent.memory._group_buffer.clear()
        OlivaAIAgent.ambient._history.clear()
        OlivaAIAgent.ambient._group_locks.clear()
        OlivaAIAgent.vision.cleanupImageCache()
        OlivaAIAgent.conversation.resetBudgetForTest()
        OlivaAIAgent.aiClient._cache_stats.clear()
        OlivaAIAgent.aiClient._cache_prefix_counts.clear()
        OlivaAIAgent.passiveReply._credentials.clear()

    def tearDown(self):
        OlivaAIAgent.pacing.clear_peakup_cache()
        OlivaAIAgent.memory._sessions.clear()
        OlivaAIAgent.memory._dirty_sessions.clear()
        OlivaAIAgent.memory._memories.clear()
        OlivaAIAgent.memory._dirty_memories.clear()
        OlivaAIAgent.memory._memory_mtime.clear()
        OlivaAIAgent.memory._group_buffer.clear()
        OlivaAIAgent.ambient._history.clear()
        OlivaAIAgent.ambient._group_locks.clear()
        OlivaAIAgent.vision.cleanupImageCache()
        OlivaAIAgent.conversation.resetBudgetForTest()
        OlivaAIAgent.aiClient._cache_stats.clear()
        OlivaAIAgent.aiClient._cache_prefix_counts.clear()
        OlivaAIAgent.passiveReply._credentials.clear()
        OlivaAIAgent.conf.dataPath = self.old_data_path
        OlivaAIAgent.conf.gConf = self.old_conf
        self.temp_dir.cleanup()

    def test_pacing_long_target_skips_rank_lru_and_caps_peakup_cache(self):
        long_target = '今天群里讨论克苏鲁跑团模组设定' + ('甲乙丙丁' * 400)
        self.assertGreater(len(long_target), OlivaAIAgent.pacing._RECOMMEND_RANK_MAX_WORD2_LEN)

        OlivaAIAgent.pacing.get_recommendRank.cache_clear()
        rank_long = OlivaAIAgent.pacing.get_recommendRank('克苏鲁', long_target)
        self.assertEqual(0, rank_long)
        self.assertEqual(0, OlivaAIAgent.pacing.get_recommendRank.cache_info().currsize)

        rank_short = OlivaAIAgent.pacing.get_recommendRank('克苏鲁', '一起玩克苏鲁跑团')
        self.assertEqual(0, rank_short)
        self.assertEqual(1, OlivaAIAgent.pacing.get_recommendRank.cache_info().currsize)

        dmap = {'克苏鲁': '神话体系', '蔚蓝': '平台跳跃游戏'}
        with mock.patch.object(OlivaAIAgent.pacing, '_PEAKUP_CACHE_MAX_PER_DICT', 3):
            for idx in range(6):
                target = ('克苏鲁讨论第%d轮 ' % idx) + ('文本' * 80)
                matched = OlivaAIAgent.pacing.peak_up_recommendMatch(
                    target, dmap, 'test_dict', ageing=3600, rate=0.1,
                )
                self.assertIn('克苏鲁', matched)
            bucket = OlivaAIAgent.pacing._gPeakUpCache['test_dict']
            self.assertEqual(3, len(bucket))
            for key in bucket:
                self.assertTrue(key.startswith('sha1:'))

        OlivaAIAgent.pacing.clear_peakup_cache()
        self.assertEqual(0, len(OlivaAIAgent.pacing._gPeakUpCache))
        self.assertEqual(0, len(OlivaAIAgent.pacing._gBigramIndex))
        self.assertEqual(0, OlivaAIAgent.pacing.get_recommendRank.cache_info().currsize)

    def test_memory_caches_cap_lru_and_reload_evicted_records_without_loss(self):
        with mock.patch.object(OlivaAIAgent.memory, '_SESSIONS_CACHE_MAX', 2):
            k1 = OlivaAIAgent.memory.sessionKey('qqGuild', 'g1', 'u1')
            k2 = OlivaAIAgent.memory.sessionKey('qqGuild', 'g1', 'u2')
            k3 = OlivaAIAgent.memory.sessionKey('qqGuild', 'g1', 'u3')
            OlivaAIAgent.memory.appendSession(k1, [{'role': 'user', 'content': 'hello-1'}])
            OlivaAIAgent.memory.appendSession(k2, [{'role': 'user', 'content': 'hello-2'}])
            # 刷新 k1 为最近使用，随后 k3 应淘汰 k2
            self.assertEqual('hello-1', OlivaAIAgent.memory.getSession(k1)[0]['content'])
            OlivaAIAgent.memory.appendSession(k3, [{'role': 'user', 'content': 'hello-3'}])
            self.assertEqual([k1, k3], list(OlivaAIAgent.memory._sessions.keys()))
            # 被淘汰的 k2 仍在磁盘上，可无损重读
            reloaded = OlivaAIAgent.memory.getSession(k2)
            self.assertEqual('hello-2', reloaded[0]['content'])

        with mock.patch.object(OlivaAIAgent.memory, '_MEMORIES_CACHE_MAX', 2):
            m1 = OlivaAIAgent.memory.userMemKey('qqGuild', 'u1')
            m2 = OlivaAIAgent.memory.userMemKey('qqGuild', 'u2')
            m3 = OlivaAIAgent.memory.userMemKey('qqGuild', 'u3')
            OlivaAIAgent.memory.memAdd(m1, '喜欢草莓蛋糕', 10)
            OlivaAIAgent.memory.memAdd(m2, '喜欢猫', 10)
            OlivaAIAgent.memory.memAdd(m3, '喜欢跑团', 10)
            self.assertEqual(2, len(OlivaAIAgent.memory._memories))
            self.assertNotIn(m1, OlivaAIAgent.memory._memories)
            self.assertNotIn(m1, OlivaAIAgent.memory._memory_mtime)
            self.assertEqual('喜欢草莓蛋糕', OlivaAIAgent.memory.memList(m1)[0]['content'])

        with mock.patch.object(OlivaAIAgent.memory, '_GROUP_BUFFER_MAX', 2):
            OlivaAIAgent.memory.bufferAppend('qqGuild', 'g1', 'u1', 'A', 'msg1')
            OlivaAIAgent.memory.bufferAppend('qqGuild', 'g2', 'u2', 'B', 'msg2')
            OlivaAIAgent.memory.bufferAppend('qqGuild', 'g3', 'u3', 'C', 'msg3')
            self.assertEqual(2, len(OlivaAIAgent.memory._group_buffer))
            self.assertNotIn(('qqGuild', 'g1'), OlivaAIAgent.memory._group_buffer)

    def test_ambient_history_and_idle_group_locks_are_bounded(self):
        with mock.patch.object(OlivaAIAgent.ambient, '_HISTORY_CACHE_MAX', 2), \
             mock.patch.object(OlivaAIAgent.ambient, '_scheduleMemoryExtraction'):
            OlivaAIAgent.ambient.addToHistory('qqGuild', 'g1', 'bot1', 'u1', 'A', 'first-group')
            OlivaAIAgent.ambient.addToHistory('qqGuild', 'g2', 'bot1', 'u2', 'B', 'second-group')
            OlivaAIAgent.ambient.addToHistory('qqGuild', 'g3', 'bot1', 'u3', 'C', 'third-group')
            self.assertEqual(2, len(OlivaAIAgent.ambient._history))
            self.assertNotIn('qqGuild|g1', OlivaAIAgent.ambient._history)
            reloaded = OlivaAIAgent.ambient.getHistory('qqGuild', 'g1', bot_hash='bot1')
            self.assertEqual('first-group', reloaded[0]['message'])

        with mock.patch.object(OlivaAIAgent.ambient, '_GROUP_LOCKS_MAX', 2):
            lock1 = OlivaAIAgent.ambient.getGroupLock('qqGuild', 'g1')
            lock1.acquire()
            try:
                self.assertFalse(lock1.isIdle())
                lock2 = OlivaAIAgent.ambient.getGroupLock('qqGuild', 'g2')
                self.assertTrue(lock2.isIdle())
                OlivaAIAgent.ambient.getGroupLock('qqGuild', 'g3')
                # g1 正在被持有，不能被淘汰；空闲的 g2 应被淘汰
                self.assertIn('qqGuild|g1', OlivaAIAgent.ambient._group_locks)
                self.assertNotIn('qqGuild|g2', OlivaAIAgent.ambient._group_locks)
                self.assertIn('qqGuild|g3', OlivaAIAgent.ambient._group_locks)
            finally:
                lock1.release()
            self.assertTrue(lock1.isIdle())

    def test_vision_conversation_aiclient_and_passive_reply_caches_are_bounded(self):
        with mock.patch.object(OlivaAIAgent.vision, '_IMAGE_CACHE_MAX_GROUPS', 2):
            OlivaAIAgent.vision._pushGroupCache('g1', 'a.png', {'content': '图1', 'type': '图片'})
            OlivaAIAgent.vision._pushGroupCache('g2', 'b.png', {'content': '图2', 'type': '图片'})
            OlivaAIAgent.vision._pushGroupCache('g3', 'c.png', {'content': '图3', 'type': '图片'})
            self.assertEqual(['g2', 'g3'], list(OlivaAIAgent.vision._imageCache.keys()))

        OlivaAIAgent.conf.gConf['vision']['enable'] = True
        OlivaAIAgent.conf.gConf['vision']['timeout_sec'] = 180
        vc = OlivaAIAgent.vision._visionConf()
        self.assertEqual(180, vc['timeout_sec'])

        with mock.patch.object(OlivaAIAgent.conversation, '_THREADS_MAX', 2):
            for gid in ('g1', 'g2', 'g3'):
                OlivaAIAgent.conversation.observeIncoming(
                    'qqGuild', gid, {'text': 'hi'}, user_id='u1', nickname='A',
                )
            self.assertEqual(['qqGuild|g2', 'qqGuild|g3'], list(OlivaAIAgent.conversation._threads.keys()))

        with mock.patch.object(OlivaAIAgent.aiClient, '_CACHE_STATS_MAX', 2):
            bc = {'_name': 'openai', 'wire': 'openai', 'model': 'm1'}
            for key in ('k1', 'k2', 'k3'):
                OlivaAIAgent.aiClient._observeCachePrefix(bc, key)
                OlivaAIAgent.aiClient._recordCacheUsage(
                    bc, {'cached_tokens': 10, 'input_tokens': 100}, cache_key=key,
                )
            self.assertEqual(2, len(OlivaAIAgent.aiClient._cache_prefix_counts))
            self.assertEqual(2, len(OlivaAIAgent.aiClient._cache_stats))

        with mock.patch.object(OlivaAIAgent.passiveReply, '_MAX_CREDENTIALS_PER_CHAT', 3), \
             mock.patch.object(OlivaAIAgent.passiveReply, '_MAX_CHATS', 2):
            for idx in range(5):
                ev = SimpleNamespace(
                    platform={'platform': 'qqGuild', 'sdk': 'qqGuildv2_link'},
                    plugin_info={'func_type': 'group_message'},
                    bot_info=SimpleNamespace(hash='bot1'),
                    base_info={'self_id': 'bot-self'},
                    data=SimpleNamespace(
                        group_id='g1',
                        user_id='u1',
                        message_id='msg-%d' % idx,
                        extend={'flag_from_qq': True, 'flag_from_direct': False, 'reply_msg_id': 'msg-%d' % idx},
                    ),
                )
                OlivaAIAgent.passiveReply.registerIncoming(ev)
            chat_items = OlivaAIAgent.passiveReply._credentials[('bot1', 'qq_group', 'g1')]
            self.assertEqual(['msg-2', 'msg-3', 'msg-4'], list(chat_items.keys()))
            for gid in ('g2', 'g3'):
                ev = SimpleNamespace(
                    platform={'platform': 'qqGuild', 'sdk': 'qqGuildv2_link'},
                    plugin_info={'func_type': 'group_message'},
                    bot_info=SimpleNamespace(hash='bot1'),
                    base_info={'self_id': 'bot-self'},
                    data=SimpleNamespace(
                        group_id=gid,
                        user_id='u1',
                        message_id='m-' + gid,
                        extend={'flag_from_qq': True, 'flag_from_direct': False, 'reply_msg_id': 'm-' + gid},
                    ),
                )
                OlivaAIAgent.passiveReply.registerIncoming(ev)
            self.assertEqual(2, len(OlivaAIAgent.passiveReply._credentials))
            self.assertNotIn(('bot1', 'qq_group', 'g1'), OlivaAIAgent.passiveReply._credentials)


if __name__ == '__main__':
    unittest.main()
