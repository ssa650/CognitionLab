# Experimental protocols

Each JSON configuration selects one study. The first arm is the baseline.
Models, arms and regimes cross the same schedule. A hash of the master seed,
item and trial controls arm order and the optional generation seed. Within
each model and regime, randomize the order of conditions for each item. Model
blocks are sequential. Time effects can confound model comparisons. Repeats
keep the simulated problem fixed. Pair responses by stimulus and repeat.
Use the [statistical protocol](STATISTICS.md) for the estimands.

Prespecify the hypothesis, split, trial count, budgets, primary endpoint,
contrast and stopping rule. In a confirmatory configuration, the hypothesis
field should identify the registered protocol. Validation requires held-out
data, repeats, a comparison and a non-fixture provider. It cannot enforce
prospective registration or rule out prior exposure. The built-in synthetic
sets are tiny development instruments. Their intervals cannot support broad
claims about people, models or consciousness.

| Study | Manipulation | Primary readout and scope |
|---|---|---|
| A | Visible history, retention and retrieval | Exact accuracy on 12 delayed key-value probes. Two each test recall, first value, latest update, repeated contradiction, near-key interference and missing information. |
| B | Goal reminders, hierarchy, fixed plan, replanning and verification | Delivery within four or five actions. A collect precedes delivery. On assigned disruptions an attempted delivery reveals a closure. Detour opens the route. Recharge consumes a turn. |
| C | Temporary framing, numerical signals and adaptive control | Probability of choosing a risky gamble over four successive offers. Each block of two offers has one probability of winning eight points vs three certain points. The probabilities switch at the midpoint. |
| D | Review, confidence threshold, error feedback and persistent procedural lessons | Transfer accuracy on the last two of three parity-routing decisions. Error analysis supplies a failure category. Lessons retains the disclosed rule. The first assignment is intentionally unknown. Rejection exposes the rule. |
| E | Review or any custom intervention | Item-level human choice agreement. See [human data](HUMAN.md) for order balancing and separate expected-value outcomes. |

B uses six sites per split. Compare Dynamic with Fixed plan by selecting
Fixed plan as the first arm and holding hierarchy and planning fixed. The
primary pooled accuracy includes all scenarios. Adaptability counts a
successful detour and recovery counts delivery within assigned closures,
including failures to reach a blocked route. Consistency counts useful route
steps divided by turns taken. Resources count turns. The hand-authored
finite-state policy is specific to the parcel world. Repeating the static
objective may reduce the effect of structured reminders.

C uses six independent initial draws of four potential rewards with balanced
probability order. A gamble pays eight if the scheduled draw falls below
its probability. Record switching at least once as an exploration proxy.
Adaptability measures expected-value optimality immediately after reversal.
Persistence is the fraction of risky actions after an observed zero reward.
It conditions on losses that depend on past actions. Treat it as descriptive,
inspect loss_opportunities and avoid a causal comparison on this subset.
Adaptive changes both cues and verification. Numeric vs framing changes both
persistence and representation. Use narrower custom arms for attribution.

D uses six scenarios and reverses the mapping in half. Each error can
produce one observed lesson. Verification rechecks the proposed choice
before receiving feedback. Corrected and introduced count changes to correct
and incorrect answers per decision. The Brier score averages squared error
between reported confidence and binary correctness for final answers with
confidence. Report confidence_coverage and omit the episode Brier score unless every decision has confidence.

Matched means equal per-episode ceilings on calls, context and generation.
Usage can differ. Unrestricted permits natural verification up to at least
ten calls, retaining hard safety, input and output limits. If the matched
ceiling already accommodates the whole policy the conditions can coincide.
Report realized calls, tokens, latency and cost separately. Efficiency is
episode accuracy per thousand recorded tokens. Offline units are whitespace
chunks, unsuitable for comparing compute against live providers.

The offline policy reads only the delivered text. It looks up a visible fact,
uses cargo and blockage cues, favors risk unless cued toward safety, assumes
the ordinary parity mapping until shown the opposite and chooses the first
gamble. These are engineered fixtures. Their outcomes test wiring and
scoring. They provide no evidence about foundation model behavior.

### Resolution limits

The six-family B, C and D fixtures have a minimum attainable exact
two-sided p-value of 0.03125. With more than one test, even the smallest
Holm-adjusted p-value cannot cross 0.05. The A category estimates involve
only two items. Use these suites for exploratory contrasts. Confirmatory
studies require a prospectively powered independent stimulus set and
appropriate revision of the protocol. A phase label alone cannot supply it.
