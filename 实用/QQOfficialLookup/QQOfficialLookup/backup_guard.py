"""自动检测 OlivaDiceMaster 备份窗口与归档锁，避免 SQLite 在备份期间写锁冲突。"""

import datetime
import sys

# 预留的备份避让窗口：自动备份时间前 10 秒至后 90 秒暂停写盘；前 120 秒到前 10 秒提前刷盘。
PRE_FLUSH_WINDOW_SECONDS = 120
QUIET_BEFORE_SECONDS = 10
QUIET_AFTER_SECONDS = 90


def _default_archive_locked():
    master = sys.modules.get('OlivaDiceMaster')
    backup = getattr(master, 'backup', None)
    lock = getattr(backup, '_archiveLock', None)
    if lock is not None and hasattr(lock, 'locked'):
        try:
            return bool(lock.locked())
        except Exception:
            return False
    return False


def _default_backup_config():
    core = sys.modules.get('OlivaDiceCore')
    console = getattr(core, 'console', None)
    getter = getattr(console, 'getBackupConfigByKey', None)
    if not callable(getter):
        return None
    try:
        # OlivaDiceMaster 约定 isBackup == 1 表示关闭自动备份，0/None 表示开启。
        is_disabled = getter('isBackup') == 1
        backup_time = getter('backupTime')
    except Exception:
        return None
    should_today = True
    next_backup_time = None
    master = sys.modules.get('OlivaDiceMaster')
    backup = getattr(master, 'backup', None)
    status_getter = getattr(backup, 'getCachedBackupStatus', None)
    if callable(status_getter):
        try:
            cached = status_getter()
            if isinstance(cached, tuple) and len(cached) >= 3 and cached[2]:
                should_today = bool(cached[0])
                if isinstance(cached[1], datetime.datetime):
                    next_backup_time = cached[1]
        except Exception:
            pass
    return {
        'enabled': not is_disabled,
        'backup_time': backup_time,
        'should_today': should_today,
        'next_backup_time': next_backup_time,
    }


def _seconds_until_backup(backup_time_str, now):
    """计算距离当天计划备份时刻的秒数（正数表示未到，负数表示已过），跨午夜取最近一次。"""
    if not isinstance(backup_time_str, str) or not backup_time_str.strip():
        return None
    try:
        parsed = datetime.datetime.strptime(backup_time_str.strip(), '%H:%M:%S').time()
    except ValueError:
        return None
    target_today = datetime.datetime.combine(now.date(), parsed)
    deltas = [
        (target_today - now).total_seconds(),
        (target_today + datetime.timedelta(days=1) - now).total_seconds(),
        (target_today - datetime.timedelta(days=1) - now).total_seconds(),
    ]
    return min(deltas, key=abs)


def get_backup_state(now=None, *, lock_probe=None, config_probe=None):
    """返回当前备份避让状态，供写盘前与 WebUI 运维面板展示使用。"""
    current = now if isinstance(now, datetime.datetime) else datetime.datetime.now()
    archive_locked = bool((lock_probe or _default_archive_locked)())
    config = (config_probe or _default_backup_config)()

    in_quiet_window = False
    in_pre_flush = False
    seconds_to_backup = None
    backup_time = None
    auto_enabled = False

    if isinstance(config, dict):
        auto_enabled = bool(config.get('enabled'))
        backup_time = config.get('backup_time')
        should_today = bool(config.get('should_today', True))
        next_backup_time = config.get('next_backup_time')
        if auto_enabled and backup_time:
            if should_today:
                seconds_to_backup = _seconds_until_backup(backup_time, current)
            elif isinstance(next_backup_time, datetime.datetime):
                # 今日不备份但跨午夜临近次日计划备份（如 passDay > 1 且 backupTime=00:00:00）时仍需避让。
                seconds_to_backup = (next_backup_time - current).total_seconds()
            else:
                seconds_to_backup = _seconds_until_backup(backup_time, current)
            effective_window = should_today or isinstance(next_backup_time, datetime.datetime)
            if seconds_to_backup is not None and effective_window:
                if -QUIET_AFTER_SECONDS <= seconds_to_backup <= QUIET_BEFORE_SECONDS:
                    in_quiet_window = True
                elif QUIET_BEFORE_SECONDS < seconds_to_backup <= PRE_FLUSH_WINDOW_SECONDS:
                    in_pre_flush = True

    busy = archive_locked or in_quiet_window
    if archive_locked:
        reason = 'archive_lock'
    elif in_quiet_window:
        reason = 'backup_window'
    elif in_pre_flush:
        reason = 'pre_flush'
    else:
        reason = 'idle'

    return {
        'busy': busy,
        'archive_locked': archive_locked,
        'in_quiet_window': in_quiet_window,
        'in_pre_flush': in_pre_flush,
        'auto_backup_enabled': auto_enabled,
        'backup_time': backup_time,
        'seconds_to_backup': round(seconds_to_backup, 1) if seconds_to_backup is not None else None,
        'reason': reason,
    }


def is_backup_busy(now=None, *, lock_probe=None, config_probe=None):
    """快捷判断当前是否应跳过磁盘写入与 VACUUM。"""
    return get_backup_state(now=now, lock_probe=lock_probe, config_probe=config_probe)['busy']
