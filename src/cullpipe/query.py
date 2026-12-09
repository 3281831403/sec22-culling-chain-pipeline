"""Condition validation and hit assembly.

A condition is exactly ``{"stage", "min_tier", "limit"}``: an extra member is
a malformed request, not a hint.  A stage is a shape-valid name and a tier is
one of the four canonical levels (compared case insensitively); the limit is
an honest integer in ``[1, 50]`` -- booleans are not integers here.

Assembly walks the stage posting list, which the index keeps in answer order,
and stops as soon as it has collected ``limit`` hits at or above the tier floor.
The whole-table scan the old wiring used is not needed and never happens.
"""

from __future__ import annotations

import re

from . import Meter

LEVELS = ("coarse", "normal", "strict", "exact")
LIMIT_MAX = 50

_RANK = {name: position for position, name in enumerate(LEVELS)}
_SPEC_KEYS = frozenset(("stage", "min_tier", "limit"))
_STAGE = re.compile(r"[a-z][a-z0-9_]{2,24}\Z")


def validate(spec):
    """Return ``(ok, reason)`` for a condition."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != _SPEC_KEYS:
        return False, "bad_spec"
    key = spec["stage"]
    if not isinstance(key, str) or not _STAGE.match(key):
        return False, "bad_stage"
    tier = spec["min_tier"]
    if not isinstance(tier, str):
        return False, "bad_tier"
    floor = _RANK.get(tier.lower())
    if floor is None:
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
    floor = _RANK[spec["min_tier"].lower()]
    cache_key = (key, floor, limit)
    hits = cache.get(cache_key)
    if hits is None:
        records = index["records"]
        ranks = index["ranks"]
        hits = []
        for position in index["postings"].get(key, ()):
            meter.charge(1)
            if ranks[position] < floor:
                continue
            hits.append(_hit(records[position]))
            if len(hits) == limit:
                break
        cache.put(cache_key, hits)
    return [dict(hit) for hit in hits]
