"""Facebook Page posts through the Meta Graph API: GET /{page-id}/posts with a Page access token.

Source config keys (besides the generic ones and those in `meta.py`):
    page_id    the Page's numeric id (required)

The title is the post's first sentence (`meta.split_text`), the excerpt the rest. `links` holds the shared links' real
targets (`unshimmed_url`, i.e. not the l.facebook.com redirect), so `skip_links_to` can drop posts
that only share an article the RSS source already posts.
"""

from __future__ import annotations

import urllib.parse

from ..items import Item
from . import meta

FIELDS = "id,message,permalink_url,created_time,full_picture,attachments{url,unshimmed_url,title}"


def _unshim(url: str) -> str:
    """https://l.facebook.com/l.php?u=<target>&… → <target>; other URLs unchanged."""
    parts = urllib.parse.urlsplit(url)
    if (parts.hostname or "").casefold() in ("l.facebook.com", "lm.facebook.com"):
        target = urllib.parse.parse_qs(parts.query).get("u")
        if target:
            return target[0]
    return url


def parse(data: list[dict], options: dict) -> list[Item]:
    length = int(options.get("excerpt_length", meta.DEFAULT_EXCERPT_LENGTH))
    items = []
    for post in data:
        if not post.get("id"):
            continue
        attachments = (post.get("attachments") or {}).get("data") or []
        title, summary = meta.split_text(post.get("message"), length)
        if not title:  # a bare share: fall back to the shared item's title
            title = next((a["title"].strip() for a in attachments if (a.get("title") or "").strip()), "")
        items.append(Item(
            id=post["id"],
            title=title,
            url=post.get("permalink_url") or f"https://www.facebook.com/{post['id']}",
            summary=summary,
            published=meta.timestamp(post.get("created_time")),
            categories=("Facebook",),
            image=post.get("full_picture") or None,
            links=tuple(_unshim(link) for a in attachments if (link := a.get("unshimmed_url") or a.get("url"))),
        ))
    return items


def fetch(options: dict) -> list[Item]:
    if not options.get("page_id"):
        raise ValueError(f"source {options.get('id')!r}: facebook needs a page_id")
    return parse(meta.graph_get(f"{options['page_id']}/posts", FIELDS, options), options)
