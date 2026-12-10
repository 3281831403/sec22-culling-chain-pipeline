"""Condition validation and hit assembly.

A condition is exactly ``{"stage", "min_tier", "limit"}`` — nothing more,
nothing less.  Validation is strict: an unknown field, a 阶段 that does not
match the documented shape, a tier outside the four known names, or a limit
outside 1..50 all send the condition back before it can touch the index, the
cache or the run counters.

Assembly answers from the 阶段 postings: the first time a 阶段 is asked for,
its ids are collected and ordered newest first (one unit charged per
candidate), and that ordered list lives in the cache.  Later conditions for
the same 阶段 reuse it, so a replayed condition costs nothing and always
returns the same batch.  The tier floor is applied while walking the ordered
ids and the walk stops as soon as the limit is filled, so the floor never
changes which entries make the cut — only how far the walk goes.
"""

from __future__ import annotations

import re

from . import Meter
from .index import tier_rank

LEVELS = ("coarse", "normal", "strict", "exact")
LIMIT_MAX = 50

_STAGE = re.compile(r"[a-z][a-z0-9_]{2,24}\Z")
_FIELDS = frozenset(("stage", "min_tier", "limit"))


def validate(spec):
    """Return ``(ok, reason)`` for a condition."""
    if not isinstance(spec, dict) or set(spec) != _FIELDS:
        return False, "bad_spec"
    key = spec["stage"]
    if not isinstance(key, str) or not _STAGE.match(key):
        return False, "bad_stage"
    tier = spec["min_tier"]
    if not isinstance(tier, str) or tier not in LEVELS:
        return False, "bad_tier"
    limit = spec["limit"]
    if isinstance(limit, bool) or not isinstance(limit, int):
        return False, "bad_limit"
    if limit < 1 or limit > LIMIT_MAX:
        return False, "bad_limit"
    return True, ""


def _hit(record):
    return {
        "id": record["id"],
        "ts": record["ts"],
        "stage": record["stage"],
        "tier": record["tier"],
        "cell": record["cell"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for an already validated condition."""
    meter = meter if meter is not None else Meter()
    key = spec["stage"]
    limit = spec["limit"]
    floor = tier_rank(spec["min_tier"])
    records = index["records"]
    ordered = cache.get(key)
    if ordered is None:
        ordered = []
        for rid in index["postings"].get(key, ()):
            meter.charge(1)
            ordered.append(rid)
        ordered.sort(key=lambda rid: (-records[rid]["ts"], rid))
        cache.put(key, ordered)
    hits = []
    for rid in ordered:
        record = records[rid]
        if tier_rank(record["tier"]) >= floor:
            hits.append(_hit(record))
            if len(hits) >= limit:
                break
    return hits
