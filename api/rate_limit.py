"""Atomic rolling-window admissions with bounded client identity storage."""
from collections import OrderedDict, deque
from dataclasses import dataclass
from ipaddress import ip_address, ip_network
import math
from threading import RLock
from time import monotonic


@dataclass(frozen=True)
class Admission:
    allowed: bool
    code: str = ""
    retry_after: int = 0


class SlidingWindowLimiter:
    limit = 10
    window = 1.0

    def __init__(self, max_ips=10000, idle_seconds=60, *, clock=monotonic):
        if max_ips < 1 or idle_seconds < self.window:
            raise ValueError("Invalid rate limiter bounds")
        self.max_ips, self.idle_seconds, self.clock = max_ips, idle_seconds, clock
        self._buckets = OrderedDict()
        self._lock = RLock()

    def _cleanup(self, now):
        # Ordered by last attempt, not insertion time. An idle bucket is necessarily
        # outside the rolling window. Active buckets are NEVER evicted for capacity.
        while self._buckets:
            key, (_, last_seen) = next(iter(self._buckets.items()))
            if now - last_seen < self.idle_seconds:
                break
            del self._buckets[key]

    def admit(self, ip):
        with self._lock:
            now = self.clock()
            self._cleanup(now)
            if ip not in self._buckets:
                if len(self._buckets) >= self.max_ips:
                    return Admission(False, "RATE_LIMIT_CAPACITY", 1)
                self._buckets[ip] = (deque(), now)
            timestamps, _ = self._buckets[ip]
            while timestamps and timestamps[0] <= now - self.window:
                timestamps.popleft()
            self._buckets[ip] = (timestamps, now)
            self._buckets.move_to_end(ip)
            if len(timestamps) >= self.limit:
                retry = max(1, math.ceil(timestamps[0] + self.window - now))
                return Admission(False, "RATE_LIMITED", retry)
            timestamps.append(now)
            return Admission(True)

    def clear(self):
        with self._lock:
            self._buckets.clear()

    def stats(self):
        with self._lock:
            self._cleanup(self.clock())
            return {"ips": len(self._buckets),
                    "timestamps": sum(len(item[0]) for item in self._buckets.values())}


def normalized_ip(value):
    if "%" in value:
        raise ValueError("Scoped addresses are not client identities")
    address = ip_address(value)
    return str(getattr(address, "ipv4_mapped", None) or address)


class ClientIdentity:
    """Use XFF only from explicitly trusted peers; server proxy rewriting must be off."""
    def __init__(self, trusted_proxies=()):
        self.networks = tuple(ip_network(value, strict=False) for value in trusted_proxies)

    def trusted(self, address):
        ip = ip_address(address)
        return any(ip in network for network in self.networks)

    def resolve(self, scope):
        try:
            peer = normalized_ip(scope["client"][0])
        except (KeyError, TypeError, ValueError):
            return "unknown"  # Shared conservative bucket, never a bypass.
        if not self.trusted(peer):
            return peer
        values = [value for key, value in scope.get("headers", []) if key.lower() == b"x-forwarded-for"]
        if len(values) != 1 or len(values[0]) > 4096:
            return peer
        try:
            parts = values[0].decode("ascii").split(",")
            if len(parts) > 32:
                return peer
            chain = [normalized_ip(part.strip()) for part in parts]
        except (ValueError, UnicodeError):
            return peer
        client = peer
        for address in reversed(chain):
            if not self.trusted(client):
                break
            client = address
        return client
