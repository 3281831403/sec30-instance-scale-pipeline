"""Lookup structures over accepted decisions.

Each fleet gets a posting list of record ids.  At build time every posting is
ordered by the shipped answer key (replicas descending, then at descending,
then id ascending), so a query only walks one posting list and stops as soon
as the window and the limit are settled instead of scanning every event.

Serialisation is columnar JSON with no whitespace or wall clock stamp: the
fleet vocabulary is written once and the records as compact positional rows,
which keeps the export small and byte identical across replays.  Deserialising
and serialising again returns the exact same bytes.

One unit is charged per event filed.
"""

from __future__ import annotations

import json

from . import (
    ENTITY_KEY,
    LADDER,
    MID_KEY,
    RANK_KEY,
    Meter,
)

_MAGIC = "SFC1"
_SHIP_KEY = ("replicas", "at", "id")

_RANK = {name: position for position, name in enumerate(LADDER)}


def rank_of(name):
    """Numeric rank for a level name; unknown names sort with the lowest one."""
    return _RANK.get(name, 0)


def _ship_key(record):
    return -record[MID_KEY], -record["at"], record["id"]


def _structure(records, postings):
    return {
        "records": records,
        "postings": {name: list(ids) for name, ids in postings.items()},
        "ranks": [rank_of(record[RANK_KEY]) for record in records],
        "vocab": sorted(postings),
    }


def build(records, meter=None):
    """Build the lookup structures; one unit is charged per event filed."""
    meter = meter if meter is not None else Meter()
    buckets = {}
    for record in records:
        meter.charge(1)
        buckets.setdefault(record[ENTITY_KEY], []).append(record)
    postings = {}
    for fleet, bucket in buckets.items():
        bucket.sort(key=_ship_key)
        postings[fleet] = [record["id"] for record in bucket]
    return _structure(records, postings)


def _payload(index):
    records = index["records"]
    fleets = sorted(index["postings"])
    fleet_pos = {name: position for position, name in enumerate(fleets)}
    return {
        "magic": _MAGIC,
        "fleets": fleets,
        "records": [
            [
                record["id"],
                record["at"],
                fleet_pos[record[ENTITY_KEY]],
                record[MID_KEY],
                rank_of(record[RANK_KEY]),
            ]
            for record in records
        ],
    }


def serialize(index):
    """Write the lookup structures out as deterministic bytes."""
    return json.dumps(_payload(index), separators=(",", ":"), sort_keys=True).encode(
        "utf-8"
    )


def audit(data):
    """Audit an export without trusting its ids.

    Returns ``{"ok": bool, "issues": [...]}`` where every issue names the
    kind (``duplicate``/``missing``/``wrong``/``malformed``), the offending
    id and a short detail.  Ids must form the contiguous, ascending sequence
    ``0..n-1``; every fleet reference must resolve to a known vocabulary
    position and every rank to a documented tier.
    """
    issues = []
    try:
        payload = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        return {"ok": False, "issues": [{"kind": "malformed", "id": None, "detail": str(exc)}]}
    if not isinstance(payload, dict) or payload.get("magic") != _MAGIC:
        return {
            "ok": False,
            "issues": [{"kind": "malformed", "id": None, "detail": "unknown payload"}],
        }
    fleets = payload.get("fleets")
    rows = payload.get("records")
    if not isinstance(fleets, list) or not isinstance(rows, list):
        return {
            "ok": False,
            "issues": [{"kind": "malformed", "id": None, "detail": "missing columns"}],
        }
    seen = []
    for position, row in enumerate(rows):
        if not (isinstance(row, list) and len(row) == 5):
            issues.append({"kind": "malformed", "id": None, "detail": "row %d" % position})
            continue
        identifier, at, fleet_pos, replicas, rank = row
        seen.append(identifier)
        if not isinstance(fleet_pos, int) or not 0 <= fleet_pos < len(fleets):
            issues.append(
                {"kind": "wrong", "id": identifier, "detail": "fleet position %r" % (fleet_pos,)}
            )
        if not isinstance(rank, int) or not 0 <= rank < len(LADDER):
            issues.append(
                {"kind": "wrong", "id": identifier, "detail": "tier rank %r" % (rank,)}
            )
    counts = {identifier: seen.count(identifier) for identifier in seen}
    for identifier, count in sorted(counts.items()):
        if count > 1:
            issues.append(
                {"kind": "duplicate", "id": identifier, "detail": "%d copies" % count}
            )
    unique_ids = set(seen)
    if rows:
        expected = set(range(len(rows)))
        for identifier in sorted(expected - unique_ids):
            issues.append({"kind": "missing", "id": identifier, "detail": "no row"})
    for identifier in sorted(unique_ids - set(range(len(rows)))):
        issues.append(
            {"kind": "wrong", "id": identifier, "detail": "outside 0..%d" % (len(rows) - 1)}
        )
    return {"ok": not issues, "issues": issues}


def repair(data):
    """Reissue a clean export from a damaged one and return a receipt.

    Rows are de-duplicated by id (first copy wins), re-sequenced to the
    contiguous order ``0..n-1`` and re-serialised through the same canonical
    writer, so the result round-trips byte-stably.  The receipt lists every
    change made; an already clean package comes back with an empty receipt.
    """
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("magic") != _MAGIC:
        raise ValueError("unknown payload")
    fleets = list(payload["fleets"])
    unique = {}
    for row in payload["records"]:
        identifier = row[0]
        if identifier not in unique:
            unique[identifier] = row
    ordered = [unique[key] for key in sorted(unique)]
    receipt = []
    if len(payload["records"]) != len(ordered):
        receipt.append(
            "removed %d duplicate row(s)" % (len(payload["records"]) - len(ordered))
        )
    resequenced = []
    sanitized = []
    for position, row in enumerate(ordered):
        identifier, at, fleet_pos, replicas, rank = row
        if identifier != position:
            resequenced.append((identifier, position))
        if not isinstance(fleet_pos, int) or not 0 <= fleet_pos < len(fleets):
            receipt.append("row %d: bad fleet position %r reset to 0" % (position, fleet_pos))
            fleet_pos = 0
        if not isinstance(rank, int) or not 0 <= rank < len(LADDER):
            receipt.append("row %d: bad tier rank %r reset to 0" % (position, rank))
            rank = 0
        sanitized.append([position, at, fleet_pos, replicas, rank])
    if resequenced:
        receipt.append(
            "resequenced %d id(s) into the contiguous range 0..%d"
            % (len(resequenced), len(ordered) - 1)
        )
    clean = dict(payload)
    clean["fleets"] = fleets
    clean["records"] = sanitized
    rebuilt = deserialize(json.dumps(clean, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    out = serialize(rebuilt)
    if not receipt:
        receipt.append("no changes needed")
    return {"data": out, "receipt": receipt}


def deserialize(data):
    """Rebuild lookup structures from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("magic") != _MAGIC:
        raise ValueError("unknown payload")
    fleets = payload["fleets"]
    records = []
    postings = {name: [] for name in fleets}
    for row in payload["records"]:
        identifier, at, fleet_pos, replicas, rank = row
        fleet = fleets[fleet_pos]
        tier = LADDER[rank]
        records.append(
            {
                "id": identifier,
                "at": at,
                ENTITY_KEY: fleet,
                MID_KEY: replicas,
                RANK_KEY: tier,
                "note": "",
            }
        )
        postings[fleet].append(identifier)
    index = _structure(records, postings)
    # Rows are stored in id order on the wire; postings must present the same
    # shipped order as a fresh build, so re-sort rather than trust the wire.
    by_id = {record["id"]: record for record in records}
    for fleet, ids in list(index["postings"].items()):
        ids.sort(key=lambda identifier: _ship_key(by_id[identifier]))
    return index
