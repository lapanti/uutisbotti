"""Discord webhook payloads."""

from __future__ import annotations

from .http import post_json
from .items import Item
from .text import trim

# Discord limits: embed title 256, description 4096, footer 2048, author name 256.


def _color(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    return int(str(value).lstrip("#"), 16)


def payload(item: Item, label: str | None, source_name: str | None, webhook: dict) -> dict:
    """One message with one embed: linked title, excerpt, category in the footer and the post date
    as the embed timestamp (Discord shows it in each reader's own time zone)."""
    embed: dict = {"title": trim(item.title, 256) or item.url, "url": item.url}
    if item.summary:
        embed["description"] = trim(item.summary, 4096)
    if label:
        embed["footer"] = {"text": trim(label, 2048)}
    if item.published is not None:
        embed["timestamp"] = item.published.isoformat()
    if item.image:
        embed["image"] = {"url": item.image}
    if source_name:
        embed["author"] = {"name": trim(source_name, 256)}
    color = _color(webhook.get("color"))
    if color is not None:
        embed["color"] = color
    message: dict = {"embeds": [embed], "allowed_mentions": {"parse": []}}
    if webhook.get("username"):
        message["username"] = webhook["username"]
    if webhook.get("avatar_url"):
        message["avatar_url"] = webhook["avatar_url"]
    return message


def send(webhook_url: str, message: dict) -> None:
    post_json(webhook_url, message)
