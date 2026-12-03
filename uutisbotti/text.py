"""HTML-to-excerpt cleanup shared by source types."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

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


class _MetaImage(HTMLParser):
    """Collects og:image / twitter:image from <meta> tags, in either attribute order."""

    KEYS = ("og:image:secure_url", "og:image", "twitter:image")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        a = {k: (v or "") for k, v in attrs}
        key = (a.get("property") or a.get("name") or "").strip().lower()
        content = a.get("content", "").strip()
        if key in self.KEYS and content.startswith("https://"):
            self.found.setdefault(key, content)


def meta_image(page: str) -> str | None:
    """The page's share image (og:image), or None."""
    parser = _MetaImage()
    parser.feed(page)
    return next((parser.found[k] for k in _MetaImage.KEYS if k in parser.found), None)


def trim(text: str, limit: int) -> str:
    """Cut to at most `limit` characters on a word boundary, ending with an ellipsis when cut."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(" ,.;:–-") + "…"
