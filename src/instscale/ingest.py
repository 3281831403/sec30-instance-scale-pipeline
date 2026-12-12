"""Intake for one hash separated line per decision.

A line carries exactly five ``#`` separated segments::

    at#fleet#replicas#tier#note

Every segment is validated against the documented contract and a line that
fails any check is rejected with a single reason, so accepted plus rejected
always equals the number of lines examined:

    bad_fields    - not exactly five segments, or the line is not a string
    bad_at        - ten digit timestamp inside [1600000000, 1900000000]
    bad_fleet     - [a-z][a-z0-9.]{2,23}
    bad_replicas  - [1-9][0-9]{0,2} inside [1, 500]
    bad_tier      - one of the documented ladder names
    empty_note    - whitespace only note
    long_note     - more than 130 characters after whitespace normalisation

The note is stored with runs of whitespace collapsed, and ids are assigned in
acceptance order starting at 0.
"""

from __future__ import annotations

import re

from . import ENTITY_KEY, MID_KEY, RANK_KEY, LADDER, Meter

DELIM = "#"
FIELDS = 5
AT_MIN = 1600000000
AT_MAX = 1900000000
MID_MIN = 1
MID_MAX = 500
NOTE_MAX = 130

_AT = re.compile(r"[0-9]{10}\Z")
_ENTITY = re.compile(r"[a-z][a-z0-9.]{2,23}\Z")
_MID = re.compile(r"[1-9][0-9]{0,2}\Z")


def _bump(reasons, reason):
    reasons[reason] = reasons.get(reason, 0) + 1


def parse_lines(lines, meter=None):
    """Split raw lines into accepted records and rejection counts.

    Returns ``(records, reasons)``; every examined line is either accepted or
    counted under exactly one reason.  One unit is charged per line examined.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        meter.charge(1)
        if not isinstance(line, str):
            _bump(reasons, "bad_fields")
            continue
        parts = line.strip().split(DELIM)
        if len(parts) != FIELDS:
            _bump(reasons, "bad_fields")
            continue
        at_text, fleet, mid_text, tier, note = parts
        if not _AT.match(at_text) or not AT_MIN <= int(at_text) <= AT_MAX:
            _bump(reasons, "bad_at")
            continue
        if not _ENTITY.fullmatch(fleet):
            _bump(reasons, "bad_fleet")
            continue
        if not _MID.fullmatch(mid_text) or not MID_MIN <= int(mid_text) <= MID_MAX:
            _bump(reasons, "bad_replicas")
            continue
        if tier not in LADDER:
            _bump(reasons, "bad_tier")
            continue
        text = " ".join(note.split())
        if not text:
            _bump(reasons, "empty_note")
            continue
        if len(text) > NOTE_MAX:
            _bump(reasons, "long_note")
            continue
        records.append(
            {
                "id": len(records),
                "at": int(at_text),
                ENTITY_KEY: fleet,
                MID_KEY: int(mid_text),
                RANK_KEY: tier,
                "note": text,
            }
        )
    return records, reasons
