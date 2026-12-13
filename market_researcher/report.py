"""Markdown rendering. Text that came from websites is always escaped."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import quote

KIND_LABELS = {
    "price": "Price",
    "title": "Page title",
    "description": "Meta description",
    "headline": "Headlines",
    "cta": "Calls to action",
    "new_page_link": "New page links",
    "new_post": "New posts",
    "copy": "Page copy",
}


def esc(text: str, limit: int = 300) -> str:
    text = " ".join(str(text).split())
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return re.sub(r"([\\`*_\[\]<>|#~])", r"\\\1", text)


def url(address: str) -> str:
    return "<" + quote(address, safe=":/?#[]@!$&'()*+,;=%-._~") + ">"


def _evidence(ids: list[str]) -> str:
    return "[" + ", ".join(esc(i) for i in ids) + "]"


def _change_lines(change: dict) -> list[str]:
    head = f"- **{change['id']} · {KIND_LABELS[change['kind']]}** on {url(change['url'])}"
    if change["kind"] in ("title", "description"):
        before = esc(change["before"][0]) or "(empty)"
        after = esc(change["after"][0]) or "(empty)"
        return [head, f"  - was: {before}", f"  - now: {after}"]
    lines = [head]
    lines += [f"  - removed: {esc(item)}" for item in change["before"]]
    lines += [f"  - added: {esc(item)}" for item in change["after"]]
    if change["omitted"]:
        lines.append(f"  - …and {change['omitted']} more (see the saved snapshot)")
    return lines


def _matrix(claims: list[dict]) -> list[str]:
    lines = [
        "| | Company | Headline | Page title | Prices seen | Calls to action |",
        "|---|---|---|---|---|---|",
    ]
    for c in claims:
        prices = "; ".join(
            f"{p['plan']}: {p['price']}" if p["plan"] else p["price"] for p in c["prices"][:6]
        )
        lines.append(
            f"| {c['id']} | {esc(c['company'])} | {esc(c['headline'], 120)} | "
            f"{esc(c['title'], 100)} | {esc(prices, 200) or 'none seen'} | "
            f"{esc(', '.join(c['ctas'][:4]), 120) or 'none seen'} |"
        )
    return lines


def _ad_links(competitors: list[dict]) -> list[str]:
    lines = ["## Ads: check by hand", "", "This runner does not read ad libraries. Open these:", ""]
    for c in competitors:
        meta = (
            "https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=ALL"
            f"&search_type=keyword_unordered&q={quote(c['name'])}"
        )
        google = f"https://adstransparency.google.com/?region=anywhere&domain={quote(c['domain'])}"
        lines.append(f"- {esc(c['name'])}: [Meta Ad Library]({meta}) · [Google Ads]({google})")
    return lines


def weekly(
    today: date,
    competitors: list[dict],
    changes: list[dict],
    research: list[dict],
    claims: list[dict],
    failures: list[str],
    screenshots: list[tuple[str, str]],
    analysis: dict | None,
    notes: list[str],
) -> str:
    out = [f"# Marketing brief, {today.isoformat()}", ""]
    out += [f"> {esc(n, 600)}" for n in notes] + ([""] if notes else [])
    if failures:
        out += ["## Could not check", "", "These were **not** compared. No news is not good news here.", ""]
        out += [f"- {esc(f, 400)}" for f in failures] + [""]
    if analysis:
        out += ["## Bottom line", "", esc(analysis["summary"], 1500), ""]
        if analysis["flags"]:
            out += ["## Moves to know about", ""]
            order = {"high": 0, "medium": 1, "low": 2}
            for f in sorted(analysis["flags"], key=lambda f: order[f["severity"]]):
                out.append(
                    f"- **{f['severity'].upper()} · {esc(f['competitor'])}:** "
                    f"{esc(f['what_happened'], 600)} {esc(f['why_it_matters'], 600)} "
                    f"{_evidence(f['evidence'])}"
                )
            out.append("")
        if analysis["counter_moves"]:
            out += ["## Suggested counter-moves", ""]
            for n, m in enumerate(analysis["counter_moves"], 1):
                out.append(
                    f"{n}. **{esc(m['action'], 500)}** ({m['verdict']}, {m['effort']} effort). "
                    f"{esc(m['why'], 600)} {_evidence(m['evidence'])}"
                )
            out.append("")

    out += ["## What changed", ""]
    for competitor in competitors:
        name = competitor["name"]
        out += [f"### {esc(name)}", ""]
        mine = [c for c in changes if c["company"] == name]
        for change in mine:
            out += _change_lines(change)
        if not mine:
            ok, new = competitor["ok"], competitor["new"]
            if ok == 0:
                out.append("- Not compared (see “Could not check”).")
            elif new == ok:
                out.append("- First look. Baseline saved; changes show from the next run.")
            elif ok < competitor["total"]:
                out.append("- No change on the pages that could be read.")
            elif new:
                out.append("- No change on pages seen before. New pages were baselined.")
            else:
                out.append("- No change.")
        out.append("")

    if research:
        out += ["## From web and X search", "", "Reported by search, not observed by this tool. Open the sources.", ""]
        for r in research:
            out += [f"### {r['id']} · {esc(r['company'])}", ""]
            text = re.sub(r"\[\[\d+\]\]\([^)]*\)", "", r["text"])
            out += [esc(line, 600) for line in text.splitlines() if line.strip()]
            out += [""] + [f"- {url(u)}" for u in r["sources"][:10]] + [""]

    if claims:
        out += ["## Messaging side by side", ""] + _matrix(claims) + [""]
    if screenshots:
        out += ["## Screenshots", ""]
        out += [f"- [{esc(label)}]({path})" for label, path in screenshots] + [""]
    out += _ad_links(competitors)
    return "\n".join(out) + "\n"


def strategy(today: date, items: list[dict], analysis: dict | None, notes: list[str]) -> str:
    out = [f"# Monthly strategy read, {today.isoformat()}", ""]
    out += [f"> {esc(n, 600)}" for n in notes] + ([""] if notes else [])
    if analysis:
        out += [esc(analysis["summary"], 2000), "", "## Ranked moves", ""]
        for n, m in enumerate(analysis["moves"], 1):
            out.append(
                f"{n}. **{esc(m['action'], 500)}** ({m['verdict']}). {esc(m['why'], 800)} "
                f"First step: {esc(m['first_step'], 400)} {_evidence(m['evidence'])}"
            )
        out.append("")
    out += ["## Evidence from the last 35 days", ""]
    for item in items:
        detail = "; ".join(item.get("after") or item.get("before") or [item.get("text", "")])
        label = KIND_LABELS.get(item.get("kind", ""), "Search finding")
        source = item.get("url") or (item.get("sources") or [""])[0]
        link = f" {url(source)}" if source else ""
        out.append(
            f"- **{item['id']}** {item['date']} · {esc(item['company'])} · {label}: "
            f"{esc(detail, 200)}{link}"
        )
    return "\n".join(out) + "\n"
