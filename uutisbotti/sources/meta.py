"""Shared helpers for the Meta Graph API source types (`facebook`, `instagram`).

The access token travels in the `access_token` query parameter, as in all of Meta's examples, so
the request URL is a secret: nothing here logs it, and errors carry only Graph's error code, type
and message (with the token redacted should Graph ever echo it).

Source config keys shared by both types:
    token_env      name of the environment variable holding the access token (required). The token
                   itself never goes in the config.
    api_version    Graph API version, default DEFAULT_API_VERSION
    limit          how many recent posts to read, default 25
    excerpt_length max characters of the excerpt, default 300
"""

from __future__ import annotations

import json
import os
import urllib.parse
from datetime import datetime

from ..http import HttpError, get
from ..text import trim

GRAPH = "https://graph.facebook.com"
DEFAULT_API_VERSION = "v27.0"  # current on 2026-12-03; Meta keeps each version for about two years
DEFAULT_LIMIT = 25
DEFAULT_EXCERPT_LENGTH = 300


def token(options: dict) -> str:
    name = options.get("token_env")
    if not name:
        raise ValueError(f"source {options.get('id')!r}: {options.get('type')} needs token_env")
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"source {options.get('id')!r}: environment variable {name} is not set")
    return value


def graph_get(path: str, fields: str, options: dict, fetch=None) -> list[dict]:
    """GET /{path}?fields=… and return its `data` list."""
    secret = token(options)
    query = urllib.parse.urlencode({
        "fields": fields,
        "limit": int(options.get("limit", DEFAULT_LIMIT)),
        "access_token": secret,
    })
    url = f"{GRAPH}/{options.get('api_version', DEFAULT_API_VERSION)}/{path}?{query}"
    try:
        body = (fetch or get)(url)
    except HttpError as error:
        raise HttpError(_describe_error(error, secret)) from None
    data = json.loads(body).get("data")
    if not isinstance(data, list):
        raise ValueError("Graph API response has no data list")
    return data


def _describe_error(error: HttpError, secret: str) -> str:
    """'GET failed: HTTP 400' plus Graph's own error, e.g. 'OAuthException 190: Error validating…'."""
    text = str(error)
    try:
        detail = json.loads(error.body or b"{}").get("error") or {}
    except (ValueError, AttributeError):
        detail = {}
    if detail:
        text += f" ({detail.get('type', '?')} {detail.get('code', '?')}: {detail.get('message', '')})"
    return text.replace(secret, "[token]") if secret else text


def split_text(text: str | None, length: int) -> tuple[str, str]:
    """(title, summary): the first non-empty line, trimmed, and the rest as the excerpt."""
    lines = [line.strip() for line in (text or "").splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return "", ""
    return lines[0], trim(" ".join(lines[1:]), length)


def timestamp(value: str | None) -> datetime | None:
    """Graph's '2026-12-03T06:00:19+0000'."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
