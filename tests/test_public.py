"""Public checks for the Instance scale pipeline.

The batch below is generated deterministically, so a failure is reproducible.
Nothing here measures a budget; it pins the contract the counted targets are
built on: what a batch reports about itself, what a hit looks like, how the
tier floor narrows a result, that a returned payload round-trips, and
that a malformed line never reaches the event list.
"""

from __future__ import annotations

import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from instscale import index, pipeline  # noqa: E402

CAPACITY = 4
EXPECTED_FIELDS = {"accepted", "rejected", "reject_reasons", "records", "fleets", "peak_replicas", "requests", "hits", "cache_hits", "cache_misses", "version"}


DELIM = "#"
FIELDS = 5
AT_MIN = 1600000000
AT_MAX = 1900000000
NOTE_MAX = 130
MID_MIN = 1
MID_MAX = 500
LIMIT_MAX = 32
ENTITY_KEY = "fleet"
MID_KEY = "replicas"
RANK_KEY = "tier"
FLOOR_KEY = "min_tier"
WINDOW_KEY = "since"
VERSION = "scale-2"
POSITIONAL = ("id", "at", "fleet", "replicas", "tier")
ENTITIES = ("fleet.alpha", "fleet.bravo", "fleet.charlie", "fleet.delta", "fleet.echo", "fleet.foxtrot", "fleet.golf", "fleet.hotel")
ITEMS = ("pool-a", "pool-b", "pool-c", "pool-d")
VOCAB = ("scale", "burst", "pool", "warm", "cool", "drain", "shift", "refill", "spike", "hold", "spill", "audit", "probe", "budget", "quota", "trend", "cycle", "spare", "trim", "reserve", "surge", "floor", "ceiling", "sweep")
LADDER = ("edge", "core", "batch")
WEIGHTS = (0.22, 0.50, 0.28)
RANK = {name: position for position, name in enumerate(LADDER)}
POISON_ENTITY = "fleet.poison"
WINDOW_POINTS = (1700003000, 1700001000, 1600000000)

_AT = re.compile(r"[0-9]{10}\Z")
_ENTITY = re.compile(r"[a-z][a-z0-9.]{2,23}")
_MID = re.compile(r"[1-9][0-9]{0,2}")


def row(at, entity, mid, rank, note="scale note"):
    return "%d#%s#%s#%s#%s" % (at, entity, mid, rank, note)


def crafted_lines():
    """Eight events for one fleet; the newest half sits below the floor."""
    entity = ENTITIES[2]
    rows = []
    for position in range(8):
        at = 1700000000 + 100 - position * 10
        rank = LADDER[-1] if position < 4 else LADDER[0]
        rows.append(row(at, entity, position + 1, rank))
    return rows


def bad_lines():
    """Ten lines that must not survive intake."""
    return [
        "not-a-record-line",
        "1700000000#fleet.alpha#12",
        "1700000000#fleet.alpha#12#core#scale note#extra",
        "170000000#fleet.alpha#12#core#scale note",
        "1500000000#fleet.alpha#12#core#scale note",
        "1950000000#fleet.alpha#12#core#scale note",
        "1700000x00#fleet.alpha#12#core#scale note",
        "#fleet.alpha#12#core#scale note",
        "1700000000#FLEET.ALPHA#12#core#scale note",
        "1700000000#9fleet#12#core#scale note",
    ]


def malformed_24():
    """Twenty four malformed lines paired with the reason each one earns."""
    entity = ENTITIES[0]
    mid = MID_MIN
    return [
        ("not-a-record-line", "bad_fields"),
        ("1700000000#fleet.alpha#12", "bad_fields"),
        ("1700000000#fleet.alpha#12#core#scale note#extra", "bad_fields"),
        ("170000000#fleet.alpha#12#core#scale note", "bad_at"),
        ("1500000000#fleet.alpha#12#core#scale note", "bad_at"),
        ("1950000000#fleet.alpha#12#core#scale note", "bad_at"),
        ("1700000x00#fleet.alpha#12#core#scale note", "bad_at"),
        ("#fleet.alpha#12#core#scale note", "bad_at"),
        ("1700000000#FLEET.ALPHA#12#core#scale note", "bad_fleet"),
        ("1700000000#9fleet#12#core#scale note", "bad_fleet"),
        ("1700000000#ab#12#core#scale note", "bad_fleet"),
        ("1700000000#zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz#12#core#scale note", "bad_fleet"),
        ("1700000000#fleet.alpha#0#core#scale note", "bad_replicas"),
        ("1700000000#fleet.alpha#00#core#scale note", "bad_replicas"),
        ("1700000000#fleet.alpha#501#core#scale note", "bad_replicas"),
        ("1700000000#fleet.alpha#5x#core#scale note", "bad_replicas"),
        ("1700000000#fleet.alpha#12#retired#scale note", "bad_tier"),
        ("1700000000#fleet.alpha#12##scale note", "bad_tier"),
        ("1700000000#fleet.alpha#12#Core#scale note", "bad_tier"),
        ("1700000000#fleet.alpha#12#core#", "empty_note"),
        ("1700000000#fleet.alpha#12#core#   ", "empty_note"),
        ("1700000000#fleet.alpha#12#core#	", "empty_note"),
        ("1700000000#fleet.alpha#12#core#xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "long_note"),
        ("1700000000#fleet.alpha#12#core#word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word ", "long_note")
    ]


def malformed_7():
    """Seven malformed lines of mixed shape."""
    entity = ENTITIES[0]
    mid = MID_MIN
    return [
        "broken-line-without-separators",
        "1700000000#%s#%s#%s" % (entity, mid, LADDER[0]),
        "170000000#%s#%s#%s#note" % (entity, mid, LADDER[0]),
        "1700000000#%s#%s#%s#note" % (entity.upper(), mid, LADDER[0]),
        "1700000000#%s#%s#retired#note" % (entity, mid),
        "1700000000#%s#%s#%s#" % (entity, mid, LADDER[0]),
        "1700000000#%s#%s#%s#" % (entity, mid, LADDER[0]) + "q" * (130 + 10),
    ]


def malformed_5():
    """Five rejected lines, every one of them carrying the poison fleet."""
    poison = POISON_ENTITY
    mid = MID_MIN
    return [
        "170000000#%s#%s#%s#note" % (poison, mid, LADDER[0]),
        "1700000000#%s#%s#%s#note" % (poison.upper(), mid, LADDER[0]),
        "1700000000#%s#%s#retired#note" % (poison, mid),
        "1700000000#%s#%s#%s#" % (poison, mid, LADDER[0]),
        "1700000000#%s#%s#%s#note#extra" % (poison, mid, LADDER[0]),
    ]


def extreme_lines():
    """Four accepted boundary rows and eight rejected ones."""
    entity = ENTITIES[3]
    good = [
        row(AT_MIN, entity, MID_MIN, LADDER[-1]),
        row(AT_MAX, entity, MID_MAX, LADDER[0]),
        row(AT_MIN, ENTITIES[4], MID_MIN, LADDER[1]),
        row(AT_MAX, ENTITIES[5], MID_MAX, LADDER[2]),
    ]
    bad = [
        row(AT_MIN - 1, entity, MID_MIN, LADDER[0]),
        row(AT_MAX + 1, entity, MID_MIN, LADDER[0]),
        "1700000000#%s#%s#%s#note" % (entity.upper(), MID_MIN, LADDER[0]),
        "1700000000#%s#%s#retired#note" % (entity, MID_MIN),
        "not-a-record-line",
        "1700000000#%s#%s#%s" % (entity, MID_MIN, LADDER[0]),
        "1700000000#%s#%s#%s#note#extra" % (entity, MID_MIN, LADDER[0]),
        "1700000000#%s#%s#%s#" % (entity, MID_MIN, LADDER[0]) + "x" * (130 + 10),
    ]
    return good, bad


def make_lines(seed, n):
    """Deterministic batch of well formed lines."""
    rng = random.Random(seed)
    at = 1700000000
    lines = []
    for _ in range(n):
        at += rng.randint(17, 57)
        rank = rng.choices(LADDER, weights=WEIGHTS)[0]
        entity = rng.choice(ENTITIES)
        mid = rng.randint(MID_MIN, MID_MAX)
        note = "%s %s scale note" % (rng.choice(VOCAB), rng.choice(VOCAB))
        lines.append(row(at, entity, mid, rank, note))
    return lines


def batch_with_rejects(seed, total, bad):
    """A batch of ``total`` lines that carries ``bad`` malformed ones."""
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    pool = bad_lines()
    noisy = [pool[position % len(pool)] for position in range(bad)]
    return good[:half] + noisy + good[half:]


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        if not isinstance(line, str):
            continue
        parts = line.strip().split(DELIM)
        if len(parts) != FIELDS:
            continue
        at_text, entity, mid_text, rank, note = parts
        if not _AT.match(at_text):
            continue
        if not AT_MIN <= int(at_text) <= AT_MAX:
            continue
        if not _ENTITY.fullmatch(entity):
            continue
        if not _MID.fullmatch(mid_text):
            continue
        if not MID_MIN <= int(mid_text) <= MID_MAX:
            continue
        if rank not in RANK:
            continue
        text = " ".join(note.split())
        if not text or len(text) > NOTE_MAX:
            continue
        records.append(
            {
                "id": len(records),
                "at": int(at_text),
                ENTITY_KEY: entity,
                MID_KEY: int(mid_text),
                RANK_KEY: rank,
                "note": text,
            }
        )
    return records


def reference_hits(records, spec):
    floor = RANK[spec[FLOOR_KEY]]
    hits = [
        {name: record[name] for name in POSITIONAL}
        for record in records
        if record[ENTITY_KEY] == spec[ENTITY_KEY]
        and RANK[record[RANK_KEY]] >= floor
        and record["at"] >= spec["since"]
    ]
    hits.sort(key=lambda item: (-item["replicas"], -item["at"], item["id"]))
    return hits[: spec["limit"]]


def make_specs(seed, n, limit=5):
    rng = random.Random(seed)
    return [
        {
            ENTITY_KEY: rng.choice(ENTITIES),
            FLOOR_KEY: rng.choice(LADDER),
            "since": rng.choice(WINDOW_POINTS),
            "limit": limit,
        }
        for _ in range(n)
    ]


def busiest_entity(records):
    counts = {}
    for record in records:
        counts[record[ENTITY_KEY]] = counts.get(record[ENTITY_KEY], 0) + 1
    return max(sorted(counts), key=lambda name: counts[name])


def f1(got, want):
    got_ids = {hit["id"] for hit in got}
    want_ids = {hit["id"] for hit in want}
    if not want_ids:
        return 1.0 if not got_ids else 0.0
    if not got_ids:
        return 0.0
    common = len(got_ids & want_ids)
    if not common:
        return 0.0
    precision = common / len(got_ids)
    recall = common / len(want_ids)
    return 2 * precision * recall / (precision + recall)


def ids(hits):
    return [hit["id"] for hit in hits]


def key_of(spec):
    return (spec[ENTITY_KEY], spec[FLOOR_KEY], spec["since"], spec["limit"])


def test_batch_counts_clean_and_malformed():
    lines = make_lines(1600 + 11, 24) + bad_lines()[:5]
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == 5
    assert report["records"] == 24
    assert sum(report["reject_reasons"].values()) == 5


def test_payload_roundtrip_is_stable():
    lines = make_lines(1600 + 12, 60)
    state = pipeline.build(lines)
    data = index.serialize(state["index"])
    assert isinstance(data, bytes) and data
    assert len(data) <= 30000
    assert index.serialize(index.deserialize(data)) == data


def test_window_floor_and_limit():
    lines = crafted_lines()
    state = pipeline.build(lines)
    spec = {
        ENTITY_KEY: ENTITIES[2],
        FLOOR_KEY: LADDER[2],
        WINDOW_KEY: WINDOW_POINTS[2],
        "limit": 2,
    }
    answer = pipeline.search(state, spec)
    assert answer["ok"] is True
    got = [hit["id"] for hit in answer["hits"]]
    assert got == [3, 2]
    assert all(RANK[hit[RANK_KEY]] >= RANK[LADDER[2]] for hit in answer["hits"])


def test_repeat_conditions_and_summary():
    lines = make_lines(1600 + 13, 40)
    state = pipeline.build(lines)
    specs = [
        {
            ENTITY_KEY: ENTITIES[position % 3],
            FLOOR_KEY: LADDER[(position // 3) % len(LADDER)],
            WINDOW_KEY: WINDOW_POINTS[2],
            "limit": 3,
        }
        for position in range(6)
    ]
    first = [pipeline.search(state, spec)["hits"] for spec in specs]
    second = [pipeline.search(state, spec)["hits"] for spec in specs]
    assert first == second
    report = pipeline.summarize(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["cache_hits"] + report["cache_misses"] == 12
    assert report["version"] == VERSION


def test_invalid_lines_and_conditions_refused():
    noisy = bad_lines()[:5]
    state = pipeline.build(noisy)
    report = pipeline.summarize(state)
    assert report["accepted"] == 0
    assert report["rejected"] == 5
    assert report["records"] == 0
    before = (pipeline.text(state), index.serialize(state["index"]))
    bad_specs = [
        {
            ENTITY_KEY: ENTITIES[0].upper(),
            FLOOR_KEY: LADDER[0],
            WINDOW_KEY: WINDOW_POINTS[2],
            "limit": 5,
        },
        {
            ENTITY_KEY: ENTITIES[1],
            FLOOR_KEY: "retired",
            WINDOW_KEY: WINDOW_POINTS[2],
            "limit": 5,
        },
        {
            ENTITY_KEY: ENTITIES[1],
            FLOOR_KEY: LADDER[0],
            WINDOW_KEY: WINDOW_POINTS[2],
            "limit": 33,
        },
        "not a condition",
    ]
    for spec in bad_specs:
        answer = pipeline.search(state, spec)
        assert answer["ok"] is False
        assert isinstance(answer.get("reason"), str) and answer["reason"]
    assert (pipeline.text(state), index.serialize(state["index"])) == before
