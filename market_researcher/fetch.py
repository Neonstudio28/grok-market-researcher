"""Read-only fetching of public pages.

Only GET requests are ever sent to watched sites. In rendered mode every
non-GET request the page tries to make is aborted. robots.txt is honoured.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "MarketResearcher/1.0 (read-only competitor monitor)"
MAX_BYTES = 3_000_000
MAX_REDIRECTS = 5


class FetchError(Exception):
    pass


@dataclass
class Fetched:
    url: str
    content_type: str
    text: str
    screenshot: bytes | None = None


class Fetcher:
    def __init__(self, delay: float = 1.0, allow_private: bool = False):
        self.delay = delay
        self.allow_private = allow_private
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30.0)
        self._robots: dict[str, RobotFileParser] = {}
        self._last_hit: dict[str, float] = {}
        self._playwright = None
        self._browser = None

    def close(self) -> None:
        self.client.close()
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()

    # -- guards ---------------------------------------------------------

    def _check_url(self, url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise FetchError(f"not a web address: {url}")
        if self.allow_private:
            return
        try:
            infos = socket.getaddrinfo(parts.hostname, None)
        except OSError as exc:
            raise FetchError(f"could not resolve {parts.hostname}") from exc
        for info in infos:
            if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
                raise FetchError(f"{parts.hostname} is not a public address")

    def _wait(self, host: str) -> None:
        remaining = self.delay - (time.monotonic() - self._last_hit.get(host, -1e9))
        if remaining > 0:
            time.sleep(remaining)
        self._last_hit[host] = time.monotonic()

    def _request(self, url: str) -> tuple[int, httpx.Headers, bytes, str]:
        """One GET, no redirect following, with a size cap."""
        self._check_url(url)
        self._wait(urlsplit(url).netloc)
        try:
            with self.client.stream("GET", url) as response:
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise FetchError("page is larger than 3 MB")
                encoding = response.charset_encoding or "utf-8"
                return response.status_code, response.headers, bytes(body), encoding
        except httpx.HTTPError as exc:
            raise FetchError(f"request failed: {exc.__class__.__name__}") from exc

    def _check_robots(self, url: str) -> None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        rules = self._robots.get(origin)
        if rules is None:
            target = origin + "/robots.txt"
            for _ in range(MAX_REDIRECTS + 1):
                status, headers, body, _encoding = self._request(target)
                if status in (301, 302, 303, 307, 308) and "location" in headers:
                    target = urljoin(target, headers["location"])
                    continue
                break
            if status >= 500:
                raise FetchError(f"robots.txt unavailable (HTTP {status})")
            rules = RobotFileParser()
            text = body.decode("utf-8", "replace") if status == 200 else ""
            rules.parse(text.splitlines())
            self._robots[origin] = rules
        if not rules.can_fetch(USER_AGENT, url):
            raise FetchError("robots.txt disallows this page")

    # -- fetching -------------------------------------------------------

    def get(self, url: str, render: bool = False) -> Fetched:
        if render:
            return self._render(url)
        for _ in range(MAX_REDIRECTS + 1):
            self._check_url(url)
            self._check_robots(url)
            status, headers, body, encoding = self._request(url)
            if status in (301, 302, 303, 307, 308) and "location" in headers:
                url = urljoin(url, headers["location"])
                continue
            if status != 200:
                raise FetchError(f"HTTP {status}")
            try:
                text = body.decode(encoding, "replace")
            except LookupError:
                text = body.decode("utf-8", "replace")
            return Fetched(url, headers.get("content-type", ""), text)
        raise FetchError("too many redirects")

    def _start_browser(self):
        if self._browser is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as exc:
                raise FetchError(
                    "render: true needs Playwright (pip install -r requirements-render.txt)"
                ) from exc
            try:
                self._playwright = sync_playwright().start()
                self._browser = self._playwright.chromium.launch()
            except Exception as exc:
                raise FetchError(f"browser would not start: {str(exc).splitlines()[0]}") from exc
        return self._browser

    def _guard_route(self, route) -> None:
        request = route.request
        if request.method != "GET":
            route.abort()
            return
        if request.url.startswith(("http://", "https://")):
            try:
                self._check_url(request.url)
            except FetchError:
                route.abort()
                return
        route.continue_()

    def _render(self, url: str) -> Fetched:
        self._check_url(url)
        self._check_robots(url)
        context = self._start_browser().new_context(
            user_agent=USER_AGENT,
            service_workers="block",
            viewport={"width": 1280, "height": 900},
        )
        try:
            context.route("**/*", self._guard_route)
            page = context.new_page()
            self._wait(urlsplit(url).netloc)
            response = page.goto(url, wait_until="load", timeout=30_000)
            if response is None or response.status != 200:
                raise FetchError(f"HTTP {response.status if response else 'no response'}")
            try:
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:
                pass  # chatty pages never go idle; use what has loaded
            self._check_url(page.url)
            self._check_robots(page.url)
            return Fetched(page.url, "text/html", page.content(), page.screenshot(full_page=True))
        except FetchError:
            raise
        except Exception as exc:
            raise FetchError(f"render failed: {str(exc).splitlines()[0]}") from exc
        finally:
            context.close()
