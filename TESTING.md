# Verification

Use Python 3.12 and uv 0.14.0. Run from the checkout.

```sh
uv sync --python 3.12 --locked --extra providers
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy src
uv run --no-sync pytest -m 'not live'
uv build
```

The default tests exercise offline fixtures. Investigate unexpected network
requests, failing comparisons and skipped browser coverage. Never provide
production credentials to CI.
