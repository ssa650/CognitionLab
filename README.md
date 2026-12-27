# CognitionLab

Compare agent memory, goal management, verification and simulated affect on
the same stimuli. Examine what entered the prompt, what action the agent
took, what the environment did next and how outcomes changed relative to
a baseline. The framework extends [Inspect AI](https://inspect.aisi.org.uk/)
through its public Python interfaces.

**Research preview.** The default model is a deterministic software fixture.
It makes no paid calls. The built-in studies demonstrate a method and check
implementation behavior. No results here establish subjective experience or
equivalence to human cognitive processes.

## Run locally

Use macOS or Linux, Python 3.12 and [uv](https://docs.astral.sh/uv/).
Installation needs network access. The default experiment works offline
afterward.

```sh
git clone --branch integration https://github.com/ssa650/CognitionLab.git
cd CognitionLab
uv sync --locked --python 3.12
uv run --no-sync python -m cognitionlab run A
uv run --no-sync python -m cognitionlab serve
```

Open [the workstation](http://127.0.0.1:8765/) and select the saved run.
The CLI prints a run ID. Its directory under `runs/` contains the complete
configuration, manifest, SQLite checkpoints, raw JSON, statistical summary
and native offline logs. The [workstation guide](docs/WORKSTATION.md)
explains controls and exports.

## Design a comparison

| Study | Built-in comparison | Main question |
|---|---|---|
| A | Seven memory configurations | Which facts survive delay, conflicting updates and distractors? |
| B | Static instructions, goals, plans and review | Can the controller recover from a blocked route? |
| C | Framing, numerical state and adaptive policy | How often is the risky option chosen? |
| D | Direct response, checks, error analysis and lessons | Does feedback transfer to later decisions in the same episode? |
| E | Counterbalanced choices on published gambles | Do model choice frequencies resemble human observations? |

```sh
uv run --no-sync python -m cognitionlab template E > study.json
uv run --no-sync python -m cognitionlab estimate study.json
uv run --no-sync python -m cognitionlab run study.json
uv run --no-sync python scripts/reproduce.py
```

Change one field per contrast in the JSON or duplicate a condition in the
workstation. The first condition is the baseline. Choose both regimes to
report common ceilings alongside natural-policy usage under safety limits.
See [protocol definitions](docs/PROTOCOLS.md), [statistical methods](docs/STATISTICS.md)
and [replication checks](REPRODUCIBILITY.md).

For hosted or local models use `uv sync --locked --python 3.12 --extra providers`.
Set credentials outside the configuration, supply exact Inspect model IDs,
input and output prices and a maximum estimated spend. Pass
`--allow-model PROVIDER/MODEL` for each authorized ID to run, resume or serve.
See [model configuration](docs/RUNTIME.md) and [security](SECURITY.md)
before enabling provider access. Inspect provider support varies.

## Research and extension

Use the [offline evidence analysis](docs/EVIDENCE.md) to measure how the
same editing change affects two questions and check answer margins against
the strongest competing token. A local arithmetic example is included.

- [Literature and upstream rights](RESEARCH.md) · [Inspect version audit](docs/UPSTREAM.md)
- [Human reference data](docs/HUMAN.md) · [LongMemEval adaptation](docs/LONGMEM.md)
- [Architecture](ARCHITECTURE.md) · [Memory](docs/MEMORY.md) · [Controller](docs/CONTROL.md)
- [Verification](TESTING.md) · [Progress](PROGRESS.md) · [Work packages](tasks.json)

Original code uses the [MIT license](LICENSE). The bundled aggregate
choice table has [separate CC BY 3.0 attribution](src/cognitionlab/data/NOTICE.md).
Cite the code revision with [CITATION.cff](CITATION.cff) and credit each
underlying study and dataset used.
