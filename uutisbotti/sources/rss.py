"""RSS 2.0 source (e.g. a WordPress `/feed/`).

Source config keys (besides the generic `id`, `type`, `name`, `categories`):
    url               feed URL (required)
    excerpt_length    max characters of the excerpt, default 300
    drop_paragraphs   regexes; description paragraphs matching any are removed before the excerpt
                      is made. Default drops WordPress' "The post … first appeared on …" footer.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime

from ..http import get
from ..items import Item
from ..text import DEFAULT_DROP_PARAGRAPHS, html_to_text, trim

DEFAULT_EXCERPT_LENGTH = 300


def _text(element: ET.Element, tag: str) -> str:
    found = element.find(tag)
    return (found.text or "").strip() if found is not None else ""


def _date(value: str):
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    # "-0000", a missing zone or a named one ("EEST") parse as naive. RFC 2822 reads "-0000" as
    # UTC; assume it for the rest too, because naive and aware datetimes cannot be compared.
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def parse(xml: bytes, options: dict) -> list[Item]:
    """Parse an RSS 2.0 document into items, in feed order."""
    drop = options.get("drop_paragraphs", DEFAULT_DROP_PARAGRAPHS)
    length = int(options.get("excerpt_length", DEFAULT_EXCERPT_LENGTH))
    channel = ET.fromstring(xml).find("channel")
    if channel is None:
        raise ValueError("not an RSS 2.0 feed: no <channel>")
    items = []
    for node in channel.findall("item"):
        link = _text(node, "link")
        item_id = _text(node, "guid") or link
        if not item_id:
            continue  # nothing stable to remember it by
        items.append(Item(
            id=item_id,
            title=html_to_text(_text(node, "title")),
            url=link,
            summary=trim(html_to_text(_text(node, "description"), drop), length),
            published=_date(_text(node, "pubDate")),
            categories=tuple(c.text.strip() for c in node.findall("category") if c.text and c.text.strip()),
        ))
    return items


def fetch(options: dict) -> list[Item]:
    if not options.get("url"):
        raise ValueError(f"source {options.get('id')!r}: rss needs a url")
    return parse(get(options["url"]), options)
