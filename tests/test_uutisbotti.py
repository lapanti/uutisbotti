import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from uutisbotti import discord, http
from uutisbotti.http import HttpError, post_json
from uutisbotti.run import matching_category, run
from uutisbotti.sources import rss
from uutisbotti.state import KEEP, State
from uutisbotti.text import html_to_text, meta_image, trim

FIXTURE = (Path(__file__).parent / "fixtures" / "wordpress.xml").read_bytes()
JPEG = b"\xff\xd8\xff\xe0 fake jpeg"
PAGE = b"""<html><head>
<meta property="og:title" content="Tiedote" />
<meta property="og:image" content="https://example.org/kuva.jpg" />
<meta name="twitter:image" content="https://example.org/twitter.jpg" />
</head><body></body></html>"""
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
SOURCE = {"id": "esim", "type": "rss", "url": "https://example.org/feed/", "categories": ["Tiedotteet"]}


def items():
    return rss.parse(FIXTURE, SOURCE)


class ParseTest(unittest.TestCase):
    def test_fields(self):
        first = items()[0]
        self.assertEqual(first.id, "https://example.org/?p=103")
        self.assertEqual(first.title, "Tiedote: puisto – avataan")
        self.assertEqual(first.url, "https://example.org/2026/12/03/puisto/")
        self.assertEqual(first.published, datetime(2026, 12, 3, 6, 0, 19, tzinfo=timezone.utc))
        self.assertEqual(first.categories, ("Tiedotteet", "puisto"))

    def test_excerpt_drops_wordpress_footer_and_html(self):
        self.assertEqual(items()[0].summary, "Puisto avataan maanantaina & kaikki ovat tervetulleita.")

    def test_id_falls_back_to_link(self):
        self.assertEqual(items()[3].id, "https://example.org/2026/10/01/vanha/")

    def test_excerpt_length(self):
        short = rss.parse(FIXTURE, {**SOURCE, "excerpt_length": 20})[0].summary
        self.assertLessEqual(len(short), 20)
        self.assertTrue(short.endswith("…"))

    def test_not_rss(self):
        with self.assertRaises(ValueError):
            rss.parse(b"<feed/>", SOURCE)


class TextTest(unittest.TestCase):
    def test_trim_word_boundary(self):
        self.assertEqual(trim("yksi kaksi kolme", 12), "yksi kaksi…")
        self.assertEqual(trim("lyhyt", 12), "lyhyt")

    def test_meta_image(self):
        self.assertEqual(meta_image(PAGE.decode()), "https://example.org/kuva.jpg")
        reversed_attrs = '<meta content="https://e.org/a.png" name="twitter:image">'
        self.assertEqual(meta_image(reversed_attrs), "https://e.org/a.png")
        self.assertIsNone(meta_image('<meta property="og:image" content="/relative.png">'))
        self.assertIsNone(meta_image("<html></html>"))

    def test_drop_is_optional(self):
        text = html_to_text("<p>a</p><p>first appeared on b</p>", [])
        self.assertEqual(text, "a first appeared on b")


class FilterTest(unittest.TestCase):
    def test_label_is_the_configured_category_not_a_tag(self):
        aloite = items()[2]  # categories: Aloitteet, Tiedotteet
        self.assertEqual(matching_category(aloite, ["Tiedotteet"]), (True, "Tiedotteet"))
        self.assertEqual(matching_category(aloite, ["blogi", "aloitteet"]), (True, "aloitteet"))
        self.assertEqual(matching_category(items()[1], ["Tiedotteet"]), (False, None))

    def test_no_filter_passes_all(self):
        self.assertEqual(matching_category(items()[1], None), (True, "Blogi"))


class RunTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.state = Path(self.dir.name) / "state.json"
        self.sent = []
        self.files = []
        self.log = []

    def tearDown(self):
        self.dir.cleanup()

    def go(self, source=SOURCE, feed=None, **kwargs):
        config = {"webhook": {"username": "Botti", "color": "#2e7d32"}, "sources": [source], **kwargs.pop("config", {})}
        return run(config, self.state, "https://hook.invalid", now=NOW,
                   fetch=kwargs.pop("fetch", lambda s: feed if feed is not None else rss.parse(FIXTURE, s)),
                   send=self.fake_send, log=self.log.append,
                   **{"dry_run": False, "seed": False, "fetch_page": lambda url: PAGE, **kwargs})

    def fake_send(self, url, message, files=None):
        self.sent.append(message)
        self.files.append(files)
        return {"embeds": [{"image": {"width": 1600, "height": 1066}}]}

    def seed_without(self, *ids):
        State({"esim": [i.id for i in items() if i.id not in ids]}).save(self.state)

    def test_first_run_seeds_without_posting(self):
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.sent, [])
        self.assertEqual(len(json.loads(self.state.read_text())["sources"]["esim"]["seen"]), 4)
        self.assertEqual(self.go(), 0)  # nothing new on the second run either
        self.assertEqual(self.sent, [])

    def test_posts_new_matching_items_oldest_first_once(self):
        self.seed_without("https://example.org/?p=103", "https://example.org/?p=101")
        self.go()
        titles = [m["embeds"][0]["title"] for m in self.sent]
        self.assertEqual(titles, ["Aloite pyöräteistä", "Tiedote: puisto – avataan"])
        self.go()
        self.assertEqual(len(self.sent), 2)  # dedupe

    def test_filtered_items_are_remembered(self):
        self.seed_without("https://example.org/2026/12/01/blogi/")
        self.go()
        self.assertEqual(self.sent, [])
        # Adding Blogi to the filter later must not post the old blog backlog.
        self.go(source={**SOURCE, "categories": ["Tiedotteet", "Blogi"]})
        self.assertEqual(self.sent, [])

    def test_old_items_are_skipped(self):
        self.seed_without("https://example.org/2026/10/01/vanha/")
        self.go()
        self.assertEqual(self.sent, [])
        self.assertTrue(any("older than" in line for line in self.log))

    def test_per_run_limit_leaves_rest_for_next_run(self):
        self.seed_without("https://example.org/?p=103", "https://example.org/?p=101")
        self.go(config={"max_posts_per_run": 1})
        self.assertEqual(len(self.sent), 1)
        self.go(config={"max_posts_per_run": 1})
        self.assertEqual(len(self.sent), 2)

    def test_dry_run_posts_nothing_and_keeps_state(self):
        self.seed_without("https://example.org/?p=103")
        before = self.state.read_text()
        self.go(dry_run=True)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.state.read_text(), before)
        self.assertTrue(any("would post: Tiedote" in line for line in self.log))

    def test_seed_flag_marks_without_posting(self):
        self.seed_without("https://example.org/?p=103")
        self.go(seed=True)
        self.assertEqual(self.sent, [])
        self.assertTrue(State.load(self.state).seen("esim", "https://example.org/?p=103"))

    def test_failed_post_is_retried_next_run(self):
        self.seed_without("https://example.org/?p=103")

        def fail(url, message, files=None):
            raise RuntimeError("HTTP 500")

        config = {"sources": [SOURCE]}
        code = run(config, self.state, "x", dry_run=False, seed=False, now=NOW,
                   fetch=lambda s: rss.parse(FIXTURE, s), send=fail, fetch_page=lambda url: PAGE,
                   log=self.log.append)
        self.assertEqual(code, 1)
        self.go()
        self.assertEqual(len(self.sent), 1)

    def test_post_has_the_page_image(self):
        self.seed_without("https://example.org/?p=103")
        self.go()
        self.assertEqual(self.sent[0]["embeds"][0]["image"], {"url": "https://example.org/kuva.jpg"})

    def test_image_is_uploaded_as_attachment(self):
        self.seed_without("https://example.org/?p=103")
        self.go(fetch_page=lambda url: JPEG if url.endswith(".jpg") else PAGE)
        self.assertEqual(self.sent[0]["embeds"][0]["image"], {"url": "attachment://image.jpg"})
        self.assertEqual(self.files[0], [("image.jpg", JPEG, "image/jpeg")])

    def test_dry_run_reports_the_attachment(self):
        self.seed_without("https://example.org/?p=103")
        self.go(dry_run=True, fetch_page=lambda url: JPEG if url.endswith(".jpg") else PAGE)
        self.assertTrue(any(f"would attach image.jpg ({len(JPEG)} bytes)" in line for line in self.log))

    def test_page_failure_posts_without_image(self):
        self.seed_without("https://example.org/?p=103")

        def down(url):
            raise RuntimeError("HTTP 500")

        self.go(fetch_page=down)
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn("image", self.sent[0]["embeds"][0])

    def test_page_image_can_be_turned_off(self):
        self.seed_without("https://example.org/?p=103")
        self.go(source={**SOURCE, "page_image": False}, fetch_page=None)
        self.assertNotIn("image", self.sent[0]["embeds"][0])

    def test_fetch_failure_does_not_touch_state(self):
        self.seed_without()

        calls, waits = [], []

        def broken(source):
            calls.append(source["id"])
            raise RuntimeError("down")

        before = self.state.read_text()
        code = run({"sources": [SOURCE]}, self.state, "x", dry_run=False, seed=False, now=NOW,
                   fetch=broken, send=None, log=self.log.append, sleep=waits.append)
        self.assertEqual(code, 1)
        self.assertEqual(self.state.read_text(), before)
        self.assertEqual(len(calls), 3)  # retried before giving up
        self.assertEqual(len(waits), 2)
        self.assertIn("[esim] fetch failed: down", self.log)

    def test_fetch_that_fails_once_is_retried(self):
        self.seed_without("https://example.org/?p=103")
        answers = [RuntimeError("mismatched tag: line 93, column 2")]

        def flaky(source):
            if answers:
                raise answers.pop()
            return rss.parse(FIXTURE, source)

        waits = []
        self.assertEqual(self.go(fetch=flaky, sleep=waits.append), 0)
        self.assertEqual(waits, [20])
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(any("fetch failed" in line for line in self.log))


class PayloadTest(unittest.TestCase):
    def test_embed(self):
        message = discord.payload(items()[0], "Tiedotteet", "Yhdistys",
                                  {"username": "Botti", "avatar_url": "https://a/b.png", "color": "#2e7d32"})
        embed = message["embeds"][0]
        self.assertEqual(embed["title"], "Tiedote: puisto – avataan")
        self.assertEqual(embed["url"], "https://example.org/2026/12/03/puisto/")
        self.assertEqual(embed["footer"], {"text": "Tiedotteet"})
        self.assertEqual(embed["timestamp"], "2026-12-03T06:00:19+00:00")
        self.assertEqual(embed["color"], 0x2E7D32)
        self.assertEqual(embed["author"], {"name": "Yhdistys"})
        self.assertEqual(message["username"], "Botti")
        self.assertEqual(message["allowed_mentions"], {"parse": []})


class ImageFileTest(unittest.TestCase):
    def test_types_from_magic_bytes(self):
        self.assertEqual(discord.image_file(JPEG)[0::2], ("image.jpg", "image/jpeg"))
        self.assertEqual(discord.image_file(b"\x89PNG\r\n")[0], "image.png")
        self.assertEqual(discord.image_file(b"RIFF\0\0\0\0WEBPVP8")[0], "image.webp")
        self.assertIsNone(discord.image_file(PAGE))
        self.assertIsNone(discord.image_file(b""))
        self.assertIsNone(discord.image_file(b"\xff\xd8\xff" + b"0" * discord.MAX_IMAGE_BYTES))


class HttpTest(unittest.TestCase):
    def test_multipart_body(self):
        captured = {}

        def fake_post(url, body, content_type):
            captured.update(url=url, body=body, type=content_type)
            return b'{"id": "1"}'

        original = http.post
        http.post = fake_post
        try:
            sent = discord.send("https://hook.invalid/x", {"embeds": [{}]}, [("image.jpg", JPEG, "image/jpeg")])
        finally:
            http.post = original
        self.assertEqual(sent, {"id": "1"})
        self.assertEqual(captured["url"], "https://hook.invalid/x?wait=true")
        boundary = captured["type"].split("boundary=")[1]
        self.assertIn(f"--{boundary}\r\nContent-Disposition: form-data; name=\"payload_json\"".encode(), captured["body"])
        self.assertIn(b'name="files[0]"; filename="image.jpg"\r\nContent-Type: image/jpeg\r\n\r\n' + JPEG, captured["body"])
        self.assertTrue(captured["body"].endswith(f"--{boundary}--\r\n".encode()))

    def test_errors_never_quote_the_webhook_url(self):
        for url in ("discord.invalid/api/webhooks/SECRET", "https://x.invalid/SECRET\nmore"):
            with self.assertRaises(HttpError) as caught:
                post_json(url, {})
            self.assertNotIn("SECRET", str(caught.exception))


class StateTest(unittest.TestCase):
    def test_cap_drops_oldest(self):
        state = State()
        for n in range(KEEP + 5):
            state.mark("s", str(n))
        self.assertTrue(state.seen("s", str(KEEP + 4)))
        self.assertFalse(state.seen("s", "0"))


if __name__ == "__main__":
    unittest.main()
