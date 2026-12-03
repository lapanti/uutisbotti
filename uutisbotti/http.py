"""Minimal HTTP helpers on the standard library.

Error messages never include the request URL: the webhook URL is a secret and the CI log is public.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

USER_AGENT = "uutisbotti/1.0"
TIMEOUT = 30


class HttpError(Exception):
    pass


def get(url: str) -> bytes:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise HttpError(f"GET failed: HTTP {error.code}") from None
    except (urllib.error.URLError, TimeoutError) as error:
        raise HttpError(f"GET failed: {getattr(error, 'reason', error)}") from None
    except Exception as error:
        raise HttpError(f"GET failed: {type(error).__name__}") from None


def post_json(url: str, payload: dict, retries: int = 3) -> None:
    """POST JSON, waiting out Discord's 429 rate limits."""
    body = json.dumps(payload).encode()
    for _ in range(retries + 1):
        try:
            request = urllib.request.Request(url, data=body, method="POST", headers={
                "User-Agent": USER_AGENT, "Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=TIMEOUT):
                return
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise HttpError(f"POST failed: HTTP {error.code}") from None
            try:
                wait = float(json.loads(error.read() or b"{}").get("retry_after", 1))
            except ValueError:
                wait = 1.0
            time.sleep(min(wait, 60) + 0.5)
        except (urllib.error.URLError, TimeoutError) as error:
            raise HttpError(f"POST failed: {getattr(error, 'reason', error)}") from None
        except Exception as error:  # e.g. ValueError/InvalidURL quote the URL: name the type only
            raise HttpError(f"POST failed: {type(error).__name__}") from None
    raise HttpError("POST failed: still rate limited")
