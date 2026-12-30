"""OneBot 查询结果合并为一条消息：B30 无请稍候提示、pages 多图与卡片曲绘不拆开。"""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from LanotaPlugin import message, pages, utils  # noqa: E402


@pytest.fixture
def onebot_event(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    message.b30_last_used.clear()
    reply = Mock()
    event = SimpleNamespace(
        bot_info=SimpleNamespace(hash='bot'),
        data=SimpleNamespace(
            user_id='u1', group_id='g1', message_id='m1', message='.la b30',
            extend={'chat_type': 'qq_group', 'chat_id': 'g1'},
        ),
        bot_info_dict={},
        platform={'platform': 'qq', 'sdk': 'onebot', 'model': 'default'},
        plugin_info={'func_type': 'group_message'},
        reply=reply,
        indeAPI=SimpleNamespace(),
    )
    monkeypatch.setattr(utils, 'load_bot_config', lambda _h: {'reply_mode': 'markdown'})
    monkeypatch.setattr(utils, 'load_global_config', lambda: {'markdown_enable_switch': True})
    yield event, reply, tmp_path
    message.b30_last_used.clear()


def test_b30_on_onebot_sends_exactly_one_image_message(onebot_event, monkeypatch):
    event, reply, tmp_path = onebot_event
    card = tmp_path / 'b30_card.webp'
    card.write_bytes(b'webp-bytes')

    card_data = {'entries': [], 'notice': '', 'player': {}, 'metrics': {}}
    monkeypatch.setattr(message.portal, 'get_bound_region', lambda _e: 'global')
    monkeypatch.setattr(message.portal, 'get_bound_nano_id', lambda _e, _r: 'NANO')
    monkeypatch.setattr(message.function, 'load_song_data', lambda: [])
    monkeypatch.setattr(message.crawler, 'ensure_official_catalog_fields', lambda s: (s, {}))
    monkeypatch.setattr(message.b30, 'build_chart_catalog', lambda _s: {})
    monkeypatch.setattr(message.portal, 'get_me', lambda _r: {'nanoId': 'OTHER'})
    monkeypatch.setattr(message.portal, 'get_compare_data_cached', lambda _e, _r: ({'songs': []}, 'NANO', None))
    monkeypatch.setattr(message.b30, 'build_inferred_card_data', lambda *_a: card_data)
    monkeypatch.setattr(message.score_overrides, 'reconcile_official_scores', lambda *_a: 0)
    monkeypatch.setattr(message.score_overrides, 'apply_to_card', lambda _e, d, *_a: d)
    monkeypatch.setattr(message.b30, 'build_fallback_text', lambda _d: 'B30_FALLBACK_TEXT')
    monkeypatch.setattr(message, 'is_plain_text_mode', lambda _e: False)
    monkeypatch.setattr(message.b30, 'attach_cover_urls', lambda _d: None)
    monkeypatch.setattr(message.portal, 'render_b30_card', lambda _d: str(card))
    monkeypatch.setattr(message.utils, 'reply_message', Mock())

    message.handle_b30(event, 'global')

    assert reply.call_count == 1
    sent = reply.call_args.args[0]
    assert '[OP:image,file=' in sent and 'card' in sent
    assert 'B30_FALLBACK_TEXT' not in sent and '请稍候' not in sent
    assert message.utils.reply_message.call_count == 0


def test_reply_card_combines_card_and_covers_in_one_message(onebot_event, tmp_path):
    event, reply, _ = onebot_event
    card = tmp_path / 'card.webp'
    cover1 = tmp_path / 'cover1.png'
    cover2 = tmp_path / 'cover2.png'
    for p in (card, cover1, cover2):
        p.write_bytes(b'img')

    message._reply_card(event, 'markdown', [str(cover1), str(cover2)], str(card), 'FALLBACK_TEXT')

    assert reply.call_count == 1
    sent = reply.call_args.args[0]
    assert sent.count('[OP:image,file=') == 3
    assert 'FALLBACK_TEXT' not in sent


def test_pages_send_on_onebot_sends_one_combined_message(onebot_event, monkeypatch, tmp_path):
    event, reply, _ = onebot_event
    img1 = tmp_path / 'p1.png'
    img2 = tmp_path / 'p2.png'
    img1.write_bytes(b'p1')
    img2.write_bytes(b'p2')
    monkeypatch.setattr(pages.portal, 'render_page', Mock(side_effect=[str(img1), str(img2)]))

    pages.send(event, 'time', '时长榜单说明文字', [({'a': 1}, 't1'), ({'b': 2}, 't2')])

    assert reply.call_count == 1
    sent = reply.call_args.args[0]
    assert sent.count('[OP:image,file=') == 2
    assert sent.endswith('时长榜单说明文字')
