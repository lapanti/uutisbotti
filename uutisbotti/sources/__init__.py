"""Source types. Each maps a source config dict to a list of `Item`s.

A new type (e.g. a Facebook page or Instagram account through the Meta Graph API) is a module with a
`fetch(options) -> list[Item]` function registered below. Filtering, dedupe and posting are generic
and need no changes. Secrets such as a page token come from the environment, never from the config.
"""

from __future__ import annotations

from typing import Callable

from ..items import Item
from . import rss

FETCHERS: dict[str, Callable[[dict], list[Item]]] = {
    "rss": rss.fetch,
}


def fetch(options: dict) -> list[Item]:
    kind = options.get("type", "rss")
    if kind not in FETCHERS:
        raise ValueError(f"source {options.get('id')!r}: unknown type {kind!r}")
    return FETCHERS[kind](options)
