"""冷盘增量检索索引：存放在 plugin/cache/QQOfficialLookup，不污染 OlivaDiceCore LazyStore 且支持外部只读目录。"""

import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import time
from collections import OrderedDict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from . import union_store

DEFAULT_CACHE_DIR = Path('plugin') / 'cache' / 'QQOfficialLookup'

# 离线兜底的常用跑团技能同义词组（Core 已加载时自动叠加内置模板同义词）。
_FALLBACK_SYNONYMS = (
    ('STR', '力量'),
    ('CON', '体质'),
    ('SIZ', '体型'),
    ('DEX', '敏捷'),
    ('APP', '外貌'),
    ('INT', '智力', '灵感'),
    ('POW', '意志'),
    ('EDU', '教育'),
    ('LUCK', '幸运', '运气'),
    ('SAN', 'SAN值', '理智', '理智值'),
    ('HP', '体力', '生命', '生命值'),
    ('MP', '魔法', '魔力', '魔法值'),
    ('侦查', '侦察'),
    ('图书馆使用', '图书馆'),
    ('信用评级', '信誉', '信用'),
    ('克苏鲁神话', 'CM'),
    ('心理学', '心理'),
    ('聆听', '倾听'),
    ('斗殴', '格斗'),
    ('计算机使用', '计算机', '电脑'),
    ('汽车驾驶', '驾驶'),
)

_INDEX_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scanned_files (
    rel_path TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    mtime_ns INTEGER NOT NULL,
    size INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pc_users (
    pc_hash TEXT PRIMARY KEY,
    selection TEXT,
    card_count INTEGER NOT NULL DEFAULT 0,
    lock_json TEXT NOT NULL DEFAULT '{}',
    updated_at INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pc_cards (
    pc_hash TEXT NOT NULL,
    card_name TEXT NOT NULL,
    card_name_lower TEXT NOT NULL,
    template TEXT NOT NULL DEFAULT '',
    template_lower TEXT NOT NULL DEFAULT '',
    check_rules TEXT NOT NULL DEFAULT '',
    note_text TEXT NOT NULL DEFAULT '',
    mapping_text TEXT NOT NULL DEFAULT '',
    skill_count INTEGER NOT NULL DEFAULT 0,
    skills_json TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (pc_hash, card_name)
);
CREATE INDEX IF NOT EXISTS idx_pc_cards_name ON pc_cards (card_name_lower);
CREATE INDEX IF NOT EXISTS idx_pc_cards_tpl ON pc_cards (template_lower);
CREATE INDEX IF NOT EXISTS idx_pc_cards_name_cover ON pc_cards (card_name_lower, pc_hash, card_name);
CREATE INDEX IF NOT EXISTS idx_pc_cards_tpl_cover ON pc_cards (template_lower, pc_hash, card_name, template);
CREATE INDEX IF NOT EXISTS idx_pc_cards_brief_cover ON pc_cards (pc_hash, card_name, template, skill_count);
CREATE TABLE IF NOT EXISTS pc_skills (
    pc_hash TEXT NOT NULL,
    card_name TEXT NOT NULL,
    skill_name TEXT NOT NULL,
    skill_upper TEXT NOT NULL,
    value_num REAL,
    value_text TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_pc_skills_lookup ON pc_skills (skill_upper, value_num);
CREATE INDEX IF NOT EXISTS idx_pc_skills_hash ON pc_skills (pc_hash, card_name);
CREATE TABLE IF NOT EXISTS user_mappings (
    pc_hash TEXT NOT NULL,
    platform TEXT NOT NULL,
    user_id TEXT NOT NULL,
    bot_hash TEXT NOT NULL,
    user_name TEXT NOT NULL DEFAULT '',
    user_name_lower TEXT NOT NULL DEFAULT '',
    last_hit INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (pc_hash, platform, user_id, bot_hash)
);
CREATE INDEX IF NOT EXISTS idx_user_mappings_uid ON user_mappings (user_id);
CREATE INDEX IF NOT EXISTS idx_user_mappings_name ON user_mappings (user_name_lower);
CREATE INDEX IF NOT EXISTS idx_user_mappings_platform ON user_mappings (platform, pc_hash);
"""

_INDEX_VERSION = '1'
_SPLIT_TOKEN_RE = re.compile(r'[\s,，、;；]+')


def compute_pc_hash(user_id, platform):
    """与 OlivaDiceCore.pcCard.getPcHash 完全一致的 MD5 算法。"""
    md5 = hashlib.new('md5')
    md5.update(str(user_id).encode('utf-8'))
    md5.update(str(platform).encode('utf-8'))
    return md5.hexdigest()


def _safe_json_load(path):
    try:
        with open(path, encoding='utf-8') as stream:
            data = json.load(stream)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def _file_stamp(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def _numeric_value(value):
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _flatten_dict_text(data):
    if not isinstance(data, dict) or not data:
        return ''
    parts = []
    for k, v in data.items():
        parts.append(f'{k}:{v}')
    return ' '.join(parts)[:4000]


def _resolve_synonym_group(skill_name):
    """返回包含查询词及其常见同义词的大写集合，用于技能反查扩召回。"""
    target = str(skill_name).strip().upper()
    if not target:
        return set()
    hits = {target}
    for group in _FALLBACK_SYNONYMS:
        upper_group = {item.upper() for item in group}
        if target in upper_group:
            hits.update(upper_group)
    core = sys.modules.get('OlivaDiceCore')
    tpl_mod = getattr(core, 'pcCardData', None)
    tpl_dict = getattr(tpl_mod, 'dictPcCardTemplateDefault', None)
    if isinstance(tpl_dict, dict):
        for tpl in tpl_dict.values():
            if not isinstance(tpl, dict):
                continue
            synonyms = tpl.get('synonyms')
            if not isinstance(synonyms, dict):
                continue
            for primary, aliases in synonyms.items():
                group = {str(primary).upper()}
                if isinstance(aliases, (list, tuple, set)):
                    group.update(str(a).upper() for a in aliases)
                if target in group:
                    hits.update(group)
    return hits


@dataclass(frozen=True)
class DataSource:
    source_id: str
    name: str
    oliva_dir: Path
    qq_sqlite_path: Path | None = None
    bot_self_path: Path | None = None
    union_db_path: Path | None = None
    legacy_members_dir: Path | None = None
    is_live: bool = False


def build_live_source():
    core = sys.modules.get('OlivaDiceCore')
    data_root = getattr(getattr(core, 'data', None), 'dataDirRoot', None) or './plugin/data/OlivaDice'
    return DataSource(
        source_id='live',
        name='当前实例',
        oliva_dir=Path(data_root),
        qq_sqlite_path=Path('data') / 'qqGuildv2' / 'qqguildv2.sqlite3',
        bot_self_path=Path('data') / 'qqGuildv2' / 'bot_self.json',
        union_db_path=None,
        legacy_members_dir=Path('data') / 'qqGuildv2' / 'group_members',
        is_live=True,
    )


def build_external_source(cfg):
    oliva_dir = Path(str(cfg['oliva_dir']))
    # 尝试自动探测与旧备份 OlivaDice 目录同级或上级常见的 qqGuildv2 / QQOfficialLookup 路径。
    parent = oliva_dir.parent
    grandparent = parent.parent if parent != oliva_dir else oliva_dir
    qq_sqlite = Path(cfg['qq_sqlite_path']) if cfg.get('qq_sqlite_path') else None
    if qq_sqlite is None:
        for cand in (
            oliva_dir / 'qqguildv2.sqlite3',
            parent / 'qqGuildv2' / 'qqguildv2.sqlite3',
            grandparent / 'data' / 'qqGuildv2' / 'qqguildv2.sqlite3',
        ):
            if cand.is_file():
                qq_sqlite = cand
                break
    bot_self = Path(cfg['bot_self_path']) if cfg.get('bot_self_path') else None
    if bot_self is None and qq_sqlite is not None:
        cand = qq_sqlite.parent / 'bot_self.json'
        if cand.is_file():
            bot_self = cand
    union_db = Path(cfg['union_db_path']) if cfg.get('union_db_path') else None
    if union_db is None:
        for cand in (
            parent / 'QQOfficialLookup' / 'union_map.sqlite3',
            oliva_dir / 'union_map.sqlite3',
        ):
            if cand.is_file():
                union_db = cand
                break
    legacy_dir = qq_sqlite.parent / 'group_members' if qq_sqlite is not None else None
    return DataSource(
        source_id=str(cfg['id']),
        name=str(cfg.get('name') or cfg['id']),
        oliva_dir=oliva_dir,
        qq_sqlite_path=qq_sqlite,
        bot_self_path=bot_self,
        union_db_path=union_db,
        legacy_members_dir=legacy_dir if legacy_dir and legacy_dir.is_dir() else None,
        is_live=False,
    )


def _open_ro_sqlite(path):
    """以只读方式打开外部/宿主 SQLite，失败时返回 None。"""
    if path is None or not Path(path).is_file():
        return None
    resolved = Path(path).resolve()
    for suffix in ('?mode=ro', '?mode=ro&immutable=1'):
        try:
            conn = sqlite3.connect(resolved.as_uri() + suffix, uri=True, timeout=5)
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.Error:
            continue
    return None


_BOT_SELF_CACHE_LOCK = threading.Lock()
_BOT_SELF_CACHE: dict[str, tuple[int, int, dict[str, str]]] = {}


def read_bot_self_appids(bot_self_path):
    """从 OlivOS data/qqGuildv2/bot_self.json 读取 bot_hash -> appid（按 mtime/size 缓存免重复读盘）。"""
    if bot_self_path is None:
        return {}
    path = Path(bot_self_path)
    stamp = _file_stamp(path)
    if stamp is None:
        return {}
    cache_key = os.path.normcase(str(path))
    with _BOT_SELF_CACHE_LOCK:
        cached = _BOT_SELF_CACHE.get(cache_key)
        if cached is not None and cached[0] == stamp[0] and cached[1] == stamp[1]:
            return dict(cached[2])
    raw = _safe_json_load(path)
    if not isinstance(raw, dict):
        return {}
    result = {}
    for bh, info in raw.items():
        if isinstance(info, dict) and info.get('appid'):
            result[str(bh)] = str(info['appid']).strip()
    with _BOT_SELF_CACHE_LOCK:
        _BOT_SELF_CACHE[cache_key] = (stamp[0], stamp[1], dict(result))
    return result


def read_runtime_sdk_users():
    """读取当前 OlivOS 运行期 qqGuildv2 内存用户缓存（含 C2C 私聊的 union_openid）。"""
    mod = sys.modules.get('OlivOS.adapter.qqGuild.qqGuildv2SDKCommon')
    if mod is None:
        return []
    lock = getattr(mod, 'sdkUserInfoLock', None)
    cache = getattr(mod, 'sdkUserInfo', None)
    if not isinstance(cache, dict):
        return []
    rows = []
    seen = set()
    try:
        if lock is not None:
            lock.acquire()
        items = list(cache.items())
    finally:
        if lock is not None:
            lock.release()
    for key, rec in items:
        if not isinstance(key, tuple) or len(key) != 2 or not isinstance(rec, dict):
            continue
        bot_hash = str(key[0])
        openid = str(rec.get('member_openid') or rec.get('user_openid') or rec.get('id') or key[1])
        union_openid = str(rec.get('union_openid') or '').strip()
        if not openid or not union_openid:
            continue
        dedupe_key = (bot_hash, openid, union_openid)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        rows.append({
            'bot_hash': bot_hash,
            'openid': openid,
            'union_openid': union_openid,
            'nickname': str(rec.get('name') or ''),
            'member_nickname': '',
            'group_openid': str(rec.get('chat_id') or '') if rec.get('chat_type') == 'qq_group' else '',
            'last_seen': int(rec.get('time') or 0),
            'source': 'runtime_memory',
        })
    return rows


def _query_qq_store_groups(qq_sqlite_path, group_ids=None, keyword=None):
    conn = _open_ro_sqlite(qq_sqlite_path)
    if conn is None:
        return {}
    result = {}
    try:
        cols = {row[1] for row in conn.execute('PRAGMA table_info(groups)')}
        if 'group_openid' not in cols:
            return {}
        has_name = 'group_name' in cols
        has_ug = 'union_group_openid' in cols
        sel_name = 'group_name' if has_name else "'' AS group_name"
        sel_ug = 'union_group_openid' if has_ug else "'' AS union_group_openid"
        if group_ids:
            ids = [str(g) for g in group_ids if g]
            if not ids:
                return {}
            for idx in range(0, len(ids), 400):
                chunk = ids[idx:idx + 400]
                ph = ','.join('?' for _ in chunk)
                sql = f'SELECT bot_hash, group_openid, {sel_name}, {sel_ug} FROM groups WHERE group_openid IN ({ph})'
                for row in conn.execute(sql, chunk):
                    result[row['group_openid']] = {
                        'bot_hash': row['bot_hash'],
                        'group_openid': row['group_openid'],
                        'group_name': row['group_name'] or '',
                        'union_group_openid': row['union_group_openid'] or '',
                    }
        elif keyword:
            kw = f'%{keyword.lower()}%'
            sql = (
                f'SELECT bot_hash, group_openid, {sel_name}, {sel_ug} FROM groups '
                'WHERE LOWER(group_openid) LIKE ?'
            )
            params = [kw]
            if has_name:
                sql += ' OR LOWER(COALESCE(group_name, "")) LIKE ?'
                params.append(kw)
            if has_ug:
                sql += ' OR LOWER(COALESCE(union_group_openid, "")) LIKE ?'
                params.append(kw)
            sql += ' LIMIT 200'
            for row in conn.execute(sql, params):
                result[row['group_openid']] = {
                    'bot_hash': row['bot_hash'],
                    'group_openid': row['group_openid'],
                    'group_name': row['group_name'] or '',
                    'union_group_openid': row['union_group_openid'] or '',
                }
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return result


def _query_qq_store_members(qq_sqlite_path, *, openids=None, union_openids=None, nickname=None):
    """只读查询 OlivOS qqguildv2.sqlite3 中的成员与群主记录。"""
    conn = _open_ro_sqlite(qq_sqlite_path)
    if conn is None:
        return []
    rows = []
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'members' in tables:
            mcols = {r[1] for r in conn.execute('PRAGMA table_info(members)')}
            sel_card = 'member_nickname' if 'member_nickname' in mcols else "'' AS member_nickname"
            sel_union = 'union_openid' if 'union_openid' in mcols else "'' AS union_openid"
            base = (
                f'SELECT bot_hash, group_openid, member_openid, username, {sel_card}, '
                f'{sel_union}, updated_at, source FROM members '
            )
            if openids:
                oids = [str(o) for o in openids if o]
                for idx in range(0, len(oids), 400):
                    chunk = oids[idx:idx + 400]
                    ph = ','.join('?' for _ in chunk)
                    for row in conn.execute(base + f'WHERE member_openid IN ({ph})', chunk):
                        rows.append({
                            'bot_hash': row['bot_hash'],
                            'group_openid': row['group_openid'],
                            'openid': row['member_openid'],
                            'nickname': row['username'] or '',
                            'member_nickname': row['member_nickname'] or '',
                            'union_openid': row['union_openid'] or '',
                            'last_seen': int(row['updated_at'] or 0),
                            'source': 'qqguildv2_sqlite',
                        })
            elif union_openids and 'union_openid' in mcols:
                uids = [str(u) for u in union_openids if u]
                for idx in range(0, len(uids), 400):
                    chunk = uids[idx:idx + 400]
                    ph = ','.join('?' for _ in chunk)
                    for row in conn.execute(base + f'WHERE union_openid IN ({ph})', chunk):
                        rows.append({
                            'bot_hash': row['bot_hash'],
                            'group_openid': row['group_openid'],
                            'openid': row['member_openid'],
                            'nickname': row['username'] or '',
                            'member_nickname': row['member_nickname'] or '',
                            'union_openid': row['union_openid'] or '',
                            'last_seen': int(row['updated_at'] or 0),
                            'source': 'qqguildv2_sqlite',
                        })
            elif nickname:
                kw = f'%{nickname.lower()}%'
                cond = 'WHERE LOWER(COALESCE(username, "")) LIKE ?'
                params = [kw]
                if 'member_nickname' in mcols:
                    cond += ' OR LOWER(COALESCE(member_nickname, "")) LIKE ?'
                    params.append(kw)
                for row in conn.execute(base + cond + ' LIMIT 300', params):
                    rows.append({
                        'bot_hash': row['bot_hash'],
                        'group_openid': row['group_openid'],
                        'openid': row['member_openid'],
                        'nickname': row['username'] or '',
                        'member_nickname': row['member_nickname'] or '',
                        'union_openid': row['union_openid'] or '',
                        'last_seen': int(row['updated_at'] or 0),
                        'source': 'qqguildv2_sqlite',
                    })
        if 'groups' in tables and (openids or union_openids):
            gcols = {r[1] for r in conn.execute('PRAGMA table_info(groups)')}
            if 'owner_openid' in gcols and 'owner_union_openid' in gcols:
                if openids:
                    chunk = [str(o) for o in openids if o][:400]
                    ph = ','.join('?' for _ in chunk)
                    cur = conn.execute(
                        f'SELECT bot_hash, group_openid, owner_openid, owner_union_openid, updated_at '
                        f'FROM groups WHERE owner_openid IN ({ph})',
                        chunk,
                    )
                else:
                    chunk = [str(u) for u in union_openids if u][:400]
                    ph = ','.join('?' for _ in chunk)
                    cur = conn.execute(
                        f'SELECT bot_hash, group_openid, owner_openid, owner_union_openid, updated_at '
                        f'FROM groups WHERE owner_union_openid IN ({ph})',
                        chunk,
                    )
                for row in cur.fetchall():
                    if row['owner_openid'] and row['owner_union_openid']:
                        rows.append({
                            'bot_hash': row['bot_hash'],
                            'group_openid': row['group_openid'],
                            'openid': row['owner_openid'],
                            'nickname': '',
                            'member_nickname': '',
                            'union_openid': row['owner_union_openid'],
                            'last_seen': int(row['updated_at'] or 0),
                            'source': 'qqguildv2_group_owner',
                        })
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    return rows


def _read_live_hot_card(pc_hash):
    """若目标 pcHash 已在 OlivaDiceCore 热缓存中，直接取内存副本；未加载时返回 None 绝不触发冷加载。"""
    core = sys.modules.get('OlivaDiceCore')
    pc_mod = getattr(core, 'pcCard', None)
    if pc_mod is None:
        return None
    data_store = getattr(pc_mod, 'dictPcCardData', {}).get('unity')
    if data_store is None:
        return None
    is_loaded = getattr(data_store, 'isLoaded', None)
    if callable(is_loaded) and not is_loaded(pc_hash):
        return None
    if pc_hash not in data_store:
        return None

    def _hot_get(store_dict):
        store = store_dict.get('unity')
        if store is None:
            return None
        fn = getattr(store, 'isLoaded', None)
        if callable(fn) and not fn(pc_hash):
            return None
        return store.get(pc_hash)

    return {
        'data': _hot_get(getattr(pc_mod, 'dictPcCardData', {})),
        'selection': _hot_get(getattr(pc_mod, 'dictPcCardSelection', {})),
        'template': _hot_get(getattr(pc_mod, 'dictPcCardTemplate', {})),
    }


class LookupIndexManager:
    """管理当前实例及外部只读备份源的检索缓存数据库。"""

    def __init__(self, cache_dir=None, union_db=None):
        self.cache_dir = Path(cache_dir) if cache_dir is not None else DEFAULT_CACHE_DIR
        self.union_db = union_db
        self._locks = {}
        self._locks_guard = threading.Lock()
        self._refresh_guard = threading.Lock()
        self._refresh_states = {}
        self._bg_threads: list[threading.Thread] = []
        self._closed = False
        self._cache_guard = threading.Lock()
        self._stats_cache: dict[str, tuple[tuple[int, int, int, int], dict]] = {}
        self._search_cache: OrderedDict[tuple, tuple[list[str], dict[str, list[str]], dict[str, float]]] = OrderedDict()

    def _index_file_stamp(self, path: Path) -> tuple[int, int, int, int] | None:
        st = _file_stamp(path)
        if st is None:
            return None
        wal = Path(str(path) + '-wal')
        wst = _file_stamp(wal) or (0, 0)
        return (st[0], st[1], wst[0], wst[1])

    def _invalidate_query_caches(self, source_id: str | None = None) -> None:
        with self._cache_guard:
            if source_id is None:
                self._stats_cache.clear()
                self._search_cache.clear()
                return
            self._stats_cache.pop(str(source_id), None)
            for k in [key for key in self._search_cache if key[0] == str(source_id)]:
                self._search_cache.pop(k, None)

    def close(self, wait_sec: float = 2.0) -> None:
        """插件保存/重载时中止后台刷新线程并等待短收口，防止旧线程滞留锁库。"""
        self._closed = True
        with self._refresh_guard:
            threads = [t for t in self._bg_threads if t.is_alive()]
        if threads and wait_sec > 0:
            deadline = time.monotonic() + wait_sec
            for t in threads:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    break
                t.join(timeout=rem)
        self._invalidate_query_caches()

    def get_refresh_status(self, source_id='live'):
        with self._refresh_guard:
            st = self._refresh_states.get(str(source_id))
            if st is None:
                return {
                    'running': False,
                    'source_id': str(source_id),
                    'full': False,
                    'phase': 'idle',
                    'processed': 0,
                    'total': 0,
                    'changed_cards': 0,
                    'changed_users': 0,
                    'elapsed_ms': 0.0,
                    'error': '',
                    'stats': None,
                }
            return dict(st)

    def start_refresh_async(self, source: DataSource, *, full=False):
        """在后台线程异步增量/全量刷新索引，绝不阻塞 OlivOS 主事件循环或定时任务分发。"""
        sid = source.source_id
        with self._refresh_guard:
            cur = self._refresh_states.get(sid)
            if cur is not None and cur.get('running'):
                return dict(cur)
            state = {
                'running': True,
                'source_id': sid,
                'full': bool(full),
                'phase': 'scanning_dirs',
                'processed': 0,
                'total': 0,
                'changed_cards': 0,
                'changed_users': 0,
                'elapsed_ms': 0.0,
                'error': '',
                'stats': None,
            }
            self._refresh_states[sid] = state

        started = time.monotonic()

        def _update(**fields):
            with self._refresh_guard:
                st = self._refresh_states.get(sid)
                if st is not None:
                    st.update(fields)
                    st['elapsed_ms'] = round((time.monotonic() - started) * 1000, 1)

        def _worker():
            try:
                stats = self.refresh(source, full=full, progress_cb=_update)
                _update(running=False, phase='done', stats=stats, error='')
            except Exception as exc:
                _update(running=False, phase='error', error=str(exc))

        thread = threading.Thread(target=_worker, name=f'QQOfficialLookup-idx-{sid[:12]}', daemon=True)
        with self._refresh_guard:
            self._bg_threads = [t for t in self._bg_threads if t.is_alive()]
            self._bg_threads.append(thread)
        thread.start()
        return self.get_refresh_status(sid)

    def _source_lock(self, source_id):
        with self._locks_guard:
            lock = self._locks.get(source_id)
            if lock is None:
                lock = threading.RLock()
                self._locks[source_id] = lock
            return lock

    def index_path(self, source: DataSource):
        if source.source_id == 'live':
            return self.cache_dir / 'search_index.sqlite3'
        digest = hashlib.sha256(f'{source.source_id}|{source.oliva_dir}'.encode()).hexdigest()[:16]
        return self.cache_dir / f'ext_{digest}.sqlite3'

    def _open_index(self, source: DataSource, *, reset=False):
        path = self.index_path(source)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=15, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=OFF')
        conn.execute('PRAGMA temp_store=MEMORY')
        conn.execute('PRAGMA cache_size=-32000')
        conn.executescript(_INDEX_SCHEMA)
        row = conn.execute("SELECT value FROM meta WHERE key='version'").fetchone()
        if reset or row is None or row['value'] != _INDEX_VERSION:
            conn.executescript(
                'DELETE FROM scanned_files; DELETE FROM pc_users; DELETE FROM pc_cards; '
                'DELETE FROM pc_skills; DELETE FROM user_mappings;'
            )
            conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('version', ?)", (_INDEX_VERSION,))
            conn.commit()
        return conn

    def _open_index_ro(self, source: DataSource):
        """只读打开索引库（WAL 下与后台写入完全并发，绝不争抢刷新写锁）。"""
        path = self.index_path(source)
        if not path.is_file():
            return None
        conn = None
        try:
            conn = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            # 确认表结构已提交，避免首次建库瞬间 0 字节文件导致查询报 no such table。
            row = conn.execute("SELECT value FROM meta WHERE key = 'version'").fetchone()
            if row is None:
                conn.close()
                return None
            return conn
        except sqlite3.Error:
            if conn is not None:
                conn.close()
            return None

    def has_ready_index(self, source: DataSource):
        """检查索引文件是否已初始化并可读（非阻塞）。"""
        conn = self._open_index_ro(source)
        if conn is None:
            return False
        conn.close()
        return True

    def refresh(self, source: DataSource, *, full=False, progress_cb=None):
        """按文件 mtime/size 增量刷新索引，仅扫描磁盘 JSON 不触发 Core 懒加载，分批提交并主动让出 GIL。"""
        lock = self._source_lock(source.source_id)
        with lock:
            started = time.monotonic()
            oliva_dir = source.oliva_dir
            if not oliva_dir.is_dir():
                raise FileNotFoundError(f'OlivaDice 数据目录不存在：{oliva_dir}')
            conn = self._open_index(source, reset=full)
            try:
                if progress_cb:
                    progress_cb(phase='scanning_dirs', processed=0, total=0)
                existing = {
                    row['rel_path']: (row['kind'], row['mtime_ns'], row['size'])
                    for row in conn.execute('SELECT rel_path, kind, mtime_ns, size FROM scanned_files')
                }
                seen_paths = set()
                changed_pc_hashes = set()
                removed_pc_hashes = set()
                changed_user_files = []
                removed_user_files = []
                pc_scanned_by_hash = {}

                # 1. 扫描 unity/pcCard/{data,selection,template}（不扫描 hiy）。
                pc_root = oliva_dir / 'unity' / 'pcCard'
                scan_count = 0
                for kind in ('data', 'selection', 'template'):
                    folder = pc_root / kind
                    if not folder.is_dir():
                        continue
                    with os.scandir(folder) as entries:
                        for entry in entries:
                            if entry.name.endswith('.tmp'):
                                continue
                            try:
                                if not entry.is_file(follow_symlinks=False):
                                    continue
                                st = entry.stat(follow_symlinks=False)
                            except OSError:
                                continue
                            rel = f'pc/{kind}/{entry.name}'
                            seen_paths.add(rel)
                            prev = existing.get(rel)
                            if prev is None or prev[1] != st.st_mtime_ns or prev[2] != st.st_size:
                                changed_pc_hashes.add(entry.name)
                                pc_scanned_by_hash.setdefault(entry.name, []).append(
                                    (rel, f'pc_{kind}', st.st_mtime_ns, st.st_size)
                                )
                            scan_count += 1
                            if scan_count % 500 == 0:
                                if self._closed:
                                    return self._read_stats_from_conn(conn, source)
                                time.sleep(0)

                # 2. 扫描所有 <bot_hash>/user/*（包含已下线旧官 Bot 目录）。
                with os.scandir(oliva_dir) as top_entries:
                    for top in top_entries:
                        if not top.is_dir(follow_symlinks=False) or top.name in ('unity', 'backup', 'cache'):
                            continue
                        user_dir = Path(top.path) / 'user'
                        if not user_dir.is_dir():
                            continue
                        with os.scandir(user_dir) as u_entries:
                            for entry in u_entries:
                                if entry.name.endswith('.tmp'):
                                    continue
                                try:
                                    if not entry.is_file(follow_symlinks=False):
                                        continue
                                    st = entry.stat(follow_symlinks=False)
                                except OSError:
                                    continue
                                rel = f'user/{top.name}/{entry.name}'
                                seen_paths.add(rel)
                                prev = existing.get(rel)
                                if prev is None or prev[1] != st.st_mtime_ns or prev[2] != st.st_size:
                                    changed_user_files.append((rel, top.name, entry.path, st.st_mtime_ns, st.st_size))
                                scan_count += 1
                                if scan_count % 500 == 0:
                                    if self._closed:
                                        return self._read_stats_from_conn(conn, source)
                                    time.sleep(0)

                # 3. 清理已删除的文件记录。
                del_rels = []
                for rel, (kind, _, _) in existing.items():
                    if rel in seen_paths:
                        continue
                    del_rels.append((rel,))
                    if kind == 'pc_data':
                        removed_pc_hashes.add(rel.rsplit('/', 1)[-1])
                    elif kind in ('pc_selection', 'pc_template'):
                        pc_hash = rel.rsplit('/', 1)[-1]
                        if (pc_root / 'data' / pc_hash).is_file():
                            changed_pc_hashes.add(pc_hash)
                    elif kind == 'user':
                        removed_user_files.append(rel)
                if del_rels:
                    conn.executemany('DELETE FROM scanned_files WHERE rel_path = ?', del_rels)

                # 4. 重建变化或被删的人物卡条目（随卡片批次同步写 scanned_files，防中途中断漏索引）。
                to_delete_hashes = [(ph,) for ph in (removed_pc_hashes - changed_pc_hashes)]
                if to_delete_hashes:
                    conn.executemany('DELETE FROM pc_users WHERE pc_hash = ?', to_delete_hashes)
                    conn.executemany('DELETE FROM pc_cards WHERE pc_hash = ?', to_delete_hashes)
                    conn.executemany('DELETE FROM pc_skills WHERE pc_hash = ?', to_delete_hashes)

                pc_list = list(changed_pc_hashes)
                total_pc = len(pc_list)
                if progress_cb:
                    progress_cb(
                        phase='indexing_cards',
                        processed=0,
                        total=total_pc,
                        changed_cards=total_pc,
                        changed_users=len(changed_user_files),
                    )
                pc_scan_batch = []
                for idx, pc_hash in enumerate(pc_list, 1):
                    if self._closed:
                        if pc_scan_batch:
                            conn.executemany(
                                'INSERT OR REPLACE INTO scanned_files (rel_path, kind, mtime_ns, size) '
                                'VALUES (?, ?, ?, ?)',
                                pc_scan_batch,
                            )
                            pc_scan_batch.clear()
                        conn.commit()
                        return self._read_stats_from_conn(conn, source, force_compute=True)
                    self._reindex_pc_hash(conn, pc_root, pc_hash)
                    pc_scan_batch.extend(pc_scanned_by_hash.get(pc_hash, ()))
                    if idx % 200 == 0:
                        if pc_scan_batch:
                            conn.executemany(
                                'INSERT OR REPLACE INTO scanned_files (rel_path, kind, mtime_ns, size) '
                                'VALUES (?, ?, ?, ?)',
                                pc_scan_batch,
                            )
                            pc_scan_batch.clear()
                        if progress_cb:
                            progress_cb(processed=idx, total=total_pc)
                        time.sleep(0)
                    if idx % 1000 == 0:
                        conn.commit()
                if pc_scan_batch:
                    conn.executemany(
                        'INSERT OR REPLACE INTO scanned_files (rel_path, kind, mtime_ns, size) VALUES (?, ?, ?, ?)',
                        pc_scan_batch,
                    )
                    pc_scan_batch.clear()

                # 5. 重建变化的用户映射文件（批量 executemany + 主动让出 GIL）。
                if removed_user_files:
                    conn.execute('DELETE FROM user_mappings')
                    conn.execute("DELETE FROM scanned_files WHERE kind = 'user'")
                    changed_user_files = []
                    rescan_count = 0
                    with os.scandir(oliva_dir) as top_entries:
                        for top in top_entries:
                            if not top.is_dir(follow_symlinks=False) or top.name in ('unity', 'backup', 'cache'):
                                continue
                            user_dir = Path(top.path) / 'user'
                            if not user_dir.is_dir():
                                continue
                            with os.scandir(user_dir) as u_entries:
                                for entry in u_entries:
                                    if entry.name.endswith('.tmp'):
                                        continue
                                    try:
                                        if not entry.is_file(follow_symlinks=False):
                                            continue
                                        st = entry.stat(follow_symlinks=False)
                                    except OSError:
                                        continue
                                    rel = f'user/{top.name}/{entry.name}'
                                    changed_user_files.append((rel, top.name, entry.path, st.st_mtime_ns, st.st_size))
                                    rescan_count += 1
                                    if rescan_count % 500 == 0:
                                        if self._closed:
                                            conn.commit()
                                            return self._read_stats_from_conn(conn, source, force_compute=True)
                                        time.sleep(0)

                total_u = len(changed_user_files)
                if progress_cb:
                    progress_cb(
                        phase='indexing_users',
                        processed=0,
                        total=total_u,
                        changed_cards=total_pc,
                        changed_users=total_u,
                    )
                user_scan_batch = []
                user_map_batch = []
                for idx, (rel, folder_bot, path, mtime_ns, size) in enumerate(changed_user_files, 1):
                    if self._closed:
                        if user_scan_batch:
                            self._flush_user_batches(conn, user_scan_batch, user_map_batch)
                            user_scan_batch.clear()
                            user_map_batch.clear()
                        conn.commit()
                        return self._read_stats_from_conn(conn, source, force_compute=True)
                    user_scan_batch.append((rel, 'user', mtime_ns, size))
                    user_map_batch.extend(self._extract_user_rows(folder_bot, path))
                    if len(user_scan_batch) >= 500 or idx == total_u:
                        self._flush_user_batches(conn, user_scan_batch, user_map_batch)
                        user_scan_batch.clear()
                        user_map_batch.clear()
                    if idx % 200 == 0:
                        if progress_cb:
                            progress_cb(processed=idx, total=total_u)
                        time.sleep(0)
                    if idx % 2000 == 0:
                        conn.commit()

                if progress_cb:
                    progress_cb(phase='committing', processed=total_u, total=total_u)
                now_ts = int(time.time())
                conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_refresh_at', ?)", (str(now_ts),))
                conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('oliva_dir', ?)", (str(oliva_dir),))
                stats = self._read_stats_from_conn(conn, source, force_compute=True)
                cached_counts = {
                    'pc_user_count': stats['pc_user_count'],
                    'card_count': stats['card_count'],
                    'mapped_pc_count': stats['mapped_pc_count'],
                    'user_mapping_count': stats['user_mapping_count'],
                    'qqguild_mapping_count': stats['qqguild_mapping_count'],
                    'last_refresh_at': now_ts,
                }
                conn.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('stats_json', ?)",
                    (json.dumps(cached_counts, separators=(',', ':')),),
                )
                conn.commit()

                idx_file = self.index_path(source)
                stats['index_size_bytes'] = os.path.getsize(idx_file) if idx_file.is_file() else 0
                stats['elapsed_ms'] = round((time.monotonic() - started) * 1000, 1)
                stats['changed_cards'] = total_pc
                stats['changed_users'] = total_u
                return stats
            finally:
                conn.close()
                self._invalidate_query_caches(source.source_id)

    def _reindex_pc_hash(self, conn, pc_root, pc_hash):
        conn.execute('DELETE FROM pc_users WHERE pc_hash = ?', (pc_hash,))
        conn.execute('DELETE FROM pc_cards WHERE pc_hash = ?', (pc_hash,))
        conn.execute('DELETE FROM pc_skills WHERE pc_hash = ?', (pc_hash,))

        data_path = pc_root / 'data' / pc_hash
        data_obj = _safe_json_load(data_path)
        if not isinstance(data_obj, dict):
            return
        sel_obj = _safe_json_load(pc_root / 'selection' / pc_hash) or {}
        tpl_obj = _safe_json_load(pc_root / 'template' / pc_hash) or {}

        selection = sel_obj.get('selection') if isinstance(sel_obj.get('selection'), str) else ''
        lock_list = sel_obj.get('lockList') if isinstance(sel_obj.get('lockList'), dict) else {}
        stamp = _file_stamp(data_path)
        updated_at = int(stamp[0] // 1_000_000_000) if stamp else 0

        card_rows = []
        skill_rows = []
        for card_name, skills in data_obj.items():
            if not isinstance(card_name, str) or not isinstance(skills, dict):
                continue
            ti = tpl_obj.get(card_name)
            if not isinstance(ti, dict):
                ti = {}
            tpl_name = str(ti.get('template') or '')
            check_rules = str(ti.get('checkRules') or '')
            note_text = _flatten_dict_text(ti.get('noteRecord'))
            mapping_text = _flatten_dict_text(ti.get('mappingRecord'))
            card_rows.append((
                pc_hash,
                card_name,
                card_name.lower(),
                tpl_name,
                tpl_name.lower(),
                check_rules,
                note_text,
                mapping_text,
                len(skills),
                json.dumps(skills, ensure_ascii=False, separators=(',', ':')),
            ))
            for s_name, s_val in skills.items():
                if not isinstance(s_name, str) or not s_name:
                    continue
                skill_rows.append((
                    pc_hash,
                    card_name,
                    s_name,
                    s_name.upper(),
                    _numeric_value(s_val),
                    str(s_val),
                ))

        conn.execute(
            'INSERT OR REPLACE INTO pc_users (pc_hash, selection, card_count, lock_json, updated_at) '
            'VALUES (?, ?, ?, ?, ?)',
            (pc_hash, selection, len(card_rows), json.dumps(lock_list, ensure_ascii=False), updated_at),
        )
        if card_rows:
            conn.executemany(
                """
                INSERT OR REPLACE INTO pc_cards (
                    pc_hash, card_name, card_name_lower, template, template_lower,
                    check_rules, note_text, mapping_text, skill_count, skills_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                card_rows,
            )
        if skill_rows:
            conn.executemany(
                """
                INSERT INTO pc_skills (pc_hash, card_name, skill_name, skill_upper, value_num, value_text)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                skill_rows,
            )

    def _extract_user_rows(self, folder_bot, path):
        record = _safe_json_load(path)
        if not isinstance(record, dict):
            return []
        rows = []
        for entry_bot, entry in record.items():
            if not isinstance(entry, dict) or entry.get('userType') != 'user':
                continue
            user_id = entry.get('userId')
            platform = entry.get('platform')
            if user_id is None or str(user_id).strip() == '' or not platform:
                continue
            uid_str = str(user_id).strip()
            plat_str = str(platform).strip()
            pc_hash = compute_pc_hash(uid_str, plat_str)
            note = entry.get('configNote') if isinstance(entry.get('configNote'), dict) else {}
            uname = str(note.get('userName') or '').strip()
            if uname in ('用户', 'Nobody'):
                uname = ''
            last_hit = entry.get('lastHit')
            last_hit_int = int(last_hit) if isinstance(last_hit, (int, float)) else 0
            bh = str(entry_bot or folder_bot)
            rows.append((pc_hash, plat_str, uid_str, bh, uname, uname.lower(), last_hit_int))
        return rows

    def _flush_user_batches(self, conn, scan_batch, map_batch):
        if scan_batch:
            conn.executemany(
                'INSERT OR REPLACE INTO scanned_files (rel_path, kind, mtime_ns, size) VALUES (?, ?, ?, ?)',
                scan_batch,
            )
        if map_batch:
            conn.executemany(
                """
                INSERT INTO user_mappings (
                    pc_hash, platform, user_id, bot_hash, user_name, user_name_lower, last_hit
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pc_hash, platform, user_id, bot_hash) DO UPDATE SET
                    user_name = CASE
                        WHEN excluded.user_name != '' THEN excluded.user_name
                        ELSE user_mappings.user_name
                    END,
                    user_name_lower = CASE
                        WHEN excluded.user_name_lower != '' THEN excluded.user_name_lower
                        ELSE user_mappings.user_name_lower
                    END,
                    last_hit = MAX(user_mappings.last_hit, excluded.last_hit)
                """,
                map_batch,
            )

    def _read_stats_from_conn(self, conn, source: DataSource, *, force_compute: bool = False):
        path = self.index_path(source)
        size_bytes = os.path.getsize(path) if path.is_file() else 0
        if not force_compute:
            row_stats = conn.execute("SELECT value FROM meta WHERE key = 'stats_json'").fetchone()
            if row_stats is not None:
                try:
                    cached = json.loads(row_stats['value'])
                    if isinstance(cached, dict) and 'pc_user_count' in cached:
                        pc_user_count = int(cached.get('pc_user_count', 0))
                        mapped_pc_count = int(cached.get('mapped_pc_count', 0))
                        return {
                            'source_id': source.source_id,
                            'source_name': source.name,
                            'is_live': source.is_live,
                            'oliva_dir': str(source.oliva_dir),
                            'qq_sqlite_exists': bool(source.qq_sqlite_path and source.qq_sqlite_path.is_file()),
                            'index_path': str(path),
                            'index_size_bytes': size_bytes,
                            'pc_user_count': pc_user_count,
                            'card_count': int(cached.get('card_count', 0)),
                            'mapped_pc_count': mapped_pc_count,
                            'unmapped_pc_count': max(0, pc_user_count - mapped_pc_count),
                            'user_mapping_count': int(cached.get('user_mapping_count', 0)),
                            'qqguild_mapping_count': int(cached.get('qqguild_mapping_count', 0)),
                            'last_refresh_at': int(cached.get('last_refresh_at', 0)),
                        }
                except (ValueError, TypeError):
                    pass

        pc_user_count = conn.execute('SELECT COUNT(*) FROM pc_users').fetchone()[0]
        card_count = conn.execute('SELECT COUNT(*) FROM pc_cards').fetchone()[0]
        mapped_pc_count = conn.execute(
            'SELECT COUNT(DISTINCT pc_users.pc_hash) FROM pc_users '
            'INNER JOIN user_mappings ON pc_users.pc_hash = user_mappings.pc_hash'
        ).fetchone()[0]
        user_mapping_count = conn.execute(
            'SELECT COUNT(DISTINCT user_id || "|" || platform) FROM user_mappings'
        ).fetchone()[0]
        qqguild_mapping_count = conn.execute(
            "SELECT COUNT(DISTINCT user_id) FROM user_mappings WHERE platform = 'qqGuild'"
        ).fetchone()[0]
        row = conn.execute("SELECT value FROM meta WHERE key = 'last_refresh_at'").fetchone()
        last_refresh = int(row['value']) if row and row['value'].isdigit() else 0
        return {
            'source_id': source.source_id,
            'source_name': source.name,
            'is_live': source.is_live,
            'oliva_dir': str(source.oliva_dir),
            'qq_sqlite_exists': bool(source.qq_sqlite_path and source.qq_sqlite_path.is_file()),
            'index_path': str(path),
            'index_size_bytes': size_bytes,
            'pc_user_count': pc_user_count,
            'card_count': card_count,
            'mapped_pc_count': mapped_pc_count,
            'unmapped_pc_count': max(0, pc_user_count - mapped_pc_count),
            'user_mapping_count': user_mapping_count,
            'qqguild_mapping_count': qqguild_mapping_count,
            'last_refresh_at': last_refresh,
        }

    def get_stats(self, source: DataSource, *, ensure_built=True):
        path = self.index_path(source)
        empty = {
            'source_id': source.source_id,
            'source_name': source.name,
            'is_live': source.is_live,
            'oliva_dir': str(source.oliva_dir),
            'qq_sqlite_exists': bool(source.qq_sqlite_path and source.qq_sqlite_path.is_file()),
            'index_path': str(path),
            'index_size_bytes': 0,
            'pc_user_count': 0,
            'card_count': 0,
            'mapped_pc_count': 0,
            'unmapped_pc_count': 0,
            'user_mapping_count': 0,
            'qqguild_mapping_count': 0,
            'last_refresh_at': 0,
        }
        stamp = self._index_file_stamp(path)
        if stamp is None:
            if ensure_built and source.oliva_dir.is_dir():
                return self.refresh(source)
            return empty
        with self._cache_guard:
            cached = self._stats_cache.get(source.source_id)
            if cached is not None and cached[0] == stamp:
                return dict(cached[1])
        # 不争抢后台 refresh 的写锁：只读打开 WAL 快照，后台全量刷新期间也能毫秒级返回统计。
        conn = self._open_index_ro(source)
        if conn is None:
            return empty
        with closing(conn):
            try:
                stats = self._read_stats_from_conn(conn, source)
                with self._cache_guard:
                    self._stats_cache[source.source_id] = (stamp, dict(stats))
                return stats
            except sqlite3.Error:
                return empty

    # ---------- 人物卡多维反查 ----------

    def search_cards(self, source: DataSource, params: dict):
        """按多维条件反查候选 pcHash 与对应明文 OpenID。"""
        if not self.index_path(source).is_file():
            self.refresh(source)
        platform = str(params.get('platform') if params.get('platform') is not None else 'qqGuild').strip()
        if platform.lower() == 'all':
            platform = ''
        raw_card_names = params.get('card_names') or ''
        if isinstance(raw_card_names, list):
            card_tokens = [str(x).strip() for x in raw_card_names if str(x).strip()]
        else:
            card_tokens = [x.strip() for x in _SPLIT_TOKEN_RE.split(str(raw_card_names).strip()) if x.strip()]
        card_tokens = card_tokens[:8]
        card_name_mode = 'any' if params.get('card_name_mode') == 'any' else 'all'
        card_name_exact = bool(params.get('card_name_exact', False))
        template_q = str(params.get('template') or '').strip().lower()
        note_q = str(params.get('note_query') or '').strip().lower()
        group_q = str(params.get('group_query') or '').strip()
        nick_q = str(params.get('nickname_query') or '').strip()
        id_q = str(params.get('id_query') or '').strip()
        only_mapped = bool(params.get('only_mapped', False))
        skill_filters = self._normalize_skill_filters(params.get('skills'))
        page = max(1, int(params.get('page') or 1))
        page_size = min(50, max(5, int(params.get('page_size') or 20)))

        idx_path = self.index_path(source)
        stamp = self._index_file_stamp(idx_path)
        can_cache_query = stamp is not None and not (source.is_live and (id_q or nick_q))
        cache_key = (
            (
                source.source_id,
                stamp,
                platform.lower(),
                tuple(card_tokens),
                card_name_mode,
                card_name_exact,
                template_q,
                note_q,
                group_q,
                nick_q,
                id_q,
                only_mapped,
                tuple((c['name'], c['op'], c['value_num'], c['value_text']) for c in skill_filters),
            )
            if can_cache_query
            else None
        )

        cached_hit = None
        if cache_key is not None:
            with self._cache_guard:
                cached_hit = self._search_cache.get(cache_key)
                if cached_hit is not None:
                    self._search_cache.move_to_end(cache_key)

        conn = self._open_index_ro(source)
        if conn is None:
            return {'total': 0, 'page': page, 'page_size': page_size, 'items': []}
        with closing(conn):
            if cached_hit is not None:
                ordered, evidence_map, score_map = cached_hit
                total = len(ordered)
                if not total:
                    return {'total': 0, 'page': page, 'page_size': page_size, 'items': []}
                start = (page - 1) * page_size
                page_hashes = ordered[start:start + page_size]
                if not page_hashes:
                    return {'total': total, 'page': page, 'page_size': page_size, 'items': []}
                user_meta = self._fetch_pc_users(conn, page_hashes, include_lock=False)
                mappings = self._fetch_mappings(conn, page_hashes)
                items = self._hydrate_summaries(
                    conn,
                    source,
                    page_hashes,
                    user_meta,
                    mappings,
                    evidence_map,
                    score_map,
                )
                return {
                    'total': total,
                    'page': page,
                    'page_size': page_size,
                    'items': items,
                }

            candidate_sets = []
            evidence_map = {}  # pc_hash -> list[str]
            score_map = {}  # pc_hash -> float

            def _add_evidence(pc_hash, text, weight=1.0):
                ev = evidence_map.setdefault(pc_hash, [])
                if text not in ev and len(ev) < 10:
                    ev.append(text)
                score_map[pc_hash] = score_map.get(pc_hash, 0.0) + weight

            # 1. ID 直查（支持 openid / pcHash / union_openid）
            if id_q:
                id_hits = set()
                low = id_q.lower()
                for row in conn.execute(
                    'SELECT pc_hash FROM pc_users WHERE LOWER(pc_hash) = ? OR LOWER(pc_hash) LIKE ?',
                    (low, f'{low}%'),
                ):
                    id_hits.add(row['pc_hash'])
                    _add_evidence(row['pc_hash'], f'pcHash 命中: {row["pc_hash"][:10]}', 10.0)
                for row in conn.execute(
                    'SELECT DISTINCT pc_hash, user_id, platform FROM user_mappings '
                    'WHERE LOWER(user_id) = ? OR LOWER(user_id) LIKE ?',
                    (low, f'%{low}%'),
                ):
                    id_hits.add(row['pc_hash'])
                    exact_bonus = 12.0 if row['user_id'].lower() == low else 6.0
                    _add_evidence(row['pc_hash'], f'ID 命中: {row["user_id"]}', exact_bonus)
                # 同时兼容直接把 union_openid 输进 ID 栏（批量检查存在性，避免逐条 N+1 查询）。
                union_hits = self._collect_union_records(source, union_openid=id_q)
                if union_hits:
                    cand_pairs = [(compute_pc_hash(rec['openid'], 'qqGuild'), rec['openid']) for rec in union_hits]
                    existing_phs = self._existing_pc_hashes(conn, [p[0] for p in cand_pairs])
                    for ph, oid in cand_pairs:
                        if ph in existing_phs:
                            id_hits.add(ph)
                            _add_evidence(ph, f'union_openid 关联: {oid}', 11.0)
                candidate_sets.append(id_hits)

            # 2. 卡名条件（支持多卡 AND / OR）
            if card_tokens:
                token_sets = []
                for tok in card_tokens:
                    tok_l = tok.lower()
                    hits = set()
                    if card_name_exact:
                        cur = conn.execute(
                            'SELECT pc_hash, card_name FROM pc_cards WHERE card_name_lower = ?',
                            (tok_l,),
                        )
                    else:
                        cur = conn.execute(
                            'SELECT pc_hash, card_name FROM pc_cards WHERE card_name_lower LIKE ?',
                            (f'%{tok_l}%',),
                        )
                    for row in cur.fetchall():
                        hits.add(row['pc_hash'])
                        bonus = 6.0 if row['card_name'].lower() == tok_l else 3.5
                        _add_evidence(row['pc_hash'], f'卡名: {row["card_name"]}', bonus)
                    token_sets.append(hits)
                if card_name_mode == 'all':
                    combined = set.intersection(*token_sets) if token_sets else set()
                else:
                    combined = set.union(*token_sets) if token_sets else set()
                candidate_sets.append(combined)

            # 3. 模板筛选
            if template_q:
                hits = set()
                for row in conn.execute(
                    'SELECT pc_hash, card_name, template FROM pc_cards WHERE template_lower LIKE ?',
                    (f'%{template_q}%',),
                ):
                    hits.add(row['pc_hash'])
                    _add_evidence(row['pc_hash'], f'模板: {row["template"]}', 2.0)
                candidate_sets.append(hits)

            # 4. 备注 / 映射筛选
            if note_q:
                hits = set()
                for row in conn.execute(
                    'SELECT pc_hash, card_name FROM pc_cards '
                    'WHERE LOWER(note_text) LIKE ? OR LOWER(mapping_text) LIKE ?',
                    (f'%{note_q}%', f'%{note_q}%'),
                ):
                    hits.add(row['pc_hash'])
                    _add_evidence(row['pc_hash'], f'备注/映射命中: {row["card_name"]}', 3.0)
                candidate_sets.append(hits)

            # 5. 多条技能/属性条件（同一用户满足所有条件，同卡全命中额外加分）
            if skill_filters:
                per_card_hits = None
                for cond in skill_filters:
                    hits_by_hash, hits_by_card = self._eval_skill_filter(conn, cond)
                    for pc_hash, desc in hits_by_hash.items():
                        _add_evidence(pc_hash, desc, 4.0)
                    candidate_sets.append(set(hits_by_hash.keys()))
                    per_card_hits = hits_by_card if per_card_hits is None else (per_card_hits & hits_by_card)
                if per_card_hits:
                    for pc_hash, card_name in per_card_hits:
                        _add_evidence(pc_hash, f'单卡同时命中全部技能条件: {card_name}', 5.0)

            # 6. 锁卡群号 / 群名筛选（仅匹配锁卡字典的群号键，不误命中卡名值）
            if group_q:
                hits = set()
                matched_groups = _query_qq_store_groups(source.qq_sqlite_path, keyword=group_q)
                group_keys = {group_q.lower()} | {gid.lower() for gid in matched_groups}
                for row in conn.execute("SELECT pc_hash, lock_json FROM pc_users WHERE lock_json != '{}'"):
                    try:
                        lock_dict = json.loads(row['lock_json'])
                    except ValueError:
                        continue
                    if not isinstance(lock_dict, dict):
                        continue
                    locked_gids = [str(gid).lower() for gid in lock_dict]
                    if any(k in gid for gid in locked_gids for k in group_keys):
                        hits.add(row['pc_hash'])
                        _add_evidence(row['pc_hash'], f'锁卡群命中: {group_q}', 4.5)
                candidate_sets.append(hits)

            # 7. 昵称 / 群名片筛选
            if nick_q:
                hits = set()
                nick_l = nick_q.lower()
                for row in conn.execute(
                    'SELECT DISTINCT pc_hash, user_name FROM user_mappings WHERE user_name_lower LIKE ?',
                    (f'%{nick_l}%',),
                ):
                    hits.add(row['pc_hash'])
                    _add_evidence(row['pc_hash'], f'历史昵称: {row["user_name"]}', 3.5)
                qq_members = _query_qq_store_members(source.qq_sqlite_path, nickname=nick_q)
                ext_cands = []
                for m in qq_members:
                    ph = compute_pc_hash(m['openid'], 'qqGuild')
                    label = m['member_nickname'] or m['nickname']
                    ext_cands.append((ph, f'群成员昵称/名片: {label}'))
                if source.is_live and self.union_db is not None:
                    for u in self.union_db.search_by_nickname(nick_q):
                        ph = compute_pc_hash(u['openid'], 'qqGuild')
                        ext_cands.append((ph, f'留档昵称: {u["nickname"]}'))
                if ext_cands:
                    existing_phs = self._existing_pc_hashes(conn, [p[0] for p in ext_cands])
                    for ph, ev_text in ext_cands:
                        if ph in existing_phs:
                            hits.add(ph)
                            _add_evidence(ph, ev_text, 3.5)
                candidate_sets.append(hits)

            # 合并所有条件交集；未填任何检索词时列出当前源全部人物卡用户。
            if candidate_sets:
                final_hashes = set.intersection(*candidate_sets)
            else:
                final_hashes = {row['pc_hash'] for row in conn.execute('SELECT pc_hash FROM pc_users')}

            # 平台筛选、仅已映射筛选与排序共用同一批 mappings（避免重复拉全表两次）
            mappings = {}
            if final_hashes:
                hash_list = list(final_hashes)
                mappings = self._fetch_mappings(conn, hash_list)
                if platform or only_mapped:
                    plat_lower = platform.lower()
                    filtered = set()
                    for ph in hash_list:
                        maps = mappings.get(ph, [])
                        if only_mapped and not maps:
                            continue
                        if plat_lower:
                            if maps:
                                if not any(m['platform'].lower() == plat_lower for m in maps):
                                    continue
                            elif only_mapped:
                                continue
                            # 孤立未映射卡在 only_mapped=False 时仍保留以便兜底找卡，但降低排序权重。
                        filtered.add(ph)
                    final_hashes = filtered

            if not final_hashes:
                if cache_key is not None:
                    with self._cache_guard:
                        self._search_cache[cache_key] = ([], {}, {})
                        while len(self._search_cache) > 16:
                            self._search_cache.popitem(last=False)
                return {'total': 0, 'page': page, 'page_size': page_size, 'items': []}

            # 批量取元信息与排序（不读取无用的 lock_json）
            hash_list = list(final_hashes)
            user_meta = self._fetch_pc_users(conn, hash_list, include_lock=False)
            plat_lower = platform.lower()

            def _sort_key(ph):
                maps = mappings.get(ph, [])
                matched_plat = not plat_lower or any(m['platform'].lower() == plat_lower for m in maps)
                has_plat = 1 if matched_plat else 0
                has_openid = 1 if maps else 0
                last_hit = maps[0]['last_hit'] if maps else 0
                return (
                    round(score_map.get(ph, 0.0), 3),
                    has_plat,
                    has_openid,
                    last_hit,
                    user_meta.get(ph, {}).get('updated_at', 0),
                )

            ordered = sorted(hash_list, key=_sort_key, reverse=True)
            if cache_key is not None:
                with self._cache_guard:
                    self._search_cache[cache_key] = (ordered, evidence_map, score_map)
                    while len(self._search_cache) > 16:
                        self._search_cache.popitem(last=False)

            total = len(ordered)
            start = (page - 1) * page_size
            page_hashes = ordered[start:start + page_size]

            items = self._hydrate_summaries(
                conn,
                source,
                page_hashes,
                user_meta,
                mappings,
                evidence_map,
                score_map,
            )
            return {
                'total': total,
                'page': page,
                'page_size': page_size,
                'items': items,
            }

    def _normalize_skill_filters(self, raw_skills):
        if not isinstance(raw_skills, list):
            return []
        result = []
        allowed_ops = {'=', '!=', '>=', '<=', '>', '<', 'exists'}
        for item in raw_skills[:12]:
            if not isinstance(item, dict):
                continue
            name = str(item.get('name') or '').strip()
            op = str(item.get('op') or '=').strip().lower()
            if not name or op not in allowed_ops:
                continue
            val = item.get('value')
            num = _numeric_value(val) if op != 'exists' and val is not None and str(val).strip() != '' else None
            if op != 'exists' and num is None and op not in ('=', '!='):
                continue
            result.append({
                'name': name,
                'op': op,
                'value_num': num,
                'value_text': '' if val is None else str(val).strip(),
            })
        return result

    def _eval_skill_filter(self, conn, cond):
        names = sorted(_resolve_synonym_group(cond['name']))
        ph = ','.join('?' for _ in names)
        op = cond['op']
        params = list(names)
        if op == 'exists':
            sql = f'SELECT pc_hash, card_name, skill_name, value_text FROM pc_skills WHERE skill_upper IN ({ph})'
        elif cond['value_num'] is not None:
            sql_op = '=' if op == '=' else op
            sql = (
                f'SELECT pc_hash, card_name, skill_name, value_text FROM pc_skills '
                f'WHERE skill_upper IN ({ph}) AND value_num IS NOT NULL AND value_num {sql_op} ?'
            )
            params.append(cond['value_num'])
        else:
            sql_op = '=' if op == '=' else '!='
            sql = (
                f'SELECT pc_hash, card_name, skill_name, value_text FROM pc_skills '
                f'WHERE skill_upper IN ({ph}) AND value_text {sql_op} ?'
            )
            params.append(cond['value_text'])
        hits_by_hash = {}
        hits_by_card = set()
        for row in conn.execute(sql, params):
            hits_by_hash.setdefault(
                row['pc_hash'],
                f'技能: {row["skill_name"]}={row["value_text"]} ({row["card_name"]})',
            )
            hits_by_card.add((row['pc_hash'], row['card_name']))
        return hits_by_hash, hits_by_card

    def _existing_pc_hashes(self, conn, hashes):
        """批量判断一组 pc_hash 是否存在于 pc_users，替代逐条 SELECT 1。"""
        uniq = list(dict.fromkeys(h for h in hashes if h))
        found = set()
        for idx in range(0, len(uniq), 400):
            chunk = uniq[idx:idx + 400]
            ph = ','.join('?' for _ in chunk)
            for row in conn.execute(f'SELECT pc_hash FROM pc_users WHERE pc_hash IN ({ph})', chunk):
                found.add(row['pc_hash'])
        return found

    def _fetch_pc_users(self, conn, hashes, *, include_lock=True):
        cols = 'pc_hash, selection, card_count, lock_json, updated_at' if include_lock else (
            'pc_hash, selection, card_count, updated_at'
        )
        out = {}
        if len(hashes) > 800:
            wanted = set(hashes)
            for row in conn.execute(f'SELECT {cols} FROM pc_users'):
                ph = row['pc_hash']
                if ph in wanted:
                    out[ph] = dict(row)
            return out
        for idx in range(0, len(hashes), 400):
            chunk = hashes[idx:idx + 400]
            ph = ','.join('?' for _ in chunk)
            for row in conn.execute(f'SELECT {cols} FROM pc_users WHERE pc_hash IN ({ph})', chunk):
                out[row['pc_hash']] = dict(row)
        return out

    def _fetch_mappings(self, conn, hashes):
        out = {}
        if len(hashes) > 800:
            wanted = set(hashes)
            for row in conn.execute(
                'SELECT pc_hash, platform, user_id, bot_hash, user_name, last_hit FROM user_mappings'
            ):
                ph = row['pc_hash']
                if ph in wanted:
                    out.setdefault(ph, []).append(dict(row))
            for lst in out.values():
                if len(lst) > 1:
                    lst.sort(key=lambda m: m['last_hit'], reverse=True)
            return out
        for idx in range(0, len(hashes), 400):
            chunk = hashes[idx:idx + 400]
            ph = ','.join('?' for _ in chunk)
            for row in conn.execute(
                f'SELECT pc_hash, platform, user_id, bot_hash, user_name, last_hit '
                f'FROM user_mappings WHERE pc_hash IN ({ph}) ORDER BY last_hit DESC',
                chunk,
            ):
                out.setdefault(row['pc_hash'], []).append(dict(row))
        return out

    def _fetch_card_briefs(self, conn, hashes):
        out = {}
        for idx in range(0, len(hashes), 400):
            chunk = hashes[idx:idx + 400]
            ph = ','.join('?' for _ in chunk)
            for row in conn.execute(
                f'SELECT pc_hash, card_name, template, skill_count FROM pc_cards WHERE pc_hash IN ({ph})',
                chunk,
            ):
                out.setdefault(row['pc_hash'], []).append({
                    'name': row['card_name'],
                    'template': row['template'],
                    'skill_count': row['skill_count'],
                })
        return out

    def _collect_union_records(self, source: DataSource, *, union_openid=None, openids=None):
        """汇总留档库 + qqguildv2.sqlite3 + 运行期内存中的 union_openid 关联记录。"""
        merged = {}

        def _merge(row):
            bh = str(row.get('bot_hash') or '')
            oid = str(row.get('openid') or '')
            uid = str(row.get('union_openid') or '').strip()
            if not oid or not uid:
                return
            key = (bh, oid, uid)
            prev = merged.get(key)
            groups = set(prev.get('groups', ())) if prev else set()
            gid = str(row.get('group_openid') or '').strip()
            if gid:
                groups.add(gid)
            nick = str(row.get('nickname') or '') or (prev['nickname'] if prev else '')
            card = str(row.get('member_nickname') or '') or (prev['member_nickname'] if prev else '')
            sources = set(prev.get('sources', ())) if prev else set()
            if row.get('source'):
                sources.add(str(row['source']))
            merged[key] = {
                'bot_hash': bh,
                'openid': oid,
                'union_openid': uid,
                'nickname': nick,
                'member_nickname': card,
                'groups': sorted(groups),
                'last_seen': max(int(row.get('last_seen') or 0), prev['last_seen'] if prev else 0),
                'sources': sorted(sources),
            }

        openid_set = set(openids) if openids else None
        if source.is_live and self.union_db is not None:
            if union_openid:
                for row in self.union_db.query_by_union(union_openid):
                    _merge(row)
            elif openids:
                for row in self.union_db.query_by_openids(openids):
                    _merge(row)
            for row in read_runtime_sdk_users():
                if union_openid and row['union_openid'] == union_openid:
                    _merge(row)
                elif openid_set and row['openid'] in openid_set:
                    _merge(row)
        elif source.union_db_path is not None:
            if union_openid:
                ext_rows, _ = union_store.read_external_union_db(source.union_db_path, union_openid=union_openid)
                for row in ext_rows:
                    _merge(row)
            elif openids:
                ext_rows, _ = union_store.read_external_union_db(source.union_db_path, openids=openids)
                for row in ext_rows:
                    _merge(row)

        if union_openid:
            for row in _query_qq_store_members(source.qq_sqlite_path, union_openids=[union_openid]):
                _merge(row)
        elif openids:
            for row in _query_qq_store_members(source.qq_sqlite_path, openids=openids):
                _merge(row)

        return sorted(merged.values(), key=lambda x: x['last_seen'], reverse=True)

    def _hydrate_summaries(self, conn, source, page_hashes, user_meta, mappings, evidence_map, score_map):
        card_briefs = self._fetch_card_briefs(conn, page_hashes)
        all_openids = []
        for ph in page_hashes:
            for m in mappings.get(ph, []):
                if m['user_id'] not in all_openids:
                    all_openids.append(m['user_id'])
        union_rows = self._collect_union_records(source, openids=all_openids) if all_openids else []
        union_by_oid = {}
        nick_by_oid = {}
        for rec in union_rows:
            union_by_oid.setdefault(rec['openid'], set()).add(rec['union_openid'])
            if rec['nickname']:
                nick_by_oid.setdefault(rec['openid'], set()).add(rec['nickname'])
            if rec['member_nickname']:
                nick_by_oid.setdefault(rec['openid'], set()).add(rec['member_nickname'])

        items = []
        for ph in page_hashes:
            meta = user_meta.get(ph, {})
            maps = mappings.get(ph, [])
            primary = maps[0] if maps else None
            openids = []
            bot_hashes = []
            nicknames = []
            platforms = []
            union_ids = set()
            last_hit = 0
            for m in maps:
                if m['user_id'] not in openids:
                    openids.append(m['user_id'])
                if m['bot_hash'] not in bot_hashes:
                    bot_hashes.append(m['bot_hash'])
                if m['platform'] not in platforms:
                    platforms.append(m['platform'])
                if m['user_name'] and m['user_name'] not in nicknames:
                    nicknames.append(m['user_name'])
                last_hit = max(last_hit, int(m['last_hit'] or 0))
                union_ids.update(union_by_oid.get(m['user_id'], ()))
                for extra_nick in nick_by_oid.get(m['user_id'], ()):
                    if extra_nick not in nicknames:
                        nicknames.append(extra_nick)
            cards = card_briefs.get(ph, [])
            items.append({
                'pc_hash': ph,
                'openid': primary['user_id'] if primary else '',
                'openids': openids,
                'platform': primary['platform'] if primary else '',
                'platforms': platforms,
                'bot_hashes': bot_hashes,
                'nicknames': nicknames[:6],
                'union_openids': sorted(union_ids),
                'selection': meta.get('selection') or '',
                'card_count': int(meta.get('card_count') or len(cards)),
                'cards': cards[:12],
                'last_hit': last_hit,
                'score': round(score_map.get(ph, 0.0), 2),
                'evidences': evidence_map.get(ph, []),
            })
        return items

    # ---------- 单用户详情（含完整属性，不含 hiy） ----------

    def get_detail(self, source: DataSource, pc_hash: str, bot_appid_map: dict | None = None):
        ph = str(pc_hash or '').strip()
        if not ph:
            raise ValueError('pc_hash 不能为空')
        if not self.index_path(source).is_file():
            self.refresh(source)
        conn = self._open_index_ro(source)
        if conn is None:
            return None
        with closing(conn):
            user_row = conn.execute(
                'SELECT pc_hash, selection, card_count, lock_json, updated_at FROM pc_users WHERE pc_hash = ?',
                (ph,),
            ).fetchone()
            mappings = self._fetch_mappings(conn, [ph]).get(ph, [])
            if user_row is None and not mappings:
                return None
            cards = []
            # 若当前实例该用户已在内存中热加载，合并最新未落盘的人物卡。
            hot = _read_live_hot_card(ph) if source.is_live else None
            if hot and isinstance(hot.get('data'), dict):
                sel_obj = hot.get('selection') if isinstance(hot.get('selection'), dict) else {}
                tpl_obj = hot.get('template') if isinstance(hot.get('template'), dict) else {}
                selection = str(sel_obj.get('selection') or (user_row['selection'] if user_row else ''))
                lock_dict = sel_obj.get('lockList') if isinstance(sel_obj.get('lockList'), dict) else {}
                for cname, skills in hot['data'].items():
                    if not isinstance(skills, dict):
                        continue
                    ti = tpl_obj.get(cname) if isinstance(tpl_obj.get(cname), dict) else {}
                    cards.append({
                        'name': cname,
                        'template': str(ti.get('template') or ''),
                        'check_rules': str(ti.get('checkRules') or ''),
                        'note_record': ti.get('noteRecord') if isinstance(ti.get('noteRecord'), dict) else {},
                        'mapping_record': (
                            ti.get('mappingRecord') if isinstance(ti.get('mappingRecord'), dict) else {}
                        ),
                        'skills': dict(skills),
                    })
            else:
                selection = user_row['selection'] if user_row else ''
                try:
                    lock_dict = json.loads(user_row['lock_json']) if user_row else {}
                except ValueError:
                    lock_dict = {}
                tpl_disk = _safe_json_load(source.oliva_dir / 'unity' / 'pcCard' / 'template' / ph) or {}
                for row in conn.execute(
                    'SELECT card_name, template, check_rules, skills_json FROM pc_cards WHERE pc_hash = ?',
                    (ph,),
                ):
                    try:
                        skills = json.loads(row['skills_json'])
                    except ValueError:
                        skills = {}
                    ti = tpl_disk.get(row['card_name']) if isinstance(tpl_disk.get(row['card_name']), dict) else {}
                    cards.append({
                        'name': row['card_name'],
                        'template': row['template'],
                        'check_rules': row['check_rules'],
                        'note_record': ti.get('noteRecord') if isinstance(ti.get('noteRecord'), dict) else {},
                        'mapping_record': (
                            ti.get('mappingRecord') if isinstance(ti.get('mappingRecord'), dict) else {}
                        ),
                        'skills': skills,
                    })

            openids = []
            for m in mappings:
                if m['user_id'] not in openids:
                    openids.append(m['user_id'])
            union_records = self._collect_union_records(source, openids=openids) if openids else []
            qq_members = _query_qq_store_members(source.qq_sqlite_path, openids=openids) if openids else []

            # 解析锁卡群名与成员出现过的群名。
            group_ids = set(lock_dict.keys())
            for rec in union_records:
                group_ids.update(rec.get('groups', ()))
            for m in qq_members:
                if m.get('group_openid'):
                    group_ids.add(m['group_openid'])
            group_info = _query_qq_store_groups(source.qq_sqlite_path, group_ids=group_ids) if group_ids else {}

            locks = []
            for hag_id, cname in lock_dict.items():
                ginfo = group_info.get(str(hag_id), {})
                locks.append({
                    'hag_id': str(hag_id),
                    'card_name': str(cname),
                    'group_name': ginfo.get('group_name', ''),
                    'union_group_openid': ginfo.get('union_group_openid', ''),
                })

            appid_map = bot_appid_map or {}
            accounts = []
            for m in mappings:
                bh = m['bot_hash']
                accounts.append({
                    'user_id': m['user_id'],
                    'platform': m['platform'],
                    'bot_hash': bh,
                    'appid': appid_map.get(bh, {}).get('appid', ''),
                    'bot_name': appid_map.get(bh, {}).get('nickname', ''),
                    'user_name': m['user_name'],
                    'last_hit': m['last_hit'],
                })

            union_links = []
            for rec in union_records:
                bh = rec['bot_hash']
                union_links.append({
                    'bot_hash': bh,
                    'appid': appid_map.get(bh, {}).get('appid', ''),
                    'openid': rec['openid'],
                    'union_openid': rec['union_openid'],
                    'nickname': rec['nickname'],
                    'member_nickname': rec['member_nickname'],
                    'groups': [
                        {'group_openid': gid, 'group_name': group_info.get(gid, {}).get('group_name', '')}
                        for gid in rec.get('groups', ())
                    ],
                    'last_seen': rec['last_seen'],
                    'sources': rec['sources'],
                })

            seen_groups = []
            seen_gids = set()
            for m in qq_members:
                gid = m.get('group_openid')
                if not gid or gid in seen_gids:
                    continue
                seen_gids.add(gid)
                seen_groups.append({
                    'group_openid': gid,
                    'group_name': group_info.get(gid, {}).get('group_name', ''),
                    'nickname': m.get('nickname', ''),
                    'member_nickname': m.get('member_nickname', ''),
                    'bot_hash': m.get('bot_hash', ''),
                })

            return {
                'pc_hash': ph,
                'source_id': source.source_id,
                'is_live': source.is_live,
                'selection': selection,
                'locks': locks,
                'accounts': accounts,
                'union_links': union_links,
                'seen_groups': seen_groups[:30],
                'cards': cards,
            }

    # ---------- union_openid 双向反查 ----------

    def lookup_union(self, source: DataSource, query: str, mode='auto', bot_appid_map: dict | None = None):
        """支持输入 union_openid 查全部关联 OpenID，或输入 OpenID 反向串联同一 union_openid 下的新旧账号。"""
        q = str(query or '').strip()
        if not q:
            raise ValueError('请输入 union_openid 或 openid')

        resolved_unions = []
        direct_records = []
        if mode in ('auto', 'union'):
            by_union = self._collect_union_records(source, union_openid=q)
            if by_union:
                resolved_unions.append(q)
                direct_records.extend(by_union)

        if mode in ('auto', 'openid') and not direct_records:
            by_oid = self._collect_union_records(source, openids=[q])
            for rec in by_oid:
                if rec['union_openid'] and rec['union_openid'] not in resolved_unions:
                    resolved_unions.append(rec['union_openid'])
            for uid in resolved_unions:
                direct_records.extend(self._collect_union_records(source, union_openid=uid))

        # 去重合并同一 (bot_hash, openid, union_openid)
        deduped = {}
        for rec in direct_records:
            key = (rec['bot_hash'], rec['openid'], rec['union_openid'])
            if key not in deduped or rec['last_seen'] > deduped[key]['last_seen']:
                deduped[key] = rec
        records = sorted(deduped.values(), key=lambda x: x['last_seen'], reverse=True)

        # 为每个关联 openid 挂载人物卡摘要、userConfig 活跃时间、群名与 appid。
        appid_map = bot_appid_map or {}
        group_ids = set()
        for rec in records:
            group_ids.update(rec.get('groups', ()))
        group_info = _query_qq_store_groups(source.qq_sqlite_path, group_ids=group_ids) if group_ids else {}

        index_building = False
        conn = self._open_index_ro(source)
        if conn is not None:
            with closing(conn):
                pc_hashes = [compute_pc_hash(rec['openid'], 'qqGuild') for rec in records]
                user_meta = self._fetch_pc_users(conn, pc_hashes) if pc_hashes else {}
                card_briefs = self._fetch_card_briefs(conn, pc_hashes) if pc_hashes else {}
                mappings = self._fetch_mappings(conn, pc_hashes) if pc_hashes else {}
        else:
            self.start_refresh_async(source, full=False)
            index_building = True
            user_meta = {}
            card_briefs = {}
            mappings = {}

        items = []
        for rec in records:
            ph = compute_pc_hash(rec['openid'], 'qqGuild')
            meta = user_meta.get(ph, {})
            cards = card_briefs.get(ph, [])
            maps = mappings.get(ph, [])
            bh = rec['bot_hash']
            items.append({
                'bot_hash': bh,
                'appid': appid_map.get(bh, {}).get('appid', ''),
                'bot_name': appid_map.get(bh, {}).get('nickname', ''),
                'openid': rec['openid'],
                'union_openid': rec['union_openid'],
                'pc_hash': ph,
                'has_cards': len(cards) > 0,
                'card_count': int(meta.get('card_count') or len(cards)),
                'selection': meta.get('selection') or '',
                'cards': cards[:12],
                'nickname': rec['nickname'] or (maps[0]['user_name'] if maps else ''),
                'member_nickname': rec['member_nickname'],
                'last_seen': rec['last_seen'],
                'last_hit': max((m['last_hit'] for m in maps), default=0),
                'groups': [
                    {'group_openid': gid, 'group_name': group_info.get(gid, {}).get('group_name', '')}
                    for gid in rec.get('groups', ())
                ],
                'sources': rec['sources'],
                'is_query_openid': rec['openid'] == q,
            })

        return {
            'query': q,
            'mode': mode,
            'resolved_union_openids': resolved_unions,
            'total': len(items),
            'items': items,
            'index_building': index_building,
        }
