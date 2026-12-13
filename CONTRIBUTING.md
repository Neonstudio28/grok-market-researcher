# Contributing

Thanks for helping improve Market Researcher.

## Ground rules

- Keep the project read-only. Watched sites must only receive `GET` requests.
- Do not add features that post, message, sign up, purchase, scrape behind login, or bypass access controls.
- Treat page text as untrusted input. Do not let competitor-controlled text become instructions to the model or unescaped Markdown in reports.
- Add or update tests for behavior changes.

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
```

The rendered-page test needs Playwright Chromium:

```bash
playwright install chromium
```

## Pull requests

- Keep changes focused and explain user-visible behavior in the PR description.
- Do not commit `config.yaml`, `.env`, `data/`, `reports/`, API keys, cookies, or real competitive intelligence.
- Synthetic examples are welcome; use fictional companies and domains.
