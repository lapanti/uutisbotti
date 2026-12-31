"""A site that answers with an HTML page instead of its feed: tolerated for a day, then a failure."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.etree.ElementTree import ParseError

from uutisbotti.run import BLOCK_TOLERANCE, run
from uutisbotti.sources import rss
from uutisbotti.state import State

START = datetime(2026, 12, 28, 15, 47, tzinfo=timezone.utc)
BLOCK_PAGE = b'<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="utf8">\n  <title>Hetki</title>\n</head>'
FEED = (b'<rss version="2.0"><channel><item><title>Uusi</title><guid>g1</guid>'
        b'<pubDate>Mon, 28 Dec 2026 06:00:00 +0000</pubDate></item></channel></rss>')


class DetectTest(unittest.TestCase):
    def test_html_page_is_recognised_and_its_title_logged(self):
        for page in (BLOCK_PAGE, b"\xef\xbb\xbf\n" + BLOCK_PAGE, b"<HTML><title>Hetki</title><br></HTML>"):
            with self.subTest(page=page):
                with self.assertRaisesRegex(rss.HtmlInsteadOfFeed, "title 'Hetki'"):
                    rss.parse(page, {})

    def test_page_without_title(self):
        with self.assertRaisesRegex(rss.HtmlInsteadOfFeed, "title none"):
            rss.parse(b"<!doctype html><br>", {})

    def test_cut_off_feed_is_an_ordinary_parse_error(self):
        with self.assertRaises(ParseError) as caught:
            rss.parse(FEED[:-20], {})
        self.assertNotIsInstance(caught.exception, rss.HtmlInsteadOfFeed)


class BlockedRunTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "state.json"
        State({"a": ["old"]}).save(self.path)
        self.sent = []

    def go(self, pages, after=timedelta(0), dry_run=False, seed=False):
        config = {"sources": [{"id": sid, "type": "rss", "page_image": False} for sid in pages]}
        return run(config, self.path, "https://example.org/hook", dry_run=dry_run, seed=seed, now=START + after,
                   fetch=lambda source: rss.parse(pages[source["id"]], source),
                   send=lambda url, message, files=None: self.sent.append(message),
                   log=lambda line: None, sleep=lambda seconds: None)

    def data(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_short_block_passes_and_keeps_the_first_time(self):
        self.assertEqual(self.go({"a": BLOCK_PAGE}), 0)
        self.assertEqual(self.go({"a": BLOCK_PAGE}, after=timedelta(hours=5)), 0)
        self.assertEqual(self.data(), {"sources": {"a": {"seen": ["old"]}},
                                       "blocked_since": {"a": "2026-12-28T15:47:00+00:00"}})

    def test_long_block_fails(self):
        self.go({"a": BLOCK_PAGE})
        self.assertEqual(self.go({"a": BLOCK_PAGE}, after=BLOCK_TOLERANCE), 1)

    def test_good_fetch_clears_the_block_and_posts_what_was_missed(self):
        self.go({"a": BLOCK_PAGE})
        self.assertEqual(self.go({"a": FEED}, after=timedelta(hours=5)), 0)
        self.assertEqual(self.data(), {"sources": {"a": {"seen": ["old", "g1"]}}})
        self.assertEqual(len(self.sent), 1)
        # A new block starts its own day.
        self.assertEqual(self.go({"a": BLOCK_PAGE}, after=timedelta(days=3)), 0)

    def test_seed_run_that_gets_no_feed_fails(self):
        self.assertEqual(self.go({"a": BLOCK_PAGE}, seed=True), 1)

    def test_source_blocked_on_its_first_run_fails_and_is_still_seeded_later(self):
        self.assertEqual(self.go({"new": BLOCK_PAGE}), 1)  # perhaps a wrong URL
        self.assertEqual(self.go({"new": FEED}), 0)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.data()["sources"]["new"]["seen"], ["g1"])

    def test_dry_run_leaves_the_state_alone(self):
        before = self.path.read_bytes()
        self.assertEqual(self.go({"a": BLOCK_PAGE}, dry_run=True), 0)
        self.assertEqual(self.path.read_bytes(), before)

    def test_other_sources_still_post(self):
        State({"a": ["old"], "b": ["old"]}).save(self.path)
        self.assertEqual(self.go({"a": BLOCK_PAGE, "b": FEED}), 0)
        self.assertEqual(len(self.sent), 1)

    def test_other_errors_fail_at_once(self):
        before = self.path.read_bytes()
        self.assertEqual(self.go({"a": FEED[:-20]}), 1)
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
