"""Condition checks and hit assembly.

A condition carries exactly four fields: a fleet, a tier floor, a starting
point (``since``) and a limit.  Validation is exhaustive and pure: a rejected
condition never touches the cache, the counters or the index, so refusal is
observable only through the returned envelope.

Assembly walks the fleet posting, which the index already keeps in the shipped
order (replicas descending, at descending, id ascending).  The tier floor and
the time window are applied while walking, the first ``limit`` survivors are
kept, and the walk stops early once the limit is filled.  One unit is charged
per posting entry examined; a cache resident answers for free.
"""

from __future__ import annotations

import re

from . import (
    ENTITY_KEY,
    FLOOR_KEY,
    LADDER,
    LIMIT_MAX,
    POSITIONAL,
    Meter,
)
from .index import rank_of

WINDOW_KEY = "since"
_SPEC_KEYS = frozenset((ENTITY_KEY, FLOOR_KEY, WINDOW_KEY, "limit"))
_ENTITY = re.compile(r"[a-z][a-z0-9.]{2,23}\Z")


def validate(spec):
    """Return ``(ok, reason)`` for a condition.

    The reason is an empty string when the condition is accepted.
    """
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != _SPEC_KEYS:
        return False, "bad_fields"
    fleet = spec.get(ENTITY_KEY)
    if not isinstance(fleet, str) or not _ENTITY.fullmatch(fleet):
        return False, "bad_fleet"
    floor = spec.get(FLOOR_KEY)
    if floor not in LADDER:
        return False, "bad_floor"
    since = spec.get(WINDOW_KEY)
    if isinstance(since, bool) or not isinstance(since, int):
        return False, "bad_since"
    limit = spec.get("limit")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= LIMIT_MAX:
        return False, "bad_limit"
    return True, ""


def _hit(record):
    return {name: record[name] for name in POSITIONAL}


def run(index, cache, spec, meter=None):
    """Assemble the hits for an already validated condition."""
    meter = meter if meter is not None else Meter()
    entity = spec[ENTITY_KEY]
    floor_rank = rank_of(spec[FLOOR_KEY])
    since = spec[WINDOW_KEY]
    limit = spec["limit"]
    key = (entity, spec[FLOOR_KEY], since, limit)
    cached = cache.get(key)
    if cached is not None:
        return cached
    ids = index["postings"].get(entity, ())
    by_id = index["records"]
    hits = []
    for identifier in ids:
        meter.charge(1)
        record = by_id[identifier]
        if index["ranks"][identifier] < floor_rank:
            continue
        if record["at"] < since:
            continue
        hits.append(_hit(record))
        if len(hits) >= limit:
            break
    cache.put(key, hits)
    return hits
