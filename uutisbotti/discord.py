"""Discord webhook payloads."""

from __future__ import annotations

import json

from .http import post_json, post_multipart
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
    embed: dict = {"title": trim(item.title, 256) or item.url}
    if item.url:  # Discord rejects the whole message for an empty url, so leave it out
        embed["url"] = item.url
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


MAX_IMAGE_BYTES = 8 * 1024 * 1024  # Discord allows 10 MB per upload on servers without boosts
_IMAGE_TYPES = [(b"\xff\xd8\xff", "jpg", "image/jpeg"), (b"\x89PNG", "png", "image/png"),
                (b"GIF8", "gif", "image/gif")]


def image_file(data: bytes) -> tuple[str, bytes, str] | None:
    """(filename, data, content type) for an upload, or None if `data` is not a usable image.
    The type comes from the file's first bytes, not from headers or the URL."""
    if not data or len(data) > MAX_IMAGE_BYTES:
        return None
    for magic, extension, content_type in _IMAGE_TYPES:
        if data.startswith(magic):
            return f"image.{extension}", data, content_type
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image.webp", data, "image/webp"
    return None


def attach(message: dict, file: tuple[str, bytes, str]) -> dict:
    """Point the embed image at the uploaded file instead of the site. Discord cannot always fetch
    images from a site itself (some hosts block its servers), but the bot can."""
    embed = {**message["embeds"][0], "image": {"url": f"attachment://{file[0]}"}}
    return {**message, "embeds": [embed]}


def send(webhook_url: str, message: dict, files: list[tuple[str, bytes, str]] | None = None) -> dict:
    """Post and return Discord's copy of the message (`wait=true`)."""
    url = webhook_url + ("&" if "?" in webhook_url else "?") + "wait=true"
    body = post_multipart(url, message, files) if files else post_json(url, message)
    try:
        return json.loads(body or b"{}")
    except ValueError:
        return {}
