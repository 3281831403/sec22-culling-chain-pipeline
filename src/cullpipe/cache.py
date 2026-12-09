"""Bounded store for assembled result lists.

The store is keyed by the condition the answer was assembled for.  It is a
strictly bounded least-recently-used map: a capacity of ``n`` keeps at most
``n`` residents, and a capacity of zero keeps none.  Eviction is deterministic
(in insertion order), so replaying the same conditions walks the same path and
produces the same answers.

Values are handed back exactly as they were stored.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with a deterministic resident bound."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        try:
            value = self._data.pop(key)
        except KeyError:
            self.misses += 1
            return None
        self._data[key] = value
        self.hits += 1
        return value

    def put(self, key, value):
        if self.capacity <= 0:
            return
        if key in self._data:
            self._data.pop(key)
        while len(self._data) >= self.capacity:
            self._data.popitem(last=False)
        self._data[key] = value

    def stats(self):
        return {
            "hits": self.hits,
            "misses": self.misses,
            "size": len(self._data),
            "capacity": self.capacity,
        }

    def keys(self):
        return sorted(self._data, key=repr)
