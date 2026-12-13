# Security policy

Market Researcher is intentionally read-only, but defects in URL validation, sandboxing, report escaping, or secret handling are security-sensitive.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting (Security → Advisories → Report a vulnerability) instead of opening a public issue.

Do not include API keys, cookies, private competitor data, or unpublished research in a report. Redact secrets and use synthetic examples where possible.

## Operational safety

- Run real monitoring from a private repository or private copy.
- Never commit `.env`, `config.yaml`, `data/`, or `reports/` to a public repository.
- The GitHub Actions workflow refuses to run when `config.yaml` exists in a public repository, but this is a backstop, not a substitute for private operation.
