"""Deterministic comparison of two snapshots of the same page."""

from __future__ import annotations

from .extract import PRICE_RE

MAX_ITEMS = 15


def _difference(new: list[str], old: list[str]) -> list[str]:
    seen = {item.casefold() for item in old}
    return [item for item in new if item.casefold() not in seen]


def _change(kind: str, before: list[str], after: list[str]) -> dict:
    return {
        "kind": kind,
        "before": before[:MAX_ITEMS],
        "after": after[:MAX_ITEMS],
        "omitted": max(0, len(before) - MAX_ITEMS) + max(0, len(after) - MAX_ITEMS),
    }


def _price_changes(old: list[dict], new: list[dict]) -> list[dict]:
    def by_plan(prices):
        plans: dict[str, list[str]] = {}
        for entry in prices:
            plans.setdefault(entry["plan"], []).append(entry["price"])
        return plans

    before, after = by_plan(old), by_plan(new)
    changes = []
    for plan in list(dict.fromkeys([*before, *after])):
        gone = _difference(before.get(plan, []), after.get(plan, []))
        came = _difference(after.get(plan, []), before.get(plan, []))
        if gone or came:
            label = f"{plan}: " if plan else ""
            changes.append(
                _change("price", [label + p for p in gone], [label + p for p in came])
            )
    return changes


def diff_snapshots(old: dict, new: dict) -> list[dict]:
    if new["kind"] == "feed":
        known = {p["link"] or p["title"] for p in old.get("posts", [])}
        posts = [
            f"{p['title']} ({p['link']})" if p["link"] else p["title"]
            for p in new["posts"]
            if (p["link"] or p["title"]) not in known
        ]
        return [_change("new_post", [], posts)] if posts else []

    changes = _price_changes(old.get("prices", []), new["prices"])
    for kind, key in (("title", "title"), ("description", "description")):
        if old.get(key, "") != new[key]:
            changes.append(_change(kind, [old.get(key, "")], [new[key]]))
    for kind, key in (("headline", "headings"), ("cta", "ctas")):
        removed = _difference(old.get(key, []), new[key])
        added = _difference(new[key], old.get(key, []))
        if removed or added:
            changes.append(_change(kind, removed, added))
    new_links = _difference(new["links"], old.get("links", []))
    if new_links:
        changes.append(_change("new_page_link", [], new_links))

    covered = {
        item.casefold() for key in ("headings", "ctas") for s in (old, new) for item in s.get(key, [])
    }

    def body_copy(lines):
        return [
            line
            for line in lines
            if len(line) >= 20 and line.casefold() not in covered and not PRICE_RE.search(line)
        ]

    removed = body_copy(_difference(old.get("lines", []), new["lines"]))
    added = body_copy(_difference(new["lines"], old.get("lines", [])))
    if removed or added:
        changes.append(_change("copy", removed, added))
    return changes
