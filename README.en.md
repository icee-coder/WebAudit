# WebAudit

An asynchronous, passive website auditing CLI written in Python. It generates standalone HTML reports and JSON and CSV exports.

[Русская документация](README.md) · [Sample report](examples/demo.html)

## Getting started

Requires Python 3.11 or newer. The core has no runtime dependencies.

```bash
python -m venv .venv
# Activate the environment for your operating system
python -m pip install -e .
python -m webaudit https://example.com
python -m webaudit https://example.com --mode full --max-pages 50 --max-depth 3
```

On Windows PowerShell, run `.\setup.ps1` and then `.\run.ps1 https://example.com`.
Reports are saved under `reports/` by default. Use `--help` for all options.

## Features

- Bounded asynchronous crawling with robots.txt support, timeouts and redirect validation.
- HTTP, broken link and asset checks, SEO, security headers and accessibility checks.
- Response timings, compression, caching and image size heuristics.
- Offline HTML reports in Russian with filters and actionable recommendations.
- Optional Playwright desktop and mobile screenshots and layout checks.

## Browser mode

```bash
python -m pip install -e ".[browser]"
python -m playwright install chromium
python -m webaudit https://example.com --browser
```

Use `--browser-channel chrome` or `msedge` with an installed browser instead.

## Testing

```bash
python -m unittest discover -v
```

Tests use a local synthetic HTTP server. Set `WEBAUDIT_TEST_BROWSER=chrome` to enable the optional browser test.

## Scope and limitations

Audit only sites you are authorized to check. The tool performs passive requests, respects robots.txt by default and blocks private IP addresses unless explicitly enabled for local testing. SEO and accessibility findings are heuristics. The tool does not measure field Core Web Vitals or certify WCAG compliance. Browser mode blocks third-party requests, cookies and POST, which can affect rendering.

Reports may contain sensitive URLs or page data. Review them before sharing. See the Russian documentation for scoring details.

## License

MIT. See [LICENSE](LICENSE).
