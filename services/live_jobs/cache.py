"""Small process-local TTL cache containing public provider data only."""
from collections import OrderedDict
from copy import deepcopy
from threading import BoundedSemaphore, RLock
import time


class PublicJobCache:
    def __init__(self, ttl_seconds=900, max_entries=96, clock=None, max_concurrent_fetches=2):
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock or time.monotonic
        self._entries = OrderedDict()
        self._lock = RLock()
        self._fetch_limit = BoundedSemaphore(max_concurrent_fetches)

    def _cached(self, key, now):
        entry = self._entries.get(key)
        if entry is None:
            return None
        created_at, value = entry
        if now - created_at >= self.ttl_seconds:
            self._entries.pop(key, None)
            return None
        self._entries.move_to_end(key)
        return deepcopy(value)

    def get_or_fetch(self, key, fetch, force_refresh=False):
        with self._lock:
            if not force_refresh:
                cached = self._cached(key, self._clock())
                if cached is not None:
                    return cached

        with self._fetch_limit:
            with self._lock:
                if not force_refresh:
                    cached = self._cached(key, self._clock())
                    if cached is not None:
                        return cached
            result = fetch()
            if result.get("ok"):
                with self._lock:
                    self._entries[key] = (self._clock(), deepcopy(result))
                    self._entries.move_to_end(key)
                    while len(self._entries) > self.max_entries:
                        self._entries.popitem(last=False)
            return deepcopy(result)

    def clear(self):
        with self._lock:
            self._entries.clear()


PUBLIC_JOB_CACHE = PublicJobCache()
REMOTIVE_PUBLIC_CACHE = PublicJobCache(ttl_seconds=6 * 60 * 60)
