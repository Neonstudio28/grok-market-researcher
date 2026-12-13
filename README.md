# Market Researcher

Watches your competitors' public pages, records what changed, and suggests
counter-moves. It never posts, messages or signs up for anything.

This is an independent rebuild of the
[Market Researcher bot by Josh Kim](https://grok-bot.directory/bots/market-researcher),
written from its [public marketplace listing](https://grok.com/marketplace/bots/market-researcher).
It does not contain the author's original files. If you only want the original,
use **Add to Grok Bot** on the listing.

## Two ways to run it

| | A. Inside Grok Bot (`bot/`) | B. Python runner (`market_researcher/`) |
|---|---|---|
| Needs | A plan that includes Grok Bot | Python 3.10+. An xAI API key for analysis (billed per use) |
| Watches ads | Yes, using the bot's browser | No. Gives you ad library links, plus Grok web/X search |
| Your ad and analytics accounts | Yes, read-only, you sign in | No |
| Runs on a schedule | Grok Bot routines | GitHub Actions |

## A. Grok Bot

1. Create a bot named **Market Researcher**.
2. Attach the files in `bot/` and send the message in [`bot/setup-message.md`](bot/setup-message.md).
3. Check that ten skills and two paused routines were saved.

## B. Python runner

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt            # requirements-render.txt for render: true
# playwright install chromium              # once, only for render: true

cp config.example.yaml config.yaml         # then edit it
python -m market_researcher check          # can every page be read? saves nothing

export XAI_API_KEY=...                     # optional, from console.x.ai
python -m market_researcher weekly         # first run saves the baseline
python -m market_researcher strategy       # ranked moves from the last 35 days
```

Without a key (or with `--no-llm`) you still get every observed change, just no
analysis or search.

### On a schedule with GitHub Actions

1. Keep the repository **private**: briefs and snapshots are committed to it.
2. Add the secret `XAI_API_KEY` (Settings, Secrets and variables, Actions).
3. Commit your `config.yaml`. Until it exists, scheduled runs do nothing.
4. Actions, **Market brief**, Run workflow, choose `check`, then `weekly`.

It then runs Mondays 08:00 and on the 1st at 10:00, India time. Change the two
`cron` lines (UTC) and `MR_TIMEZONE` in `.github/workflows/market-brief.yml` for
another zone. A run turns red when a page or the API could not be read.

## What a brief contains

- **Could not check**, first, so a failure never reads as "no change"
- Bottom line, flagged moves and 2 to 5 counter-moves (needs a key)
- Observed changes: prices by plan, headlines, titles, calls to action, new
  page links, new blog posts, page copy
- Search findings with their sources, labelled as unverified
- A side-by-side messaging table
- Links to each competitor's ads in the Meta and Google libraries

If every page was read and nothing changed, no brief is written.

## How it stays honest and read-only

- Changes are found by code comparing saved snapshots, not by the model.
- A model flag or move that cites no real change, page claim or search finding is
  removed. This checks that the citation exists, not that the reasoning is right.
- Watched sites only ever receive `GET` requests; rendered pages have other
  requests blocked. `robots.txt` is honoured. The one `POST` goes to `api.x.ai`.
- Page text is passed to the model as untrusted data. The model can search, but
  has no tool that can post or change anything.

## Limits

- Some sites refuse automated visitors, especially from GitHub's servers. They
  show under "Could not check".
- A/B tests, rotating testimonials and visitor counters create noise. Silence
  them with `ignore` patterns.
- Prices are matched as currency text. Check the page before quoting a change.
- A new page is only noticed once a watched page links to it.

## Tests

```bash
pip install -r requirements-dev.txt && python -m pytest
```

The tests use a local fake website and a stand-in for the xAI API. **The live
xAI API and real competitor sites have not been exercised**, so run `check` and
one `weekly` by hand before trusting the schedule. The `bot/` files have not been
imported into a real Grok Bot either.
