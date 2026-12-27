# Work packages

| Stage | Packages | Exit check |
|---|---|---|
| 0 | F foundation, U upstream, R literature, H data rights | Reproducible environment, verified citations and baseline |
| 1 | K execution | Inspect offline and opt-in model contracts, bounded generation |
| 2 | M memory | Deterministic retrieval, updates, ablations and retention |
| 3 | G control | Observable plans, conflicts, bounded feedback and affect |
| 4 | S statistics, X experiments | Held-out tasks, trials, matched and less restricted runs, export |
| 5 | W workstation | Local experiment setup, monitor, inspect, compare, export |
| 6 | Q replication and review | Independent tests, clean installation, repeatable offline study |

K, M, G and S can develop against separate interfaces. X consumes them.
W consumes X. See tasks.json for package ownership and specific gates.

## Evidence localization

The [offline analysis](docs/EVIDENCE.md) accepts matched next-token scores.
Open questions include whether a score identifies a source when the query
changes but the story stays fixed, whether simpler text retrieval matches it
and whether changing an internal readout changes answer quality. Separately
track single-question accuracy, paired ordering and causal interventions.
