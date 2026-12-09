"""Intake for raw 视锥剔除链 output.

The collector hands over one text line per entry, six pipe separated segments:
timestamp, 阶段, tier, 单元, 实例数 and 备注.  A line is kept only when all six
segments are present and every one of them satisfies the documented shape:

* timestamp: exactly ten digits in ``[1600000000, 1900000000]``
* 阶段: ``[a-z][a-z0-9_]{2,24}``
* tier: one of the four names, matched case insensitively and stored in its
  canonical lower-case form
* 单元: ``cell-NNN``
* 实例数: one to six digits in ``[1, 65535]``
* 备注: whitespace collapsed, non-empty and at most 110 characters

Anything else is rejected, and the rejection is attributed to the segment that
failed.  Intake charges one unit per raw line; the accepted records are filed
by :mod:`cullpipe.index`, which charges one unit per record.
"""

from __future__ import annotations

import re
import sys

from . import Meter

LEVELS = ("coarse", "normal", "strict", "exact")

_TS = re.compile(r"[0-9]{10}\Z")
_KEY = re.compile(r"[a-z][a-z0-9_]{2,24}\Z")
_E1 = re.compile(r"cell-[0-9]{3}\Z")
_E2 = re.compile(r"[0-9]{1,6}\Z")

MSG_MAX = 110
E1_MAX = 8
E2_MIN = 1
E2_MAX = 65535
TS_MIN = 1600000000
TS_MAX = 1900000000

_CANONICAL_TIER = {name: name for name in LEVELS}


def clean_message(message):
    """Collapse runs of whitespace inside a message."""
    return " ".join(message.split())


def _drop(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; ids are assigned in acceptance order starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        meter.charge(1)
        parts = line.strip().split("|")
        if len(parts) != 6:
            _drop(reasons, "bad_fields")
            continue
        ts_text, key, tier_text, e1, e2, message = parts

        if not _TS.match(ts_text):
            _drop(reasons, "bad_ts")
            continue
        stamp = int(ts_text)
        if not TS_MIN <= stamp <= TS_MAX:
            _drop(reasons, "bad_ts")
            continue

        if not _KEY.match(key):
            _drop(reasons, "bad_stage")
            continue

        level = _CANONICAL_TIER.get(tier_text.lower())
        if level is None:
            _drop(reasons, "bad_tier")
            continue

        if not _E1.match(e1) or len(e1) > E1_MAX:
            _drop(reasons, "bad_cell")
            continue

        if not _E2.match(e2):
            _drop(reasons, "bad_count")
            continue
        count = int(e2)
        if not E2_MIN <= count <= E2_MAX:
            _drop(reasons, "bad_count")
            continue

        note = clean_message(message)
        if not note or len(note) > MSG_MAX:
            _drop(reasons, "bad_note")
            continue

        records.append(
            {
                "id": len(records),
                "ts": stamp,
                "stage": sys.intern(key),
                "tier": level,
                "cell": sys.intern(e1),
                "count": count,
                "note": sys.intern(note),
            }
        )
    return records, reasons
