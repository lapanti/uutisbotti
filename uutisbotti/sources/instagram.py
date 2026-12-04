"""Instagram professional account media through the Meta Graph API (Instagram API with Facebook
Login): GET /{ig-user-id}/media with the linked Facebook Page's access token.

Source config keys (besides the generic ones and those in `meta.py`):
    ig_user_id    the Instagram account's id, from GET /{page-id}?fields=instagram_business_account

The title is the caption's first sentence (`meta.split_text`), the excerpt the rest. The image is `media_url` (for an album,
its cover) or, for a video, `thumbnail_url`.
"""

from __future__ import annotations

from ..items import Item
from . import meta

FIELDS = "id,caption,permalink,timestamp,media_type,media_url,thumbnail_url"


def parse(data: list[dict], options: dict) -> list[Item]:
    length = int(options.get("excerpt_length", meta.DEFAULT_EXCERPT_LENGTH))
    items = []
    for media in data:
        if not media.get("id"):
            continue
        title, summary = meta.split_text(media.get("caption"), length)
        if media.get("media_type") == "VIDEO":
            image = media.get("thumbnail_url")
        else:
            image = media.get("media_url") or media.get("thumbnail_url")
        items.append(Item(
            id=media["id"],
            title=title,
            url=media.get("permalink") or "",
            summary=summary,
            published=meta.timestamp(media.get("timestamp")),
            categories=("Instagram",),
            image=image or None,
        ))
    return items


def fetch(options: dict) -> list[Item]:
    if not options.get("ig_user_id"):
        raise ValueError(f"source {options.get('id')!r}: instagram needs an ig_user_id")
    return parse(meta.graph_get(f"{options['ig_user_id']}/media", FIELDS, options), options)
