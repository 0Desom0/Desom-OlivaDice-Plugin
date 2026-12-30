"""曲绘下载：Wikia CDN 需要 Referer 头，下载异常写入 debug 日志。"""
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from LanotaPlugin import crawler, utils  # noqa: E402


def _png_bytes() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new('RGB', (4, 2), (40, 90, 140)).save(buf, format='PNG')
    return buf.getvalue()


class _FakeResponse:
    def __init__(self, payload: bytes, content_type: str = 'image/png'):
        self._payload = payload
        self.headers = {'Content-Type': content_type}

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size=65536):
        yield self._payload


class _FakeSession:
    def __init__(self, response):
        self._response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self._response


def test_download_cover_file_sends_wiki_referer(tmp_path, monkeypatch):
    cover_dir = tmp_path / 'CoverArt'
    cover_dir.mkdir()
    monkeypatch.setattr(utils, 'get_cover_art_dir', lambda: str(cover_dir))
    payload = _png_bytes()
    session = _FakeSession(_FakeResponse(payload))

    path = crawler.download_cover_file(
        session,
        {'chapter': 'Event-117'},
        'File:Re-End of a Dream (GRG REMIX).png',
        {
            'url': 'https://static.wikia.nocookie.net/lanota/images/2/27/Re-End_of_a_Dream.png/revision/latest',
            'mime': 'image/png',
        },
        1,
    )

    assert path and Path(path).read_bytes() == payload
    assert len(session.calls) == 1
    _url, kwargs = session.calls[0]
    assert kwargs.get('headers', {}).get('Referer') == 'https://lanota.fandom.com/'
    assert crawler._cover_download_headers()['Referer'] == 'https://lanota.fandom.com/'


def test_ensure_song_covers_logs_download_exception(monkeypatch):
    monkeypatch.setattr(crawler, 'get_cached_cover_paths', lambda _s: [])
    monkeypatch.setattr(utils, 'load_global_config', lambda: {'download_cover_on_demand': True})
    monkeypatch.setattr(crawler, 'API_DEPENDENCIES_AVAILABLE', True)

    class _Session:
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    monkeypatch.setattr(crawler.requests, 'Session', lambda: _Session())

    def boom(_session, _song):
        raise RuntimeError('cdn 403')

    monkeypatch.setattr(crawler, 'fetch_song_cover_sources', boom)
    logs = []
    monkeypatch.setattr(utils, 'debug_log', lambda _proc, msg: logs.append(msg))

    result = crawler.ensure_song_covers({'chapter': 'Event-117', 'title': 'GRG'})
    assert result == []
    assert len(logs) == 1 and '曲绘按需下载失败' in logs[0] and 'cdn 403' in logs[0]
