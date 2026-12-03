"""python -m uutisbotti [--config config.json] [--state state.json] [--dry-run] [--seed]"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .discord import image_file
from .http import get
from .run import run
from .text import meta_image


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uutisbotti", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    parser.add_argument("--state", type=Path, default=Path("state.json"))
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would be posted; post nothing and leave the state file alone")
    parser.add_argument("--seed", action="store_true",
                        help="mark everything currently in the feeds as seen without posting")
    parser.add_argument("--page-image", metavar="URL",
                        help="print the share image (og:image) found on a page, then exit")
    args = parser.parse_args(argv)

    if args.page_image:
        page = get(args.page_image).decode("utf-8", errors="replace")
        image = meta_image(page)
        print(f"{len(page)} chars, og:image: {image}")
        if image:
            data = get(image)
            file = image_file(data)
            print(f"downloaded {len(data)} bytes, upload as: {file[0] + ' ' + file[2] if file else 'not uploadable'}")
        return 0

    config = json.loads(args.config.read_text(encoding="utf-8"))
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip() or None
    if not (args.dry_run or args.seed) and not webhook_url:
        print("DISCORD_WEBHOOK_URL is not set", file=sys.stderr)
        return 2
    return run(config, args.state, webhook_url, dry_run=args.dry_run, seed=args.seed)


if __name__ == "__main__":
    sys.exit(main())
