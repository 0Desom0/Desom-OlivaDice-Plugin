# -*- encoding: utf-8 -*-
"""金榜命令、排序、渲染和缓存的离线回归测试。"""

import json
import tempfile
import unittest
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from . import function, golden, golden_clients as clients, message, message_custom, render, tier, utils


def gb_entry(key, name, author='Kosei', mod=637482):
    return golden._entry('gb', {
        'id': key, 'name': name, 'author_gb_name': author, 'url': f'https://gamebanana.com/mods/{mod}',
    })


def map_payload():
    return {
        'id': 6025, 'name': 'Celesterraria', 'author_gb_name': 'Kosei', 'golden_changes': 'Unknown',
        'campaign': {'id': 2544, 'name': 'Crossover Collab', 'url': 'https://gamebanana.com/mods/637482'},
        'collectibles': [['2', '', '', '30', ''], ['3', '14', '', '', '']],
        'challenges': [
            {'id': 7941, 'difficulty': {'sort': 8}, 'objective': {'name': 'Golden Berry'}, 'likes': 8,
             'submissions': [{'player_id': 9, 'is_verified': True}, {'player_id': 10, 'is_verified': False}]},
            {'id': 7974, 'difficulty': {'sort': 20}, 'requires_fc': True, 'likes': 9, 'submissions': []},
        ],
    }


def keyboard_actions(board):
    return [b['action']['data'] for row in board['content']['rows'] for b in row['buttons']] if board else []


class GoldenTests(unittest.TestCase):
    def setUp(self):
        network = mock.patch.object(function, 'http_get', side_effect=AssertionError('test attempted real HTTP'))
        self.http = network.start()
        self.addCleanup(network.stop)

    def test_tier_bidirectional_including_extended_groups(self):
        for value in range(1, 1001):
            with self.subTest(value=value):
                self.assertEqual(tier.old_to_tier(tier.tier_to_old(f't{value}')), value)
        self.assertEqual([tier.tier_to_old(x) for x in (21, 22, 23, 24, 28)],
                         ['olT-1', 'omT-1', 'ohT-1', 'olT-2', 'omT-3'])
        self.assertEqual(tier.tier_to_old('undetermined'), '未定档')
        self.assertEqual(tier.tier_to_old('untiered'), '无意义')
        self.assertEqual(tier.old_to_tier('未定档'), 'undetermined')
        self.assertEqual(tier.old_to_tier('未决定'), 'undetermined')
        self.assertEqual(tier.old_to_tier('无意义'), 'untiered')
        self.assertEqual(tier.tier_to_old('trivial'), '无意义')
        self.assertEqual(tier.old_to_tier('Trivial'), 'trivial')
        self.assertEqual(tier.format_gist_tier('t20'), 'ohT0/T20')
        self.assertEqual(tier.format_gist_tier('t20', False), 'T20')
        self.assertEqual(tier.format_gist_tier('undetermined'), '未定档')
        self.assertEqual(tier.format_gist_tier('untiered'), '无意义')
        self.assertEqual(tier.format_gist_tier('trivial'), '无意义')
        self.assertEqual(tier.format_gb_tier(8), 'T8')
        self.assertEqual(tier.format_gb_tier(-1), '未定档')
        self.assertEqual(tier.format_gb_tier(0), '无意义')

    def test_title_matching_real_names_and_aliases(self):
        titles = (
            'Celesterraria', 'Reckoning', 'Atone the Void', 'Avian Ascension', 'Fortress Fall',
            'Forsaken City A-side', 'Strawberry Jam', 'Glitchtophen', 'Celestecraft', 'Rift',
            'CELESTE 2', 'A Celeste Map, But...', 'Eclair', 'Celestris', 'Celeste Dash',
            'Flowing Water on the Peak', 'Falling Into Place', 'The Last Stop', 'Mirror Temple', 'Moonstone',
        )
        entries = [gb_entry(idx, name, mod=idx + 8000) for idx, name in enumerate(titles, 1)]
        cn = golden._entry('gist', {'id': 27, 'name': 'Forsaken City A-side', 'cnName': '被遗弃的城市 A面',
                                    'searchAliases': ['1A']})
        index = golden.TitleIndex([*entries, cn])
        for original in titles:
            with self.subTest(query=original):
                self.assertEqual(golden.rank_maps(index, original, ('gb', 'gist'))[0].name, original)
        for query, expected in (('CEL ESTERRARIA [FC]', 'Celesterraria'), ('Celesterra', 'Celesterraria'),
                                ('lesterr', 'Celesterraria'), ('Celesterrria', 'Celesterraria'),
                                ('ＶＯＩＤ atone (V1.1)', 'Atone the Void'), ('１Ａ', 'Forsaken City A-side'),
                                ('被遗弃的城市Ａ面', 'Forsaken City A-side')):
            with self.subTest(query=query):
                self.assertEqual(golden.rank_maps(index, query, ('gb', 'gist'))[0].name, expected)

    def test_same_title_different_authors_not_merged(self):
        first = gb_entry(2694, 'Celestris', 'Billy Bobby Joey', 101)
        second = gb_entry(6017, 'Celestris', 'Evidence02', 102)
        domestic = golden._entry('gist', {'id': 15, 'name': 'Celestris', 'author': 'Evidence02',
                                          'url': 'https://gamebanana.com/mods/102'})
        index = golden.TitleIndex([first, second, domestic])
        self.assertEqual({x.key for x in golden.rank_maps(index, 'Celestris', ('gb', 'gist'))}, {'2694', '6017'})
        self.assertEqual(golden.rank_maps(index, 'Celestris by Evidence02', ('gb', 'gist')), [second])
        self.assertIsNone(index.related(first, 'gist'))
        self.assertEqual(index.related(second, 'gist'), domestic)

    def _assert_keyboard(self, board, per_row=2):
        if board is None:
            return
        self.assertLessEqual(len(board['content']['rows']), 5)
        for row in board['content']['rows']:
            self.assertLessEqual(len(row['buttons']), per_row)
            for item in row['buttons']:
                self.assertLessEqual(len(item['render_data']['label']), 6)

    def test_golden_map_render_variants_and_plain_links(self):
        gb = map_payload()
        weg = golden._entry('weg', {'weg_id': '332', 'name': gb['name'], 'author': 'Kosei',
                                    'page_url': gb['campaign']['url']})
        domestic = golden._entry('gist', {'id': 2583, 'name': gb['name'], 'campaignId': 9},
                                 {'gameBananaUrl': gb['campaign']['url']})
        gist = {'campaigns_by_id': {9: {'name': 'Crossover Collab', 'cnName': '跨界合作'}},
                'challenges_by_map': {2583: [{'type': 'FC', 'tier': 't20', 'clearCount': 1}]}}
        tags = [{'name': 'Meta', 'tags': [{'short': 'Peak', 'values': [{'id': 1, 'name': 'Exp'}]}]}]
        with (mock.patch.object(clients, 'gist_indexes', return_value=gist),
              mock.patch.object(clients, 'gb_tag_dict', return_value=tags),
              mock.patch.object(clients, 'gb_tag_counts', return_value=[
                  {'challenge_id': 7941, 'tag_value_id': 1, 'count': 3, 'negative': 1}])):
            cards = (
                golden._make_golden_card(golden.TitleIndex([weg, domestic]), gb, None),
                golden._make_golden_card(golden.TitleIndex([weg]), gb, None),
                golden._make_golden_card(golden.TitleIndex([weg, domestic]), None, domestic),
                golden._make_golden_card(golden.TitleIndex([weg]), None, weg),
                golden._make_golden_card(golden.TitleIndex([]), gb, None),
            )
        expected_sources = [(True, True), (True, False), (False, True), (False, False), (True, False)]
        for card, (gb_shown, gist_shown) in zip(cards, expected_sources):
            md, board = render.render_golden_card(card)
            plain = render.format_golden_card(card)
            self._assert_keyboard(board)
            for body in (md, plain):
                self.assertEqual('国外金榜' in body, gb_shown, body)
                self.assertEqual('国内金榜' in body, gist_shown, body)
                self.assertNotIn('\n\n', body)
        md, board = render.render_golden_card(cards[0])
        for expected in ('Celesterraria', '跨界合作', 'T8 [C]（1）', 'ohT0/T20 [FC]（1）',
                         '**id**：637482', '未知/无', '草莓 ×30', '软盘 ×1'):
            self.assertIn(expected, md)
        # 金榜按 Tier 降序（T20 在 T8 前），国内外各自同序。
        self.assertIn('**国外金榜**：\nT20 [FC]（0） · 喜欢 9\nT8 [C]（1） · 喜欢 8', md)
        self.assertIn('**国内金榜**：\nohT0/T20 [FC]（1）', md)
        self.assertNotIn('标签 / 喜欢', md)
        self.assertNotIn('Peak Exp', md)
        self.assertNotIn('Meta：', md)
        self.assertEqual(len(keyboard_actions(board)), 4)
        self.assertIn('clst:id:637482', keyboard_actions(board))
        self.assertIn('/submissions/detail/332/Celesterraria', render.format_golden_card(cards[0]))
        self.assertIsNone(render.render_golden_card(cards[3])[1])
        self.assertEqual(render.format_golden_card(cards[3]), message_custom.golden_no_map)
        self.assertIn('查看详情', str(render.render_golden_card(cards[4])[1]))

    def test_golden_markdown_preserves_real_data_and_escapes_markup(self):
        cases = (
            ('草莓酱 > 秋色堡垒', '草莓酱 > 秋色堡垒'), ('Len >60m', 'Len >60m'), ('Star_11', 'Star_11'),
            ('#14', '#14'), ('房间 #14', '房间 #14'), ('b3_13-TheDavSmasher', 'b3_13-TheDavSmasher'),
            ('f07_and_you', 'f07_and_you'), ('房间 A*2', '房间 A*2'), ('A&B < C', 'A&B < C'),
            (' # 标题', r' \# 标题'), ('>引用', r'\>引用'), ('- 列表', r'\- 列表'), ('+ 列表', r'\+ 列表'),
            ('1. 列表', r'1\. 列表'), ('12) 列表', r'12\) 列表'), ('[地图] | 房间', r'\[地图] \| 房间'),
            ('_斜体_ **加粗**', r'\_斜体\_ \*\*加粗\*\*'),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(render._golden_text(value, True), expected)
        self.assertEqual(render._golden_text('A&B > [OP:x] [CQ:y]', False), 'A&B > [OP\u200b:x] [CQ\u200b:y]')

    def test_collectibles_prefers_variant_and_groups_other_kinds(self):
        rows = [
            ['3', '14', '', '', ''], ['14', '1', '', '', ''], ['14', '8', '', '120', ''],
            ['99', '123', '', '2', ''], ['6', '123', '', '', ''], ['5', '', '', '1', ''],
        ]
        self.assertEqual(golden.collectibles(rows), '软盘 ×1 · 钥匙 ×1 · 其它 ×122 · 磁带 ×1 · 铂金草莓 ×1')

    def test_numeric_map_404_checks_campaign_before_weg_and_has_one_cover(self):
        index = golden.TitleIndex([gb_entry(1, 'Celesterraria')])
        campaign = {'id': 2544, 'name': 'Crossover Collab', 'author_gb_name': 'Mapper', 'icon_url': '/icons/cover.png'}
        with (mock.patch.object(clients, 'gb_map_result', return_value=(None, 404)),
              mock.patch.object(clients, 'gb_campaign_by_gb_url', return_value=[campaign]),
              mock.patch.object(clients, 'gb_campaign', return_value={'maps': [1, 2, 3]})):
            kind, card = golden._golden_id(index, 'number', 637482)
        self.assertEqual(kind, 'golden')
        markdown, board = render.render_golden_card(card, pack=True)
        self.assertEqual(markdown.count('{{golden_cover}}'), 1)
        self.assertIn('图包 · Crossover Collab', markdown)
        self.assertIn('地图数**：3', markdown)
        self.assertNotIn('Celesterraria', markdown)
        self.assertEqual(keyboard_actions(board), ['https://goldberries.net/campaign/2544'])
        self.assertEqual(render.format_golden_card(card, pack=True).count('[OP:image,'), 1)
        self._assert_keyboard(board)

    def test_campaign_endpoint_failure_retains_verified_indexed_pack(self):
        payload = map_payload()
        campaign = dict(payload['campaign'], icon_url='/icons/cover.png')
        pack_maps = [golden._entry('gb', dict(payload, id=key, name=name, campaign=campaign), campaign)
                     for key, name in ((6025, 'Celesterraria'), (6017, 'Celestris'))]
        weg = golden._entry('weg', {'name': 'Crossover Collab', 'weg_id': '332', 'page_url': campaign['url']})
        with (mock.patch.object(clients, 'gb_map_result', return_value=(None, 404)),
              mock.patch.object(clients, 'gb_campaign_by_gb_url', return_value=None),
              mock.patch.object(clients, 'gb_campaign', return_value=None)):
            kind, card = golden._golden_id(golden.TitleIndex([*pack_maps, weg]), 'number', 637482)
        self.assertEqual(kind, 'golden')
        self.assertEqual(card['map_count'], 2)
        self.assertEqual(card['cover'], 'https://goldberries.net/icons/cover.png')
        self.assertEqual(card['detail'], 'clst:cell:332')

    def test_hist_partitions_dual_flag_and_marks_missing_source(self):
        hisy = {'map': {'slug': 'reckoning', 'name': 'Reckoning', 'stars': 8,
                        'runs': [{'type': 'CLEAR_GB', 'verifiedStatus': 'VERIFIED', 'difficultyOpinion': 8.5},
                                 {'type': 'CLEAR', 'verifiedStatus': 'PENDING'}]}}
        cn = {'map': {'slug': 'reckoning', 'name': 'Reckoning', 'stars': 5, 'subTier': 'upper',
                      'upCount': 6, 'downCount': 0, 'avgDifficultyRating': 5},
              'runs': [{'tagGoldenBerry': True, 'tagFc': True}, {'tagGoldenBerry': True}, {}],
              'runsPagination': {'total': 40}}
        index = golden.TitleIndex([])
        with (mock.patch.object(clients, 'hisy_map', return_value=hisy),
              mock.patch.object(clients, 'cnhist_map_result', return_value=(cn, False))):
            card, _ = golden._history_card(index, 'hist', identifier='reckoning')
        body, board = render.render_hist_card(card)
        for expected in ('Hisy', 'CNHist', '8.50★', '5★上位', '100% (6/6)', '3/40'):
            self.assertIn(expected, body)
        self.assertEqual([card['sections']['CNHist'][k] for k in golden._HIST_COUNTS], [1, 1, 1])
        self.assertEqual(card['sections']['Hisy']['Clear'], 0)
        self._assert_keyboard(board)
        with (mock.patch.object(clients, 'hisy_map', return_value=None),
              mock.patch.object(clients, 'cnhist_map_result', return_value=(cn, True))):
            card, _ = golden._history_card(index, 'hist', identifier='reckoning')
        body = render.format_hist_card(card)
        self.assertIn('（仅 CNHist）', body)
        self.assertIn(message_custom.golden_stale, body)
        self.assertNotIn('Hisy', body)

    def test_online_latest_timestamp_sort_and_callback_keeps_all_mode(self):
        domestic = {'players': [{'playerName': '推图者', 'activity': 'push', 'tier': 't28'},
                                {'playerName': '带金者', 'holdingGolden': True, 'tier': 't8'}]}
        foreign = [{'player': {'name': 'Foreign'}, 'is_online': True, 'statuses': [
            {'date': '2026-01-02T00:00:00Z', 'in_golden_run': True, 'room_number': 7, 'max_room_number': 10,
             'challenge': {'difficulty': {'sort': 20}}},
            {'date': '2026-01-01T00:00:00Z', 'room_number': 1},
        ]}]
        with (mock.patch.object(clients, 'gist_online', return_value=domestic),
              mock.patch.object(clients, 'gb_online', return_value=foreign),
              mock.patch.object(clients, 'gist_indexes', return_value=None)):
            rows, _ = golden.online_players(True)
        self.assertEqual([x['name'] for x in rows], ['Foreign', '带金者', '推图者'])
        self.assertEqual(rows[0]['room'], '7/10')

        mixed_cn = {'players': [
            {'playerName': 'CN推图T28', 'activity': 'push', 'tier': 't28'},
            {'playerName': 'CN练习T25', 'activity': 'practice', 'tier': 't25'},
            {'playerName': 'CN带金T8', 'holdingGolden': True, 'tier': 't8'},
        ]}
        mixed_gb = [
            {'player': {'name': 'GB带金T20'}, 'is_online': True, 'statuses': [
                {'date': '2026-01-02T00:00:00Z', 'in_golden_run': True, 'challenge': {'difficulty': {'sort': 20}}},
            ]},
            {'player': {'name': 'GB练习T27'}, 'is_online': True, 'statuses': [
                {'date': '2026-01-02T00:00:00Z', 'in_golden_run': False, 'challenge': {'difficulty': {'sort': 27}}},
            ]},
            {'player': {'name': 'GB推图无难度'}, 'is_online': True, 'statuses': [
                {'date': '2026-01-02T00:00:00Z', 'in_golden_run': False},
            ]},
        ]
        with (mock.patch.object(clients, 'gist_online', return_value=mixed_cn),
              mock.patch.object(clients, 'gb_online', return_value=mixed_gb),
              mock.patch.object(clients, 'gist_indexes', return_value=None)):
            mixed_rows, _ = golden.online_players(True)
        self.assertEqual(
            [x['name'] for x in mixed_rows],
            ['GB带金T20', 'CN带金T8', 'GB练习T27', 'CN练习T25', 'CN推图T28', 'GB推图无难度'],
        )
        body, board = render.render_online_page(rows, include_gb=True, updated_at='19:50:29')
        self.assertIn('olT3 / T8', body)
        self.assertIn('ohT0 / T20', body)
        self.assertIn('更新于 19:50:29', body)
        self.assertIsNone(board)
        body, board = render.render_online_page(rows * 10, include_gb=True, page=2)
        self.assertIn('第 2/3 页', body)
        self.assertEqual(keyboard_actions(board), [
            'clst:online:pg:all:1', 'clst:online:pg:all:3', 'clst:online:pg:all:jump',
        ])
        self.assertIn('/clst online all 3', render.format_online_page(rows * 10, include_gb=True, page=2))
        self._assert_keyboard(board, per_row=3)

    def test_online_keeps_detail_line_when_location_fields_are_missing(self):
        players = [
            {'name': '-Methanol-', 'activity': '练习', 'path': '', 'challenge': None, 'room': None},
            {'name': '未知位置', 'activity': '练习', 'tier': 'oT8'},
            {'name': '已定位', 'activity': '练习', 'room': 'Star_11'},
        ]
        for body, name in ((render.render_online_page(players)[0], '**-Methanol-**'),
                           (render.format_online_page(players), '-Methanol-')):
            self.assertIn(f'{name}　练习\n未知地图 ｜ 房间 -\n', body)
            self.assertIn('\n未知地图 ｜ 房间 - ｜ oT8\n', body)
            self.assertIn('\n房间 Star_11\n', body)

    def test_golden_multi_segment_card_names_each_challenge(self):
        """多段图每行要标出是哪一段；单挑战图的 Golden Berry 不重复显示。"""
        gb = {
            'id': 2508, 'name': 'Final Goodbye', 'author_gb_name': 'Monika523', 'collectibles': None,
            'golden_changes': '', 'campaign': {'id': 867, 'name': 'The D-Sides Pack',
                                               'url': 'https://gamebanana.com/mods/150759'},
            'challenges': [
                {'id': 1, 'label': 'Start ~ Curiosity', 'difficulty': {'sort': 5}, 'likes': 20,
                 'objective': {'name': 'Segment'}, 'submissions': []},
                {'id': 2, 'label': None, 'difficulty': {'sort': 22}, 'likes': 133,
                 'objective': {'name': 'Platinum Berry'}, 'submissions': []},
            ],
        }
        card = golden._make_golden_card(golden.TitleIndex([]), gb, None, tags_cache_only=True)
        md, _ = render.render_golden_card(card)
        self.assertIn('T5 [C] Start ~ Curiosity（0） · 喜欢 20', md)
        self.assertIn('T22 [C] Platinum Berry（0） · 喜欢 133', md)

        # GB difficulty.sort == -1 / 0 应显示为 未定档 / 无意义，而不是 T-1 / T0。
        undetermined_gb = dict(gb, challenges=[
            {'id': 3, 'difficulty': {'sort': 19}, 'requires_fc': True, 'likes': 12, 'submissions': []},
            {'id': 4, 'difficulty': {'sort': -1}, 'requires_fc': False, 'likes': 2, 'submissions': []},
            {'id': 5, 'difficulty': {'sort': 0}, 'requires_fc': False, 'likes': 0, 'submissions': []},
        ])
        undetermined_md, _ = render.render_golden_card(
            golden._make_golden_card(golden.TitleIndex([]), undetermined_gb, None, tags_cache_only=True)
        )
        self.assertIn('T19 [FC]（0） · 喜欢 12', undetermined_md)
        self.assertIn('未定档 [C]（0） · 喜欢 2', undetermined_md)
        self.assertIn('无意义 [C]（0） · 喜欢 0', undetermined_md)
        self.assertNotIn('T-1', undetermined_md)

    def test_golden_selection_page_has_cancel_button_and_plain_hint(self):
        entries = [gb_entry(str(i), f'Map{i}') for i in range(1, 4)]
        session = {
            'results': [{'name': e.name, 'author': e.author, 'entry': e} for e in entries],
            'golden_mode': 'gb', 'golden_token': 'tok', 'page': 1, 'total': 3, 'title': '匹配到多张地图',
        }
        sender = mock.Mock(return_value={'active': True})
        event = SimpleNamespace(
            data=SimpleNamespace(message_id='M', group_id='G', user_id='U',
                                 extend={'flag_from_qq': True, 'flag_from_direct': False}),
            indeAPI=SimpleNamespace(create_markdown_message=sender),
            plugin_info={'func_type': 'group_message'}, platform={'platform': 'qqguild'},
        )
        with (mock.patch.object(utils, 'can_send_markdown', return_value=True),
              mock.patch.object(utils, 'load_global_config', return_value={}),
              mock.patch.object(utils, 'load_bot_config', return_value={}),
              mock.patch.object(utils, 'get_bot_hash_from_event', return_value='BOT')):
            message.send_golden_selection_page(event, session)
        rows = sender.call_args.kwargs['keyboard']['content']['rows']
        self.assertEqual([b['render_data']['label'] for r in rows[:-1] for b in r['buttons']], ['选 1', '选 2', '选 3'])
        self.assertEqual([b['render_data']['label'] for b in rows[-1]['buttons']], ['结束'])
        self.assertEqual(rows[-1]['buttons'][0]['action']['data'], 'clst:cancel')
        self.assertEqual(rows[-1]['buttons'][0]['action']['type'], 1)

        # 非 QQ 官方（纯文本回退）也要提示可以结束。
        captured = {}
        with (mock.patch.object(utils, 'can_send_markdown', return_value=False),
              mock.patch.object(utils, 'reply_long_text', side_effect=lambda ev, text: captured.update(text=text))):
            message.send_golden_selection_page(event, session)
        self.assertIn('回复「结束」', captured['text'])

    def test_online_button_passive_reply_uses_click_event_id(self):
        md_sender = mock.Mock(return_value={'active': True})
        event = SimpleNamespace(
            data=SimpleNamespace(
                button_data='clst:online:pg:all:2', message_id='ORIGIN_CARD', group_id='GROUP', user_id='USER',
                extend={'event_id': 'CLICK', 'chat_type': 'qq_group', 'chat_id': 'GROUP'},
            ),
            indeAPI=SimpleNamespace(create_markdown_message=md_sender),
            plugin_info={'func_type': 'button_click'}, platform={'platform': 'qqguild'},
        )
        players = [{'source': 'CN', 'name': str(i), 'activity': '练习', 'tier': 'ohT0 / T20', 'tier_key': 't20'}
                   for i in range(11)]
        with (mock.patch.object(utils, 'load_global_config', return_value={}),
              mock.patch.object(utils, 'load_bot_config', return_value={}),
              mock.patch.object(utils, 'get_bot_hash_from_event', return_value='BOT'),
              mock.patch.object(utils, 'check_core_group_enable', return_value=True),
              mock.patch.object(utils, 'is_group_disabled', return_value=False),
              mock.patch.object(golden, 'online_players', return_value=(players, '')),
              mock.patch.object(clients, 'tier_colors', return_value={'t20': '#f874c6'}),
              mock.patch.object(clients, 'goldenberry_icon_path', return_value=''),
              mock.patch.object(utils, 'save_online_image', return_value='CelestePlugin/online/test.png'),
              mock.patch.object(utils, '_prepare_local_images', return_value={'online_card': 'CelestePlugin/online/test.png'})):
            message.handle_button_click(event, None)
        payload = md_sender.call_args.kwargs
        self.assertEqual(payload['event_id'], 'CLICK')
        self.assertNotIn('msg_id', payload)
        self.assertEqual(payload['local_images'], {'online_card': 'CelestePlugin/online/test.png'})
        self.assertEqual(len(payload['keyboard']['content']['rows']), 1)
        self.assertEqual(keyboard_actions(payload['keyboard']), ['clst:online:pg:all:1', 'clst:online:pg:all:jump'])

    def test_ambiguous_title_reply_selects_requested_map_not_first_match(self):
        first = gb_entry(2694, 'Celestris', 'Billy Bobby Joey', 101)
        target = gb_entry(6017, 'Celestris', 'Evidence02', 102)
        index = golden.TitleIndex([first, target])
        event = SimpleNamespace(reply=mock.Mock())
        payload = dict(map_payload(), id=6017, name='Celestris', author_gb_name='Evidence02')
        with (mock.patch.object(golden, 'get_index', return_value=index),
              mock.patch.object(clients, 'gb_map', return_value=payload) as lookup,
              mock.patch.object(clients, 'gb_tag_dict', return_value=None),
              mock.patch.object(utils, 'load_global_config', return_value={}),
              mock.patch.object(message, 'selection_session_dict', {}),
              mock.patch.object(message, 'build_selection_key', return_value='BOT|GROUP|USER')):
            message.dispatch_clst_command(event, 'GIST Celestris')
            candidate_text = event.reply.call_args.args[0]
            self.assertIn('1. Celestris｜Billy Bobby Joey', candidate_text)
            self.assertIn('2. Celestris｜Evidence02', candidate_text)
            lookup.assert_not_called()
            self.assertTrue(message.handle_selection_input(event, '2'))
        lookup.assert_called_once_with('6017')
        self.assertIn('作者：Evidence02', event.reply.call_args.args[0])

    def test_cold_gb_index_searches_even_when_domestic_title_matches(self):
        gb = map_payload()
        gist = golden._entry('gist', {'id': 2583, 'name': gb['name'], 'campaignId': 2544},
                             {'gameBananaUrl': gb['campaign']['url']})
        domestic = {2583: [{'type': 'C', 'tier': 't9', 'clearCount': 1}]}
        compact = dict(gb, challenges=None)
        event = SimpleNamespace(reply=mock.Mock())
        with (mock.patch.object(golden, 'get_index', return_value=golden.TitleIndex([gist])),
              mock.patch.object(clients, 'gb_search', return_value={'maps': [compact]}) as search,
              mock.patch.object(clients, 'gb_map', return_value=gb) as detail,
              mock.patch.object(clients, 'schedule_gb_tags') as background,
              mock.patch.object(clients, 'gb_tag_dict', return_value=None),
              mock.patch.object(clients, 'gist_indexes', return_value={'challenges_by_map': domestic}),
              mock.patch.object(utils, 'load_global_config', return_value={})):
            message.dispatch_clst_command(event, 'gb Celesterraria')
        search.assert_called_once_with('Celesterraria')
        detail.assert_called_once_with('6025')
        background.assert_called_once_with([7941, 7974])
        body = event.reply.call_args.args[0]
        self.assertIn('国外金榜：', body)
        self.assertIn('国内金榜：', body)

    def test_help_lists_working_bilingual_aliases(self):
        home_md, home_board = render.render_help()
        self.assertIn('【金榜 Golden】', message_custom.help_text)
        self.assertIn('【难图 Hist】', message_custom.help_text)
        self.assertIn('金榜 Golden', home_md)
        self.assertIn('难图 Hist', home_md)
        self.assertIn('clst:help:golden', keyboard_actions(home_board))
        self.assertIn('clst:help:hist', keyboard_actions(home_board))
        self._assert_keyboard(home_board)

        golden_plain = message_custom.help_topic_text('golden')
        golden_md, golden_board = render.render_help_topic('gb')
        self.assertIn('clst:help', keyboard_actions(golden_board))
        self.assertIn('clst:online:pg:1', keyboard_actions(golden_board))
        self.assertIn('clst:online:pg:all:1', keyboard_actions(golden_board))
        self.assertIn('clst:help:hist', keyboard_actions(golden_board))
        for chinese, english in (('金榜', 'gb'), ('在线', 'online')):
            for body in (golden_plain, golden_md):
                self.assertIn(f'.clst {chinese}', body)
                self.assertIn(f'.clst {english}', body)
        self.assertIn('.clst gist', golden_plain)
        self.assertIn('.clst gist', golden_md)
        self._assert_keyboard(golden_board)

        hist_plain = message_custom.help_topic_text('hist')
        hist_md, hist_board = render.render_help_topic('hist')
        self.assertIn('clst:help', keyboard_actions(hist_board))
        self.assertIn('clst:help:golden', keyboard_actions(hist_board))
        for chinese, english in (('难图', 'hist'), ('国外难图', 'hisy'), ('国内难图', 'cnhist')):
            for body in (hist_plain, hist_md):
                self.assertIn(f'.clst {chinese}', body)
                self.assertIn(f'.clst {english}', body)
        self.assertIn('.clst histcn', hist_plain)
        self.assertIn('.clst histcn', hist_md)
        self._assert_keyboard(hist_board)

    def test_golden_and_hist_help_qqguildv2_buttons_fallback_and_onebot_plain(self):
        sender = mock.Mock(return_value={'active': True})
        qq_event = SimpleNamespace(
            data=SimpleNamespace(message_id='M1', group_id='G1', user_id='U1',
                                 extend={'flag_from_qq': True, 'flag_from_direct': False}),
            indeAPI=SimpleNamespace(create_markdown_message=sender),
            plugin_info={'func_type': 'group_message'},
            platform={'platform': 'qqguild', 'sdk': 'qqGuildv2_link'},
            reply=mock.Mock(),
        )
        with (mock.patch.object(utils, 'load_global_config', return_value={}),
              mock.patch.object(utils, 'load_bot_config', return_value={}),
              mock.patch.object(utils, 'get_bot_hash_from_event', return_value='BOT')):
            message.dispatch_clst_command(qq_event, '帮助 难图')
        self.assertEqual(sender.call_count, 1)
        payload = sender.call_args.kwargs
        self.assertIn('## 难图 Hist (Hardlist)', payload['markdown']['content'])
        self.assertIn('clst:help:golden', keyboard_actions(payload['keyboard']))
        qq_event.reply.assert_not_called()

        # qqGuildv2 发送 Markdown 失败时，回退到纯文本帮助。
        sender.reset_mock()
        sender.return_value = {'active': False, 'data': {'error': 'denied'}}
        with (mock.patch.object(utils, 'load_global_config', return_value={}),
              mock.patch.object(utils, 'load_bot_config', return_value={}),
              mock.patch.object(utils, 'get_bot_hash_from_event', return_value='BOT')):
            message.dispatch_clst_command(qq_event, 'hist')
        self.assertIn('【难图 Hist (Hardlist)】', qq_event.reply.call_args.args[0])
        self.assertIn('.clst hisy', qq_event.reply.call_args.args[0])

        # 第三方 OneBot（无 create_markdown_message）直接发普通文本。
        onebot_event = SimpleNamespace(
            data=SimpleNamespace(message_id='M2', group_id='G2', user_id='U2'),
            plugin_info={'func_type': 'group_message'},
            platform={'platform': 'qq', 'sdk': 'onebot'},
            reply=mock.Mock(),
        )
        with mock.patch.object(utils, 'load_global_config', return_value={}):
            message.dispatch_clst_command(onebot_event, '金榜')
            self.assertIn('【金榜 Golden】', onebot_event.reply.call_args.args[0])
            message.dispatch_clst_command(onebot_event, 'help hist')
            self.assertIn('【难图 Hist (Hardlist)】', onebot_event.reply.call_args.args[0])
            message.dispatch_clst_command(onebot_event, 'online help')
            self.assertIn('【在线玩家 Online】', onebot_event.reply.call_args.args[0])
            message.dispatch_clst_command(onebot_event, 'online all 帮助')
            self.assertIn('【在线玩家 Online】', onebot_event.reply.call_args.args[0])
            message.dispatch_clst_command(onebot_event, 'hist player')
            self.assertIn('用法：.clst hist player', onebot_event.reply.call_args.args[0])

    def test_hist_search_bridges_chinese_title_from_gist(self):
        gist_entry = golden._entry('gist', {
            'id': 1420, 'name': 'Darkmoon Ruins', 'cnName': '暗月遗迹',
            'url': 'https://gamebanana.com/mods/365001',
        })
        cnhist_entry = golden._entry('cnhist', {
            'slug': 'darkmoon-ruins', 'name': 'Darkmoon Ruins', 'author': 'ruins',
            'publishUrl': 'https://gamebanana.com/mods/365001',
        })
        index = golden.TitleIndex([gist_entry, cnhist_entry])
        self.assertEqual(golden._resolve_history(index, 'hist', '暗月遗迹'), [cnhist_entry])

    def test_hist_sites_merge_prefixed_split_and_renamed_entries(self):
        def hisy(slug, name, author, mod):
            return golden._entry('hisy', {'slug': slug, 'name': name, 'creator': {'name': author},
                                          'gamebananaUrl': f'https://gamebanana.com/mods/{mod}'})

        def cn(slug, name, author, mod):
            return golden._entry('cnhist', {'slug': slug, 'name': name, 'author': author,
                                            'publishUrl': f'https://gamebanana.com/mods/{mod}'})

        hisy_maps = [
            hisy('sj-the-solar-express', '[SJ] The Solar Express', 'Soloiini', 424541),
            hisy('ssc24-penumbra', '[SSC24] Penumbra', 'Maya', 713014),
            hisy('lavande-fc', 'Lavande [FC]', 'Le N', 557112),
            hisy('lavande-c', 'Lavande [C]', 'Le N', 557112),
            hisy('black-magic-fc', 'Black Magic [FC]', 'Pulse', 540960),
            hisy('black-magic-c', 'Black Magic [C]', 'Pulse', 540960),
            hisy('dragonfruit-decline-fc', 'Dragonfruit Decline [FC]', '#mapping-grandmaster', 473798),
            hisy('pale-violet', 'Pale Violet', 'Egrym', 470435),
            hisy('annihilate-pride', 'Annihilate (Pride Ending)', 'MrGlasses', 589573),
            hisy('afterlife', 'AFTERLIFE', 'noelle', 653812),
            hisy('city', 'Αβαδδών-City', 'JuliaRRQ', 566170),
            hisy('rehabilitation', 'rehabilitation', 'constantwkb', 111),
        ]
        cn_maps = [
            cn('the-solar-express', 'The Solar Express', 'Soloiini', 424541),
            cn('penumbra', 'Penumbra', 'Maya', 532531),
            cn('lavande-c', 'Lavande [C]', 'Le N', 557112),
            cn('black-magic', 'Black Magic', 'Pulse', 540960),
            cn('dragonfruit-decline', 'Dragonfruit Decline', '#mapping-grandmaster', 473798),
            cn('pale-violet-fc', 'Pale Violet [FC]', 'Egrym', 470435),
            cn('annihilate-pride', 'Annihilate (Pride)', 'MrGlasses', 589573),
            cn('afterlife', 'AFTERLIFE', 'Noelleyz', 653812),
            cn('abaddon-city', 'Abaddon City', 'JuliaRRQ', 566170),
            cn('rehabilitation', 'Rehabilitation', 'Almunde', 222),
        ]
        index = golden.TitleIndex([*hisy_maps, *cn_maps])
        pairs = {cn_entry.key: getattr(index.related(cn_entry, 'hisy'), 'key', None) for cn_entry in cn_maps}
        self.assertEqual(pairs, {
            'the-solar-express': 'sj-the-solar-express', 'penumbra': 'ssc24-penumbra', 'lavande-c': 'lavande-c',
            'black-magic': 'black-magic-c', 'dragonfruit-decline': None, 'pale-violet-fc': None,
            'annihilate-pride': 'annihilate-pride', 'afterlife': 'afterlife', 'abaddon-city': 'city',
            'rehabilitation': None,
        })
        self.assertIsNone(index.related(hisy_maps[2], 'cnhist'))
        self.assertIsNone(index.related(hisy_maps[4], 'cnhist'))
        self.assertEqual(index.related(hisy_maps[5], 'cnhist'), cn_maps[3])
        self.assertIsNone(index.related(hisy_maps[6], 'cnhist'))
        self.assertIsNone(index.related(hisy_maps[7], 'cnhist'))
        self.assertEqual(index.related(hisy_maps[10], 'cnhist'), cn_maps[8])
        self.assertEqual(golden._resolve_history(index, 'hist', 'the solar express'), [hisy_maps[0]])
        self.assertEqual(golden._resolve_history(index, 'hist', 'Abaddon City'), [hisy_maps[10]])
        self.assertEqual(golden._resolve_history(index, 'hist', 'Αβαδδών-City'), [hisy_maps[10]])

    def test_online_mixed_tier_and_cn_gb_diff_formatting(self):
        self.assertEqual(tier.format_mixed_tier('t20', 20)[:2], ('ohT0 / T20', 't20'))
        self.assertEqual(tier.format_mixed_tier('t15', 14)[:2], ('omT1 / cnT15 / gbT14', 't15'))
        self.assertEqual(tier.format_mixed_tier('undetermined', -1)[:2], ('未定档', 'undetermined'))
        self.assertEqual(tier.format_mixed_tier('untiered', 0)[:2], ('无意义', 'trivial'))
        self.assertEqual(tier.format_mixed_tier('trivial')[:2], ('无意义', 'trivial'))

        snapshot = clients._gist_snapshot({
            'campaigns': [{'id': 1, 'name': 'Darkmoon Ruins', 'cnName': '暗月遗迹',
                           'gameBananaUrl': 'https://gamebanana.com/mods/12345'}],
            'maps': [{'id': 1420, 'campaignId': 1, 'name': 'Darkmoon Ruins', 'cnName': '暗月遗迹', 'primaryTier': 't19'}],
            'challenges': [{'id': 1, 'mapId': 1420, 'name': 'Silver 2 Pyroxene ~ Hoarfrost [C/FC]',
                            'type': 'C/FC', 'tier': 't15'}],
            'multiMapChallenges': [],
            'players': [],
            'submissions': [],
        })
        foreign = [{
            'player': {'name': 'PAIN'}, 'is_online': True,
            'statuses': [{
                'date': '2026-12-01T12:00:00Z', 'in_golden_run': False,
                'room_number': 29, 'max_room_number': 34,
                'challenge': {
                    'label': 'Pyroxene ~ Hoarfrost', 'requires_fc': False,
                    'difficulty': {'sort': 14},
                    'objective': {'name': 'Segment'},
                    'map': {'name': 'Darkmoon Ruins',
                            'campaign': {'name': 'Darkmoon Ruins', 'url': 'https://gamebanana.com/mods/12345'}},
                },
            }],
        }]
        with (mock.patch.object(clients, 'gist_online', return_value={'players': []}),
              mock.patch.object(clients, 'gb_online', return_value=foreign),
              mock.patch.object(clients, 'gist_indexes', return_value=snapshot.indexes)):
            rows, _ = golden.online_players(True)
        self.assertEqual(rows[0]['tier'], 'omT1 / cnT15 / gbT14')
        self.assertEqual(rows[0]['tier_key'], 't15')
        self.assertEqual(rows[0]['path'], '暗月遗迹 > 暗月遗迹')
        self.assertEqual(rows[0]['progress_current'], 29)
        self.assertEqual(rows[0]['progress_total'], 34)

    def test_tier_colors_fetch_and_pin_then_reuse_without_refetch(self):
        def fake_http(url, **_kwargs):
            if url == 'https://cngist.com':
                return {'ok': True, 'status': 200,
                        'content': b'<link rel="stylesheet" href="/assets/index-test.css">'}
            if url == 'https://cngist.com/assets/index-test.css':
                return {'ok': True, 'status': 200,
                        'content': b':root{--tier-undetermined:#d8d8d8;--tier-t20:#f874c6;--tier-t8:#fbf3cf;}'}
            return {'ok': False, 'status': 404, 'content': b''}

        self.http.side_effect = fake_http
        with (tempfile.TemporaryDirectory() as folder,
              mock.patch.object(clients, '_tier_colors_path', return_value=str(Path(folder) / 'tier_colors.json')),
              mock.patch.object(clients, '_tier_color_cache', None),
              mock.patch.object(clients, '_tier_color_retry_at', 0.0)):
            colors = clients.tier_colors({'t20', 't8'})
            self.assertEqual(colors['t20'], '#f874c6')
            self.assertEqual(colors['t8'], '#fbf3cf')
            pinned = json.loads((Path(folder) / 'tier_colors.json').read_text(encoding='utf-8'))
            self.assertEqual(pinned['colors']['t20'], '#f874c6')

            # 已固定的颜色后续直接复用，不再在线请求（即便网络报错也不会触发）。
            self.http.reset_mock()
            self.http.side_effect = AssertionError('should reuse pinned colors')
            colors2 = clients.tier_colors({'t20', 't8'})
            self.assertEqual(colors2['t20'], '#f874c6')

            # 缺失新 Tier 时才再次联网补齐，且不覆盖已有固定值。
            def fake_http_more(url, **_kwargs):
                if url == 'https://cngist.com':
                    return {'ok': True, 'status': 200,
                            'content': b'<link rel="stylesheet" href="/assets/index-new.css">'}
                if url == 'https://cngist.com/assets/index-new.css':
                    return {'ok': True, 'status': 200,
                            'content': b':root{--tier-t20:#111111;--tier-t23:#9933ff;}'}
                return {'ok': False, 'status': 404, 'content': b''}

            self.http.side_effect = fake_http_more
            colors3 = clients.tier_colors({'t20', 't23'})
            self.assertEqual(colors3['t20'], '#f874c6')
            self.assertEqual(colors3['t23'], '#9933ff')

    def test_online_renders_png_and_sends_markdown_or_pure_image_with_fallback(self):
        players = [
            {'source': 'GB', 'name': 'Nazrin', 'activity': '带金', 'path': '草莓酱 > 草莓酱',
             'challenge': 'Full Game Run Beginner Lobby Deathless C', 'challenge_label': '挑战',
             'tier': 'olT3 / T8', 'tier_key': 't8', 'progress_current': 172, 'progress_total': 321},
            {'source': 'CN', 'name': 'dsbnfn', 'activity': '练习', 'path': '草莓酱 > 百香万神殿',
             'challenge': 'C', 'challenge_label': '推测挑战',
             'tier': 'omT0 / T19', 'tier_key': 't19', 'progress_current': 24, 'progress_total': 25},
            {'source': 'GB', 'name': 'PAIN', 'activity': '推图', 'path': '暗月遗迹 > 暗月遗迹',
             'challenge': 'Segment Pyroxene ~ Hoarfrost C', 'challenge_label': '挑战',
             'tier': 'omT1 / cnT15 / gbT14', 'tier_key': 't15', 'progress_current': 29, 'progress_total': 34},
            {'source': 'CN', 'name': 'NoTierPlayer', 'activity': '推图', 'path': '新年月 > 新年月',
             'room': 'e-0010', 'tier': '', 'tier_key': ''},
        ]
        with (mock.patch.object(clients, 'tier_colors',
                                return_value={'t8': '#fbf3cf', 't19': '#ff97d8', 't15': '#ff9989', 'undetermined': '#d8d8d8'}),
              mock.patch.object(clients, 'goldenberry_icon_path', return_value='')):
            png = render.render_online_image(players, include_gb=True, page=1, updated_at='20:42:55')
        self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))
        # 第 4 行无 Tier 玩家也应渲染灰色未定档色条（#d8d8d8）和灰框，且奇偶行背景深浅交替。
        from PIL import Image
        import io
        rendered = Image.open(io.BytesIO(png))
        self.assertEqual(rendered.width, 760)
        self.assertEqual(rendered.getpixel((26, 198 + 3 * 124 + 40))[:3], (216, 216, 216))
        self.assertEqual(rendered.getpixel((380, 198 + 0 * 124 + 15))[:3], (20, 21, 23))
        self.assertEqual(rendered.getpixel((380, 198 + 1 * 124 + 15))[:3], (16, 17, 19))

        # 官方机器人单页：Markdown 发本地图片，无翻页按钮；多页：一排上一页/下一页/跳页按钮。
        md_sender = mock.Mock(return_value={'active': True})
        qq_event = SimpleNamespace(
            data=SimpleNamespace(message_id='M9', group_id='G9', user_id='U9',
                                 extend={'flag_from_qq': True, 'flag_from_direct': False}),
            indeAPI=SimpleNamespace(create_markdown_message=md_sender),
            plugin_info={'func_type': 'group_message'},
            platform={'platform': 'qqguild', 'sdk': 'qqGuildv2_link'},
            reply=mock.Mock(),
        )
        with (mock.patch.object(golden, 'online_players', return_value=(players, '')),
              mock.patch.object(render, 'render_online_image', return_value=png),
              mock.patch.object(utils, 'save_online_image', return_value='CelestePlugin/online/p1.png'),
              mock.patch.object(utils, '_prepare_local_images', return_value={'online_card': 'CelestePlugin/online/p1.png'}),
              mock.patch.object(utils, 'load_global_config', return_value={'markdown_enable_switch': True})):
            golden.send_online(qq_event, True, 1)
        payload1 = md_sender.call_args.kwargs
        self.assertEqual(payload1['local_images'], {'online_card': 'CelestePlugin/online/p1.png'})
        self.assertIn('{{online_card}}', payload1['markdown']['content'])
        self.assertNotIn('keyboard', payload1)
        qq_event.reply.assert_not_called()

        many_players = players * 10  # 30 人 -> 3 页
        md_sender.reset_mock()
        with (mock.patch.object(golden, 'online_players', return_value=(many_players, '')),
              mock.patch.object(render, 'render_online_image', return_value=png),
              mock.patch.object(utils, 'save_online_image', return_value='CelestePlugin/online/p2.png'),
              mock.patch.object(utils, '_prepare_local_images', return_value={'online_card': 'CelestePlugin/online/p2.png'}),
              mock.patch.object(utils, 'load_global_config', return_value={'markdown_enable_switch': True})):
            golden.send_online(qq_event, True, 2)
        payload2 = md_sender.call_args.kwargs
        self.assertEqual(len(payload2['keyboard']['content']['rows']), 1)
        self.assertEqual(
            keyboard_actions(payload2['keyboard']),
            ['clst:online:pg:all:1', 'clst:online:pg:all:3', 'clst:online:pg:all:jump'],
        )

        # 官方机器人 Markdown 发送失败时，回退纯图片。
        md_sender.return_value = {'active': False, 'data': {'error': 'denied'}}
        with (mock.patch.object(golden, 'online_players', return_value=(players, '')),
              mock.patch.object(render, 'render_online_image', return_value=png),
              mock.patch.object(utils, 'save_online_image', return_value='CelestePlugin/online/p1.png'),
              mock.patch.object(utils, '_prepare_local_images', return_value={'online_card': 'CelestePlugin/online/p1.png'}),
              mock.patch.object(utils, 'load_global_config', return_value={'markdown_enable_switch': True})):
            golden.send_online(qq_event, True, 1)
        self.assertEqual(qq_event.reply.call_args.args[0], '[OP:reply,id=M9][OP:image,file=CelestePlugin/online/p1.png]')

        # 第三方 OneBot：直接发纯图片；图片渲染失败时回退纯文本。
        onebot_event = SimpleNamespace(
            data=SimpleNamespace(message_id='M10', group_id='G10', user_id='U10'),
            plugin_info={'func_type': 'group_message'},
            platform={'platform': 'qq', 'sdk': 'onebot'},
            reply=mock.Mock(),
        )
        with (mock.patch.object(golden, 'online_players', return_value=(players, '')),
              mock.patch.object(render, 'render_online_image', return_value=png),
              mock.patch.object(utils, 'save_online_image', return_value='CelestePlugin/online/ob.png'),
              mock.patch.object(utils, 'load_global_config', return_value={'markdown_enable_switch': True})):
            golden.send_online(onebot_event, True, 1)
        self.assertEqual(onebot_event.reply.call_args.args[0], '[OP:reply,id=M10][OP:image,file=CelestePlugin/online/ob.png]')

        onebot_event.reply.reset_mock()
        with (mock.patch.object(golden, 'online_players', return_value=(players, '')),
              mock.patch.object(render, 'render_online_image', return_value=b'')):
            golden.send_online(onebot_event, True, 1)
        self.assertIn('olT3 / T8', onebot_event.reply.call_args.args[0])
        self.assertIn('omT1 / cnT15 / gbT14', onebot_event.reply.call_args.args[0])

    def test_disk_stale_snapshot_served_until_background_refresh(self):
        with (tempfile.TemporaryDirectory() as folder,
              mock.patch.object(clients, '_cache_path', side_effect=lambda key: str(Path(folder) / f'{key}.json')),
              mock.patch.object(clients, '_memory_cache', OrderedDict()),
              mock.patch.object(clients, '_refresh_retry_at', {}),
              mock.patch.object(clients.time, 'time', return_value=1000) as clock):
            data = [{'id': 1, 'name': 'old'}]
            self.assertTrue(clients._write_disk('gb_players', data))
            self.assertEqual(clients._read_disk('gb_players'), {'saved_at': 1000, 'data': data})
            clock.return_value = 1000 + 7 * 3600
            self.assertEqual(clients.gb_player_all(), data)
            fetch = mock.Mock(return_value=[{'id': 2, 'name': 'new'}])
            clients._refresh_one('gb_players', 6 * 3600, fetch)
            self.assertEqual(clients.gb_player_all(), [{'id': 2, 'name': 'new'}])
            self.assertEqual(clients._read_disk('gb_players')['saved_at'], clock.return_value)
            self.http.assert_not_called()

    def test_cnhist_queue_spacing_and_failure_backoff(self):
        elapsed = [100.0]
        attempts = []

        def http(url, **kwargs):
            attempts.append((elapsed[0], kwargs['timeout_seconds']))
            if len(attempts) == 2:
                return {'ok': False, 'status': 503, 'content': b''}
            return {'ok': True, 'status': 200, 'content': json.dumps({'map': {'name': url}}).encode()}

        def sleep(seconds):
            elapsed[0] += seconds

        self.http.side_effect = http
        with (mock.patch.object(clients, '_memory_cache', OrderedDict()),
              mock.patch.object(clients, '_last_cnhist_request', None),
              mock.patch.object(clients, '_cnhist_failures', 0),
              mock.patch.object(clients, '_cnhist_retry_at', 0.0),
              mock.patch.object(clients.time, 'time', side_effect=lambda: elapsed[0]),
              mock.patch.object(clients.time, 'monotonic', side_effect=lambda: elapsed[0]),
              mock.patch.object(clients.time, 'sleep', side_effect=sleep)):
            self.assertIsNotNone(clients.cnhist_map('first'))
            self.assertEqual(clients.cnhist_map_result('second'), (None, True))
            self.assertIsNotNone(clients.cnhist_map('third'))
            self.assertIsNotNone(clients.cnhist_map('first'))
        self.assertEqual(attempts, [(100.0, 15), (105.0, 15), (110.0, 15)])

    def test_flight_parser_handles_framing_and_nested_runs(self):
        body = b'1:T5,ha\nha2:["$L15",null,{"map":{"slug":"reckoning","runs":[{"type":"CLEAR"}]}}]\n'
        with mock.patch.object(clients, '_memory_cache', OrderedDict()):
            self.http.side_effect = None
            self.http.return_value = {'ok': True, 'status': 200, 'content': body}
            value = clients.hisy_map('reckoning')
        self.assertEqual(value['map']['runs'][0]['type'], 'CLEAR')

    def test_golden_search_matches_campaign_and_selection_shows_pack(self):
        summit_celeste = golden._entry('gb', {
            'id': 10, 'name': 'The Summit', 'author_gb_name': 'EXOK',
            'url': 'https://gamebanana.com/mods/100',
            'campaign': {'id': 1, 'name': 'Celeste', 'url': 'https://gamebanana.com/mods/100'},
        }, {'id': 1, 'name': 'Celeste', 'url': 'https://gamebanana.com/mods/100'})
        summit_d = golden._entry('gb', {
            'id': 20, 'name': 'The Summit', 'author_gb_name': 'Monika523',
            'url': 'https://gamebanana.com/mods/200',
            'campaign': {'id': 2, 'name': 'The D-Sides Pack', 'url': 'https://gamebanana.com/mods/200'},
        }, {'id': 2, 'name': 'The D-Sides Pack', 'url': 'https://gamebanana.com/mods/200'})
        summit_eq = golden._entry('gb', {
            'id': 30, 'name': 'The Summit', 'author_gb_name': 'Earthquake',
            'url': 'https://gamebanana.com/mods/300',
            'campaign': {'id': 3, 'name': 'Earthquake Sides', 'url': 'https://gamebanana.com/mods/300'},
        }, {'id': 3, 'name': 'Earthquake Sides', 'url': 'https://gamebanana.com/mods/300'})
        summit_sj_gist = golden._entry('gist', {
            'id': 40, 'name': 'Summit', 'cnName': '山顶', 'author': 'Mapper',
            'url': 'https://gamebanana.com/mods/400', 'campaignId': 4,
        }, {'id': 4, 'name': 'Strawberry Jam', 'cnName': '草莓酱', 'shortName': 'SJ',
            'gameBananaUrl': 'https://gamebanana.com/mods/400'})
        summit_compact1 = golden._entry('gb', {
            'id': 45, 'name': 'The summit', 'author_gb_name': 'erou',
            'url': 'https://gamebanana.com/mods/450',
            'campaign': {'id': 45, 'name': 'Compact sides', 'url': 'https://gamebanana.com/mods/450'},
        }, {'id': 45, 'name': 'Compact sides', 'url': 'https://gamebanana.com/mods/450'})
        summit_compact2 = golden._entry('gb', {
            'id': 46, 'name': 'Summit', 'author_gb_name': 'DestroG',
            'url': 'https://gamebanana.com/mods/460',
            'campaign': {'id': 46, 'name': "Destro's Compact Sides", 'url': 'https://gamebanana.com/mods/460'},
        }, {'id': 46, 'name': "Destro's Compact Sides", 'url': 'https://gamebanana.com/mods/460'})
        sj_lobby = golden._entry('gb', {
            'id': 50, 'name': 'Strawberry Jam', 'author_gb_name': 'SJ Team',
            'url': 'https://gamebanana.com/mods/500',
            'campaign': {'id': 5, 'name': 'Strawberry Jam', 'url': 'https://gamebanana.com/mods/500'},
        }, {'id': 5, 'name': 'Strawberry Jam', 'url': 'https://gamebanana.com/mods/500'})
        index = golden.TitleIndex([
            summit_celeste, summit_d, summit_eq, summit_sj_gist, summit_compact1, summit_compact2, sj_lobby,
        ])

        for query, expected in (
            ('the summit earthquake side', [summit_eq]),
            ('earthquake side the summit', [summit_eq]),
            ('the summit | earthquake side', [summit_eq]),
            ('summit d side', [summit_d]),
            ('summit compact', [summit_compact1, summit_compact2]),
            ('草莓酱 山顶', [summit_sj_gist]),
            ('草莓酱山顶', [summit_sj_gist]),
            ('summit sj', [summit_sj_gist]),
            ('Strawberry Jam', [sj_lobby]),
        ):
            with self.subTest(query=query):
                self.assertEqual(golden.rank_maps(index, query, ('gb', 'gist', 'weg')), expected)

        # 纯搜 the summit 会列多个同名图，选择页必须显示所属图包。
        event = SimpleNamespace(reply=mock.Mock())
        with (mock.patch.object(golden, 'get_index', return_value=index),
              mock.patch.object(utils, 'load_global_config', return_value={}),
              mock.patch.object(message, 'selection_session_dict', {}),
              mock.patch.object(message, 'build_selection_key', return_value='BOT|GROUP|USER')):
            message.dispatch_clst_command(event, 'gb the summit')
        candidate_text = event.reply.call_args.args[0]
        self.assertIn('图包：Earthquake Sides', candidate_text)
        self.assertIn('图包：The D-Sides Pack', candidate_text)
        self.assertIn('图包：Celeste', candidate_text)

    def test_player_hardest_clears_layout_has_no_backslash_and_splits_lines(self):
        rows = [
            {'map': {'stars': 5, 'name': 'Plasma Deck'}},
            {'map': {'stars': 4, 'name': 'Until Dawn'}},
            {'map': {'stars': 4, 'name': 'Penumbra'}},
        ]
        section = golden._hist_player_section(rows, 'cnhist')
        card = {'title': 'the_rebels_bastard', 'sections': {'CNHist': section}, 'links': []}
        md, _ = render.render_golden_player(card)
        plain = render.format_golden_player(card)
        expected_block = '\n· 最难：\n　5★ [Clear] Plasma Deck\n　4★ [Clear] Until Dawn\n　4★ [Clear] Penumbra\n'
        self.assertIn(expected_block, md)
        self.assertIn(expected_block, plain)
        self.assertNotIn('\\[Clear]', md)

        # 单条最难保持单行，图名里的方括号仍然做 Markdown 转义。
        gist_card = {
            'title': 'player',
            'sections': {'Gist': {'记录': 1, '最难': [('ohT0/T20', 'FC', '[Test] Map')]}},
            'links': [],
        }
        gist_md, _ = render.render_golden_player(gist_card)
        self.assertIn('· 最难：ohT0/T20 [FC] \\[Test] Map', gist_md)


if __name__ == '__main__':
    unittest.main()
