"""Which items have been handled, per source. Webhooks cannot read channel history, so this file is
the only memory; CI commits it back to the repository after each run."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

KEEP = 500  # per source; far more than any feed shows at once


class State:
    def __init__(self, seen: dict[str, list[str]] | None = None, blocked_since: dict[str, str] | None = None):
        self._seen = {source: list(ids) for source, ids in (seen or {}).items()}
        # ISO times. Kept apart from `_seen`: a source that was blocked before its first good fetch
        # must stay unknown, or its backlog would be posted instead of seeded.
        self._blocked_since = dict(blocked_since or {})

    @classmethod
    def load(cls, path: Path) -> "State":
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls({source: entry.get("seen", []) for source, entry in data.get("sources", {}).items()},
                   data.get("blocked_since"))

    def save(self, path: Path) -> None:
        data = {"sources": {source: {"seen": ids} for source, ids in sorted(self._seen.items())}}
        if self._blocked_since:
            data["blocked_since"] = dict(sorted(self._blocked_since.items()))
        # Write a sibling file and rename it over the old one: a run killed mid-write must not leave
        # a truncated state.json, which would stop every later run.
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)

    def knows(self, source: str) -> bool:
        return source in self._seen

    def seen(self, source: str, item_id: str) -> bool:
        return item_id in self._seen.get(source, ())

    def add_source(self, source: str) -> None:
        """Remember that a source has been seeded, even if its feed was empty."""
        self._seen.setdefault(source, [])

    def blocked(self, source: str, now: datetime) -> datetime:
        """Remember that a source is blocked. Returns when the block was first seen."""
        return datetime.fromisoformat(self._blocked_since.setdefault(source, now.isoformat(timespec="seconds")))

    def unblocked(self, source: str) -> None:
        self._blocked_since.pop(source, None)

    def mark(self, source: str, item_id: str) -> None:
        ids = self._seen.setdefault(source, [])
        if item_id in ids:
            return
        ids.append(item_id)  # in the order marked, so the cap drops the earliest
        del ids[:-KEEP]
