"""python -m uutisbotti: flags, the webhook check and the --page-image debug tool."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from uutisbotti import __main__ as cli

JPEG = b"\xff\xd8\xff\xe0 fake jpeg"
PAGE = b'<meta property="og:image" content="https://example.org/kuva.jpg">'
WEBHOOK = "https://discord.com/api/webhooks/1/SECRET"


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.config = Path(self.dir.name) / "config.json"
        self.config.write_text(json.dumps({"sources": []}), encoding="utf-8")
        self.state = Path(self.dir.name) / "state.json"
        patcher = mock.patch.object(cli, "run", return_value=0)
        self.run = patcher.start()
        self.addCleanup(patcher.stop)

    def main(self, *args, env=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env or {}, clear=True), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--config", str(self.config), "--state", str(self.state), *args])
        return code, out.getvalue(), err.getvalue()

    def test_missing_webhook_exits_2(self):
        for env in ({}, {"DISCORD_WEBHOOK_URL": "  \n"}):
            with self.subTest(env=env):
                code, out, err = self.main(env=env)
                self.assertEqual(code, 2)
                self.assertIn("DISCORD_WEBHOOK_URL is not set", err)
        self.run.assert_not_called()

    def test_real_run_gets_the_trimmed_webhook(self):
        self.run.return_value = 1
        code, _, _ = self.main(env={"DISCORD_WEBHOOK_URL": WEBHOOK + "\n"})
        self.assertEqual(code, 1)  # run()'s exit code passes through
        config, state, webhook = self.run.call_args.args
        self.assertEqual((config, state, webhook), ({"sources": []}, self.state, WEBHOOK))
        self.assertEqual(self.run.call_args.kwargs, {"dry_run": False, "seed": False})

    def test_dry_run_and_seed_need_no_webhook(self):
        for flag, kwargs in (("--dry-run", {"dry_run": True, "seed": False}),
                             ("--seed", {"dry_run": False, "seed": True})):
            with self.subTest(flag=flag):
                code, _, _ = self.main(flag)
                self.assertEqual(code, 0)
                self.assertIsNone(self.run.call_args.args[2])
                self.assertEqual(self.run.call_args.kwargs, kwargs)

    def test_page_image(self):
        pages = {"https://example.org/kirjoitus/": PAGE, "https://example.org/kuva.jpg": JPEG}
        with mock.patch.object(cli, "get", side_effect=pages.__getitem__):
            code, out, _ = self.main("--page-image", "https://example.org/kirjoitus/")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            f"{len(PAGE)} chars, og:image: https://example.org/kuva.jpg",
            f"downloaded {len(JPEG)} bytes, upload as: image.jpg image/jpeg",
        ])
        self.run.assert_not_called()

    def test_page_image_not_uploadable(self):
        with mock.patch.object(cli, "get", side_effect=[PAGE, b"<html>not an image</html>"]):
            _, out, _ = self.main("--page-image", "https://example.org/kirjoitus/")
        self.assertIn("upload as: not uploadable", out)

    def test_page_without_image(self):
        with mock.patch.object(cli, "get", return_value=b"<html></html>") as get:
            _, out, _ = self.main("--page-image", "https://example.org/kirjoitus/")
        self.assertEqual(out.strip(), "13 chars, og:image: None")
        get.assert_called_once()  # nothing to download

    def test_page_image_needs_no_config(self):
        self.config.unlink()
        with mock.patch.object(cli, "get", return_value=b""):
            code, _, _ = self.main("--page-image", "https://example.org/")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
