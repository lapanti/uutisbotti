"""state.json: the bot's only memory of what it has handled."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from uutisbotti.state import State


class StateFileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "state.json"

    def test_missing_file_is_empty(self):
        state = State.load(self.path)
        self.assertFalse(state.knows("esim"))
        self.assertFalse(self.path.exists())

    def test_round_trip_keeps_sources_order_and_unicode(self):
        state = State()
        state.mark("b", "https://example.org/ä")
        state.mark("b", "2")
        state.add_source("a")
        state.save(self.path)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(list(data["sources"]), ["a", "b"])  # sorted: stable diffs in git
        self.assertEqual(data["sources"]["b"]["seen"], ["https://example.org/ä", "2"])
        self.assertIn("ä", self.path.read_text(encoding="utf-8"))
        loaded = State.load(self.path)
        self.assertTrue(loaded.knows("a"))
        self.assertTrue(loaded.seen("b", "2"))

    def test_reset_file_seeds_every_source_again(self):
        self.path.write_text('{"sources": {}}\n', encoding="utf-8")
        self.assertFalse(State.load(self.path).knows("esim"))

    def test_entry_without_seen_list(self):
        self.path.write_text('{"sources": {"esim": {}}}', encoding="utf-8")
        state = State.load(self.path)
        self.assertTrue(state.knows("esim"))
        self.assertFalse(state.seen("esim", "1"))

    def test_sources_not_in_the_config_survive_a_save(self):
        self.path.write_text('{"sources": {"vanha": {"seen": ["1"]}}}', encoding="utf-8")
        state = State.load(self.path)
        state.mark("uusi", "2")
        state.save(self.path)
        self.assertTrue(State.load(self.path).seen("vanha", "1"))

    def test_broken_file_raises_instead_of_reseeding(self):
        """Silently starting over would hide the damage; failing makes the run red."""
        for text in ("", "{", "not json"):
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    State.load(self.path)

    def test_mark_is_idempotent(self):
        state = State()
        state.mark("s", "1")
        state.mark("s", "1")
        state.save(self.path)
        self.assertEqual(json.loads(self.path.read_text())["sources"]["s"]["seen"], ["1"])

    def test_constructor_copies_its_input(self):
        seen = {"s": ["1"]}
        State(seen).mark("s", "2")
        self.assertEqual(seen, {"s": ["1"]})

    def test_failed_write_keeps_the_old_file(self):
        State({"s": ["1"]}).save(self.path)
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                State({"s": ["1", "2"]}).save(self.path)
        self.assertEqual(json.loads(self.path.read_text())["sources"]["s"]["seen"], ["1"])


if __name__ == "__main__":
    unittest.main()
