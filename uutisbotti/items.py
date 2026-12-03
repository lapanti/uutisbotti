"""The normalized item every source type returns."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Item:
    """One post from a source. `id` is what dedupe remembers, so it must be stable across fetches."""

    id: str
    title: str
    url: str
    summary: str  # plain text, already cleaned and trimmed
    published: datetime | None  # timezone-aware when known
    categories: tuple[str, ...] = field(default_factory=tuple)
    image: str | None = None  # shown large under the embed
    links: tuple[str, ...] = field(default_factory=tuple)  # URLs the post shares, for skip_links_to
