"""Process-local, byte-bounded immutable response cache with fixed TTL and LRU."""
from collections import OrderedDict
from hashlib import sha256
import json
from threading import RLock
from time import monotonic


def cache_key(endpoint, inputs, fingerprints):
    """Canonicalize object ordering/defaults, never the user's text or offsets."""
    encoded = json.dumps([endpoint, inputs, fingerprints], sort_keys=True,
                         ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


class ResponseCache:
    def __init__(self, ttl=300, max_entries=1024, max_bytes=32 * 1024 * 1024,
                 max_entry_bytes=1024 * 1024, *, clock=monotonic):
        if ttl <= 0 or min(max_entries, max_bytes, max_entry_bytes) < 1:
            raise ValueError("Cache limits must be positive")
        self.ttl, self.max_entries = ttl, max_entries
        self.max_bytes, self.max_entry_bytes = max_bytes, max_entry_bytes
        self.clock = clock
        self._items = OrderedDict()
        self._bytes = 0
        self._lock = RLock()

    def _remove(self, key):
        _, payload = self._items.pop(key)
        self._bytes -= len(payload)

    def _expire(self, now):
        for key in [key for key, (expires, _) in self._items.items() if expires <= now]:
            self._remove(key)

    def get(self, key):
        with self._lock:
            self._expire(self.clock())
            item = self._items.get(key)
            if item is None:
                return None
            self._items.move_to_end(key)
            return item[1]  # bytes are immutable; no caller owns a mutable cache object.

    def put(self, key, payload):
        if not isinstance(payload, bytes):
            raise TypeError("Cache payload must be serialized bytes")
        with self._lock:
            now = self.clock()
            self._expire(now)
            if key in self._items:
                self._remove(key)
            if len(payload) > min(self.max_entry_bytes, self.max_bytes):
                return False
            while self._items and (len(self._items) >= self.max_entries or
                                   self._bytes + len(payload) > self.max_bytes):
                self._remove(next(iter(self._items)))
            self._items[key] = (now + self.ttl, payload)
            self._bytes += len(payload)
            return True

    def clear(self):
        with self._lock:
            self._items.clear()
            self._bytes = 0

    def stats(self):
        with self._lock:
            self._expire(self.clock())
            return {"entries": len(self._items), "payload_bytes": self._bytes}
