"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: intake counters, the 阶段 list, request counters, cache counters and
the busiest 单元.  It carries no wall clock reading, so the same run always
renders the same text.
"""

from __future__ import annotations

import json


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    cache_stats = state["cache"].stats()
    records = state["records"]
    stages = sorted({record["stage"] for record in records})
    cell_counts = {}
    for record in records:
        cell = record["cell"]
        cell_counts[cell] = cell_counts.get(cell, 0) + 1
    top = sorted(cell_counts.items(), key=lambda item: (-item[1], item[0]))[:3]
    reasons = stats.get("reject_reasons", {})
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {code: reasons[code] for code in sorted(reasons)},
        "records": int(stats.get("accepted", 0)),
        "stages": stages,
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache_stats.get("hits", 0)),
        "cache_misses": int(cache_stats.get("misses", 0)),
        "top_cells": [{"cell": cell, "count": count} for cell, count in top],
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
