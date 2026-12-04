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
import re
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


_SENTENCE_END = re.compile(r"[.!?…]+[\"”’)]*\s+")
MIN_TITLE = 30  # a shorter opening ("Mitä kuuluu Kirkkonummi?", "Hei jäsen!") takes the next sentence too


def first_sentence(line: str) -> tuple[str, str]:
    """(first sentence, rest). A sentence ends at . ! ? or … followed by space and a capital letter
    or a digit, so dates such as '14.11. lukio' and times such as 'klo 17.30' don't end one."""
    for match in _SENTENCE_END.finditer(line):
        following = line[match.end():match.end() + 1]
        title = line[:match.end()].rstrip()
        if (following.isupper() or following.isdigit()) and len(title) >= MIN_TITLE:
            return title, line[match.end():]
    return line, ""


def split_text(text: str | None, length: int) -> tuple[str, str]:
    """(title, summary): the first sentence of the first non-empty line, and the rest as the excerpt.
    Posts often open with a whole paragraph on one line, which is too long for a title."""
    lines = [line.strip() for line in (text or "").splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return "", ""
    title, rest = first_sentence(lines[0])
    return title, trim(" ".join([rest, *lines[1:]]).strip(), length)


def timestamp(value: str | None) -> datetime | None:
    """Graph's '2026-12-03T06:00:19+0000'."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
