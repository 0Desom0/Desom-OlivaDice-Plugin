"""OlivaDiceMaster 备份期间，自动回收和跨库查询不能让已列出的 WAL 文件消失。"""
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from QQOfficialConsole import store


@pytest.fixture
def database(tmp_path):
    db = store.Store(tmp_path / 'plugin' / 'data' / 'QQOfficialConsole', max_open=2)
    yield db
    db.close()


@pytest.fixture
def backup(tmp_path):
    path = tmp_path / 'plugin' / 'backup' / 'data_2026-12-21_04-00-00.zip'
    path.parent.mkdir(parents=True)
    path.touch()
    return path


def assert_sidecars(path, present):
    for suffix in ('-wal', '-shm'):
        assert Path(str(path) + suffix).is_file() is present


def test_backup_keeps_sessions_and_meta_over_limit(database, backup):
    connections = []
    for key in ('a', 'b', 'c'):
        with database.session('bot', 'qq_group', key) as conn:
            connections.append((database._chat_path('bot', 'qq_group', key), conn))
        with database.meta(key) as conn:
            connections.append((database._meta_path(key), conn))

    for path, conn in connections:
        assert_sidecars(path, True)
        assert conn.execute('SELECT 1').fetchone()[0] == 1
    assert len(database._sessions) == len(database._meta) == 3 > database.max_open

    # 窗口内仍更新 LRU；把缓存时间设为 0，删掉 zip 后立即重新检测。
    with database.session('bot', 'qq_group', 'a'), database.meta('a'):
        pass
    database._BACKUP_CACHE_SECONDS = 0
    backup.unlink()
    with database.session('bot', 'qq_group', 'c'), database.meta('c'):
        pass
    assert [key[2] for key in database._sessions] == ['a', 'c']
    assert list(database._meta) == ['a', 'c']
    assert_sidecars(database._chat_path('bot', 'qq_group', 'b'), False)
    assert_sidecars(database._meta_path('b'), False)


def test_idle_connections_survive_until_backup_ends(database, backup):
    database._BACKUP_CACHE_SECONDS = 0
    database.idle_seconds = 0  # 立即过期，不依赖 sleep 或回收线程的调度。
    with database.meta('bot') as meta, database.session('bot', 'qq_group', 'a') as session:
        pass
    paths = (database._meta_path('bot'), database._chat_path('bot', 'qq_group', 'a'))
    database.close_idle()
    for path in paths:
        assert_sidecars(path, True)
    assert database._meta['bot'][0] is meta
    assert database._sessions[('bot', 'qq_group', 'a')][0] is session

    backup.unlink()
    database.close_idle()
    assert not database._meta and not database._sessions
    for path in paths:
        assert_sidecars(path, False)


def test_stale_zip_does_not_block_eviction_or_expiry(database, backup):
    old = time.time() - 3600
    os.utime(backup, (old, old))
    for key in ('a', 'b', 'c'):
        with database.session('bot', 'qq_group', key):
            pass
    assert len(database._sessions) == database.max_open
    assert_sidecars(database._chat_path('bot', 'qq_group', 'a'), False)

    database.idle_seconds = 0
    database.close_idle()
    assert not database._sessions
    for key in ('b', 'c'):
        assert_sidecars(database._chat_path('bot', 'qq_group', key), False)


def test_ignores_unrelated_files_and_directories(database, backup):
    backup.unlink()
    backup.mkdir()
    (backup.parent / 'data_latest.zip').touch()
    (backup.parent / 'data_2026-12-21_04-00-00.zip.part').touch()
    assert database._backup_window_active() is False


def test_missing_directory_and_cached_window_with_default_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with closing(store.Store()) as db:
        # now 只推进缓存用的单调时钟，zip 的 mtime 仍用系统时间判断。
        assert db._backup_window_active(now=0) is False
        backup = tmp_path / 'plugin' / 'backup' / 'data_2026-12-21_04-00-00.zip'
        backup.parent.mkdir()
        backup.touch()
        assert db._backup_window_active(now=4) is False
        assert db._backup_window_active(now=5) is True
        backup.unlink()
        assert db._backup_window_active(now=9) is True
        assert db._backup_window_active(now=10) is False


@pytest.mark.skipif(not hasattr(sqlite3, 'SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE'), reason='需要 SQLite 关闭时保留 WAL')
def test_backup_preserves_uncached_chat_sidecars(database, backup):
    database.upsert_chat('bot', 'qq_private', 'p')
    path = database._chat_path('bot', 'qq_private', 'p')
    # 模拟上次退出后留下的 WAL，没有常驻连接保护，临时连接一关就会删除。
    with closing(database._open(path, store._CHAT)) as conn:
        conn.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)
    assert_sidecars(path, True)
    database.member_names('bot')
    assert_sidecars(path, True)
    database.search_global('bot', 'p')
    assert_sidecars(path, True)
    assert not database._sessions


def test_chat_scans_pause_and_resume(database, backup):
    database._BACKUP_CACHE_SECONDS = 0
    backup.unlink()
    database.upsert_chat('bot', 'qq_group', 'g', display_name='跑团日常')
    database.add_message(
        'bot', 'qq_group', 'g', {'direction': 'in', 'content_text': '今晚跑团'},
        member={'member_openid': 'p', 'name': '小白'},
    )
    path = database._chat_path('bot', 'qq_group', 'g')
    names = database.member_names('bot')
    hits = database.search_global('bot', '跑团')
    assert names == {'p': '小白'}
    assert [row['chat_id'] for row in hits['chats']] == ['g']
    assert [row['content_text'] for row in hits['messages']] == ['今晚跑团']

    database.upsert_chat('bot', 'qq_private', 'p')
    sessions = database._sessions.copy()
    assert_sidecars(path, True)
    backup.touch()
    # 常驻连接本身就会保住 WAL，所以还要检查有没有额外开过临时连接。
    with patch.object(database, '_open', wraps=database._open) as opened:
        paused_names = database.member_names('bot')
        paused_hits = database.search_global('bot', '跑团')
        state = database.ensure_chat_name('bot', 'qq_private', 'p')
    opened.assert_not_called()
    assert database._sessions == sessions
    assert_sidecars(path, True)
    assert paused_names == {}
    assert paused_hits == {'chats': hits['chats'], 'messages': []}
    assert state == {'status': 'waiting'}

    backup.unlink()
    assert database.member_names('bot') == names
    assert database.search_global('bot', '跑团') == hits
    assert database.get_chat('bot', 'qq_private', 'p')['display_name'] == '小白'


@pytest.mark.parametrize('scan', ['member_names', 'search_global'])
def test_backup_stops_scan_before_next_chat(database, monkeypatch, scan):
    for key in ('a', 'b'):
        database.add_message(
            'bot', 'qq_group', key, {'direction': 'in', 'content_text': '开团'},
            member={'member_openid': key, 'name': '小白'},
        )
    with patch.object(database, '_open', wraps=database._open) as opened:
        # 首个库读完后就能检测到备份，不应继续开第二个库或返回不完整的结果。
        monkeypatch.setattr(database, '_backup_window_active', lambda now=None: opened.called)
        if scan == 'member_names':
            assert database.member_names('bot') == {}
        else:
            # 跳过补名，单独验证正文扫描。
            monkeypatch.setattr(database, 'member_names', lambda bot_hash: {})
            assert database.search_global('bot', '开团')['messages'] == []
        assert opened.call_count == 1


def test_vacuum_and_shutdown_still_close_connections(database, backup):
    path = database._chat_path('bot', 'qq_group', 'a')
    with database.session('bot', 'qq_group', 'a'):
        pass
    assert database.vacuum_databases()['vacuumed'] == 1
    assert not database._sessions
    assert_sidecars(path, False)
    with database.session('bot', 'qq_group', 'a'):
        pass
    database.close()
    assert_sidecars(path, False)


@pytest.fixture
def atomic_tmp(tmp_path):
    # 对齐 OlivaDiceMaster NamedTemporaryFile(suffix='.tmp') 的命名形态
    path = tmp_path / 'plugin' / 'backup' / 'tmp9a8b7c6d.tmp'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path


def test_atomic_tmp_backup_keeps_connections_and_sidecars(database, atomic_tmp):
    database._BACKUP_CACHE_SECONDS = 0
    database.idle_seconds = 0
    for key in ('a', 'b', 'c'):
        with database.session('bot', 'qq_group', key):
            pass
        with database.meta(key):
            pass

    assert database._backup_window_active() is True
    database.close_idle()
    assert len(database._sessions) == 3 > database.max_open
    assert len(database._meta) == 3 > database.max_open
    for key in ('a', 'b', 'c'):
        assert_sidecars(database._chat_path('bot', 'qq_group', key), True)
        assert_sidecars(database._meta_path(key), True)

    # 原子替换落地成正式 zip 后窗口仍保持；删掉 zip 模拟无活动备份后窗口结束并恢复回收。
    target = atomic_tmp.parent / 'data_2026-12-21_04-00-00.zip'
    os.replace(atomic_tmp, target)
    assert database._backup_window_active() is True

    target.unlink()
    database.close_idle()
    assert not database._sessions and not database._meta
    for key in ('a', 'b', 'c'):
        assert_sidecars(database._chat_path('bot', 'qq_group', key), False)


def test_atomic_tmp_backup_pauses_scans_and_releases_after_failure(database, atomic_tmp):
    database._BACKUP_CACHE_SECONDS = 0
    database.upsert_chat('bot', 'qq_group', 'g', display_name='跑团日常')
    database.add_message(
        'bot', 'qq_group', 'g', {'direction': 'in', 'content_text': '今晚跑团'},
        member={'member_openid': 'p', 'name': '小白'},
    )
    with patch.object(database, '_open', wraps=database._open) as opened:
        assert database.member_names('bot') == {}
        assert database.search_global('bot', '跑团')['messages'] == []
    opened.assert_not_called()

    # 模拟打包失败由 finally 删除临时文件后，窗口关闭并恢复正常查询。
    atomic_tmp.unlink()
    assert database._backup_window_active() is False
    assert database.member_names('bot') == {'p': '小白'}
    assert [row['content_text'] for row in database.search_global('bot', '跑团')['messages']] == ['今晚跑团']


def test_stale_atomic_tmp_does_not_block_eviction(database, atomic_tmp):
    old = time.time() - 3600
    os.utime(atomic_tmp, (old, old))
    database._BACKUP_CACHE_SECONDS = 0
    for key in ('a', 'b', 'c'):
        with database.session('bot', 'qq_group', key):
            pass
    assert database._backup_window_active() is False
    assert len(database._sessions) == database.max_open
