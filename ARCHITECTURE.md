# Architecture

CognitionLab extends Inspect AI through public interfaces. Each sample owns
its memory, goals, action budget and simulation. The experimental unit is a
stimulus or linked family. Trials are nested in that unit. Conditions share
stimuli, seeds and declared ceilings. Answers and human frequencies remain
in the scorer. Controllers see only observations and explicit feedback.

A bounded environment separates model proposals from applied actions.
Memory reads, control transitions, tool outcomes and reported confidence are
observable. These computational variables cannot establish subjective experience.
The research export omits private reasoning and raw API payloads. Inspect
View handles native offline traces. The local workstation focuses on condition
comparisons and state inspection.

## Execution path

1. `design.Study` validates a protocol. `schedule` creates paired jobs without
   passing condition names, answer keys or labels into the prompt. The first
   arm is the comparator. Every model receives its own sequence of jobs.
2. `runs.Run` checks reservations and exact authorizations before allocating a
   private run directory. The SQLite plan freezes configuration, optional
   external stimuli and source fingerprints. A POSIX file lock admits a single
   writer. A committed episode is the unit of recovery.
3. `runtime.evaluate` wraps the offline policy in an Inspect Task with
   Samples, a solver, state store and scorer. Live runs call Inspect Model.generate
   directly so provider transcripts stay out of native sample logs.
   `runtime.Session` constructs the prompt, bounds calls and validates the
   final JSON. It handles each verification as another measured inference.
4. `episodes.Episode` instantiates new `Memory` and `Control` objects. It
   translates only legal responses into bounded simulated actions. The
   route world supports collect, deliver, recharge and detour. There is no
   shell, network tool, dynamic code loader or general-purpose model executor.
5. `stats.summarize` reduces JSON-compatible rows into estimates and paired
   contrasts within each model and budget regime. The web client reads
   persisted observations through `web.application`. It polls a separate
   process so stopping a worker does not require a long HTTP request.

## Replacement points

The Python API accepts alternate memory and control factories in
`Episode(study, job, model, memory_factory=..., control_factory=...)`.
A factory receives the corresponding arm configuration. Control also
receives the objective and resources. Pass a function returning
`Memory(config, adapters={"vector": my_ranker})` to replace a cue source.
The ranker receives a visible Index and must return provenance-bearing
Cue objects. Control accepts attention and affect functions. A subclass
can change the decision to verify. Preserve the snapshot schema and add
an intervention-specific test. Inject only trusted local implementations.
The CLI and web configuration intentionally expose built-in switches only.

For a new study, generate public stimuli and private scoring fields,
implement an environment transition function, specify failure handling and
clusters, test for target leakage and add an explicit configuration choice.
Use a new run for each revised protocol. Changing study code invalidates
old checkpoints for resume.

## Evidence measurements

The offline [evidence analysis](docs/EVIDENCE.md) accepts a frozen set of
four matched next-token observations per case. Extraction of vocabulary
scores, group-level summaries and a numerical attention intervention are
separate operations. The intervention has no model access and requires an
independently instrumented model to measure its effects. The existing Inspect
runner and live-provider policy are unchanged.
