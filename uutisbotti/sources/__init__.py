"""Source types. Each maps a source config dict to a list of `Item`s.

A new type is a module with a `fetch(options) -> list[Item]` function registered below. Filtering,
dedupe and posting are generic and need no changes. Secrets such as a page token come from the
environment (the config names the variable), never from the config itself.
"""

from __future__ import annotations

from typing import Callable

from ..items import Item
from . import facebook, instagram, rss

FETCHERS: dict[str, Callable[[dict], list[Item]]] = {
    "rss": rss.fetch,
    "facebook": facebook.fetch,
    "instagram": instagram.fetch,
}

# Whether to read the share image (og:image) from the item's page when the item has none. Off for
# Facebook and Instagram: their posts carry their own image, and their pages need a login.
PAGE_IMAGE_DEFAULT = {"rss": True}


def fetch(options: dict) -> list[Item]:
    kind = options.get("type", "rss")
    if kind not in FETCHERS:
        raise ValueError(f"source {options.get('id')!r}: unknown type {kind!r}")
    return FETCHERS[kind](options)


def page_image(options: dict) -> bool:
    """The source's `page_image` setting, or its type's default."""
    return bool(options.get("page_image", PAGE_IMAGE_DEFAULT.get(options.get("type", "rss"), False)))
