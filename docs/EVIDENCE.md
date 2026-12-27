# Question and presentation effects

This offline analysis takes one measured output position per prompt. Keep
a story fixed and ask two questions. Then change one aspect of the story's
presentation and repeat both questions. Supply scores for **two preselected
words that are wrong for both questions**. Keep their ordering, the question
ordering and vocabulary fixed throughout a quartet.

Why measure wrong words? A change in the preferred answer can be obvious.
Other words might also change, even when the answer stays the same. This
comparison can detect an interaction between the question and presentation.
A person's name, absolute position or lexical cue could suffice to cause
one. It cannot on its own locate a fact in a new document or establish use
of evidence. Compare against simpler lexical and positional rules.

## Try it

Run from the installed project root after following the README. These four
vectors are **invented arithmetic inputs**. No model is involved.

```sh
mkdir -p runs
uv run --no-sync python - <<'PY'
from pathlib import Path
import numpy as np
from cognitionlab.evidence import EvidenceStudy, Quartet, Readout

vectors = np.array([
    [2., 1., 4., 2., 3.],
    [0., 1., 0., 4., 3.],
    [1., 1., 3., 1., 4.],
    [1., 1., 1., 3., 3.],
])
rows = [Readout.from_scores(v, (0, 1), target)
        for v, target in zip(vectors, (2, 3, 2, 3), strict=True)]
case = Quartet(family="story", case="order1", probes=(0,1), targets=(2,3),
               original=tuple(rows[:2]), edited=tuple(rows[2:]))
s = EvidenceStudy(study="example", model="arithmetic", scale="logit", cases=(case,))
with Path("runs/example-evidence.json").open("x", encoding="utf-8") as f:
    f.write(s.model_dump_json(indent=2))
PY
uv run --no-sync python -m cognitionlab evidence runs/example-evidence.json
```

The first two scores differ by +1 and −1 before editing, then 0 and 0.
The interaction is (1 − (−1)) − (0 − 0) = 2. Two correct tokens win outright,
the third loses and the fourth ties. The unique target rate is 0.5. A tie
counts as a failure to win uniquely and contributes to a separate tie rate.
The target margin always uses the highest score among **all** vocabulary
IDs other than the target. A supplied list of likely tokens can miss the
strongest competitor. Use a complete vocabulary vector with from_scores.

## Input contract

Use full raw logits or full log probabilities at the same temperature. A
shared additive score offset within a prompt cancels in each gap. Rounding
can still change signs near zero. Preserve raw measurements and report ties.
Never mix backends or checkpoints in one input. Use separate paired analyses
to compare models. Positive log probabilities are rejected. The reduced data cannot certify
normalization across a missing vocabulary. IDs are nonnegative integers. Targets may coincide. Each
Readout contains finite numeric first, second, target and competitor fields.
If loading reduced JSON, the caller must ensure the scores correspond to
the stated IDs. The reader has no token table or source text. The reader
rejects duplicates, impossible maxima and extra fields. It accepts at most
20,000 quartets in a single UTF-8 JSON document of at most 16 MiB.

For a real experiment store the immutable prompt bytes, token IDs, masks,
model revision, numeric precision, backend, generation options, vocabulary
and random seeds alongside the file. Check that changing the presentation
preserves meaning, token length and source positions if the design relies
on those invariances. Determine the predicted sign, thresholds, sources and
family grouping before examining held-out measurements. A positive sign
has no intrinsic meaning without an orientation.

## Unit of analysis

Group dependent cases under one family ID and give each a unique case ID.
The script first averages within families and then gives families equal
weight. A positive interaction earns one, a tie half and a negative one zero.
The sign test counts families whose mean credit exceeds or falls below a
half, drops exact ties, and compares the positive fraction against 0.5.
It assumes independent families and equally likely directions under the
conditional null. The exact binomial interval covers the positive fraction
among informative families. It is distinct from mean credit and the mean
logit effect. If all families tie, the fraction and interval are undefined
and p is 1. If a positive p-value rounds to zero, the report sets
two_sided_p to null and p_underflow to true. Use two_sided_log10_p for
the base-10 logarithm in that case. Report the tie counts. This is one unadjusted test. Additional
orientations, probes, models or benchmarks require a multiplicity plan.

## Separate attention intervention

For accessible model internals, exchange_attention takes two one-dimensional
probability rows for the same head and query site, a tuple of aligned source
indices and one operation. Omit masked entries and use probabilities before
dropout. Raw attention weights are insufficient for testing behavior.

* `mass` adopts the donor's total weight on the group. Both relative
  distributions within the recipient group and its complement are fixed.
* `conditional` adopts the donor proportions within the group and leaves
  every other entry unchanged. Total group weight stays fixed.
* `both` adopts the donor group weights and preserves the recipient's
  relative distribution elsewhere.

For example, with recipient (0.2, 0.3, 0.5), donor (0.6, 0.2, 0.2) and
sites (0, 1), the three outputs are (0.32, 0.48, 0.2), (0.375, 0.125, 0.5)
and (0.6, 0.2, 0.2). The function refuses to assign positive mass using
an undefined conditional. The normalization tolerance is 1e-6. Within that
tolerance, rows that differ from unit sum by more than eight float64 machine
epsilons are renormalized before the operation. Invariance applies to the
resulting input rows. Recompute
values, projections and later layers in the model. Compare with unmodified,
identity and matched unrelated-source controls. Measure answer accuracy
and margin independently. A causal effect on one score only applies to
the actual intervention, context and model.

Relevant precedents include [PASTA, section 3](https://arxiv.org/html/2311.02262v2#S3.SS1),
[attention redistribution in Appendix F.3](https://arxiv.org/html/2612.40377v1#A6.SS3)
and [work on discourse boundaries](https://arxiv.org/abs/2612.12193).
The helper implements probability arithmetic. It does not reproduce those
studies or assume a specific activation interface.
