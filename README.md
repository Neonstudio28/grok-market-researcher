# Market Researcher

**A read-only Grok bot and Python runner for competitor market research.**

It monitors competitors' public websites, pricing pages, feeds, positioning, messaging, and visible marketing activity on a standing cadence. It records what changed, flags moves worth knowing about, and suggests concrete strategy adjustments or pivots. It never posts, messages, signs up, buys, or contacts anyone.

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![Tests](https://github.com/Neonstudio28/grok-market-researcher/actions/workflows/tests.yml/badge.svg)

> **Public showcase repository.** This repository is public so the implementation can be inspected, reused, and demonstrated. Do not put real competitor intelligence in a public fork: run real monitoring from a **private** copy. `config.yaml`, `data/`, and `reports/` are gitignored by default, and the scheduled workflow refuses to run if `config.yaml` is present in a public repository.

## What it watches

- Homepage and landing-page positioning
- Pricing and plan packaging
- Headlines, titles, descriptions, and calls to action
- New public page links discovered from watched pages
- Blog or RSS feed posts
- Public web and X search findings for launches, campaigns, partnerships, pricing, and positioning
- Rendered JavaScript pages when `render: true` is enabled
- Ad-library entry points for manual review; the Python runner does not scrape ad libraries

## What it produces

A weekly Markdown brief with:

1. **Could not check** first, so a failure never reads as “no change”
2. Bottom line, flagged competitor moves, and 2–5 suggested counter-moves when an xAI API key is configured
3. Evidence-linked observed changes, including prices by plan, headlines, CTAs, new links, new posts, and page-copy changes
4. Web/X search findings labelled as unverified and accompanied by sources
5. A side-by-side messaging matrix for you and your competitors
6. Screenshots for rendered pages that changed
7. Links to Meta and Google ad-transparency searches

A monthly strategy read ranks durable adjustments or pivots from the last 35 days of evidence.

Synthetic examples are in [`examples/`](examples/):

- [Sample weekly brief](examples/sample-weekly-brief.md)
- [Sample strategy read](examples/sample-strategy-read.md)

If every watched page was read and nothing changed, no weekly brief is written.

## Two ways to run it

| | Grok Bot (`bot/`) | Python runner (`market_researcher/`) |
|---|---|---|
| Best for | Native Grok Bot workflows and meetup demos | Automating in GitHub Actions or locally |
| Needs | A plan that includes Grok Bot | Python 3.10+; optional xAI API key |
| Watches ads | Yes, through the bot's browser and manual review flow | Provides ad-library links plus Grok web/X search |
| Your ad/analytics accounts | Read-only if you sign in yourself | Not connected |
| Scheduler | Grok Bot routines | GitHub Actions cron or manual runs |
| State | Grok Bot memory/skills | `data/` snapshots plus `reports/` briefs |

## A. Set up the Grok Bot

1. Create a bot named **Market Researcher**.
2. Attach the files in [`bot/`](bot/) and send the message in [`bot/setup-message.md`](bot/setup-message.md).
3. Check that ten skills and two paused routines were saved.
4. Test the weekly routine before enabling either routine.

The bot instructions explicitly forbid posting, contacting people, changing settings, running ads, signing up for products, or asking for credentials.

## B. Run the Python monitor locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt            # use requirements-render.txt for render: true
# playwright install chromium              # once, only for render: true

cp config.example.yaml config.yaml         # then edit it
python -m market_researcher check          # verifies pages can be read; saves nothing

export XAI_API_KEY=...                     # optional, from console.x.ai
python -m market_researcher weekly         # first run saves the baseline
python -m market_researcher strategy       # ranked moves from the last 35 days
```

Without an xAI key, or with `--no-llm`, you still get every observed change but no model analysis or web/X research.

## Run on a schedule with GitHub Actions

Use a **private** repository or private copy for real monitoring because briefs and snapshots are committed back to the repository.

1. Copy or fork this repository privately.
2. Add the Actions secret `XAI_API_KEY` under Settings → Secrets and variables → Actions.
3. Edit `config.yaml`, then deliberately commit it with `git add -f config.yaml` because the safe default `.gitignore` excludes it.
4. In Actions, run **Market brief** manually with `check`, then `weekly`.
5. Enable the schedule once the output looks right.

The workflow runs Mondays at 08:00 and on the first day of each month at 10:00 India time. Change the two UTC `cron` lines and `MR_TIMEZONE` in [`.github/workflows/market-brief.yml`](.github/workflows/market-brief.yml) for another cadence or zone. A run turns red when a page or the API could not be read.

## Configuration

Start from [`config.example.yaml`](config.example.yaml):

```yaml
you:
  name: Your Company
  description: One or two sentences on what you sell and to whom.
  pages:
    - url: https://yourcompany.example
      type: home

competitors:
  - name: Competitor One
    x_handle: competitorone
    pages:
      - url: https://competitor-one.example
        type: home
      - url: https://competitor-one.example/pricing
        type: pricing
        render: true
      - url: https://competitor-one.example/blog/rss.xml
        type: feed

model: grok-4.7
research: true
request_delay: 1.0
```

Unknown keys are rejected so configuration typos surface. Per-page `ignore` regular expressions can silence rotating testimonials, counters, cookie banners, and other noisy text.

## Safety and trust model

- Changes are detected by deterministic code comparing saved snapshots, not by the model.
- Model-generated flags and moves must cite real evidence IDs; unsupported findings are removed. This checks citation support, not whether the reasoning is correct.
- Watched sites only ever receive `GET` requests.
- Rendered pages have non-`GET` requests blocked, service workers disabled, and private-network targets refused.
- `robots.txt` is honoured before fetching pages, including across redirects.
- Responses are capped at 3 MB and redirects at 5 hops.
- Page text is passed to Grok as untrusted data; the model has no tool that can post or change anything.
- Website-controlled Markdown is escaped before it appears in reports.
- The only outbound `POST` is the xAI Responses API call used for analysis/search.

## Repository layout

```text
bot/                         Grok Bot instructions, routines, and skills
examples/                    Synthetic example outputs for demos and documentation
market_researcher/           Python monitoring package
  cli.py                     Command-line entry point
  config.py                  YAML validation
  fetch.py                   Read-only public fetching, robots, render sandbox
  extract.py                 HTML/feed extraction
  diff.py                    Snapshot comparison
  grok.py                    xAI Responses API integration and evidence filtering
  report.py                  Safe Markdown report rendering
  runner.py                  Weekly and monthly jobs
  store.py                   Snapshot and run persistence
tests/                       Local fake-site and xAI API tests
.github/workflows/           Test and scheduled brief workflows
config.example.yaml          Annotated configuration template
```

## Limits

- Some sites refuse automated visitors, especially from hosted CI. These appear under “Could not check”.
- A/B tests, rotating testimonials, visitor counters, and localization can create noise; use `ignore` patterns.
- Prices are matched as currency text. Open the page before quoting a change externally.
- A new page is only noticed once a watched page links to it.
- Search findings are leads, not verified facts. The report labels them accordingly.
- The Grok Bot files are instructions and skills, not executable code; import them into Grok Bot and review the saved result before relying on them.

## Tests

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
playwright install chromium        # optional; enables the rendered-page test
python -m pytest -q
```

The test suite uses a local fake website and a stand-in for the xAI API. Before trusting a live schedule, run `check` and one manual `weekly` against your real configuration.

## License and attribution

Released under the [MIT License](LICENSE).

This is an independent rebuild inspired by the public marketplace listing for the [Market Researcher bot by Josh Kim](https://grok-bot.directory/bots/market-researcher). It does not contain the author's original files. If you only want the original bot, use **Add to Grok Bot** on the marketplace listing.
