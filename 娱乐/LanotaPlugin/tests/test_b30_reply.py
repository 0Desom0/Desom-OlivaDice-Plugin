"""B30 出图后只发图片、不带文字说明；发送失败才回退文字。"""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from LanotaPlugin import message  # noqa: E402


@pytest.fixture
def b30_reply_env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    message.b30_last_used.clear()
    card_data = {'entries': [], 'notice': '', 'player': {}, 'metrics': {}}

    monkeypatch.setattr(message.portal, 'get_bound_region', lambda _e: 'global')
    monkeypatch.setattr(message.portal, 'get_bound_nano_id', lambda _e, _r: 'NANO')
    monkeypatch.setattr(message.utils, 'reply_message', Mock())
    monkeypatch.setattr(message.function, 'load_song_data', lambda: [{'id': 1, 'title': 'S', 'chapter': '1-1'}])
    monkeypatch.setattr(message.crawler, 'ensure_official_catalog_fields', lambda songs: (songs, {}))
    monkeypatch.setattr(message.b30, 'build_chart_catalog', lambda _songs: {})
    monkeypatch.setattr(message.portal, 'get_me', lambda _r: {'nanoId': 'OTHER'})
    monkeypatch.setattr(message.portal, 'get_compare_data_cached', lambda _e, _r: ({'songs': []}, 'NANO', None))
    monkeypatch.setattr(message.b30, 'build_inferred_card_data', lambda *_a: card_data)
    monkeypatch.setattr(message.score_overrides, 'reconcile_official_scores', lambda *_a: 0)
    monkeypatch.setattr(message.score_overrides, 'apply_to_card', lambda _e, data, *_a: data)
    monkeypatch.setattr(message.b30, 'build_fallback_text', lambda _data: 'B30_FULL_TEXT_BODY')
    monkeypatch.setattr(message, 'is_plain_text_mode', lambda _e: False)
    monkeypatch.setattr(message.b30, 'attach_cover_urls', lambda _data: None)
    monkeypatch.setattr(message.utils, 'load_global_config', lambda: {'markdown_enable_switch': True})
    monkeypatch.setattr(message.utils, 'load_bot_config', lambda _h: {'reply_mode': 'markdown'})

    reply_mock = Mock()
    md_mock = Mock(return_value={'active': True})
    event = SimpleNamespace(
        bot_info=SimpleNamespace(hash='bot'),
        data=SimpleNamespace(
            user_id='u1', group_id='g1', message_id='m1', message='.la b30',
            extend={'chat_type': 'qq_group', 'chat_id': 'g1'},
        ),
        platform={'sdk': 'qqGuildv2_link'},
        plugin_info={'func_type': 'group_message'},
        reply=reply_mock,
        indeAPI=SimpleNamespace(create_markdown_message=md_mock),
    )

    def run():
        message.handle_b30(event, 'global')

    yield run, reply_mock, md_mock, monkeypatch
    message.b30_last_used.clear()


def test_b30_markdown_sends_image_only_without_text(b30_reply_env, monkeypatch):
    run, reply_mock, md_mock, monkeypatch = b30_reply_env
    monkeypatch.setattr(message.portal, 'render_b30_card', lambda _data: str(Path('b30_test.png').resolve()))
    Path('b30_test.png').write_bytes(b'fake-image-bytes')

    run()

    assert md_mock.call_count == 1
    payload = md_mock.call_args.kwargs
    assert payload['markdown']['content'] == '{{图片1}}'
    assert payload['local_images']
    assert 'B30_FULL_TEXT_BODY' not in str(payload)
    assert reply_mock.call_count == 0


def test_b30_image_mode_sends_image_segment_only(b30_reply_env):
    run, reply_mock, md_mock, monkeypatch = b30_reply_env
    monkeypatch.setattr(message.utils, 'load_bot_config', lambda _h: {'reply_mode': 'image'})
    monkeypatch.setattr(message.portal, 'render_b30_card', lambda _data: str(Path('b30_test2.png').resolve()))
    Path('b30_test2.png').write_bytes(b'fake-image-bytes')

    run()

    md_mock.assert_not_called()
    assert reply_mock.call_count == 1
    sent = reply_mock.call_args.args[0]
    assert 'image' in sent and 'B30_FULL_TEXT_BODY' not in sent


def test_b30_markdown_failure_falls_back_to_image_only(b30_reply_env, monkeypatch):
    run, reply_mock, md_mock, monkeypatch = b30_reply_env
    md_mock.return_value = {'active': False, 'data': {'error': 'rejected'}}
    monkeypatch.setattr(message.utils, 'error_log', lambda *_a, **_k: None)
    monkeypatch.setattr(message.portal, 'render_b30_card', lambda _data: str(Path('b30_test3.png').resolve()))
    Path('b30_test3.png').write_bytes(b'fake-image-bytes')

    run()

    assert md_mock.call_count == 1
    assert reply_mock.call_count == 1
    sent = reply_mock.call_args.args[0]
    assert 'image' in sent and 'B30_FULL_TEXT_BODY' not in sent
