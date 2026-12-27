# Verification

Use Python 3.12 and uv 0.14.0. Run from the checkout.

```sh
uv sync --python 3.12 --locked --extra providers
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy src
uv run --no-sync playwright install --only-shell chromium
uv run --no-sync pytest -m 'not live'
uv build
```

The default tests exercise offline fixtures. Investigate unexpected network
requests, failing comparisons and skipped browser coverage. Never provide
production credentials to CI.

Install Chromium before the full pytest command above.

```sh
uv run --no-sync playwright install --only-shell chromium
uv run --no-sync pytest -m 'not live and not browser'
uv run --no-sync pytest -m browser
uv run --no-sync python scripts/reproduce.py
```

Run the browser tests on a machine with Chromium dependencies installed.
Linux CI installs them with Playwright. The GitHub workflow runs the combined
non-live suite, format, lint, mypy on package sources, build, a limited
credential-pattern check and pip-audit on exported dependencies. The audit
needs network access. See [upstream coverage](docs/UPSTREAM.md) and the
[opt-in live test](docs/RUNTIME.md). No live provider is required for CI.

Run `uv run --no-sync pytest tests/test_evidence.py` for the synthetic
question and presentation checks. The tests cover crossed effects,
zero-mass boundaries, family weighting, exact sign inference and malformed
inputs. They do not demonstrate recall, localization or transfer.
