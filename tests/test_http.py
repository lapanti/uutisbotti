"""HTTP helpers, with urllib patched out: rate limits, error messages, the upload body."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from uutisbotti import discord, http
from uutisbotti.http import HttpError

SECRET_URL = "https://discord.com/api/webhooks/123/SECRET-TOKEN"


def response(body=b""):
    resp = mock.MagicMock()
    resp.__enter__.return_value.read.return_value = body
    return resp


def http_error(code, body=b""):
    return urllib.error.HTTPError(SECRET_URL, code, "error", {}, io.BytesIO(body))


class PatchedUrlopen(unittest.TestCase):
    def setUp(self):
        urlopen = mock.patch("urllib.request.urlopen")
        sleep = mock.patch("uutisbotti.http.time.sleep")
        self.urlopen = urlopen.start()
        self.sleep = sleep.start()
        self.addCleanup(urlopen.stop)
        self.addCleanup(sleep.stop)

    def assert_safe(self, caught):
        """The message must not show the URL, and neither may a chained exception in a traceback."""
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertIsNone(caught.exception.__cause__)


class RateLimitTest(PatchedUrlopen):
    def test_waits_out_a_429_then_succeeds(self):
        self.urlopen.side_effect = [http_error(429, b'{"retry_after": 0.1}'), response(b"ok")]
        self.assertEqual(http.post(SECRET_URL, b'{"embeds": []}', "application/json"), b"ok")
        self.sleep.assert_called_once_with(0.6)
        sent = [call.args[0].data for call in self.urlopen.call_args_list]
        self.assertEqual(sent, [b'{"embeds": []}', b'{"embeds": []}'])  # the retry resends the message

    def test_long_waits_are_capped(self):
        self.urlopen.side_effect = [http_error(429, b'{"retry_after": 3600}'), response(b"ok")]
        http.post(SECRET_URL, b"{}", "application/json")
        self.sleep.assert_called_once_with(60.5)

    def test_unreadable_retry_after_waits_one_second(self):
        for body in (b"<html>", b"[]", b'{"retry_after": null}', b'{"retry_after": "NaN"}',
                     b'{"retry_after": -5}', b""):
            with self.subTest(body=body):
                self.sleep.reset_mock()
                self.urlopen.side_effect = [http_error(429, body), response(b"ok")]
                self.assertEqual(http.post(SECRET_URL, b"{}", "application/json"), b"ok")
                self.sleep.assert_called_once_with(1.5)

    def test_gives_up_after_the_retries(self):
        self.urlopen.side_effect = [http_error(429, b'{"retry_after": 0}') for _ in range(4)]
        with self.assertRaises(HttpError) as caught:
            http.post(SECRET_URL, b"{}", "application/json", retries=3)
        self.assertEqual(str(caught.exception), "POST failed: still rate limited")
        self.assertEqual(self.urlopen.call_count, 4)

    def test_other_errors_are_not_retried(self):
        self.urlopen.side_effect = [http_error(500)]
        with self.assertRaises(HttpError) as caught:
            http.post(SECRET_URL, b"{}", "application/json")
        self.assertEqual(str(caught.exception), "POST failed: HTTP 500")
        self.sleep.assert_not_called()
        self.assert_safe(caught)


class ErrorMessageTest(PatchedUrlopen):
    """The webhook URL is a secret and the Actions log is public."""

    FAILURES = [
        (lambda: http_error(404), "HTTP 404"),
        (lambda: urllib.error.URLError("Name or service not known"), "Name or service not known"),
        (lambda: TimeoutError("timed out"), "timed out"),
        (lambda: ValueError(f"unknown url type: {SECRET_URL!r}"), "ValueError"),
    ]

    def test_post(self):
        for make, expected in self.FAILURES:
            with self.subTest(expected=expected):
                self.urlopen.side_effect = [make()]
                with self.assertRaises(HttpError) as caught:
                    http.post_json(SECRET_URL, {})
                self.assertEqual(str(caught.exception), f"POST failed: {expected}")
                self.assert_safe(caught)

    def test_get(self):
        for make, expected in self.FAILURES:
            with self.subTest(expected=expected):
                self.urlopen.side_effect = [make()]
                with self.assertRaises(HttpError) as caught:
                    http.get(SECRET_URL)
                self.assertEqual(str(caught.exception), f"GET failed: {expected}")
                self.assert_safe(caught)

    def test_get_returns_body_and_sends_user_agent(self):
        self.urlopen.return_value = response(b"<rss/>")
        self.assertEqual(http.get("https://example.org/feed/"), b"<rss/>")
        request = self.urlopen.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), http.USER_AGENT)


class MultipartTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("uutisbotti.http.post", return_value=b"{}")
        self.post = patcher.start()
        self.addCleanup(patcher.stop)

    def body(self, payload, files):
        http.post_multipart("https://hook.invalid", payload, files)
        url, body, content_type = self.post.call_args.args
        self.assertTrue(content_type.startswith("multipart/form-data; boundary=uutisbotti-"))
        boundary = content_type.split("boundary=")[1].encode()
        self.assertNotIn(boundary, b"".join(data for _, data, _ in files))
        return boundary, body

    def test_parts(self):
        png = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
        boundary, body = self.body({"content": "hyvää päivää"}, [("a.jpg", b"\xff\xd8\xff", "image/jpeg"),
                                                                ("b.png", png, "image/png")])
        parts = body.split(b"--" + boundary)
        self.assertEqual(parts[0], b"")
        self.assertEqual(parts[-1], b"--\r\n")
        self.assertEqual(len(parts), 5)  # leading empty, payload_json, two files, closing
        head, payload = parts[1].split(b"\r\n\r\n", 1)
        self.assertIn(b'name="payload_json"', head)
        self.assertIn(b"Content-Type: application/json", head)
        self.assertEqual(json.loads(payload.removesuffix(b"\r\n")), {"content": "hyvää päivää"})
        head, data = parts[3].split(b"\r\n\r\n", 1)
        self.assertIn(b'name="files[1]"; filename="b.png"', head)
        self.assertEqual(data, png + b"\r\n")  # binary data survives as is

    def test_boundary_differs_per_message(self):
        first, _ = self.body({}, [("a.jpg", b"x", "image/jpeg")])
        second, _ = self.body({}, [("a.jpg", b"x", "image/jpeg")])
        self.assertNotEqual(first, second)


class SendTest(unittest.TestCase):
    def test_wait_is_appended_to_an_existing_query(self):
        with mock.patch("uutisbotti.discord.post_json", return_value=b"{}") as post:
            discord.send("https://hook.invalid/x?thread_id=9", {"embeds": []})
        self.assertEqual(post.call_args.args[0], "https://hook.invalid/x?thread_id=9&wait=true")

    def test_without_files_posts_json(self):
        with mock.patch("uutisbotti.discord.post_json", return_value=b'{"id": "1"}') as post, \
                mock.patch("uutisbotti.discord.post_multipart") as multipart:
            self.assertEqual(discord.send("https://hook.invalid/x", {"embeds": []}), {"id": "1"})
        post.assert_called_once()
        multipart.assert_not_called()

    def test_unreadable_reply_is_empty(self):
        for body in (b"", b"<html>"):
            with self.subTest(body=body), mock.patch("uutisbotti.discord.post_json", return_value=body):
                self.assertEqual(discord.send("https://hook.invalid/x", {}), {})


if __name__ == "__main__":
    unittest.main()
