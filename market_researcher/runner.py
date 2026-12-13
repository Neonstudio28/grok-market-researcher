"""The two jobs: weekly brief and monthly strategy read."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from . import report
from .config import Company, Config
from .diff import diff_snapshots
from .extract import extract
from .fetch import Fetcher, FetchError
from .grok import ANALYST, STRATEGY_SCHEMA, WEEKLY_SCHEMA, Grok, GrokError, keep_supported
from .store import Store, slug, unused_path, write_text

NO_KEY = "No XAI_API_KEY, so this run has observed changes only: no analysis and no search."


@dataclass
class Result:
    path: Path | None
    failed: bool
    message: str


def _collapsed(old: dict, new: dict) -> bool:
    if old["kind"] != "html" or new["kind"] != "html":
        return False
    before = len(" ".join(old["lines"]).split())
    after = len(" ".join(new["lines"]).split())
    return before >= 100 and after < before * 0.2


def _claim(company: Company, snapshot: dict) -> dict:
    headings = snapshot.get("headings") or [""]
    return {
        "company": company.name,
        "url": snapshot["url"],
        "title": snapshot.get("title", ""),
        "description": snapshot.get("description", ""),
        "headline": headings[0],
        "headings": headings[:10],
        "prices": snapshot.get("prices", [])[:12],
        "ctas": snapshot.get("ctas", [])[:8],
    }


def _merge_claims(claims: list[dict]) -> list[dict]:
    """One row per company: first page leads, prices and CTAs come from all pages."""
    rows: dict[str, dict] = {}
    for claim in claims:
        row = rows.get(claim["company"])
        if row is None:
            rows[claim["company"]] = {**claim, "prices": list(claim["prices"]), "ctas": list(claim["ctas"])}
            continue
        row["prices"] += [p for p in claim["prices"] if p not in row["prices"]]
        row["ctas"] += [c for c in claim["ctas"] if c not in row["ctas"]]
    return [{"id": f"B{n}", **row} for n, row in enumerate(rows.values(), 1)]


def _trim(value):
    if isinstance(value, str):
        return value[:300]
    if isinstance(value, list):
        return [_trim(v) for v in value]
    if isinstance(value, dict):
        return {k: _trim(v) for k, v in value.items()}
    return value


def run_weekly(
    config: Config,
    root: Path,
    fetcher: Fetcher,
    grok: Grok | None,
    today: date,
    no_key_note: str = NO_KEY,
) -> Result:
    store = Store(root / "data")
    reports = root / "reports"
    changes: list[dict] = []
    claims: list[dict] = []
    failures: list[str] = []
    baselines: set[str] = set()
    pending: list[tuple[str, str, dict]] = []
    shots: list[tuple[str, str, bytes]] = []
    competitors = []

    for company in [config.you, *config.competitors]:
        ok = new = 0
        for page in company.pages:
            try:
                fetched = fetcher.get(page.url, render=page.render)
                snapshot = extract(fetched, page.ignore)
            except FetchError as exc:
                failures.append(f"{company.name}: {page.url}: {exc}")
                continue
            except Exception as exc:  # one odd page must not stop the whole run
                failures.append(f"{company.name}: {page.url}: could not read ({type(exc).__name__})")
                continue
            old = store.load(company.name, page.url)
            if old and _collapsed(old, snapshot):
                failures.append(
                    f"{company.name}: {page.url}: page lost over 80% of its text (a block page, "
                    "or a big redesign). Kept the old baseline; delete its file under "
                    "data/snapshots to accept the new version."
                )
                continue
            ok += 1
            found = []
            if old is None:
                new += 1
                baselines.add(company.name)
            elif old["kind"] != snapshot["kind"]:
                failures.append(f"{company.name}: {page.url}: changed between page and feed")
            elif company is not config.you:
                found = diff_snapshots(old, snapshot)
            changes += [{"company": company.name, "url": page.url, **c} for c in found]
            if fetched.screenshot and (old is None or found):
                shots.append((company.name, page.url, fetched.screenshot))
            if snapshot["kind"] == "html":
                claims.append(_claim(company, snapshot))
            pending.append((company.name, page.url, snapshot))
        if company is not config.you:
            competitors.append(
                {
                    "name": company.name,
                    "domain": company.domain,
                    "ok": ok,
                    "new": new,
                    "total": len(company.pages),
                }
            )

    notes = []
    research: list[dict] = []
    if grok and config.research:
        week_ago = today - timedelta(days=7)
        since = min(store.last_run_date() or week_ago, week_ago)
        for company in config.competitors:
            try:
                found = grok.research(company.name, company.domain, company.x_handle, since, today)
            except GrokError as exc:
                failures.append(f"{company.name}: search: {exc}")
                continue
            if found:
                research.append(
                    {"id": f"R{len(research) + 1}", "company": company.name, "text": found[0], "sources": found[1]}
                )
    for number, change in enumerate(changes, 1):
        change["id"] = f"C{number}"
    claims = _merge_claims(claims)

    def commit():
        for company_name, address, snapshot in pending:
            store.save(company_name, address, snapshot)
        store.add_run(
            today,
            {"date": today.isoformat(), "changes": changes, "research": research, "failures": failures},
        )

    if not (changes or research or failures or baselines):
        commit()
        return Result(None, False, "No changes. No brief written.")

    analysis = None
    failed = bool(failures)
    if grok is None:
        notes.append(no_key_note)
    elif changes or research or baselines:
        payload = {
            "today": today.isoformat(),
            "you": {"name": config.you.name, "description": config.you.description},
            "B_current_claims": claims,
            "C_observed_changes": changes,
            "R_search_findings": research,
            "could_not_check": failures,
            "first_look_at": sorted(baselines),
        }
        try:
            analysis = grok.structured(ANALYST, _trim(payload), WEEKLY_SCHEMA, "weekly_brief")
            known = {x["id"] for x in [*claims, *changes, *research]}
            analysis["flags"], a = keep_supported(analysis["flags"], known)
            analysis["counter_moves"], b = keep_supported(analysis["counter_moves"], known)
            if a + b:
                notes.append(f"{a + b} model finding(s) were removed because they cited no real evidence.")
        except (GrokError, KeyError, TypeError) as exc:
            analysis, failed = None, True
            notes.append(f"Analysis failed ({exc}). The observed changes below are complete.")

    path = unused_path(reports, f"{today.isoformat()}-weekly", ".md")
    screenshots = []
    for index, (company_name, address, image) in enumerate(shots, 1):
        name = f"screenshots/{path.stem}-{slug(company_name)}-{index}.png"
        target = reports / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(image)
        screenshots.append((f"{company_name}: {address}", name))

    text = report.weekly(
        today, competitors, changes, research, claims, failures,
        screenshots, analysis, notes,
    )
    write_text(path, text)
    commit()  # only after the brief exists, so a crash never swallows a change
    return Result(path, failed, f"Brief written to {path}")


def run_strategy(config: Config, root: Path, grok: Grok | None, today: date) -> Result:
    store = Store(root / "data")
    items = []
    for run in store.runs_since(today, 35):
        for entry in [*run["changes"], *run["research"]]:
            items.append({**entry, "id": f"S{len(items) + 1}", "date": run["date"]})
    if not items:
        return Result(None, False, "No changes recorded in the last 35 days. Nothing to synthesise.")

    analysis, notes, failed = None, [], False
    if grok is None:
        notes.append("No XAI_API_KEY, so this is the evidence list without recommendations.")
    else:
        payload = {
            "you": {"name": config.you.name, "description": config.you.description},
            "evidence_ids_are_S": items[-200:],
            "task": "Rank 2 to 4 moves for this company, each marked adjust or pivot. "
            "Recommend a pivot only when several independent items support it.",
        }
        try:
            analysis = grok.structured(ANALYST, _trim(payload), STRATEGY_SCHEMA, "strategy_read")
            analysis["moves"], dropped = keep_supported(analysis["moves"], {i["id"] for i in items})
            if dropped:
                notes.append(f"{dropped} move(s) were removed because they cited no real evidence.")
        except (GrokError, KeyError, TypeError) as exc:
            analysis, failed = None, True
            notes.append(f"Analysis failed ({exc}).")

    path = unused_path(root / "reports", f"{today.isoformat()}-strategy", ".md")
    write_text(path, report.strategy(today, items, analysis, notes))
    return Result(path, failed, f"Strategy read written to {path}")
