"""union_openid 持久留档库：内存缓冲合并、备份窗口零写锁避让、短事务即时关句柄与容量治理。"""

import json
import os
import sqlite3
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from pathlib import Path

from . import backup_guard

DEFAULT_DATA_DIR = Path('plugin') / 'data' / 'QQOfficialLookup'
DEFAULT_DB_NAME = 'union_map.sqlite3'

DEFAULT_SETTINGS = {
    'capture_enabled': True,
    'max_records': 100000,
    'retention_days': 365,
    'external_sources': [],
    'manual_appids': {},
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bot_registry (
    bot_hash TEXT PRIMARY KEY,
    appid TEXT NOT NULL,
    nickname TEXT,
    source TEXT NOT NULL DEFAULT 'runtime',
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS openid_union_map (
    bot_hash TEXT NOT NULL,
    openid TEXT NOT NULL,
    union_openid TEXT NOT NULL,
    nickname TEXT,
    last_seen INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'event',
    PRIMARY KEY (bot_hash, openid)
);
CREATE INDEX IF NOT EXISTS idx_union_openid ON openid_union_map (union_openid);
CREATE INDEX IF NOT EXISTS idx_union_by_openid ON openid_union_map (openid);
CREATE INDEX IF NOT EXISTS idx_union_last_seen ON openid_union_map (last_seen);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# 同一用户在该间隔内且 union_openid/昵称未变时跳过重复入队，降低写放大。
_SEEN_DEDUPE_SECONDS = 3600
_SEEN_CACHE_MAX = 20000


def _clean_text(value):
    if value is None:
        return ''
    return str(value).strip()


def _usable_name(name):
    text = _clean_text(name)
    if not text or text in ('用户', 'Nobody'):
        return ''
    return text[:128]


class UnionStore:
    """管理 plugin/data/QQOfficialLookup/union_map.sqlite3 的轻量持久层。"""

    def __init__(self, db_path=None, *, lock_probe=None, config_probe=None):
        self.db_path = Path(db_path) if db_path is not None else (DEFAULT_DATA_DIR / DEFAULT_DB_NAME)
        self._lock_probe = lock_probe
        self._config_probe = config_probe
        self._lock = threading.RLock()
        self._pending_unions = {}
        self._pending_bots = {}
        self._seen_cache = OrderedDict()
        self._settings_cache = None
        self._last_flush_at = 0
        self._last_skip_reason = None
        self._initialized = False
        self._ensure_initialized()

    @contextmanager
    def _connect(self, *, write=False):
        """短连接上下文：提交后立刻关闭句柄，平时零常驻文件锁，避免撞上每晚备份。"""
        if write:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), timeout=5, check_same_thread=False)
        else:
            uri = self.db_path.resolve().as_uri() + '?mode=ro'
            conn = sqlite3.connect(uri, uri=True, timeout=5, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            if write:
                conn.execute('PRAGMA journal_mode=DELETE')
                conn.execute('PRAGMA synchronous=NORMAL')
                conn.execute('PRAGMA auto_vacuum=INCREMENTAL')
            yield conn
            if write:
                conn.commit()
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_initialized(self, *, force=False, now=None):
        with self._lock:
            if self._initialized and self.db_path.is_file():
                return
            state = self.get_backup_state(now=now)
            # 与 flush(force=...) 保持同口径：强制刷盘仅避让真实归档锁，避免静默窗未建表导致 INSERT 报错。
            if state['archive_locked'] or (not force and state['busy']):
                return
            with self._connect(write=True) as conn:
                conn.executescript(_SCHEMA)
            self._initialized = True

    def _is_backup_busy(self, now=None):
        return backup_guard.is_backup_busy(
            now=now,
            lock_probe=self._lock_probe,
            config_probe=self._config_probe,
        )

    def get_backup_state(self, now=None):
        return backup_guard.get_backup_state(
            now=now,
            lock_probe=self._lock_probe,
            config_probe=self._config_probe,
        )

    # ---------- 配置读写 ----------

    def get_settings(self):
        with self._lock:
            if self._settings_cache is not None:
                return json.loads(json.dumps(self._settings_cache, ensure_ascii=False))
            merged = json.loads(json.dumps(DEFAULT_SETTINGS, ensure_ascii=False))
            if self.db_path.is_file():
                try:
                    with self._connect(write=False) as conn:
                        rows = conn.execute('SELECT key, value FROM settings').fetchall()
                    for row in rows:
                        key = row['key']
                        if key in merged:
                            try:
                                merged[key] = json.loads(row['value'])
                            except ValueError:
                                pass
                except sqlite3.Error:
                    pass
            self._settings_cache = merged
            return json.loads(json.dumps(merged, ensure_ascii=False))

    def update_settings(self, updates):
        if not isinstance(updates, dict):
            raise ValueError('配置参数必须是对象')
        with self._lock:
            if self._is_backup_busy():
                raise RuntimeError('当前正处于自动备份窗口，为避免文件锁冲突请稍后再保存配置')
            current = self.get_settings()
            if 'capture_enabled' in updates:
                current['capture_enabled'] = bool(updates['capture_enabled'])
            if 'max_records' in updates:
                val = int(updates['max_records'])
                if val < 1000 or val > 2000000:
                    raise ValueError('记录上限必须在 1000 到 2000000 之间')
                current['max_records'] = val
            if 'retention_days' in updates:
                val = int(updates['retention_days'])
                if val < 0 or val > 3650:
                    raise ValueError('保留天数必须在 0 到 3650 之间（0 表示永久）')
                current['retention_days'] = val
            if 'external_sources' in updates:
                sources = updates['external_sources']
                if not isinstance(sources, list):
                    raise ValueError('外部只读数据源列表格式错误')
                cleaned_sources = []
                seen_ids = set()
                for item in sources[:20]:
                    if not isinstance(item, dict):
                        continue
                    sid = _clean_text(item.get('id'))
                    name = _clean_text(item.get('name'))
                    oliva_dir = _clean_text(item.get('oliva_dir'))
                    if not sid or sid == 'live' or sid in seen_ids or not oliva_dir:
                        continue
                    seen_ids.add(sid)
                    cleaned_sources.append({
                        'id': sid[:64],
                        'name': (name or sid)[:80],
                        'oliva_dir': oliva_dir,
                        'qq_sqlite_path': _clean_text(item.get('qq_sqlite_path')),
                        'bot_self_path': _clean_text(item.get('bot_self_path')),
                        'union_db_path': _clean_text(item.get('union_db_path')),
                    })
                current['external_sources'] = cleaned_sources
            if 'manual_appids' in updates:
                raw_map = updates['manual_appids']
                if not isinstance(raw_map, dict):
                    raise ValueError('手动 AppID 映射格式错误')
                cleaned_map = {}
                for bot_hash, info in list(raw_map.items())[:200]:
                    bh = _clean_text(bot_hash)
                    if not bh:
                        continue
                    if isinstance(info, dict):
                        appid = _clean_text(info.get('appid'))
                        remark = _clean_text(info.get('remark'))[:80]
                    else:
                        appid = _clean_text(info)
                        remark = ''
                    if appid:
                        cleaned_map[bh] = {'appid': appid[:64], 'remark': remark}
                current['manual_appids'] = cleaned_map

            self._ensure_initialized()
            with self._connect(write=True) as conn:
                for key, value in current.items():
                    conn.execute(
                        'INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)',
                        (key, json.dumps(value, ensure_ascii=False)),
                    )
            self._settings_cache = current
            return json.loads(json.dumps(current, ensure_ascii=False))

    # ---------- 旁路事件内存缓冲采集 ----------

    def record_bot(self, bot_hash, appid, nickname=None, source='runtime', now=None):
        bh = _clean_text(bot_hash)
        aid = _clean_text(appid)
        if not bh or not aid or aid == '-1':
            return False
        name = _usable_name(nickname)
        ts = int(time.time() if now is None else now)
        with self._lock:
            existing = self._pending_bots.get(bh)
            if existing and existing['appid'] == aid and (not name or existing['nickname'] == name):
                return False
            self._pending_bots[bh] = {
                'appid': aid,
                'nickname': name or (existing['nickname'] if existing else ''),
                'source': _clean_text(source) or 'runtime',
                'updated_at': ts,
            }
            return True

    def record_union(self, bot_hash, openid, union_openid, nickname=None, source='event', seen_at=None):
        """仅记录携带非空 union_openid 的映射，按 (bot_hash, openid) 去重入内存缓冲。"""
        bh = _clean_text(bot_hash)
        oid = _clean_text(openid)
        uid = _clean_text(union_openid)
        if not bh or not oid or not uid or oid == '-1':
            return False
        settings = self.get_settings()
        if not settings.get('capture_enabled', True):
            return False
        name = _usable_name(nickname)
        ts = int(time.time() if seen_at is None else seen_at)
        key = (bh, oid)
        with self._lock:
            cached = self._seen_cache.get(key)
            if cached is not None:
                c_uid, c_name, c_ts = cached
                if c_uid == uid and (not name or c_name == name) and (ts - c_ts) < _SEEN_DEDUPE_SECONDS:
                    return False
                self._seen_cache.move_to_end(key)
            self._seen_cache[key] = (uid, name or (cached[1] if cached else ''), ts)
            while len(self._seen_cache) > _SEEN_CACHE_MAX:
                self._seen_cache.popitem(last=False)

            prev = self._pending_unions.get(key)
            merged_name = name or (prev['nickname'] if prev else '')
            self._pending_unions[key] = {
                'union_openid': uid,
                'nickname': merged_name,
                'last_seen': max(ts, prev['last_seen'] if prev else 0),
                'source': _clean_text(source) or 'event',
            }
            return True

    # ---------- 刷盘、剪枝与收缩 ----------

    def flush(self, *, force=False, now=None):
        """批量短事务刷盘；备份期间自动跳过，数据保留在内存缓冲。"""
        with self._lock:
            state = self.get_backup_state(now=now)
            # 哪怕 force=True（如 save 重载），只要 _archiveLock 正在被占用也绝不抢锁。
            if state['archive_locked'] or (not force and state['busy']):
                self._last_skip_reason = state['reason']
                return {
                    'flushed': False,
                    'skipped_reason': state['reason'],
                    'written_unions': 0,
                    'written_bots': 0,
                    'pending_unions': len(self._pending_unions),
                    'pending_bots': len(self._pending_bots),
                }
            if not self._pending_unions and not self._pending_bots:
                self._last_skip_reason = None
                return {
                    'flushed': True,
                    'skipped_reason': None,
                    'written_unions': 0,
                    'written_bots': 0,
                    'pending_unions': 0,
                    'pending_bots': 0,
                }
            bots_batch = dict(self._pending_bots)
            unions_batch = dict(self._pending_unions)
            self._ensure_initialized(force=force, now=now)
            with self._connect(write=True) as conn:
                if bots_batch:
                    conn.executemany(
                        """
                        INSERT INTO bot_registry (bot_hash, appid, nickname, source, updated_at)
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(bot_hash) DO UPDATE SET
                            appid = excluded.appid,
                            nickname = CASE
                                WHEN excluded.nickname != '' THEN excluded.nickname
                                ELSE bot_registry.nickname
                            END,
                            source = excluded.source,
                            updated_at = MAX(bot_registry.updated_at, excluded.updated_at)
                        """,
                        [
                            (bh, item['appid'], item['nickname'], item['source'], item['updated_at'])
                            for bh, item in bots_batch.items()
                        ],
                    )
                if unions_batch:
                    conn.executemany(
                        """
                        INSERT INTO openid_union_map (bot_hash, openid, union_openid, nickname, last_seen, source)
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(bot_hash, openid) DO UPDATE SET
                            union_openid = excluded.union_openid,
                            nickname = CASE
                                WHEN excluded.nickname != '' THEN excluded.nickname
                                ELSE openid_union_map.nickname
                            END,
                            last_seen = MAX(openid_union_map.last_seen, excluded.last_seen),
                            source = excluded.source
                        """,
                        [
                            (bh, oid, item['union_openid'], item['nickname'], item['last_seen'], item['source'])
                            for (bh, oid), item in unions_batch.items()
                        ],
                    )
            for bh in bots_batch:
                if self._pending_bots.get(bh) is bots_batch[bh]:
                    del self._pending_bots[bh]
            for key in unions_batch:
                if self._pending_unions.get(key) is unions_batch[key]:
                    del self._pending_unions[key]
            self._last_flush_at = int(time.time())
            self._last_skip_reason = None
            return {
                'flushed': True,
                'skipped_reason': None,
                'written_unions': len(unions_batch),
                'written_bots': len(bots_batch),
                'pending_unions': len(self._pending_unions),
                'pending_bots': len(self._pending_bots),
            }

    def prune(self, *, now=None):
        """按保留天数与记录上限清理最旧记录，避免数据库无界增长。"""
        with self._lock:
            state = self.get_backup_state(now=now)
            if state['busy']:
                return {'pruned': False, 'skipped_reason': state['reason'], 'deleted_expired': 0, 'deleted_overflow': 0}
            self.flush(now=now)
            if not self.db_path.is_file():
                return {'pruned': True, 'skipped_reason': None, 'deleted_expired': 0, 'deleted_overflow': 0}
            settings = self.get_settings()
            retention_days = int(settings.get('retention_days', 365))
            max_records = int(settings.get('max_records', 100000))
            now_ts = int(now.timestamp() if hasattr(now, 'timestamp') else time.time())
            deleted_expired = 0
            deleted_overflow = 0
            with self._connect(write=True) as conn:
                if retention_days > 0:
                    cutoff = now_ts - retention_days * 86400
                    cur = conn.execute('DELETE FROM openid_union_map WHERE last_seen < ?', (cutoff,))
                    deleted_expired = max(0, cur.rowcount)
                total = conn.execute('SELECT COUNT(*) FROM openid_union_map').fetchone()[0]
                if max_records > 0 and total > max_records:
                    overflow = total - max_records
                    cur = conn.execute(
                        """
                        DELETE FROM openid_union_map
                        WHERE rowid IN (
                            SELECT rowid FROM openid_union_map ORDER BY last_seen ASC LIMIT ?
                        )
                        """,
                        (overflow,),
                    )
                    deleted_overflow = max(0, cur.rowcount)
                if deleted_expired or deleted_overflow:
                    conn.execute('PRAGMA incremental_vacuum')
            return {
                'pruned': True,
                'skipped_reason': None,
                'deleted_expired': deleted_expired,
                'deleted_overflow': deleted_overflow,
            }

    def vacuum(self, *, now=None):
        """手动执行 VACUUM 收缩磁盘体积；备份期间拒绝执行。"""
        with self._lock:
            state = self.get_backup_state(now=now)
            if state['busy']:
                raise RuntimeError('当前正处于自动备份窗口，已跳过 VACUUM 防止锁冲突')
            self.flush(now=now)
            if not self.db_path.is_file():
                return {'before_bytes': 0, 'after_bytes': 0, 'reclaimed_bytes': 0, 'seconds': 0.0}
            started = time.monotonic()
            before = self.db_path.stat().st_size
            conn = sqlite3.connect(str(self.db_path), isolation_level=None, timeout=15)
            try:
                conn.execute('VACUUM')
            finally:
                conn.close()
            after = self.db_path.stat().st_size
            return {
                'before_bytes': before,
                'after_bytes': after,
                'reclaimed_bytes': max(0, before - after),
                'seconds': round(time.monotonic() - started, 3),
            }

    # ---------- 合并查询（磁盘 + 内存待刷缓冲） ----------

    def get_all_bot_appids(self):
        """返回 {bot_hash: {'appid': ..., 'nickname': ..., 'source': ...}}，合并磁盘、内存缓冲与手动表。"""
        result = {}
        with self._lock:
            if self.db_path.is_file():
                try:
                    with self._connect(write=False) as conn:
                        rows = conn.execute(
                            'SELECT bot_hash, appid, nickname, source, updated_at FROM bot_registry'
                        )
                        for row in rows:
                            result[row['bot_hash']] = {
                                'appid': row['appid'],
                                'nickname': row['nickname'] or '',
                                'source': row['source'] or 'runtime',
                                'updated_at': row['updated_at'] or 0,
                            }
                except sqlite3.Error:
                    pass
            for bh, item in self._pending_bots.items():
                result[bh] = dict(item)
            manual = self.get_settings().get('manual_appids', {})
            for bh, item in manual.items():
                if isinstance(item, dict) and item.get('appid'):
                    # 手动补充表允许覆盖或填补历史已移除旧号的 appid。
                    result[bh] = {
                        'appid': str(item['appid']),
                        'nickname': str(item.get('remark') or result.get(bh, {}).get('nickname') or ''),
                        'source': 'manual',
                        'updated_at': result.get(bh, {}).get('updated_at', 0),
                    }
        return result

    def query_by_union(self, union_openid):
        uid = _clean_text(union_openid)
        if not uid:
            return []
        merged = {}
        with self._lock:
            if self.db_path.is_file():
                try:
                    with self._connect(write=False) as conn:
                        rows = conn.execute(
                            """
                            SELECT bot_hash, openid, union_openid, nickname, last_seen, source
                            FROM openid_union_map
                            WHERE union_openid = ?
                            ORDER BY last_seen DESC
                            """,
                            (uid,),
                        ).fetchall()
                    for row in rows:
                        merged[(row['bot_hash'], row['openid'])] = dict(row)
                except sqlite3.Error:
                    pass
            for (bh, oid), item in self._pending_unions.items():
                if item['union_openid'] == uid:
                    prev = merged.get((bh, oid), {})
                    merged[(bh, oid)] = {
                        'bot_hash': bh,
                        'openid': oid,
                        'union_openid': uid,
                        'nickname': item['nickname'] or prev.get('nickname', ''),
                        'last_seen': max(item['last_seen'], prev.get('last_seen', 0)),
                        'source': item['source'],
                    }
        return sorted(merged.values(), key=lambda x: x.get('last_seen', 0), reverse=True)

    def query_by_openid(self, openid):
        oid = _clean_text(openid)
        if not oid:
            return []
        return self.query_by_openids([oid])

    def query_by_openids(self, openids):
        """批量按 openid 查询 union_openid 映射，单次短连接替代 N+1 开关句柄。"""
        cleaned = []
        seen_oids = set()
        for raw in openids or ():
            oid = _clean_text(raw)
            if oid and oid not in seen_oids:
                seen_oids.add(oid)
                cleaned.append(oid)
        if not cleaned:
            return []
        merged = {}
        with self._lock:
            if self.db_path.is_file():
                try:
                    with self._connect(write=False) as conn:
                        for idx in range(0, len(cleaned), 400):
                            chunk = cleaned[idx:idx + 400]
                            ph = ','.join('?' for _ in chunk)
                            rows = conn.execute(
                                f"""
                                SELECT bot_hash, openid, union_openid, nickname, last_seen, source
                                FROM openid_union_map
                                WHERE openid IN ({ph})
                                ORDER BY last_seen DESC
                                """,
                                chunk,
                            ).fetchall()
                            for row in rows:
                                merged[(row['bot_hash'], row['openid'])] = dict(row)
                except sqlite3.Error:
                    pass
            for (bh, cur_oid), item in self._pending_unions.items():
                if cur_oid in seen_oids:
                    prev = merged.get((bh, cur_oid), {})
                    merged[(bh, cur_oid)] = {
                        'bot_hash': bh,
                        'openid': cur_oid,
                        'union_openid': item['union_openid'],
                        'nickname': item['nickname'] or prev.get('nickname', ''),
                        'last_seen': max(item['last_seen'], prev.get('last_seen', 0)),
                        'source': item['source'],
                    }
        return sorted(merged.values(), key=lambda x: x.get('last_seen', 0), reverse=True)

    def search_by_nickname(self, keyword, limit=200):
        kw = _clean_text(keyword).lower()
        if not kw:
            return []
        merged = {}
        with self._lock:
            if self.db_path.is_file():
                try:
                    with self._connect(write=False) as conn:
                        rows = conn.execute(
                            """
                            SELECT bot_hash, openid, union_openid, nickname, last_seen, source
                            FROM openid_union_map
                            WHERE LOWER(nickname) LIKE ?
                            ORDER BY last_seen DESC
                            LIMIT ?
                            """,
                            (f'%{kw}%', max(1, int(limit))),
                        ).fetchall()
                    for row in rows:
                        merged[(row['bot_hash'], row['openid'])] = dict(row)
                except sqlite3.Error:
                    pass
            for (bh, oid), item in self._pending_unions.items():
                if kw in (item.get('nickname') or '').lower():
                    merged[(bh, oid)] = {
                        'bot_hash': bh,
                        'openid': oid,
                        'union_openid': item['union_openid'],
                        'nickname': item['nickname'],
                        'last_seen': item['last_seen'],
                        'source': item['source'],
                    }
        return list(merged.values())[:limit]

    def stats(self):
        with self._lock:
            union_count = 0
            bot_count = 0
            size_bytes = 0
            if self.db_path.is_file():
                try:
                    size_bytes = os.path.getsize(self.db_path)
                    with self._connect(write=False) as conn:
                        union_count = conn.execute('SELECT COUNT(*) FROM openid_union_map').fetchone()[0]
                        bot_count = conn.execute('SELECT COUNT(*) FROM bot_registry').fetchone()[0]
                except (OSError, sqlite3.Error):
                    pass
            return {
                'db_path': str(self.db_path),
                'size_bytes': size_bytes,
                'union_rows': union_count,
                'bot_rows': bot_count,
                'pending_unions': len(self._pending_unions),
                'pending_bots': len(self._pending_bots),
                'last_flush_at': self._last_flush_at,
                'last_skip_reason': self._last_skip_reason,
                'backup': self.get_backup_state(),
            }


def read_external_union_db(db_path, *, union_openid=None, openid=None, openids=None):
    """只读读取外部旧备份里的 union_map.sqlite3，绝不在外部目录建库或写 WAL。"""
    path = Path(db_path) if db_path else None
    if path is None or not path.is_file():
        return [], {}
    uri = path.resolve().as_uri() + '?mode=ro&immutable=1'
    rows = []
    bots = {}
    conn = None
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'bot_registry' in tables:
            for row in conn.execute('SELECT bot_hash, appid, nickname, source, updated_at FROM bot_registry'):
                bots[row['bot_hash']] = dict(row)
        if 'openid_union_map' in tables:
            if union_openid:
                cur = conn.execute(
                    'SELECT bot_hash, openid, union_openid, nickname, last_seen, source '
                    'FROM openid_union_map WHERE union_openid = ?',
                    (union_openid,),
                )
                rows = [dict(r) for r in cur.fetchall()]
            elif openids:
                cleaned = [str(o).strip() for o in openids if str(o).strip()]
                for idx in range(0, len(cleaned), 400):
                    chunk = cleaned[idx:idx + 400]
                    ph = ','.join('?' for _ in chunk)
                    cur = conn.execute(
                        f'SELECT bot_hash, openid, union_openid, nickname, last_seen, source '
                        f'FROM openid_union_map WHERE openid IN ({ph})',
                        chunk,
                    )
                    rows.extend(dict(r) for r in cur.fetchall())
            elif openid:
                cur = conn.execute(
                    'SELECT bot_hash, openid, union_openid, nickname, last_seen, source '
                    'FROM openid_union_map WHERE openid = ?',
                    (openid,),
                )
                rows = [dict(r) for r in cur.fetchall()]
    except sqlite3.Error:
        return [], {}
    finally:
        if conn is not None:
            conn.close()
    return rows, bots
