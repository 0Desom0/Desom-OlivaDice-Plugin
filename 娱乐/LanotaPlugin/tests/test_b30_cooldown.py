"""B30 冷却：生成失败不计入冷却、成功后正常冷却且分服互不影响。"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from LanotaPlugin import message  # noqa: E402


def _fail_render(calls):
    def _inner(_data):
        calls.append('fail')
        return None
    return _inner


def _ok_render(calls):
    def _inner(_data):
        calls.append('ok')
        return 'card.webp'
    return _inner


@pytest.fixture
def b30_env(monkeypatch):
    message.b30_last_used.clear()
    card_data = {'entries': [], 'notice': '', 'player': {}, 'metrics': {}}
    replies = []
    calls = []
    event = SimpleNamespace(bot_info=SimpleNamespace(hash='bot'), data=SimpleNamespace(user_id='user1'))

    monkeypatch.setattr(message.portal, 'get_bound_region', lambda _e: 'global')
    monkeypatch.setattr(message.portal, 'get_bound_nano_id', lambda _e, _r: 'NANO')
    monkeypatch.setattr(message.utils, 'reply_message', lambda *_a, **_k: None)
    monkeypatch.setattr(message.function, 'load_song_data', lambda: [{'id': 1, 'title': 'S', 'chapter': '1-1'}])
    monkeypatch.setattr(message.crawler, 'ensure_official_catalog_fields', lambda songs: (songs, {}))
    monkeypatch.setattr(message.b30, 'build_chart_catalog', lambda _songs: {})
    monkeypatch.setattr(message.portal, 'get_me', lambda _r: {'nanoId': 'OTHER'})
    monkeypatch.setattr(message.portal, 'get_compare_data_cached', lambda _e, _r: ({'songs': []}, 'NANO', None))
    monkeypatch.setattr(message.b30, 'build_inferred_card_data', lambda *_a: card_data)
    monkeypatch.setattr(message.score_overrides, 'reconcile_official_scores', lambda *_a: 0)
    monkeypatch.setattr(message.score_overrides, 'apply_to_card', lambda _e, data, *_a: data)
    monkeypatch.setattr(message.b30, 'build_fallback_text', lambda _data: 'fallback')
    monkeypatch.setattr(message, 'is_plain_text_mode', lambda _e: False)
    monkeypatch.setattr(message.b30, 'attach_cover_urls', lambda _data: None)
    monkeypatch.setattr(message.utils, 'reply_markdown', lambda *_a, **_k: True)
    monkeypatch.setattr(message.utils, 'reply_image', lambda *_a, **_k: None)
    monkeypatch.setattr(message, 'reply_text', lambda _e, text: replies.append(text))
    monkeypatch.setattr(message.portal, 'render_b30_card', _ok_render(calls))
    monkeypatch.setattr(message.portal, 'render_status_text', lambda: 'render error')

    def run(argument=''):
        replies.clear()
        message.handle_b30(event, argument)
        return list(replies)

    yield event, run, calls, monkeypatch
    message.b30_last_used.clear()


def test_failed_screenshot_does_not_consume_cooldown_and_retry_succeeds(b30_env):
    event, run, calls, monkeypatch = b30_env
    monkeypatch.setattr(message.portal, 'render_b30_card', _fail_render(calls))

    out = run('global')
    assert any('HTML 截图失败' in text for text in out)
    assert message.b30_last_used == {}
    assert calls == ['fail']

    monkeypatch.setattr(message.portal, 'render_b30_card', _ok_render(calls))
    out = run('global')
    assert not any('只能使用一次' in text for text in out)
    assert calls == ['fail', 'ok']
    assert len(message.b30_last_used) == 1

    out = run('global')
    assert any('只能使用一次' in text for text in out)
    assert calls == ['fail', 'ok']


def test_query_exception_does_not_consume_b30_cooldown(b30_env):
    _event, run, calls, monkeypatch = b30_env
    monkeypatch.setattr(message.b30, 'build_chart_catalog', lambda _s: (_ for _ in ()).throw(RuntimeError('boom')))

    out = run('global')
    assert any('B30 查询失败' in text for text in out)
    assert message.b30_last_used == {}
    assert calls == []

    monkeypatch.setattr(message.b30, 'build_chart_catalog', lambda _s: {})
    out = run('global')
    assert not any('只能使用一次' in text for text in out)
    assert len(message.b30_last_used) == 1
    assert calls == ['ok']


def test_failed_region_cooldown_rollback_keeps_other_region_cooldown(b30_env):
    event, run, calls, monkeypatch = b30_env
    assert message._consume_b30_cooldown(event, 'china') == 0
    assert message._consume_b30_cooldown(event, 'china') > 0

    monkeypatch.setattr(message.portal, 'render_b30_card', _fail_render(calls))
    out = run('global')
    assert any('HTML 截图失败' in text for text in out)
    assert message._b30_cooldown_key(event, 'global') not in message.b30_last_used
    assert calls == ['fail']

    # 国服自身冷却未受影响，国服仍被冷却拦截（不触发渲染）。
    china_out = run('cn')
    assert any('只能使用一次' in text for text in china_out)
    assert calls == ['fail']

    # 国际服失败后冷却已撤销，可立即重试成功。
    monkeypatch.setattr(message.portal, 'render_b30_card', _ok_render(calls))
    global_out = run('global')
    assert not any('只能使用一次' in text for text in global_out)
    assert calls == ['fail', 'ok']
