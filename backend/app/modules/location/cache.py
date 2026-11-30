"""TTL cache + singleflight concurrency coalescing for PIN code lookups."""

import asyncio
import time
from dataclasses import dataclass

from app.modules.location.schemas import PincodeLookupResponse


@dataclass
class _CacheEntry:
    value: PincodeLookupResponse
    expires_at: float


class PincodeCache:
    """Bounded in-memory TTL cache with per-PIN singleflight locks."""

    def __init__(self, *, max_entries: int = 2000) -> None:
        self._max_entries = max_entries
        self._entries: dict[str, _CacheEntry] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def get_lock(self, pincode: str) -> asyncio.Lock:
        lock = self._locks.get(pincode)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[pincode] = lock
        return lock

    def get(self, pincode: str) -> PincodeLookupResponse | None:
        entry = self._entries.get(pincode)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            self._entries.pop(pincode, None)
            return None
        return entry.value.model_copy(update={"cached": True})

    def set(self, pincode: str, value: PincodeLookupResponse, *, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        if len(self._entries) >= self._max_entries:
            # Evict oldest inserted key
            oldest_key = next(iter(self._entries), None)
            if oldest_key is not None:
                self._entries.pop(oldest_key, None)
        self._entries[pincode] = _CacheEntry(
            value=value.model_copy(update={"cached": False}),
            expires_at=time.monotonic() + ttl_seconds,
        )

    def invalidate(self, pincode: str) -> None:
        self._entries.pop(pincode, None)

    def clear(self) -> None:
        self._entries.clear()
        self._locks.clear()


pincode_cache = PincodeCache()
