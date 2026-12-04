import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from uutisbotti import sources
from uutisbotti.http import HttpError
from uutisbotti.run import run
from uutisbotti.sources import facebook, instagram, meta
from uutisbotti.state import State

FIXTURES = Path(__file__).parent / "fixtures"
FB_JSON = (FIXTURES / "facebook.json").read_bytes()
IG_JSON = (FIXTURES / "instagram.json").read_bytes()
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
SECRET = "EAAtesttoken123"
FB = {"id": "fb", "type": "facebook", "page_id": "111", "token_env": "UUTISBOTTI_TEST_TOKEN",
      "skip_links_to": ["kirkkonummenvihreat.fi"]}
IG = {"id": "ig", "type": "instagram", "ig_user_id": "178", "token_env": "UUTISBOTTI_TEST_TOKEN"}


def fb_items():
    return facebook.parse(json.loads(FB_JSON)["data"], FB)


def ig_items():
    return instagram.parse(json.loads(IG_JSON)["data"], IG)


class FacebookParseTest(unittest.TestCase):
    def test_fields(self):
        first = fb_items()[0]
        self.assertEqual(first.id, "111_901")
        self.assertEqual(first.title, "Puistotalkoot lauantaina!")
        self.assertEqual(first.summary, "Tule mukaan siivoamaan Kirkkonummen puistoja. Kahvit tarjolla.")
        self.assertEqual(first.url, "https://www.facebook.com/111/posts/901")
        self.assertEqual(first.published, datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc))
        self.assertEqual(first.image, "https://scontent.example/talkoot.jpg")
        self.assertEqual(first.categories, ("Facebook",))
        self.assertEqual(first.links, ())

    def test_links_are_unshimmed(self):
        self.assertEqual(fb_items()[1].links, ("https://kirkkonummenvihreat.fi/2026/12/03/puisto/",))

    def test_shim_is_decoded_when_unshimmed_url_is_missing(self):
        post = {"id": "1", "attachments": {"data": [{"url": "https://l.facebook.com/l.php?u=https%3A%2F%2Fkirkkonummenvihreat.fi%2Fx%2F&h=AT0"}]}}
        self.assertEqual(facebook.parse([post], FB)[0].links, ("https://kirkkonummenvihreat.fi/x/",))

    def test_bare_share_takes_the_attachment_title(self):
        share = fb_items()[2]
        self.assertEqual(share.title, "Uutinen muualta")
        self.assertEqual(share.summary, "")
        self.assertIsNone(share.image)

    def test_posts_without_id_are_dropped(self):
        self.assertEqual(len(fb_items()), 3)


class TitleTest(unittest.TestCase):
    def test_first_sentence_of_the_first_line(self):
        text = ("Porkkalan lukio täyttää 60 vuotta. Lauantaina 14.11. lukio juhlii Majvikissa.\n"
                "Vuosikymmenten ajan lukio on ollut hyvä.")
        self.assertEqual(meta.split_text(text, 300), (
            "Porkkalan lukio täyttää 60 vuotta.",
            "Lauantaina 14.11. lukio juhlii Majvikissa. Vuosikymmenten ajan lukio on ollut hyvä."))

    def test_dates_times_and_emoji_do_not_end_a_sentence(self):
        for line in ("Tilaisuus 30.11. klo 17.30 Fyyrissä", "Panelistit ovat selvillä! 🌲",
                     "Valoa, ei väkivaltaa!", "‼️ Vihreät jättää välikysymyksen: Suomen luonto EI saa olla kaupan."):
            self.assertEqual(meta.first_sentence(line), (line, ""))

    def test_short_opening_takes_the_next_sentence(self):
        self.assertEqual(meta.first_sentence("Mitä kuuluu Kirkkonummi? Paneeli on maanantaina. Tervetuloa."),
                         ("Mitä kuuluu Kirkkonummi? Paneeli on maanantaina.", "Tervetuloa."))

    def test_question_and_quote(self):
        self.assertEqual(meta.first_sentence("Mitä Keskusmetsälle pitäisi tapahtua? Paneeli kertoo."),
                         ("Mitä Keskusmetsälle pitäisi tapahtua?", "Paneeli kertoo."))
        self.assertEqual(meta.first_sentence('Valtuutettu sanoi kokouksessa "Ei käy." Sitten äänestettiin.'),
                         ('Valtuutettu sanoi kokouksessa "Ei käy."', "Sitten äänestettiin."))


class InstagramParseTest(unittest.TestCase):
    def test_image_post(self):
        first = ig_items()[0]
        self.assertEqual(first.id, "17900000000000003")
        self.assertEqual(first.title, "Puistotalkoot lauantaina!")
        self.assertEqual(first.summary, "Tule mukaan. #kirkkonummi")
        self.assertEqual(first.url, "https://www.instagram.com/p/AAA/")
        self.assertEqual(first.image, "https://cdninstagram.example/talkoot.jpg")
        self.assertEqual(first.categories, ("Instagram",))

    def test_video_uses_thumbnail(self):
        self.assertEqual(ig_items()[1].image, "https://cdninstagram.example/video.jpg")

    def test_album_without_caption(self):
        album = ig_items()[2]
        self.assertEqual((album.title, album.summary), ("", ""))
        self.assertEqual(album.image, "https://cdninstagram.example/album.jpg")


class GraphTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"UUTISBOTTI_TEST_TOKEN": SECRET})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_request(self):
        urls = []

        def fake_get(url):
            urls.append(url)
            return FB_JSON

        data = meta.graph_get("111/posts", facebook.FIELDS, FB, fetch=fake_get)
        self.assertEqual(len(data), 4)
        parts = urllib.parse.urlsplit(urls[0])
        self.assertEqual(f"{parts.netloc}{parts.path}", f"graph.facebook.com/{meta.DEFAULT_API_VERSION}/111/posts")
        query = urllib.parse.parse_qs(parts.query)
        self.assertEqual(query["access_token"], [SECRET])
        self.assertEqual(query["fields"], [facebook.FIELDS])
        self.assertEqual(query["limit"], ["25"])

    def test_fetchers_are_registered(self):
        with mock.patch.object(meta, "get", return_value=IG_JSON):
            self.assertEqual(len(sources.fetch(IG)), 3)
        with mock.patch.object(meta, "get", return_value=FB_JSON):
            self.assertEqual(len(sources.fetch(FB)), 3)

    def test_graph_error_is_described_without_the_token(self):
        body = json.dumps({"error": {"message": f"Invalid token {SECRET}", "type": "OAuthException",
                                     "code": 190}}).encode()

        def failing(url):
            raise HttpError("GET failed: HTTP 400", body)

        with self.assertRaises(HttpError) as caught:
            meta.graph_get("111/posts", facebook.FIELDS, FB, fetch=failing)
        message = str(caught.exception)
        self.assertIn("OAuthException 190", message)
        self.assertNotIn(SECRET, message)

    def test_real_http_error_never_quotes_the_token(self):
        # urllib fails as it would offline; http.get must not echo the URL. No network is used.
        failure = urllib.error.URLError("[Errno -2] Name or service not known")
        with mock.patch("urllib.request.urlopen", side_effect=failure):
            with self.assertRaises(HttpError) as caught:
                meta.graph_get("111/posts", facebook.FIELDS, FB)
        self.assertNotIn(SECRET, str(caught.exception))
        self.assertNotIn("access_token", str(caught.exception))

    def test_missing_token_names_the_variable_only(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "UUTISBOTTI_TEST_TOKEN is not set"):
                meta.graph_get("111/posts", facebook.FIELDS, FB, fetch=None)
        with self.assertRaisesRegex(ValueError, "needs token_env"):
            meta.graph_get("111/posts", facebook.FIELDS, {**FB, "token_env": None}, fetch=None)

    def test_required_ids(self):
        with self.assertRaisesRegex(ValueError, "page_id"):
            facebook.fetch({**FB, "page_id": None})
        with self.assertRaisesRegex(ValueError, "ig_user_id"):
            instagram.fetch({**IG, "ig_user_id": None})


class MetaRunTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.state = Path(self.dir.name) / "state.json"
        self.sent, self.pages, self.log = [], [], []

    def go(self, source, items):
        State({source["id"]: []}).save(self.state)  # known source, nothing seen yet

        def fetch_page(url):
            self.pages.append(url)
            return b"\xff\xd8\xff\xe0 fake jpeg"

        def send(url, message, files=None):
            self.sent.append(message)
            return {}

        return run({"sources": [source]}, self.state, "https://hook.invalid", dry_run=False, seed=False,
                   now=NOW, fetch=lambda s: items, send=send, fetch_page=fetch_page, log=self.log.append)

    def test_shares_of_the_own_site_are_skipped_and_remembered(self):
        self.assertEqual(self.go(FB, fb_items()), 0)
        titles = [m["embeds"][0]["title"] for m in self.sent]
        self.assertEqual(titles, ["Uutinen muualta", "Puistotalkoot lauantaina!"])
        self.assertIn("[fb] skip (links to kirkkonummenvihreat.fi): Lue tiedotteemme puiston avaamisesta.", self.log)
        self.assertTrue(State.load(self.state).seen("fb", "111_900"))

    def test_subdomains_match_and_other_domains_do_not(self):
        self.go({**FB, "skip_links_to": ["vihreat.fi"]}, fb_items())
        self.assertEqual(len(self.sent), 3)  # kirkkonummenvihreat.fi is not a subdomain of vihreat.fi
        self.sent.clear()
        self.go({**FB, "skip_links_to": ["hs.fi"]}, fb_items())
        self.assertEqual(len(self.sent), 2)  # www.hs.fi is

    def test_no_page_fetch_for_meta_sources(self):
        self.go(FB, fb_items())
        self.go(IG, ig_items())
        # Only the posts' own images are downloaded; never a facebook.com/instagram.com page.
        self.assertTrue(self.pages)
        self.assertFalse([u for u in self.pages if "facebook.com" in u or "instagram.com" in u])

    def test_footer_names_the_platform(self):
        self.go(IG, ig_items())
        self.assertEqual({m["embeds"][0]["footer"]["text"] for m in self.sent}, {"Instagram"})

    def test_page_image_defaults(self):
        self.assertTrue(sources.page_image({"type": "rss"}))
        self.assertTrue(sources.page_image({}))
        self.assertFalse(sources.page_image({"type": "facebook"}))
        self.assertTrue(sources.page_image({"type": "facebook", "page_image": True}))


if __name__ == "__main__":
    unittest.main()
