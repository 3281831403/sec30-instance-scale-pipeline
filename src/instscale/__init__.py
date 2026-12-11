"""Instance scale pipeline.

Stages exchange plain dicts, and the shapes below are the contract; they do not
move between versions:

    Record = {"id": int, "at": int, "fleet": str, "replicas": int, "tier": str, "note": str}
    Hit    = {"id": int, "at": int, "fleet": str, "replicas": int, "tier": str}
    Spec   = {"fleet": str, "min_tier": str, "since": int, "limit": int}

<<RANK_DOC>>

A condition limit stops at 32, and an event time must sit inside
[1600000000, 1900000000].

Work is counted in abstract units: a stage charges for every item it examines.
A caller may hand in a meter; otherwise the stage charges a throw-away one, so
nothing depends on module level state and a replay costs the same every time.
"""

__all__ = ["Meter", "__version__"]

__version__ = "scale-2"
VERSION = "scale-2"

LADDER = ("edge", "core", "batch")
RANK = {name: position for position, name in enumerate(LADDER)}
ENTITY_KEY = "fleet"
MID_KEY = "replicas"
RANK_KEY = "tier"
FLOOR_KEY = "min_tier"
LIMIT_MAX = 32
POSITIONAL = ("id", "at", "fleet", "replicas", "tier")


class Meter:
    """Accumulates abstract work units."""

    __slots__ = ("ops",)

    def __init__(self):
        self.ops = 0

    def charge(self, units=1):
        units = int(units)
        if units > 0:
            self.ops += units

    def reset(self):
        self.ops = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Meter(ops=%d)" % self.ops
