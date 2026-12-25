# Local workstation

Start the server from a [configured checkout](../TESTING.md).

```sh
uv run --no-sync python -m cognitionlab serve --port 8765 --root ./runs
```

Open [the local workspace](http://127.0.0.1:8765/). Keep the server on
loopback. The workstation uses bundled assets. API credentials belong in
the server environment. Never enter secrets or private data into a hypothesis,
model ID or condition name.

## Configure a comparison

1. Choose an experiment in the sidebar. On a small screen use the navigation
   button. Each experiment keeps its own draft while the page stays open.
   Reloading resets drafts. **Run history** opens saved work from the server.
2. In **Design**, record a hypothesis, phase, split, trials per item, seed and
   compute regime. Matched budgets use the configured call ceiling.
   Unrestricted runs raise it to at least ten. The remaining limits still
   apply. Choose both to compare regimes separately.
3. In **Conditions**, select a condition, duplicate it and vary one mechanism.
   Use **Make baseline** to move the comparator to the first position.
   Memory word counts describe local text selection. The runtime independently
   limits the prompt received by the model. A full-history store can still
   lose context at this later step.
4. In **Models & limits**, use the offline fixture first. It tests recording
   and analysis with scripted responses. For a provider run, select a provider,
   enter its exact server-allowed model ID, and set prices per million tokens
   and a spending limit. Review decoding options against provider support.
   The page cannot authorize an unlisted model. Confirmatory designs require
   live models, a held-out split, repeated trials and at least two conditions.
5. Check the episode count, maximum calls and estimated cost in **Run plan**.
   Estimates use the supplied prices and limits. They cannot guarantee the
   final invoice. Set an external provider spending limit. Starting or resuming
   a provider run requires a confirmation in the browser.

## Monitor, compare and export

**Start run** opens the run report. The **Hypothesis** label marks the
prediction recorded at setup. Check the estimates and comparisons for the
observed results. Keep this page open for automatic status
updates, or return through run history. **Stop run** requests a pause. Wait
for the saved status before resuming. In-flight calls may already have incurred
charges. Check coverage before using a partial run.

- **Compare** selects a model, regime and metric. Dots show item-weighted
  means. Lines show 95% cluster-bootstrap intervals. Paired differences use
  only common observations. Read the [statistical assumptions](STATISTICS.md)
  before interpreting small samples or multiple comparisons. For experiment E
  compare [human similarity](HUMAN.md) with the equal-choice reference and
  first-position preference, separately from expected value.
- **Inspect trials** selects a model, regime, condition, item and trial.
  The UI labels trials starting at one. The export uses zero-based trials.
  Select an observed step to see the action and outcome, memory records,
  retrieved cues and control transitions. Inspect the submitted prompt under
  **Model calls** to see which evidence actually reached the model. Numeric
  affect traces show simulated controller values.
- **Configuration** displays the exact saved settings. **Use as template**
  replaces the corresponding draft with a copy. The original run stays intact.
- **Export JSON** downloads the saved configuration, raw rows and manifest. A summary is available after completion.
  Row files include prompts. Keep them private. Archive the Git revision,
  dependency lock and dataset provenance alongside exports.

## Browser checks

```sh
uv run --no-sync playwright install --only-shell chromium
uv run --no-sync pytest -m browser tests/test_browser.py
```

Tests start a separate local CLI server with a temporary run directory.
They use the offline fixture for execution.
