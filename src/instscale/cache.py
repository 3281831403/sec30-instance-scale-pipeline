"""Bounded LRU store for assembled hit lists.

The store is keyed by an opaque key the caller builds.  When the store is full
the least recently used resident is evicted, so admission and eviction are
fully deterministic: the same sequence of keys leaves the same residents in
every run, regardless of insertion order elsewhere.

A capacity of zero keeps no residency bound (every distinct condition is
retained); repeat questions still resolve through the store, so a hot answer
costs nothing no matter which supported capacity tier is configured.

Stored lists are copied on put and on get so a caller mutating a returned
answer can never poison the resident or the next answer.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        if key in self._data:
            self.hits += 1
            self._data.move_to_end(key)
            return [dict(hit) for hit in self._data[key]]
        self.misses += 1
        return None

    def put(self, key, value):
        stored = [dict(hit) for hit in value]
        if key in self._data:
            self._data[key] = stored
            self._data.move_to_end(key)
            return
        self._data[key] = stored
        while self.capacity and len(self._data) > self.capacity:
            self._data.popitem(last=False)

    def stats(self):
        return {
            "hits": self.hits,
            "misses": self.misses,
            "size": len(self._data),
        }

    def keys(self):
        return sorted(repr(key) for key in self._data)
