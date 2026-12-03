"""Which items have been handled, per source. Webhooks cannot read channel history, so this file is
the only memory; CI commits it back to the repository after each run."""

from __future__ import annotations

import json
from pathlib import Path

KEEP = 500  # per source; far more than any feed shows at once


class State:
    def __init__(self, seen: dict[str, list[str]] | None = None):
        self._seen = {source: list(ids) for source, ids in (seen or {}).items()}

    @classmethod
    def load(cls, path: Path) -> "State":
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls({source: entry.get("seen", []) for source, entry in data.get("sources", {}).items()})

    def save(self, path: Path) -> None:
        data = {"sources": {source: {"seen": ids} for source, ids in sorted(self._seen.items())}}
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def knows(self, source: str) -> bool:
        return source in self._seen

    def seen(self, source: str, item_id: str) -> bool:
        return item_id in self._seen.get(source, ())

    def add_source(self, source: str) -> None:
        """Remember that a source has been seeded, even if its feed was empty."""
        self._seen.setdefault(source, [])

    def mark(self, source: str, item_id: str) -> None:
        ids = self._seen.setdefault(source, [])
        if item_id in ids:
            return
        ids.append(item_id)  # in the order marked, so the cap drops the earliest
        del ids[:-KEEP]
