"""python -m market_researcher {check,weekly,strategy}"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime
from pathlib import Path

from .config import ConfigError, load_config
from .extract import extract
from .fetch import Fetcher, FetchError
from .grok import Grok
from .runner import NO_KEY, run_strategy, run_weekly


def _today() -> date:
    name = os.environ.get("MR_TIMEZONE")
    if name:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo(name)).date()
    return date.today()


def _check(config, fetcher) -> int:
    failed = False
    for company in [config.you, *config.competitors]:
        for page in company.pages:
            try:
                snapshot = extract(fetcher.get(page.url, render=page.render), page.ignore)
            except FetchError as exc:
                failed = True
                print(f"FAIL  {company.name}  {page.url}\n      {exc}")
                continue
            if snapshot["kind"] == "feed":
                detail = f"feed with {len(snapshot['posts'])} posts"
            else:
                words = len(" ".join(snapshot["lines"]).split())
                prices = ", ".join(p["price"] for p in snapshot["prices"][:6]) or "none"
                detail = f"{words} words, prices: {prices}"
            print(f"OK    {company.name}  {page.url}\n      {detail}")
    return 2 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="market_researcher", description=__doc__)
    parser.add_argument("command", choices=["check", "weekly", "strategy"])
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--root", default=".", help="where data/ and reports/ live")
    parser.add_argument("--no-llm", action="store_true", help="never call the xAI API")
    args = parser.parse_args(argv)

    try:
        config = load_config(Path(args.config))
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1

    key = os.environ.get("XAI_API_KEY", "").strip()
    grok = None
    if key and not args.no_llm:
        grok = Grok(key, os.environ.get("XAI_MODEL") or config.model)

    fetcher = Fetcher(
        delay=config.request_delay,
        allow_private=os.environ.get("MR_ALLOW_PRIVATE_HOSTS") == "1",
    )
    try:
        if args.command == "check":
            return _check(config, fetcher)
        if args.command == "weekly":
            note = "Run with --no-llm: observed changes only." if args.no_llm else NO_KEY
            result = run_weekly(config, Path(args.root), fetcher, grok, _today(), note)
        else:
            result = run_strategy(config, Path(args.root), grok, _today())
    finally:
        fetcher.close()

    print(result.message)
    return 2 if result.failed else 0
