"""Load and validate config.yaml. Unknown keys are errors, so typos surface."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml


class ConfigError(Exception):
    pass


@dataclass
class Page:
    url: str
    type: str = "page"
    render: bool = False
    ignore: list[str] = field(default_factory=list)


@dataclass
class Company:
    name: str
    pages: list[Page]
    x_handle: str | None = None
    description: str = ""

    @property
    def domain(self) -> str:
        if not self.pages:
            return ""
        return (urlsplit(self.pages[0].url).hostname or "").removeprefix("www.")


@dataclass
class Config:
    you: Company
    competitors: list[Company]
    model: str = "grok-4.7"
    research: bool = True
    request_delay: float = 1.0


def _keys(data: object, allowed: set[str], where: str) -> dict:
    if not isinstance(data, dict):
        raise ConfigError(f"{where}: expected a mapping")
    unknown = sorted(str(k) for k in set(data) - allowed)
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {', '.join(unknown)}")
    return data


def _page(data: object, where: str) -> Page:
    if isinstance(data, str):
        data = {"url": data}
    data = _keys(data, {"url", "type", "render", "ignore"}, where)
    url = str(data.get("url", ""))
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigError(f"{where}: url must be a full http(s) address, got {url!r}")
    ignore = data.get("ignore") or []
    if not isinstance(ignore, list):
        raise ConfigError(f"{where}: ignore must be a list of patterns")
    for pattern in ignore:
        try:
            re.compile(str(pattern))
        except re.error as exc:
            raise ConfigError(f"{where}: bad ignore pattern {pattern!r}: {exc}") from exc
    return Page(
        url=url,
        type=str(data.get("type", "page")),
        render=bool(data.get("render", False)),
        ignore=[str(p) for p in ignore],
    )


def _company(data: object, where: str, need_pages: bool) -> Company:
    data = _keys(data, {"name", "pages", "x_handle", "description"}, where)
    name = str(data.get("name", "")).strip()
    if not name:
        raise ConfigError(f"{where}: name is required")
    pages = [_page(p, f"{where}.pages[{i}]") for i, p in enumerate(data.get("pages") or [])]
    if need_pages and not pages:
        raise ConfigError(f"{where}: at least one page is required")
    handle = data.get("x_handle")
    return Company(
        name=name,
        pages=pages,
        x_handle=str(handle).lstrip("@") if handle else None,
        description=str(data.get("description", "")).strip(),
    )


def load_config(path: Path) -> Config:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"{path} not found. Copy config.example.yaml to config.yaml.") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from exc

    raw = _keys(raw, {"you", "competitors", "model", "research", "request_delay"}, "config")
    you = _company(raw.get("you"), "you", need_pages=False)
    competitors = [
        _company(c, f"competitors[{i}]", need_pages=True)
        for i, c in enumerate(raw.get("competitors") or [])
    ]
    if not competitors:
        raise ConfigError("config: list at least one competitor")
    names = [c.name.casefold() for c in [you, *competitors]]
    if len(names) != len(set(names)):
        raise ConfigError("config: company names must be unique")
    return Config(
        you=you,
        competitors=competitors,
        model=str(raw.get("model", "grok-4.7")),
        research=bool(raw.get("research", True)),
        request_delay=float(raw.get("request_delay", 1.0)),
    )
