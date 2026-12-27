# Integration record

The existing public origin had no commits or branches. Administrative root
`cfa39e1782b2aec9d35aa2e0175c593c198ccc76` preserves this starting point.
No local changes predated the build. See tasks.json for gates and results.

Codex CLI 0.180.0, authenticated with ChatGPT. Config reported
gpt-6.3-astra, xhigh, fast, and fast_mode stable/enabled. The model catalog
supported the requested model and effort. Worker launches select both
explicitly. The orchestrator permits three workers plus supervisor and no
per-worker service tier control. Actual serving tier cannot be verified.
Roles rotate across independent worktrees and separate reviews.

## Milestone 0

F, R, H and U merged after independent checks. See docs/UPSTREAM.md,
RESEARCH.md and docs/HUMAN.md. The installed wheel avoids a metric registry
failure seen with a bare upstream source path. A hidden-content canary in an
offline fixture remained in native Inspect sample logs. Restrict native
traces to offline fixtures. Recomputed the nine exact EV ties before data
integration. The ledger stores scores in AGENTS.md rubric order.

## Milestones 1–4

Runtime, memory, control, statistics and protocol reviews passed. The first
runtime review exposed duplicate JSON keys, missing model choices and
cache-accounting omissions. The rerun included all three corrections.
Experiment C originally exhausted a six-call budget. Its template now
reserves eight calls across every arm. A regression distinguishes attempted
from realized verification. Fixed-plan controls, assigned disruption
denominators and complete-report Brier scores reflect scientific review.
CI passed through 3145c90 (113 offline tests). The concurrent README-only
origin/main initialization at 7ca4aec has been preserved on integration.
See docs/PROTOCOLS.md for scope and sampling limitations.

## Milestone 5 and verification

The loopback workstation and CLI share stored configurations, episode
checkpoints and analysis. A reviewer exercised pause and resume, inspected
a saved A episode, and downloaded configurations, manifests, rows and
summary JSON. Browser selectors in the first iteration were ambiguous.
The corrected tests use accessible control roles and names. Three Chromium
tests passed independently. The 122-test integrated workstation checkpoint
and the replication documentation checkpoint passed hosted CI.

The upstream provider smoke check uses Inspect's OpenAI-compatible
transport and a local HTTP fixture. Credential absence and model opt-in
are checked before launching. Factory tests use fake credentials and deny
socket connections. SDK clients need asynchronous cleanup. No hosted model
performance, billing, endpoint configuration or seed determinism has been
established. Do not infer human-level reasoning from these fixtures.

Security review corrected two accounting and validation issues. Unknown
usage now retains its full estimated reservation and request validation
errors omit rejected inputs. The runner stores one transaction per episode.
An attempted resume while source files were being edited correctly rejected
a changed fingerprint. A clean restart with matching sources passed.

### Next research steps

1. Freeze hypotheses and construct new independent, sufficiently powered
   stimulus families before confirmatory analysis. Vary evidence position
   and delay independently of memory architecture.
2. Compare fixed and adaptive routes with a reminder-only control, then
   repeat with equal realized inference usage. Report both exposure and
   success, including trials that never reached the obstruction.
3. Calibrate against randomized and always-first gamble choices before
   comparing models with held-out human observations. Include participant
   uncertainty only with suitable licensed individual-level evidence.

See tasks.json for reviewer identities, rubric subscores, limitations and
feature revisions. Use the GitHub Actions run attached to the checked-out
revision for CI status. The concurrent main initialization remains intact.

## Milestone 6

[CI on the release code](https://github.com/ssa650/CognitionLab/actions/runs/51868019692)
passed on 2796626. It ran 137 tests with one paid smoke test deselected,
checked formatting and lint, type-checked 12 package sources, built the
wheel and source archive, scanned common secret formats and reported no
known vulnerabilities in the dependency audit. The wheel includes the
static workstation and both human-data files. These checks cannot rule
out all defects. The upstream test subset is reported separately.

In a separate clone of integration, the base install used
`uv sync --locked --python 3.12` without provider extras. With uv offline,
`python scripts/reproduce.py` ran 84 A episodes twice, comparing every
non-latency field in each pair. All matched. The fixture solved 12/12
with full history and 2/12 without history, where it always chose unknown.
In the 32-episode development E check, both arms always chose the first
position. Counterbalancing yielded mean agreement 0.90 with the human
frequencies and 0.625 expected-value accuracy. This illustrates why agreement
requires a position-bias control. These numbers characterize the programmed
fixture alone.

## Offline evidence analysis

[Revision 9664a5c](https://github.com/ssa650/CognitionLab/commit/9664a5c575c63858f2d5fbc1aa13bd1f858c381b)
added [question and presentation comparisons](docs/EVIDENCE.md). Ten unit
tests cover reduced numeric measurements and probability row edits. Independent
review caught excess mass near saturation for float32, numerical underflow
of a small sign-test tail and permissive log-probability input. Retesting
included the smallest nonzero binary64 probability. The review score was
96/100. The merged offline suite passed 147 tests with one live test excluded.
Formatting, lint, type checks, the offline build and push CI passed.
The fixtures exercise arithmetic, with no empirical result implied.
