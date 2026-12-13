"""Turn a fetched page or feed into a small, comparable snapshot."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, NavigableString

from .fetch import Fetched, FetchError

MIN_WORDS = 25

PRICE_RE = re.compile(
    r"(?:US\$|\$|€|£|₹|¥|\bRs\.?|\b(?:USD|EUR|GBP|INR)\b)\s?\d(?:[\d,]*\d)?(?:\.\d+)?"
    r"(?:\s?[kKmM]\b)?"
    r"(?:\s?(?:/|\bper\b)\s?[A-Za-z]+){0,2}"
)
CTA_RE = re.compile(
    r"\b(start|get|try|book|sign ?up|demo|buy|subscribe|free|contact sales|talk to|join|"
    r"waitlist|download|request|upgrade)\b",
    re.I,
)
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "body", "button", "caption", "dd", "div",
    "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3",
    "h4", "h5", "h6", "header", "label", "li", "main", "nav", "ol", "p", "pre", "section",
    "summary", "table", "tbody", "td", "th", "thead", "tr", "ul",
}
HEADINGS = {"h1", "h2", "h3", "h4"}


def _clean(text: str) -> str:
    return " ".join(text.split())


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for item in items:
        if item and item.casefold() not in seen:
            seen.add(item.casefold())
            out.append(item)
    return out


def _join(base: str, href: str) -> str:
    """urljoin that shrugs off malformed links instead of raising."""
    try:
        return urljoin(base, href)
    except ValueError:
        return ""


def is_feed(fetched: Fetched) -> bool:
    head = fetched.text.lstrip()[:200].lower()
    kind = fetched.content_type.lower()
    if "html" in kind or head.startswith(("<!doctype html", "<html")):
        return False
    return "rss" in kind or "atom" in kind or head.startswith(("<?xml", "<rss", "<feed"))


def _feed(fetched: Fetched) -> dict:
    try:
        root = ET.fromstring(fetched.text.lstrip().encode("utf-8"))
    except (ET.ParseError, ValueError) as exc:
        raise FetchError(f"feed did not parse: {exc}") from exc
    posts = []
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        title, link = "", ""
        for child in element:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "title":
                title = _clean("".join(child.itertext()))
            elif tag == "link" and child.get("rel", "alternate") == "alternate":
                link = child.get("href") or _clean(child.text or "")
        if title or link:
            posts.append({"title": title, "link": _join(fetched.url, link) if link else ""})
    if not posts:
        raise FetchError("feed has no entries")
    return {"kind": "feed", "posts": posts}


def _text_blocks(root) -> list[tuple[str, bool]]:
    """(text, is_heading) for each run of text sharing a block element."""
    blocks: list[tuple[str, bool]] = []
    current, heading, buffer = None, False, []
    link = None

    def flush():
        text = _clean("".join(buffer))
        if text:
            blocks.append((text, heading))
        buffer.clear()

    for node in root.descendants:
        if type(node) is not NavigableString:  # skips comments, doctypes, CData
            if getattr(node, "name", None) == "br":
                buffer.append(" ")
            continue
        block, is_heading, anchor = None, False, None
        for parent in node.parents:
            if anchor is None and parent.name == "a":
                anchor = parent
            if block is None and parent.name in BLOCK_TAGS:
                block = parent
            if parent.name in HEADINGS:
                is_heading = True
        if block is not current:
            flush()
            current, heading = block, is_heading
        if anchor is not None and link is not None and anchor is not link:
            buffer.append(" ")  # neighbouring menu links are separate words
        link = anchor
        buffer.append(str(node))
    flush()
    return blocks


def _html(fetched: Fetched, ignore: list[re.Pattern]) -> dict:
    soup = BeautifulSoup(fetched.text, "html.parser")

    def keep(text: str) -> bool:
        return not any(p.search(text) for p in ignore)

    title = _clean(soup.title.get_text()) if soup.title else ""
    meta = soup.find("meta", attrs={"name": "description"}) or soup.find(
        "meta", attrs={"property": "og:description"}
    )
    description = _clean(meta.get("content", "")) if meta else ""

    for tag in soup(["script", "style", "noscript", "template", "svg", "iframe", "head"]):
        tag.decompose()
    for tag in soup.select("[hidden]"):
        tag.decompose()

    links, ctas = [], []
    host = urlsplit(fetched.url).netloc
    for anchor in soup.find_all(["a", "button"]):
        label = _clean(anchor.get_text(" "))
        if label and len(label) <= 40 and CTA_RE.search(label) and keep(label):
            ctas.append(label)
        href = anchor.get("href")
        if anchor.name == "a" and href:
            target = urlsplit(_join(fetched.url, href))
            if target.scheme in ("http", "https") and target.netloc == host:
                address = f"{target.scheme}://{target.netloc}{target.path.rstrip('/') or '/'}"
                if keep(address):
                    links.append(address)

    lines, headings, prices = [], [], []
    plan = ""
    for text, is_heading in _text_blocks(soup):
        if not keep(text):
            continue
        lines.append(text)
        found = [_clean(m.group(0)) for m in PRICE_RE.finditer(text)]
        if is_heading:
            headings.append(text)
            if not found:
                plan = text[:80]
        for price in found:
            entry = {"plan": plan, "price": price}
            if entry not in prices:
                prices.append(entry)

    if len(" ".join(lines).split()) < MIN_WORDS and not prices:
        raise FetchError(
            "almost no readable text (blocked, or built by JavaScript: try render: true)"
        )
    return {
        "kind": "html",
        "title": title if keep(title) else "",
        "description": description if keep(description) else "",
        "headings": _unique(headings),
        "lines": _unique(lines),
        "prices": prices,
        "ctas": _unique(ctas),
        "links": _unique(links),
    }


def extract(fetched: Fetched, ignore: list[str] | None = None) -> dict:
    patterns = [re.compile(p, re.I) for p in ignore or []]
    if is_feed(fetched):
        snapshot = _feed(fetched)
        snapshot["posts"] = [
            p for p in snapshot["posts"] if not any(r.search(p["title"]) for r in patterns)
        ]
    else:
        snapshot = _html(fetched, patterns)
    snapshot["url"] = fetched.url
    return snapshot
