"""Snapshots and run history as plain JSON files, so git keeps the audit trail."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "x"


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def unused_path(directory: Path, stem: str, suffix: str) -> Path:
    path, number = directory / f"{stem}{suffix}", 2
    while path.exists():
        path, number = directory / f"{stem}-{number}{suffix}", number + 1
    return path


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)

    def _snapshot_path(self, company: str, url: str) -> Path:
        folder = f"{slug(company)}-{_digest(company)}"
        page = f"{slug(urlsplit(url).path or 'home')}-{_digest(url)}.json"
        return self.root / "snapshots" / folder / page

    def load(self, company: str, url: str) -> dict | None:
        path = self._snapshot_path(company, url)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def save(self, company: str, url: str, snapshot: dict) -> None:
        text = json.dumps(snapshot, ensure_ascii=False, indent=1)
        write_text(self._snapshot_path(company, url), text + "\n")

    def add_run(self, day: date, record: dict) -> None:
        path = unused_path(self.root / "runs", day.isoformat(), ".json")
        write_text(path, json.dumps(record, ensure_ascii=False, indent=1) + "\n")

    def runs_since(self, today: date, days: int) -> list[dict]:
        cutoff = today - timedelta(days=days)
        records = []
        for path in sorted((self.root / "runs").glob("*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            if date.fromisoformat(record["date"]) >= cutoff:
                records.append(record)
        return sorted(records, key=lambda r: r["date"])

    def last_run_date(self) -> date | None:
        dates = [p.stem[:10] for p in (self.root / "runs").glob("*.json")]
        return date.fromisoformat(max(dates)) if dates else None
