"""HTML-to-excerpt cleanup shared by source types."""

from __future__ import annotations

import html
import re

# WordPress appends "The post <title> first appeared on <site>." (or "appeared first on").
DEFAULT_DROP_PARAGRAPHS = [r"(first appeared on|appeared first on)"]

_PARAGRAPH = re.compile(r"<p\b[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


def html_to_text(fragment: str, drop_paragraphs: list[str] | None = None) -> str:
    """Strip tags and entities. Paragraphs matching any `drop_paragraphs` regex are removed first."""
    patterns = [re.compile(p, re.IGNORECASE) for p in (drop_paragraphs or [])]
    if patterns:
        def keep_or_drop(match: re.Match[str]) -> str:
            body = match.group(1)
            return "" if any(p.search(body) for p in patterns) else f"{body}\n"

        fragment = _PARAGRAPH.sub(keep_or_drop, fragment)
    text = html.unescape(_TAG.sub(" ", fragment))
    return _SPACE.sub(" ", text).strip()


def trim(text: str, limit: int) -> str:
    """Cut to at most `limit` characters on a word boundary, ending with an ellipsis when cut."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(" ,.;:–-") + "…"
