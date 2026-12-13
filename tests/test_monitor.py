import json
from datetime import date

import httpx
import pytest

from market_researcher.config import Company, Config, ConfigError, Page, load_config
from market_researcher.extract import extract
from market_researcher.fetch import Fetched, Fetcher, FetchError
from market_researcher.grok import API_URL, Grok, keep_supported
from market_researcher.runner import run_strategy, run_weekly
from pages import FEED, item, page

DAY1, DAY2, DAY3 = date(2026, 12, 7), date(2026, 12, 14), date(2026, 12, 21)


@pytest.fixture
def fetcher():
    f = Fetcher(delay=0, allow_private=True)
    yield f
    f.close()


def config(site, research=False):
    return Config(
        you=Company("Mine", [Page(f"{site.url}/me")], description="Reporting tool"),
        competitors=[
            Company("Rival", [Page(f"{site.url}/rival"), Page(f"{site.url}/feed")], x_handle="rival")
        ],
        research=research,
    )


def seed(site):
    site.pages["/me"] = page("Mine", "Reports without the pain", "$19")
    site.pages["/rival"] = page("Rival", "Reports in minutes", "$29")
    site.pages["/feed"] = (200, FEED.format(items=item("a", "Hello")), "application/rss+xml")


def change_rival(site):
    site.pages["/rival"] = page(
        "Rival", "AI reports in seconds", "$39", cta="Book a demo",
        extra="<p>Now with SOC 2 compliance for every plan.</p>",
        nav='<a href="/enterprise">Enterprise</a>',
    )
    site.pages["/feed"] = (
        200, FEED.format(items=item("b", "Launching Rival AI") + item("a", "Hello")),
        "application/rss+xml",
    )


def test_extract_reads_prices_by_plan_and_ignores_scripts():
    snap = extract(Fetched("https://x.example/p", "text/html", page("T", "H", "₹1,499")))
    assert snap["prices"] == [{"plan": "Pro", "price": "₹1,499/month"}]
    assert "Start free trial" in snap["ctas"]


def test_menu_links_do_not_run_together():
    html = '<nav><a href="/a">Home</a><a href="/b">Pricing</a></nav><p>' + "word " * 30 + "</p>"
    assert "Home Pricing" in extract(Fetched("https://x.example/", "text/html", html))["lines"]


def test_malformed_link_is_skipped():
    html = "<a href='http://[bad'>Get started</a><p>" + "word " * 30 + "</p>"
    assert extract(Fetched("https://x.example/", "text/html", html))["links"] == []


def test_one_broken_page_does_not_stop_the_run(site, fetcher, tmp_path, monkeypatch):
    seed(site)
    real = fetcher.get

    def get(url, render=False):
        if url.endswith("/rival"):
            raise RuntimeError("boom")
        return real(url, render)

    monkeypatch.setattr(fetcher, "get", get)
    result = run_weekly(config(site), tmp_path, fetcher, None, DAY1)
    assert result.failed and "could not read (RuntimeError)" in result.path.read_text()


def test_baseline_then_changes_then_quiet(site, fetcher, tmp_path):
    seed(site)
    first = run_weekly(config(site), tmp_path, fetcher, None, DAY1)
    text = first.path.read_text()
    assert "First look" in text and "Messaging side by side" in text and not first.failed

    change_rival(site)
    second = run_weekly(config(site), tmp_path, fetcher, None, DAY2)
    text = second.path.read_text()
    for expected in (
        "removed: Pro: $29/month", "added: Pro: $39/month", "added: AI reports in seconds",
        "added: Book a demo", "/enterprise", "SOC 2", "Launching Rival AI",
    ):
        assert expected in text, expected
    assert "$999" not in text

    third = run_weekly(config(site), tmp_path, fetcher, None, DAY3)
    assert third.path is None and "No changes" in third.message
    assert {method for method, _ in site.methods} == {"GET"}


def test_failure_is_reported_and_baseline_is_kept(site, fetcher, tmp_path):
    seed(site)
    run_weekly(config(site), tmp_path, fetcher, None, DAY1)
    site.pages["/rival"] = (503, "down", "text/html")
    down = run_weekly(config(site), tmp_path, fetcher, None, DAY2)
    assert down.failed and "HTTP 503" in down.path.read_text()

    site.pages["/rival"] = page("Rival", "Reports in minutes", "$35")
    back = run_weekly(config(site), tmp_path, fetcher, None, DAY3)
    assert "removed: Pro: $29/month" in back.path.read_text()


def test_block_page_does_not_replace_baseline(site, fetcher, tmp_path):
    seed(site)
    site.pages["/rival"] = page("Rival", "Reports in minutes", "$29", extra="<p>" + "word " * 200 + "</p>")
    run_weekly(config(site), tmp_path, fetcher, None, DAY1)
    site.pages["/rival"] = "<html><body><p>" + "Checking your browser please wait. " * 6 + "</p></body></html>"
    result = run_weekly(config(site), tmp_path, fetcher, None, DAY2)
    assert result.failed and "lost over 80%" in result.path.read_text()


def test_robots_is_honoured(site, fetcher):
    seed(site)
    site.pages["/robots.txt"] = (200, "User-agent: *\nDisallow: /rival\n", "text/plain")
    with pytest.raises(FetchError, match="robots.txt"):
        fetcher.get(f"{site.url}/rival")
    assert ("GET", "/rival") not in site.methods


def test_redirect_cannot_dodge_robots(site, fetcher):
    seed(site)
    site.pages["/robots.txt"] = (200, "User-agent: *\nDisallow: /rival\n", "text/plain")
    site.pages["/go"] = (302, "/rival", "text/html")
    with pytest.raises(FetchError, match="robots.txt"):
        fetcher.get(f"{site.url}/go")


def test_private_addresses_are_refused(site):
    strict = Fetcher(delay=0)
    with pytest.raises(FetchError, match="not a public address"):
        strict.get(f"{site.url}/me")
    strict.close()
    assert site.methods == []


def test_config_rejects_typos(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("you: {name: A}\ncompetitor: []\n")
    with pytest.raises(ConfigError, match="unknown key"):
        load_config(path)


def test_unsupported_findings_are_dropped():
    kept, dropped = keep_supported(
        [{"evidence": ["C1", "C9"]}, {"evidence": ["C9"]}, {"evidence": []}], {"C1"}
    )
    assert kept == [{"evidence": ["C1"]}] and dropped == 2


def fake_grok(seen, fail=False):
    """Stands in for api.x.ai, replying in the documented Responses API shape."""

    def handler(request):
        assert str(request.url) == API_URL
        body = json.loads(request.content)
        seen.append(body)
        if fail:
            return httpx.Response(400, text="bad model")
        if "tools" in body:
            text, notes = "- 12 Dec: ran a launch campaign [[1]](https://news.example/a)", [
                {"type": "url_citation", "url": "https://news.example/a"}
            ]
        else:
            name = body["text"]["format"]["name"]
            move = {"action": "Publish a plain price comparison", "why": "They raised prices.",
                    "verdict": "adjust", "evidence": ["S1" if name == "strategy_read" else "C1"]}
            if name == "strategy_read":
                answer = {"summary": "Rival is moving upmarket.", "moves": [{**move, "first_step": "Draft it"}]}
            else:
                answer = {
                    "summary": "Rival raised its price.",
                    "flags": [{"competitor": "Rival", "severity": "high", "what_happened": "Invented thing.",
                               "why_it_matters": "x", "evidence": ["C99"]}],
                    "counter_moves": [{**move, "effort": "low"}],
                }
            text, notes = json.dumps(answer), []
        content = [{"type": "output_text", "text": text, "annotations": notes}]
        return httpx.Response(200, json={"output": [{"type": "message", "content": content}]})

    grok = Grok("test-key", "grok-4.7", httpx.Client(transport=httpx.MockTransport(handler)))
    grok.retry_wait = 0
    return grok


def test_analysis_search_and_strategy(site, fetcher, tmp_path):
    seed(site)
    seen = []
    run_weekly(config(site), tmp_path, fetcher, None, DAY1)
    change_rival(site)
    result = run_weekly(config(site, research=True), tmp_path, fetcher, fake_grok(seen), DAY2)
    text = result.path.read_text()
    assert "Publish a plain price comparison" in text
    assert "Invented thing" not in text and "1 model finding(s) were removed" in text
    assert "https://news.example/a" in text

    search = seen[0]
    assert [t["type"] for t in search["tools"]] == ["web_search", "x_search"]
    assert search["tools"][1]["allowed_x_handles"] == ["rival"]
    assert search["tools"][1]["from_date"] == "2026-12-07"

    monthly = run_strategy(config(site), tmp_path, fake_grok(seen), DAY3)
    assert "Rival is moving upmarket" in monthly.path.read_text()


def test_api_failure_still_writes_the_changes(site, fetcher, tmp_path):
    seed(site)
    run_weekly(config(site), tmp_path, fetcher, None, DAY1)
    change_rival(site)
    result = run_weekly(config(site), tmp_path, fetcher, fake_grok([], fail=True), DAY2)
    text = result.path.read_text()
    assert result.failed and "Analysis failed" in text and "Pro: $39/month" in text


def test_website_text_cannot_inject_markdown(site, fetcher, tmp_path):
    seed(site)
    run_weekly(config(site), tmp_path, fetcher, None, DAY1)
    site.pages["/rival"] = page("Rival", "Click [here](https://evil.example) now", "$29")
    result = run_weekly(config(site), tmp_path, fetcher, None, DAY2)
    assert "[here](https://evil.example)" not in result.path.read_text()


def test_rendered_page_reads_javascript_and_sends_only_gets(site, fetcher):
    pytest.importorskip("playwright")
    site.pages["/app"] = """<html><head><title>App</title></head><body><div id="root"></div>
<script>
fetch('/track', {method: 'POST', body: 'x'}).catch(() => {});
document.getElementById('root').innerHTML =
  '<h3>Team</h3><p>$49 per month for the whole team, billed yearly with onboarding included.</p>';
</script></body></html>"""
    try:
        fetched = fetcher.get(f"{site.url}/app", render=True)
    except FetchError as exc:
        if "browser would not start" in str(exc):
            pytest.skip(str(exc))
        raise
    assert extract(fetched)["prices"] == [{"plan": "Team", "price": "$49 per month"}]
    assert fetched.screenshot and fetched.screenshot.startswith(b"\x89PNG")
    assert all(method == "GET" for method, _ in site.methods)
