"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: eleven counters with no wall clock reading, which makes two replays of
the same batch render to the exact same text.  Rendering goes through sorted
keys, so reject reason ordering cannot depend on first sight either.
"""

from __future__ import annotations

import json

from . import VERSION


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    cache_stats = state["cache"].stats()
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "records": len(state["records"]),
        "fleets": len(state["index"]["postings"]),
        "peak_replicas": int(
            max((record["replicas"] for record in state["records"]), default=0)
        ),
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "version": VERSION,
    }


def render(report):
    """Render a summary as deterministic text."""
    return json.dumps(report, indent=1, sort_keys=True)
