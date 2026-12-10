"""Key index over accepted records.

The index keeps the record payloads next to the 阶段 postings so a lookup can
materialise a hit without a second pass over the source.

Serialisation is compact and deterministic: records are written as rows of
vocabulary indices (one vocabulary each for 阶段, 单元 and 备注 words), the
payload is compressed, and no wall clock reading is included, so the same
batch always serialises to the same bytes.
"""

from __future__ import annotations

import json
import zlib

from . import Meter

LEVELS = ("coarse", "normal", "strict", "exact")

_RANK = {name: position for position, name in enumerate(LEVELS)}

_MAGIC = "CU21"


def tier_rank(tier):
    """Numeric rank for a tier name; unknown names sort with the lowest."""
    return _RANK.get(tier, 0)


def _structure(records, postings):
    return {
        "records": records,
        "postings": postings,
        "vocab": sorted(postings),
    }


def build(records, meter=None):
    """Build the index; one unit is charged per record filed."""
    meter = meter if meter is not None else Meter()
    postings = {}
    for record in records:
        meter.charge(1)
        postings.setdefault(record["stage"], []).append(record["id"])
    return _structure(records, postings)


def serialize(index):
    """Write the index out as bytes."""
    records = index["records"]
    stages = sorted({record["stage"] for record in records})
    cells = sorted({record["cell"] for record in records})
    words = sorted({word for record in records for word in record["note"].split(" ")})
    stage_of = {name: position for position, name in enumerate(stages)}
    cell_of = {name: position for position, name in enumerate(cells)}
    word_of = {word: position for position, word in enumerate(words)}
    rows = [
        [
            record["ts"],
            stage_of[record["stage"]],
            _RANK[record["tier"]],
            cell_of[record["cell"]],
            record["count"],
            [word_of[word] for word in record["note"].split(" ")],
        ]
        for record in records
    ]
    payload = {
        "magic": _MAGIC,
        "stages": stages,
        "cells": cells,
        "words": words,
        "rows": rows,
    }
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return zlib.compress(raw.encode("utf-8"), 9)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(zlib.decompress(data).decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    stages = payload["stages"]
    cells = payload["cells"]
    words = payload["words"]
    records = []
    for position, row in enumerate(payload["rows"]):
        stamp, stage_pos, tier_pos, cell_pos, count, word_positions = row
        records.append(
            {
                "id": position,
                "ts": stamp,
                "stage": stages[stage_pos],
                "tier": LEVELS[tier_pos],
                "cell": cells[cell_pos],
                "count": count,
                "note": " ".join(words[word] for word in word_positions),
            }
        )
    postings = {}
    for record in records:
        postings.setdefault(record["stage"], []).append(record["id"])
    return _structure(records, postings)
