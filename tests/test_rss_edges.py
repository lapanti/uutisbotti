"""Feeds that are not as tidy as WordPress': missing fields, odd dates, broken XML."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from xml.etree.ElementTree import ParseError

from uutisbotti import sources
from uutisbotti.run import run
from uutisbotti.sources import rss
from uutisbotti.state import State

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
SOURCE = {"id": "esim", "type": "rss", "url": "https://example.org/feed/"}


def feed(*items: str) -> bytes:
    return f"<rss><channel>{''.join(items)}</channel></rss>".encode()


def item(guid="g1", link="https://example.org/a/", date="Wed, 03 Dec 2026 06:00:19 +0000", title="Otsikko"):
    parts = [f"<title>{title}</title>"]
    if guid is not None:
        parts.append(f"<guid>{guid}</guid>")
    if link is not None:
        parts.append(f"<link>{link}</link>")
    if date is not None:
        parts.append(f"<pubDate>{date}</pubDate>")
    return f"<item>{''.join(parts)}</item>"


class DateTest(unittest.TestCase):
    def published(self, date):
        return rss.parse(feed(item(date=date)), SOURCE)[0].published

    def test_offset_is_kept(self):
        self.assertEqual(self.published("Wed, 03 Dec 2026 08:00:19 +0200"),
                         datetime(2026, 12, 3, 6, 0, 19, tzinfo=timezone.utc))
        self.assertEqual(self.published("Wed, 03 Dec 2026 08:00:19 +0200").utcoffset(), timedelta(hours=2))

    def test_unknown_zone_is_read_as_utc(self):
        for date in ("Wed, 03 Dec 2026 06:00:19 -0000", "Wed, 03 Dec 2026 06:00:19",
                     "Wed, 03 Dec 2026 06:00:19 EEST", "Wed, 03 Dec 2026 06:00:19 GMT"):
            with self.subTest(date=date):
                self.assertEqual(self.published(date), datetime(2026, 12, 3, 6, 0, 19, tzinfo=timezone.utc))

    def test_missing_or_garbage_date_is_none(self):
        self.assertIsNone(rss.parse(feed(item(date=None)), SOURCE)[0].published)
        for date in ("", "eilen", "2026-12-03T06:00:19Z"):
            with self.subTest(date=date):
                self.assertIsNone(self.published(date))


class MissingFieldsTest(unittest.TestCase):
    def test_item_without_guid_or_link_is_dropped(self):
        parsed = rss.parse(feed(item(guid=None, link=None), item(guid="g2")), SOURCE)
        self.assertEqual([i.id for i in parsed], ["g2"])

    def test_guid_without_link(self):
        only = rss.parse(feed(item(link=None)), SOURCE)[0]
        self.assertEqual((only.id, only.url), ("g1", ""))

    def test_empty_channel(self):
        self.assertEqual(rss.parse(feed(), SOURCE), [])

    def test_entities_in_title(self):
        only = rss.parse(feed(item(title="Puisto &amp;amp; ranta")), SOURCE)[0]
        self.assertEqual(only.title, "Puisto & ranta")

    def test_malformed_xml_raises(self):
        with self.assertRaises(ParseError):
            rss.parse(b"<rss><channel><item>", SOURCE)

    def test_parse_error_shows_what_the_site_sent(self):
        page = b"<!DOCTYPE html>\n<html>\n<body>\n<p>Huoltokatko\n</body>\n</html>\n"
        with self.assertRaises(ParseError) as caught:
            rss.parse(page, SOURCE)
        message = str(caught.exception)
        self.assertIn("mismatched tag: line 5, column 2", message)
        self.assertIn(f"{len(page)} bytes", message)
        self.assertIn("starts '<!DOCTYPE html>", message)
        self.assertIn("lines 4-5: '<p>Huoltokatko' | '</body>'", message)
        self.assertEqual(caught.exception.position, (5, 2))

    def test_parse_error_snippets_are_short(self):
        with self.assertRaises(ParseError) as caught:
            rss.parse(b"<rss>" + b"x" * 1000 + b"</channel>", SOURCE)
        self.assertLess(len(str(caught.exception)), 400)
        self.assertIn(", line 1: '<rss>xxx", str(caught.exception))

    def test_fetch_needs_url(self):
        with self.assertRaises(ValueError):
            rss.fetch({"id": "esim", "type": "rss"})

    def test_fetch_uses_the_feed_url(self):
        with mock.patch.object(rss, "get", return_value=feed(item())) as get:
            self.assertEqual(len(rss.fetch(SOURCE)), 1)
        get.assert_called_once_with("https://example.org/feed/")

    def test_unknown_source_type(self):
        with self.assertRaises(ValueError):
            sources.fetch({"id": "x", "type": "gopher"})

    def test_type_defaults_to_rss(self):
        with mock.patch.dict(sources.FETCHERS, {"rss": lambda options: ["ok"]}):
            self.assertEqual(sources.fetch({"id": "x"}), ["ok"])


class RunWithOddFeedsTest(unittest.TestCase):
    """The decisions in run() must survive whatever the parser lets through."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.state = Path(self.dir.name) / "state.json"
        self.sent = []
        self.log = []

    def tearDown(self):
        self.dir.cleanup()

    def go(self, config, xml_by_source):
        def fetch(source):
            return rss.parse(xml_by_source[source["id"]], source)

        def send(url, message, files=None):
            self.sent.append(message)
            return {}

        return run(config, self.state, "https://hook.invalid", dry_run=False, seed=False, now=NOW,
                   fetch=fetch, send=send, fetch_page=lambda url: b"", log=self.log.append,
                   sleep=lambda seconds: None)

    def test_naive_and_missing_dates_post_in_order_without_crashing(self):
        State({"esim": []}).save(self.state)
        xml = feed(item(guid="ei-paivaa", date=None, title="Ei päivää"),
                   item(guid="naiivi", date="Wed, 03 Dec 2026 06:00:19 -0000", title="Naiivi"),
                   item(guid="vyohyke", date="Tue, 02 Dec 2026 06:00:19 +0200", title="Vyöhyke"))
        self.assertEqual(self.go({"sources": [SOURCE]}, {"esim": xml}), 0)
        titles = [m["embeds"][0]["title"] for m in self.sent]
        self.assertEqual(titles, ["Ei päivää", "Vyöhyke", "Naiivi"])  # undated first, then by time
        self.assertNotIn("timestamp", self.sent[0]["embeds"][0])

    def test_undated_item_is_not_age_filtered(self):
        State({"esim": []}).save(self.state)
        self.go({"sources": [SOURCE], "max_age_days": 1}, {"esim": feed(item(date=None))})
        self.assertEqual(len(self.sent), 1)

    def test_item_without_link_posts_without_embed_url(self):
        State({"esim": []}).save(self.state)
        self.go({"sources": [SOURCE]}, {"esim": feed(item(link=None))})
        self.assertNotIn("url", self.sent[0]["embeds"][0])

    def test_broken_feed_does_not_stop_the_other_sources(self):
        other = {**SOURCE, "id": "toinen"}
        State({"esim": [], "toinen": []}).save(self.state)
        code = self.go({"sources": [SOURCE, other]}, {"esim": b"<rss><channel><item>", "toinen": feed(item())})
        self.assertEqual(code, 1)
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(any(line.startswith("[esim] fetch failed") for line in self.log))
        self.assertTrue(State.load(self.state).seen("toinen", "g1"))


if __name__ == "__main__":
    unittest.main()
