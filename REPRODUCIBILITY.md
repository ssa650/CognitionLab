# Replication protocol

Pin the Git revision and uv.lock. Archive the validated configuration, dataset
revision and split, trial seeds, actual provider identifiers, budgets, observed
outputs, failed rows and analysis settings. Reproduce on a new run directory.
Compare decisions and scores separately from wall time, IDs and provider usage.
A model identifier or seed cannot guarantee a stable hosted deployment.

For confirmatory work freeze the hypothesis, sample size, exclusion policy,
primary outcome, analysis and multiplicity family before opening held-out
results. Flag all subsequent changes as exploratory. Keep negative findings.

## Executable baseline

```sh
uv sync --locked --python 3.12
uv run --no-sync python scripts/reproduce.py
```

The check executes A twice, reloads the first exported config for the second
run, requires 84 successful rows each time and compares every recorded field
except measured latency. It uses a fresh run ID each time and preserves both
directories. IDs, native log timestamps and timing estimates will differ.
For a single run, substitute its ID for RUN_ID below.

```sh
uv run --no-sync python -m cognitionlab status RUN_ID
uv run --no-sync python -m cognitionlab run runs/RUN_ID/config.json
uv run --no-sync inspect view --host 127.0.0.1 --port 7576 --log-dir runs/RUN_ID/logs --no-trust-content
```

For user-supplied LongMemEval records, add `--longmem private/split.json`
to both estimate and run with study A. Supply the identical file on replay.
The manifest hashes the transformed stimuli. Separately record the source
checksum, selected split, license and exclusions. Native logs exist only
for offline runs. Preserve the Git revision, lock and manifest alongside
all exports. Digest checks help detect accidental corruption and cannot
authenticate a hostile local writer.

### Recovery

Use `python -m cognitionlab stop RUN_ID` and `python -m cognitionlab resume RUN_ID`
in the installed environment. Stop takes effect between blocks of up to
16 offline episodes or at the next live episode. Status reports committed
rows. The final block may finish before a pause is observed. Use the same
`--root` and live authorizations. Resume rejects changes in source files,
platform or recorded dependency versions. CPU time and provider state may
still vary. A completed run is idempotent.

A provider error is recorded as a failed trial. Resume proceeds with other
jobs. A live episode interrupted before its checkpoint may already have
incurred charges. Automatic replay is refused in that case. Reconcile with
the provider and start a separately recorded replication. Missing provider
usage consumes the full estimated reservation for that episode. Never edit
the database to remove an unfavorable outcome.
