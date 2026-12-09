"""Condition validation and hit assembly.

A condition is ``{"stage", "min_tier", "limit"}``.  Validation is kept
shallow on purpose: the caller is the search entry point, the segments are
already typed there, and a deep check would duplicate the work.  What validation
does guarantee is that a condition reaching :func:`run` carries a 阶段, a
tier name and an integer limit.

Assembly walks the payload list, keeps the records whose 阶段 matches,
orders the result newest first and trims to the limit before the tier floor
is applied, so a floor never has to look at more entries than the caller asked
for.
"""

from __future__ import annotations

from . import Meter

LEVELS = ("coarse", "normal", "strict", "exact")
LIMIT_MAX = 50


def validate(spec):
    """Return ``(ok, reason)`` for a condition."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    key = spec.get("stage")
    if not isinstance(key, str) or not key:
        return False, "bad_stage"
    tier = spec.get("min_tier")
    if not isinstance(tier, str):
        return False, "bad_tier"
    limit = spec.get("limit")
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
        "count": record["count"],
        "note": record["note"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for an already validated condition."""
    meter = meter if meter is not None else Meter()
    key = spec["stage"]
    limit = spec["limit"]
    floor = spec["min_tier"]
    cache_key = (key, limit)
    hits = cache.get(cache_key)
    if hits is None:
        hits = []
        for record in index["records"]:
            meter.charge(1)
            if record["stage"] == key:
                hits.append(_hit(record))
        cache.put(cache_key, hits)
    hits.sort(key=lambda item: (-item["ts"], item["id"]))
    del hits[limit:]
    return [item for item in hits if item["tier"] >= floor]
