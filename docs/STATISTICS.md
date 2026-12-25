# Interpreting a run

Compare arms **within one model, experiment, split and compute regime**.
Specify the primary outcome, baseline, cluster definition, trial count and
missing-data rules before a confirmatory run. Keep matched and unrestricted
compute separate. Extra calls can improve a score at additional cost. Show
both performance and usage. Offline fixtures only test the implementation.

## What enters each estimate

`cognitionlab.stats.summarize(rows, seed)` accepts one experiment and one
split at a time. Each row identifies a model, regime, arm, baseline flag,
item, cluster, trial, status and numeric metrics. Cluster IDs must group all
related versions of a stimulus, including mirrored gambles. An item must
map to the same cluster in every arm. Repeated item/trial keys within an
arm, inconsistent cluster or baseline labels, ambiguous controls and
nonfinite recorded scores produce errors.

1. Count all attempts by status. Score an invalid response, exhausted budget
   or error as zero accuracy. Preserve other recorded measurements such as
   calls and tokens. Failed attempts cannot contribute human choices, regret
   or valid non-tie EV accuracy. Omit absent metrics instead of filling them
   with zero. Always compare the reported coverage with the planned schedule.
   An entirely missing row cannot be counted as an attempted trial.
2. Average observed trials **within each item** for each metric, then average
   the item estimates with equal weight. A cluster with two distinct items
   contributes twice as much as a singleton to the point estimate. A second
   model call on the same item does not increase its weight.
3. For a contrast, first intersect item and trial keys with the marked baseline
   for that metric. Recompute both item estimates using just those pairs.
   Report the item-averaged difference, arm minus baseline, in the metric's own
   units. Positive accuracy and negative cost differences can both be desirable.
   An accuracy difference of 0.08 is eight percentage points. Contrasts can
   differ from subtracting group means if coverage differs. Missing
   measurements can cause selection bias even after matching.

### Reading human similarity

For [experiment E](HUMAN.md), aggregate canonical choices before measuring
the distance to the published frequency. `choice_a` refers to the paper's A
and `first_option` to the first displayed option. For a human rate of 0.75
and choices A, A, A, B, the empirical model rate is 0.75 and
`human_similarity` is 1. The fixed equal-choice reference
`uniform_similarity` is 0.75 on that item. Both formulas use the same set
of items with valid choices. The reference and `human_a` are descriptive
and do not receive arm contrasts.

A high similarity score can result from always picking the first position
under balanced presentations. Check `first_option` and the equal-choice
reference. Few or uneven repeats can bias similarity downwards through
sampling noise. The human shares and model responses are held fixed when
resampling stimuli. Human and model sampling uncertainty require additional
data or a different design. `accuracy` includes EV ties and failed attempts.
`ev_accuracy_nontie` uses valid choices on strictly unequal EVs.
`ev_regret` uses the original monetary units and is lower for better EVs.

## Uncertainty and testing

* **Intervals** use 2,000 [whole-cluster bootstrap](https://pmc.ncbi.nlm.nih.gov/articles/PMC5965657/)
  replicates. For C observed clusters draw C clusters with replacement,
  retaining every contributing item within each selected cluster. Divide the
  sum of those item scores or paired differences by the number of items drawn.
  The 2.5th and 97.5th percentiles give a nominal, pointwise 95% interval.
  These intervals have no simultaneous-coverage guarantee.
* **Paired tests** use the absolute sum of item differences. Apply a common
  random sign to all differences within a cluster and compute the fraction of
  absolute sums at least as large as observed. With at most 15 clusters,
  enumerate all sign patterns up to global sign reversal. Above 15, draw
  4,095 random patterns and use (extreme draws + 1) / 4,096, including the
  observed assignment [as in Phipson and Smyth](https://doi.org/10.2202/1544-6115.1585).
  A valid null requires invariance to independent cluster sign flips, for
  example symmetric independent cluster differences. Equal means alone do
  not imply this. See [Winkler et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC4010955/)
  on exchangeability and sign symmetry.
* **Multiplicity** uses [Holm's step-down procedure](https://www.ime.usp.br/~abe/lista/pdf4R8xPVzCnX.pdf)
  across all available arm-by-metric tests against the baseline within one
  model and regime in this summary. Sort m testable p-values. At rank i
  starting at one, multiply by m − i + 1, take the running maximum and cap
  at one. The correction does not cover repeated analyses, omitted outcomes
  or searching across tasks, models, regimes and runs. Prespecify a larger
  family when that is the scientific question.
* **Limits** matter most with few clusters, shared templates or hand-picked
  items. One cluster yields a point estimate only. Fewer than ten triggers
  a caution, and ten does not guarantee adequacy. With five clusters the
  smallest exact two-sided p-value is 0.0625. Identical differences can give
  zero-width bootstrap intervals even with sparse data. Interpret the
  intervals descriptively for fixed benchmarks. Larger numbers of calls
  cannot create independent stimuli, people or model checkpoints.

## Output contract

The return value contains `groups`, `comparisons`, `warnings` and `seed`.
Results are sorted and reproducible given the same rows, nonnegative integer
seed and locked environment. Seeded NumPy generators depend on the number of
clusters and resampling method, so unrelated metrics cannot change the draws.

| Field | Meaning |
|---|---|
| `groups[].baseline` | Whether this arm is the designated control |
| `groups[].status_counts` | Counts of ok, invalid, budget and error attempts |
| `groups[].metrics[name]` | Item-weighted mean, ci95, n_rows, n_items and n_clusters for this metric |
| `comparisons[].baseline` | Name of the control arm |
| `comparisons[].delta` | Raw paired effect for this arm and metric |
| `comparisons[].n_pairs` | Number of matched item/trial observations |
| `comparisons[].n_items`, `n_clusters` | Distinct paired items and their clusters |
| `comparisons[].ci95`, `p`, `p_holm` | Interval endpoints, two-sided p-value and adjusted p-value, or null with one cluster |
| `warnings` | Coverage, pairing and sample-size cautions |

A missing baseline still allows descriptive summaries. An outcome with no
jointly available observations has no paired estimate. Investigate warnings
and retain failed rows before drawing conclusions.
