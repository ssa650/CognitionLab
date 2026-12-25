# What a controlled cognitive ablation can tell us

**Recommendation.** Extend [Inspect's task, solver and scorer interfaces](https://inspect.aisi.org.uk/tasks.html).
Keep the environment, answer key and scoring rule outside the agent. Vary one
observable mechanism at a time within matched trials. Compare behavior with
human observations only where the tasks and measurements align. Neither a
behavioral match nor a mismatch establishes anything about consciousness.

This is a targeted review and design proposal as of 2026-12-25. It separates
findings reported by the authors from suggested experiments. No published
result below is a result for CognitionLab.

## What to take from the six starting points

### CoALA gives the interventions a common vocabulary

[Sumers et al., CoALA, §§4–5](https://arxiv.org/html/2309.02427v3) distinguish
short-lived working context, records of experiences, general facts and
procedures. They distinguish retrieval and learning from reasoning and acting
in the world. This is an organizing framework. It does not establish that
each module helps, or that its implementation resembles a human process.

Use independent switches for each store and log writes, reads and the context
actually delivered. Call a retrieved lesson a *textual* procedural aid.
CoALA's broader notion includes executable procedures and model parameters,
which a text-only intervention cannot isolate.

### Concordia separates an agent's proposed action from its consequences

[Vezhnevets et al., Concordia](https://arxiv.org/abs/2312.03664) assign a game
master responsibility for resolving actions in a shared world. The
[component guide](https://github.com/google-deepmind/concordia/blob/82d836e172374eaefbfc5d0e52baae0bd2134dca/concordia/components/README.md)
shows how observation, memory and action selection can be composed. Borrow
that separation. A generative referee could change feedback between arms or
reward persuasive prose. Use fixed transition rules and replayable stimuli
for the first experiments. Reserve a generative world for a separately
validated generalization study.

### CogBench measures differences that accuracy can hide

[Coda-Forno et al., ICML 2024](https://proceedings.mlr.press/v235/coda-forno24a.html)
report ten behavioral metrics across seven psychology experiments and 40
language models. They model dependencies among related models and find
prompt-sensitive effects. Equal scores can coexist with different choice
policies. Retain trial-level choices, option order, feedback and task version.
Estimate a condition-specific effect such as a change in risky choices after
loss. A model-level association with training history cannot identify the
effect of adding a particular component to a fixed model.

### LongMemEval separates finding evidence from using it

[Wu et al., ICLR 2025](https://arxiv.org/abs/2410.10813) use 500 questions to
probe extraction, reasoning across sessions, time, updates and abstention.
Their design separates indexing, retrieval and reading. In a synthetic test,
score evidence coverage and end answers separately. Compare retrieval against
a diagnostic condition given only the correct evidence, and report false
answers on genuinely unanswerable items. An improvement with supplied
evidence points toward a retrieval or filtering problem.

The [release schema](https://github.com/xiaowu0162/LongMemEval/blob/9e0b455f4ef0e2ab8f2e582289761153549043fc/README.md)
includes answer-bearing turn markers, evidence IDs and an abstention suffix
on some question IDs. Keep those, answers and category labels exclusively
on the scoring side. Oracle histories need explicit date ordering. The
published evaluation example uses a hosted judge. Deterministically scored
local probes are different tests and should not be reported as LongMemEval scores.

### MemGPT motivates a controlled context budget

[Packer et al., MemGPT](https://arxiv.org/html/2310.08560v2) evaluate tiered
memory and transfer between active context and external storage on conversation
and document tasks. Separate storage capacity, retrieval policy and the
cost of managing memory. Hold the visible budget constant for comparisons
of retrieval policies. Report full history as a separate reference where
it exceeds that budget. A deterministic local store does not reproduce the
paper's learned decisions about when to move information.

### Consciousness in Artificial Intelligence sets an interpretation boundary

[Butlin et al.](https://arxiv.org/abs/2308.08708) derive candidate computational
indicators from several theories and assess systems against them. Theories,
evidence requirements and the link from an indicator to subjective experience
remain contested. A labeled state variable, confidence report, first-person
statement or human-like distribution of choices cannot establish or rule out
experience. Do not combine these outcomes into a consciousness score. Describe
exactly which inputs, state transitions and decisions changed.

## Additional evidence and proposed tests

Each row proposes a test. The controls are important even if the intervention
lowers task performance.

| Question | Evidence motivating the test | Contrast and readout | Main alternative explanation |
| --- | --- | --- | --- |
| A. Does memory retain useful evidence? | [Park et al.](https://arxiv.org/html/2304.03442v2) combine recency, importance and relevance. [Liu et al.](https://arxiv.org/abs/2307.03172) find that evidence position affects recall. | Vary one store or ranking term at a time. Cross delay with distractors and changed facts. Measure evidence recall at a fixed budget, stale answers and correct abstentions. | More text or favorable positioning could help. Match length with unrelated records, vary position and compare to rolling history. |
| B. Does a maintained goal change actions after interruption? | [PlanBench](https://arxiv.org/abs/2206.10498) uses formal planning domains to test plan validity and changes in world state. | Give both arms the same goal initially. Interrupt, resume, then reverse the goal on some trials. Score legal transitions, completion within budget and continued pursuit of an obsolete goal. | A repeated instruction may provide the entire benefit. Include a reminder-only arm and balance action labels. |
| C. Does a simulated affect variable change a decision policy? | [Rutledge et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC4143018/) relate recent expectations and prediction errors to **human reports** during risky decisions. | Hold offers and observed outcomes fixed. Vary a bounded, decaying update versus a frozen or permuted signal. Estimate the difference in next-choice rates at matched expected value. | Reward history can affect ordinary learning. Give controls the same history. A change in choices establishes neither emotion nor replication of the human self-report study. |
| D. Does monitoring improve calibration or correction? | [Kadavath et al.](https://arxiv.org/abs/2207.05221) show format-sensitive self-evaluation. [Huang et al.](https://arxiv.org/abs/2310.01798) report cases of worse reasoning after unsupported revision. | Record initial answer and probability before feedback, then final answer. Report mean squared error of confidence against binary correctness (Brier score), fixes and new errors separately. | Extra sampling or feedback may help. Include a second independent attempt with the same call budget. Separate externally assisted revision. |
| E. Which behavior agrees with human observations? | [CogBench](https://proceedings.mlr.press/v235/coda-forno24a.html) illustrates why aggregate performance alone is insufficient. | Use a licensed, protocol-matched reference. Compare conditional choice proportions and a prespecified effect with uncertainty on held-out items. | Different populations, trial order, incentives or exclusions can shift estimates. Report each mismatch. A synthetic fixture can check the calculation only. |

## Minimum design for an interpretable comparison

1. **State the contrast before looking at outcomes.** Specify the unit,
   primary metric, direction, exclusions and smallest effect of interest.
   Treat a cumulative series of upgrades as order-dependent. Test interactions
   such as goal × memory with all four combinations before interpreting them.
2. **Pair the trials.** Reuse item, initial world, exogenous random draws,
   model revision, decoding settings and prompt template. Allow legitimate
   consequences of different actions to diverge. Reset mutable state between
   independent samples and arms. Check that an empty memory arm cannot
   recover history via the transcript, tools, caches or a previous run.
3. **Verify the intervention.** For a changed fact, check that an earlier
   query cannot see a later update, then inspect which version reached the
   next decision. Retain source IDs and distinguish absence, filtering,
   truncation and wrong use. Log visible context length, calls and actual
   provider token counts separately from local whitespace-based limits.
4. **Estimate uncertainty at the right level.** Report paired differences
   and sample counts. Resample independent scenarios with all their repeated
   steps together. For human data, preserve participant clusters and account
   for repeated items. A single trajectory cannot provide independent
   replications by counting its turns. Show invalid outputs and missing
   observations by arm. Label exploratory comparisons and control multiplicity
   for confirmatory families.
5. **Separate checks from findings.** Scripted agents test the wiring.
   A programmed response to a state variable demonstrates that the control
   works. New empirical claims require independently evaluated behavior,
   held-out cases, sensitivity to prompts and budgets, and replication.

## Source and reuse audit

These are reading references. The table records public GitHub default branch
tips observed with `git ls-remote --symref`, checked against GitHub repository,
commit and recursive tree metadata. All seven returned `main` and
`archived=false`. Dates are UTC committer dates at those tips. They indicate
activity only. They do not promise support, API stability or compatibility.
Follow the revision links for the full hashes and source trees.

| Repository at reviewed revision | Tip date | Top-level license and scope | Maintenance and reuse decision |
| --- | --- | --- | --- |
| [UKGovernmentBEIS/inspect_ai · f254f07](https://github.com/UKGovernmentBEIS/inspect_ai/tree/f254f070f1ab4ce0e5c7edf873b5706495f3e373) | 2026-12-25 | MIT, with separate notices in the tree | Recent work. Use public extension points and record the actual installed version. |
| [ysymyth/awesome-language-agents · fad302f](https://github.com/ysymyth/awesome-language-agents/tree/fad302ff4c2d7bab66d4d60e019be853fa80aaa3) | 2025-01-16 | No license file located | CoALA's linked reading list and diagrams. No runtime to integrate. |
| [google-deepmind/concordia · 82d836e](https://github.com/google-deepmind/concordia/tree/82d836e172374eaefbfc5d0e52baae0bd2134dca) | 2026-12-22 | Apache-2.0 | Recent work. Use the component design as a reference. |
| [juliancodaforno/CogBench · 8e70d33](https://github.com/juliancodaforno/CogBench/tree/8e70d3399193bfad9ef5e63dc9aa6feeccabdf72) | 2024-07-18 | No license file or independent grant located for stored results | Older snapshot. Cite the study and independently implement tasks. Do not vendor the code or data. |
| [xiaowu0162/LongMemEval · 9e0b455](https://github.com/xiaowu0162/LongMemEval/tree/9e0b455f4ef0e2ab8f2e582289761153549043fc) | 2026-05-11 | MIT code | Separate dataset below. Consider an optional adapter after local controls work. |
| [letta-ai/letta · 8816d3a](https://github.com/letta-ai/letta/tree/8816d3a8516893bfdc0fa14bfb1235226012e295) | 2026-10-18 | Apache-2.0 | [MemGPT's project link](https://research.memgpt.ai/) points via cpacker/MemGPT here. The README retires the V1 server to an archive branch. |
| [letta-ai/letta-code · 46ff75d](https://github.com/letta-ai/letta-code/tree/46ff75dc84ce5bc211a2df652c7062db48d93c90) | 2026-12-25 | Apache-2.0, with additional bundled license files | Active successor identified by Letta. Its current behavior cannot stand in for the paper implementation. |

**Data require a separate check.** The [cleaned LongMemEval card](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/blob/98d7416c24c778c2fee6e6f3006e7a073259d48f/README.md)
declares MIT and replaces the original release. Its authors removed interfering
sessions. The release documentation identifies ShareGPT and UltraChat as
sources of filler for custom histories. Review provenance, privacy and
redistribution terms for the actual split before importing it. Record the
revision and checksum. In the MemGPT collection,
[MSC-Self-Instruct](https://huggingface.co/datasets/MemGPT/MSC-Self-Instruct/blob/5138f416f8fa76b75b2e080da87e8a8e346e1500/README.md)
declares Apache-2.0, while [qa_data](https://huggingface.co/datasets/MemGPT/qa_data/tree/b59334bf7e3bc3843c5e2e4ba9d893f0d1802464)
has no license identified in its metadata or file listing. No project-wide
dataset license is inferred from the code, paper or public accessibility.

This review used papers, documentation and public metadata. It did not run
external benchmarks, establish third-party rights, import participant records
or verify that any external dataset matches a particular local protocol.
