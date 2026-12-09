"""Run summary.

The summary is the fixed eleven-column report operators read: counters, the
rejection breakdown, the active stages, the cache counters, the busiest 单元
and the schema version.  It is rendered as deterministic text so two runs over
the same batch compare byte for byte; no wall clock reading is kept.
"""

from __future__ import annotations

import json

TOP_CELLS = 3


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    records = state["records"]
    stages = sorted({record["stage"] for record in records})

    cell_counts = {}
    for record in records:
        cell = record["cell"]
        cell_counts[cell] = cell_counts.get(cell, 0) + 1
    top_cells = sorted(cell_counts, key=lambda cell: (-cell_counts[cell], cell))
    top_cells = top_cells[:TOP_CELLS]

    cache_stats = state["cache"].stats()
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "records": len(records),
        "stages": stages,
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache_stats.get("hits", 0)),
        "cache_misses": int(cache_stats.get("misses", 0)),
        "top_cells": top_cells,
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
