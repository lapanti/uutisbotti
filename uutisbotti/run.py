"""Decide what to post (pure, tested) and do it."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from . import discord, http, sources
from .items import Item
from .sources.rss import HtmlInsteadOfFeed
from .state import State
from .text import meta_image


@dataclass
class Plan:
    post: list[tuple[Item, str | None]] = field(default_factory=list)  # (item, footer label), oldest first
    skip: list[tuple[Item, str]] = field(default_factory=list)  # (item, reason); marked seen, not posted


def matching_category(item: Item, wanted: list[str] | None) -> tuple[bool, str | None]:
    """(passes, label). With no filter every item passes and the label is its first category.
    With a filter the label is the configured category that matched, so tags that WordPress also
    publishes as <category> never end up as the label."""
    if not wanted:
        return True, (item.categories[0] if item.categories else None)
    have = {c.casefold() for c in item.categories}
    for category in wanted:
        if category.casefold() in have:
            return True, category
    return False, None


def linked_domain(item: Item, domains: list[str] | None) -> str | None:
    """The first of `domains` (or a subdomain of one) that the item shares a link to, or None."""
    for link in item.links:
        host = (urlsplit(link).hostname or "").casefold()
        for domain in domains or []:
            domain = domain.casefold().strip(".")
            if host == domain or host.endswith("." + domain):
                return domain
    return None


def plan(source: dict, items: list[Item], state: State, now: datetime, max_age_days: float | None) -> Plan:
    result = Plan()
    oldest = now - timedelta(days=max_age_days) if max_age_days else None
    for item in items:
        if state.seen(source["id"], item.id):
            continue
        passes, label = matching_category(item, source.get("categories"))
        domain = linked_domain(item, source.get("skip_links_to"))
        if not passes:
            result.skip.append((item, "category: " + (", ".join(item.categories) or "none")))
        elif domain:
            result.skip.append((item, f"links to {domain}"))
        elif oldest and item.published and item.published < oldest:
            result.skip.append((item, f"older than {max_age_days} days"))
        else:
            result.post.append((item, label))
    epoch = datetime.min.replace(tzinfo=timezone.utc)
    result.post.sort(key=lambda pair: pair[0].published or epoch)
    return result


def with_page_image(item: Item, source: dict, fetch_page, log) -> Item:
    """Feeds rarely carry images, so read the share image (og:image) from the post's own page.
    Only done for items about to be posted. `"page_image": false` in the source turns it off; it is
    off by default for types whose items carry their own image (see `sources.PAGE_IMAGE_DEFAULT`)."""
    if item.image or not item.url or not sources.page_image(source):
        return item
    try:
        image = meta_image(fetch_page(item.url).decode("utf-8", errors="replace"))
    except Exception as error:
        log(f"[{source['id']}] no image ({error}): {item.title}")
        return item
    log(f"[{source['id']}] image: {image or 'none on page'}")
    return replace(item, image=image) if image else item


def download_image(item: Item, source: dict, fetch_page, log):
    """The item's image as an upload, or None (then the embed keeps the plain image URL)."""
    if not item.image:
        return None
    try:
        file = discord.image_file(fetch_page(item.image))
    except Exception as error:
        log(f"[{source['id']}] image download failed ({error}): {item.title}")
        return None
    if file is None:
        log(f"[{source['id']}] image not uploadable (type or size): {item.title}")
    return file


# A site sometimes answers once with a cut-off or broken page (a feed that does not parse, a 5xx).
# A later try can get the real one; only a source that keeps failing fails the run.
FETCH_ATTEMPTS = 3
FETCH_RETRY_WAIT = 20  # seconds

# An HTML page instead of the feed rarely goes away within a run, but has by a later one (see
# `HtmlInsteadOfFeed`). Nothing is lost meanwhile, so it fails the run only after this long.
BLOCK_TOLERANCE = timedelta(hours=24)


def fetch_with_retry(source: dict, fetch, sleep, log) -> list[Item]:
    for attempt in range(1, FETCH_ATTEMPTS):
        try:
            return fetch(source)
        except Exception as error:
            log(f"[{source['id']}] fetch attempt {attempt} failed ({error}), retrying")
            sleep(FETCH_RETRY_WAIT)
    return fetch(source)  # the last try raises to the caller


def run(config: dict, state_path: Path, webhook_url: str | None, *, dry_run: bool, seed: bool,
        now: datetime | None = None, fetch=sources.fetch, send=discord.send, fetch_page=http.get,
        log=print, sleep=time.sleep) -> int:
    """Returns the process exit code: 0 when every source was handled, 1 otherwise."""
    now = now or datetime.now(timezone.utc)
    state = State.load(state_path)
    webhook = config.get("webhook", {})
    budget = int(config.get("max_posts_per_run", 5))
    max_age = config.get("max_age_days", 14)
    failed = False

    for source in config["sources"]:
        sid = source["id"]
        try:
            items = fetch_with_retry(source, fetch, sleep, log)
        except HtmlInsteadOfFeed as error:
            since = state.blocked(sid, now)
            log(f"[{sid}] fetch blocked since {since:%Y-%m-%d %H:%M} UTC: {error}")
            # A source that has never worked may simply have the wrong URL, and --seed must seed.
            if seed or not state.knows(sid) or now - since >= BLOCK_TOLERANCE:
                failed = True
            else:
                log(f"[{sid}] left for the next run")
            if not dry_run:
                state.save(state_path)
            continue
        except Exception as error:  # one broken source must not stop the others
            log(f"[{sid}] fetch failed: {error}")
            failed = True
            continue

        state.unblocked(sid)
        if seed or not state.knows(sid):
            # First run for this source: remember the backlog without posting it.
            state.add_source(sid)
            for item in items:
                state.mark(sid, item.id)
            log(f"[{sid}] seeded {len(items)} items, posted nothing")
            if not dry_run:
                state.save(state_path)
            continue

        todo = plan(source, items, state, now, max_age)
        for item, reason in todo.skip:
            log(f"[{sid}] skip ({reason}): {item.title}")
            state.mark(sid, item.id)
        for item, label in todo.post:
            if budget <= 0:
                log(f"[{sid}] per-run limit reached, left for next run: {item.title}")
                continue
            item = with_page_image(item, source, fetch_page, log)
            message = discord.payload(item, label, source.get("name"), webhook)
            file = download_image(item, source, fetch_page, log)
            if file:
                message = discord.attach(message, file)
            if dry_run:
                log(f"[{sid}] would post: {item.title}")
                if file:
                    log(f"[{sid}] would attach {file[0]} ({len(file[1])} bytes)")
                log(_describe(message))
            else:
                try:
                    sent = send(webhook_url, message, [file] if file else None)
                except Exception as error:
                    log(f"[{sid}] post failed: {error}: {item.title}")
                    failed = True
                    break  # keep the order: retry this one and the rest next run
                log(f"[{sid}] posted: {item.title}")
                shown = ((sent or {}).get("embeds") or [{}])[0].get("image") or {}
                if item.image:
                    log(f"[{sid}] image in Discord: {shown.get('width', 0)}x{shown.get('height', 0)}")
            state.mark(sid, item.id)
            budget -= 1
            if not dry_run:
                state.save(state_path)  # after each post, so a crash never reposts
        if not dry_run:
            state.save(state_path)
    return 1 if failed else 0


def _describe(message: dict) -> str:
    return json.dumps(message, ensure_ascii=False, indent=2)
