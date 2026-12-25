# Memory experiments

Instantiate one `Memory` per sample and arm. Supply only observations available
to that agent. Keep scoring labels, future outcomes and the diagnostic snapshot
out of the prompt. Steps are nonnegative integers in nondecreasing order.
The one-based event ID breaks ties within a step.

```python
from cognitionlab.memory import Memory, MemoryConfig, consolidate

memory = Memory(MemoryConfig(semantic=True, tokens=8))
memory.observe("lumen = red", 1, "sensor A", confidence=0.8)
memory.observe("lumen = blue", 3, "sensor B", confidence=0.7)
assert memory.recall("lumen", 2) == ["lumen = red"]
assert memory.recall("lumen", 3) == ["lumen = blue"]
assert memory.recall("lumen", 4, since=4) == []
assert memory.snapshot()["contradictions"][0]["before"] == "red"
assert consolidate(memory.events).episodes[0].evidence == (2,)
```

## Choosing the intervention

| Control | Information available for a read |
| --- | --- |
| Defaults | No observed records retained. Each memory type is opt-in. |
| `working="full"` | Unbounded transcript reference. Bypasses the local token limit for the entire read. A downstream model input cap can still apply. |
| `working="rolling"` | Newest records first during selection. A partially fitting working record contributes its final words and receives a truncation flag. |
| `working="summary"` | Keep the newest value per fact and collapse repeated records. Extract the first sentence up to `summary_tokens` words per record, then apply rolling selection. This can omit qualifications. |
| `prioritize=True` | Prefer working records with greater supplied importance, then newer records. |
| `episodic=True` | Rank all observed events, including actions and outcomes. Use an inclusive `since` and `step` to replay a specific time interval. |
| `semantic=True` | Extract single-line `key = value` observations and outcomes with exactly one equals sign. Normalize key case and spacing. The latest assertion wins even if confidence decreases. |
| `procedural=True` | Retrieve explicit `kind="lesson"` records as text. Never execute a returned instruction as code. |
| `vector=True` | Rank visible events by a local term-frequency cosine plus recency and importance. Exclude zero cosine. No learned embeddings or network use. |
| `consolidate=True` | For episodic and vector reads, collapse identical records from the same source and kind and replace obsolete facts. For procedural reads, merge repeated lessons and trace action sequences to the next outcome. |

Only the last occurrence of an equivalent record provides its displayed
source, importance and confidence. The evidence list includes prior supporting
IDs. Contradictory assertions start a new interval. Facts are valid from
their first supporting step through the event immediately before replacement.
A step query includes all observations recorded for that step so far. Ordinary
episodic and working history can still show superseded values when enabled
alongside semantic memory. This permits explicit interference tests.

### Selection and diagnosis

For bounded reads, `tokens` defaults to 128 whitespace-separated chunks
shared by all components. Long-term candidates compete for `top_k` slots
(default 5) before working context uses any remaining budget. Oversized
long-term cues are skipped whole. Identical text from the same event is shown
once. The selected strings always return in event order.

The score is `0.6 × relevance + 0.2 × decay^age + 0.2 × importance`.
Age counts steps since the event. Default decay is 0.95. The ordinary
retriever measures the fraction of distinct query terms present, with zero
for an empty query. Vector mode uses cosine. Both tokenize case-folded
alphanumerics. Ties favor larger event IDs. Importance and confidence are
separate inputs in [0, 1]. Confidence is metadata and is never estimated
from correctness.

`snapshot()` includes the complete event log, latest facts, contradictions,
lessons, consolidations and last retrieval. Read `ranked` for competing
long-term candidates and `selected` for what the caller actually received.
`filtered_ids` lacked an individual candidate in the interval, while
`dropped_ids` had a candidate that lost selection. Inspect `evidence` for
records represented indirectly. Capture a snapshot after each read if the
study needs every decision. Diagnostics can contain sensitive inputs.

For an interference experiment, insert 0, 2 or 8 unrelated messages between
a fixed cue and the same question. Counterbalance cue placement. Compare
rolling context with and without priority at equal budgets and include a
changed-fact condition. Track whether the correct evidence survived before
scoring the answer. Report partial truncation separately.

### Offline consolidation and strategy evaluation

`consolidate(memory.events)` builds a new index without changing the event
log. Live reads rebuild only the visible interval, preventing later facts or
outcomes from entering an earlier query. An inferred workflow describes
an observed association. Its outcome could be a failure.

```python
from cognitionlab.memory import Memory, MemoryConfig

strategies = Memory(MemoryConfig(procedural=True, consolidate=True))
strategies.observe("unlock", 1, "agent", "action")
strategies.observe("gate opened", 2, "world", "outcome")
assert strategies.recall("gate", 2) == ["unlock => gate opened"]
strategies.observe("opened", 3, "world", "outcome")
strategies.observe("stuck", 4, "world", "outcome")
report = strategies.evaluate_strategy(2, {3: True, 4: False})
assert report["success_rate"] == 0.5
```

The analyst supplies attributed later outcome IDs and binary results. The
report is descriptive, does not change future reads and cannot establish
causality. Test generalization against a matched control on held-out trials.

### Persistence and adapters

Use `memory.save(path)` and `Memory.load(path)` with a unique `pathlib.Path`
per sample or a `Storage` implementing UTF-8 `read_text` and `write_text`.
Saving explicitly replaces the destination with versioned plaintext JSON.
No automatic cross-sample cache exists. Restrict checkpoint access. The log
grows with sample length even for rolling context. This design favors
inspectable replay in small experiments.

Pass an `adapters` mapping to the constructor and again to `load` for custom
components. Keys are `working`, `semantic`, `procedural`, `episodic` and
`vector`. A callable receives an interval-specific `Index` and returns a
sequence of `Cue` objects citing visible event IDs. A disabled switch
prevents that adapter from running. Use trusted, deterministic functions and
record their version separately. The checkpoint stores data only.
