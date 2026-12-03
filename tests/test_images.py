"""The page image when the download itself fails, and embed colours."""

import unittest
from datetime import datetime, timezone

from uutisbotti import discord
from uutisbotti.items import Item
from uutisbotti.run import download_image

ITEM = Item(id="1", title="Otsikko", url="https://example.org/a/", summary="", published=None,
            image="https://example.org/kuva.jpg")
SOURCE = {"id": "esim"}


class DownloadImageTest(unittest.TestCase):
    def setUp(self):
        self.log = []

    def test_failed_download_keeps_the_plain_image_url(self):
        def down(url):
            raise RuntimeError("HTTP 403")

        self.assertIsNone(download_image(ITEM, SOURCE, down, self.log.append))
        self.assertEqual(self.log, ["[esim] image download failed (HTTP 403): Otsikko"])
        message = discord.payload(ITEM, None, None, {})
        self.assertEqual(message["embeds"][0]["image"], {"url": "https://example.org/kuva.jpg"})

    def test_no_image_downloads_nothing(self):
        item = Item(id="1", title="t", url="u", summary="", published=None)
        self.assertIsNone(download_image(item, SOURCE, None, self.log.append))
        self.assertEqual(self.log, [])


class ColorTest(unittest.TestCase):
    def color(self, value):
        item = Item(id="1", title="t", url="https://e.org/", summary="", published=datetime.now(timezone.utc))
        return discord.payload(item, None, None, {"color": value})["embeds"][0].get("color")

    def test_forms(self):
        self.assertEqual(self.color("#006845"), 0x006845)
        self.assertEqual(self.color("006845"), 0x006845)
        self.assertEqual(self.color(26693), 26693)
        self.assertIsNone(self.color(None))

    def test_bad_colour_is_a_config_error(self):
        with self.assertRaises(ValueError):
            self.color("vihreä")


if __name__ == "__main__":
    unittest.main()
