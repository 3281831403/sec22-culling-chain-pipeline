"""Intake for raw 视锥剔除链 output.

The collector hands over one text line per entry, six pipe separated segments:
timestamp, 阶段, tier, 单元, 实例数 and 备注.  Intake is strict: a line is
kept only when every segment parses and falls inside its documented range,
otherwise the line is dropped and counted under a short reason code.  Tier
names are normalised to lower case so a casing slip never splits one tier
into two.

Each line, kept or dropped, is charged one unit.
"""

from __future__ import annotations

import re

from . import Meter

LEVELS = ("coarse", "normal", "strict", "exact")

MSG_MAX = 110
TS_MIN = 1600000000
TS_MAX = 1900000000
COUNT_MAX = 65535

_TS = re.compile(r"[0-9]{10}\Z")
_STAGE = re.compile(r"[a-z][a-z0-9_]{2,24}\Z")
_CELL = re.compile(r"cell-[0-9]{3}\Z")
_COUNT = re.compile(r"[0-9]{1,6}\Z")


def clean_message(message):
    """Collapse runs of whitespace inside a message."""
    return " ".join(message.split())


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; ids are assigned in acceptance order starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}

    def drop(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        meter.charge(1)
        parts = line.strip().split("|")
        if len(parts) != 6:
            drop("bad_fields")
            continue
        ts_text, key, tier, cell, count_text, message = parts
        if not _TS.match(ts_text):
            drop("bad_ts")
            continue
        stamp = int(ts_text)
        if not TS_MIN <= stamp <= TS_MAX:
            drop("bad_ts")
            continue
        if not _STAGE.match(key):
            drop("bad_stage")
            continue
        tier = tier.lower()
        if tier not in LEVELS:
            drop("bad_tier")
            continue
        if not _CELL.match(cell):
            drop("bad_cell")
            continue
        if not _COUNT.match(count_text):
            drop("bad_count")
            continue
        count = int(count_text)
        if not 1 <= count <= COUNT_MAX:
            drop("bad_count")
            continue
        note = clean_message(message)
        if not note or len(note) > MSG_MAX:
            drop("bad_note")
            continue
        records.append(
            {
                "id": len(records),
                "ts": stamp,
                "stage": key,
                "tier": tier,
                "cell": cell,
                "count": count,
                "note": note,
            }
        )
    return records, reasons
