"""Key index over accepted records.

The index keeps the record payloads next to the stage postings so a lookup can
materialise a hit without a second pass over the source.  Each posting list is
stored in answer order (newest timestamp first, ties broken by record id), so
a query can walk it and stop as soon as it has collected its limit instead of
scanning the whole table.  Per-record tier ranks are kept in a parallel array
for the same reason.

Serialisation is a compact, deterministic form: the repeated strings are
filed once in a vocabulary, timestamps are delta encoded, and the JSON payload
is deflated.  Nothing wall-clock related is written, so two builds of the same
batch produce byte-identical output.
"""

from __future__ import annotations

import json
import zlib

from . import Meter

LEVELS = ("coarse", "normal", "strict", "exact")

_RANK = {name: position for position, name in enumerate(LEVELS)}

_MAGIC = "CU21"


def tier_rank(tier):
    """Numeric rank for a canonical tier name; unknown names rank lowest."""
    return _RANK.get(tier, -1)


def _structure(records):
    ts = []
    ranks = []
    postings = {}
    by_sev = {rank: [] for rank in range(len(LEVELS))}
    for record in records:
        rank = tier_rank(record["tier"])
        position = record["id"]
        ts.append(record["ts"])
        ranks.append(rank)
        by_sev[rank].append(position)
        postings.setdefault(record["stage"], []).append(position)
    for ids in postings.values():
        ids.sort(key=lambda position: (-ts[position], position))
    return {
        "records": list(records),
        "ts": ts,
        "ranks": ranks,
        "by_sev": by_sev,
        "postings": postings,
        "vocab": sorted(postings),
    }


def build(records, meter=None):
    """Build the index; one unit is charged per record filed."""
    meter = meter if meter is not None else Meter()
    for record in records:
        meter.charge(1)
    return _structure(records)


def serialize(index):
    """Write the index out as deterministic, deflated bytes."""
    records = index["records"]
    strings = set()
    for record in records:
        strings.add(record["stage"])
        strings.add(record["cell"])
        strings.add(record["note"])
    vocab = sorted(strings)
    lookup = {value: position for position, value in enumerate(vocab)}
    rows = []
    previous = 0
    for record in records:
        stamp = record["ts"]
        rows.append(
            [
                stamp - previous,
                lookup[record["stage"]],
                _RANK[record["tier"]],
                lookup[record["cell"]],
                record["count"],
                lookup[record["note"]],
            ]
        )
        previous = stamp
    payload = {
        "magic": _MAGIC,
        "levels": list(LEVELS),
        "vocab": vocab,
        "rows": rows,
    }
    blob = json.dumps(
        payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")
    return zlib.compress(blob, 9)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(zlib.decompress(data).decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    if list(payload.get("levels", ())) != list(LEVELS):
        raise ValueError("unknown tier vocabulary")
    vocab = payload["vocab"]
    records = []
    previous = 0
    for position, row in enumerate(payload["rows"]):
        previous += row[0]
        records.append(
            {
                "id": position,
                "ts": previous,
                "stage": vocab[row[1]],
                "tier": LEVELS[row[2]],
                "cell": vocab[row[3]],
                "count": row[4],
                "note": vocab[row[5]],
            }
        )
    return _structure(records)
