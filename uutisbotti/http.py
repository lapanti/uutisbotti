"""Minimal HTTP helpers on the standard library.

Error messages never include the request URL: the webhook URL is a secret and the CI log is public.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid

USER_AGENT = "uutisbotti/1.0"
TIMEOUT = 30


class HttpError(Exception):
    """The message is safe to log. `body` is the error response, for callers that can parse it
    (e.g. the Graph API's JSON error); it is never part of the message."""

    def __init__(self, message: str, body: bytes = b""):
        super().__init__(message)
        self.body = body


def _error_body(error: urllib.error.HTTPError) -> bytes:
    try:
        return error.read(64 * 1024)
    except Exception:
        return b""


def get(url: str) -> bytes:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        with error:  # read the body (Graph's JSON error), then close the connection
            raise HttpError(f"GET failed: HTTP {error.code}", _error_body(error)) from None
    except (urllib.error.URLError, TimeoutError) as error:
        raise HttpError(f"GET failed: {getattr(error, 'reason', error)}") from None
    except Exception as error:
        raise HttpError(f"GET failed: {type(error).__name__}") from None


def post_json(url: str, payload: dict) -> bytes:
    return post(url, json.dumps(payload).encode(), "application/json")


def post_multipart(url: str, payload: dict, files: list[tuple[str, bytes, str]]) -> bytes:
    """Discord's upload format: a `payload_json` part and one `files[n]` part per (name, data, type)."""
    boundary = "uutisbotti-" + uuid.uuid4().hex
    parts = [('name="payload_json"', "application/json", json.dumps(payload).encode())]
    for n, (name, data, content_type) in enumerate(files):
        parts.append((f'name="files[{n}]"; filename="{name}"', content_type, data))
    body = b"".join(
        f"--{boundary}\r\nContent-Disposition: form-data; {disposition}\r\n"
        f"Content-Type: {content_type}\r\n\r\n".encode() + data + b"\r\n"
        for disposition, content_type, data in parts
    ) + f"--{boundary}--\r\n".encode()
    return post(url, body, f"multipart/form-data; boundary={boundary}")


def post(url: str, body: bytes, content_type: str, retries: int = 3) -> bytes:
    """POST, waiting out Discord's 429 rate limits. Returns the response body."""
    for _ in range(retries + 1):
        try:
            request = urllib.request.Request(url, data=body, method="POST", headers={
                "User-Agent": USER_AGENT, "Content-Type": content_type})
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            with error:
                if error.code != 429:
                    raise HttpError(f"POST failed: HTTP {error.code}") from None
                reply = error.read()
            try:
                wait = float(json.loads(reply or b"{}").get("retry_after", 1))
            except (ValueError, TypeError, AttributeError):  # not JSON, not an object, not a number
                wait = 1.0
            if not wait >= 0:  # negative or NaN would make sleep() raise
                wait = 1.0
            time.sleep(min(wait, 60) + 0.5)
        except (urllib.error.URLError, TimeoutError) as error:
            raise HttpError(f"POST failed: {getattr(error, 'reason', error)}") from None
        except Exception as error:  # e.g. ValueError/InvalidURL quote the URL: name the type only
            raise HttpError(f"POST failed: {type(error).__name__}") from None
    raise HttpError("POST failed: still rate limited")
