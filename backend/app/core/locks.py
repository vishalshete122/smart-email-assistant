"""In-process per-account concurrency guards for inbox synchronization and OAuth token refresh."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Dict, Iterator


class _KeyedLockRegistry:
    """Thread-safe registry providing per-account locks without global contention across different accounts."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: Dict[int, threading.Lock] = {}

    def get_lock(self, key: int) -> threading.Lock:
        with self._guard:
            lock = self._locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._locks[key] = lock
            return lock

    def is_locked(self, key: int) -> bool:
        with self._guard:
            lock = self._locks.get(key)
            return bool(lock and lock.locked())


_sync_registry = _KeyedLockRegistry()
_token_refresh_registry = _KeyedLockRegistry()


@contextmanager
def acquire_account_sync_lock(account_id: int) -> Iterator[bool]:
    """Non-blocking per-account lock preventing overlapping inbox syncs for the same email account."""
    lock = _sync_registry.get_lock(account_id)
    acquired = lock.acquire(blocking=False)
    try:
        yield acquired
    finally:
        if acquired:
            lock.release()


def is_account_syncing(account_id: int) -> bool:
    """Check whether an inbox sync is currently active for the given account."""
    return _sync_registry.is_locked(account_id)


@contextmanager
def account_token_refresh_lock(account_id: int) -> Iterator[None]:
    """Blocking per-account lock serializing OAuth access-token refreshes for the same account."""
    lock = _token_refresh_registry.get_lock(account_id)
    lock.acquire()
    try:
        yield
    finally:
        lock.release()
