# What does a human comparison measure?

Experiment E asks whether a model's choices between two gambles resemble the
**observed choice frequencies** in one study. A second endpoint asks how often
the model chooses an option with the largest expected monetary value (EV).
These can move in opposite directions.

## Reference and reuse

The [offline CSV](../src/cognitionlab/data/pachur_d1.csv) contains all 24 problems
from Appendix D, Table D1 of Thorsten Pachur, Ralph Hertwig, Gerd Gigerenzer and
Eduard Brandstätter (2013), [Testing process predictions of models of risky choice:
a quantitative model comparison approach](https://doi.org/10.3389/fpsyg.2013.00646),
*Frontiers in Psychology* 4, 646. © 2013 Pachur, Hertwig, Gigerenzer and
Brandstätter. The [publisher XML](https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2013.00646/xml/nlm)
specifies [CC BY 3.0 Unported](https://creativecommons.org/licenses/by/3.0/).
Keep the [data notice](../src/cognitionlab/data/NOTICE.md) with copies.

The table gives aggregate percentages from 40 Berlin university students in
Experiment 1. Each row describes two outcomes and their probabilities per
gamble. We preserve their printed order, signs, probabilities, source codes and
percentages. `pct_a` is the percentage who chose the **original** gamble A.
It is unrelated to the probability of a particular payoff. There are no
participant identifiers, trial histories or individually linked responses.
The stimulus codes credit Brandstätter et al. (BGH), Kahneman and Tversky (KT)
and the study team (PHGB). All observed shares come from the same study.

## Protocol and estimands

* Reserve rows 1, 5, 6, 10, 13, 14, 17 and 20 for development. This fixed
  engineering split covers four gains and four losses, including two ties.
  The other 16 items are held out for evaluation. Keep sign-reflected versions
  of the same problem together across splits and when resampling. There are
  six development and eleven held-out families. Freeze prompts, configuration,
  trial count and stopping rules before looking at held-out results.
* Present each problem in a fresh context. Ask for a preference. Only show
  outcomes, probabilities and the response format. Hide the authors, human
  percentages, expected values, tie markers and target. Alternate option
  positions on successive trials and map the response back to the table.
  Use an even number of trials to balance position. Inspect invalid rates and
  position preference before interpreting the choice frequencies.
* On item i, let q be the fraction of **valid** model responses choosing the
  original A and h be `pct_a / 100`. Compute `human_similarity = 1 - abs(q - h)`
  **after** aggregating those responses. Average item scores equally.
  Equivalently, one minus the summary is the mean absolute error in choice
  probability. Report coverage. Omit an item with no valid choices from this
  endpoint. When comparing arms, use the same paired valid trials on both
  sides. An invalid response must never count as B.
* Compare against the fixed q = 0.5 reference. A model that always picks the
  first option can match this reference under perfect counterbalancing. One
  binary response per problem only measures agreement with a randomly sampled
  human choice, and few trials make frequency estimates noisy. Repeats of a
  deterministic policy do not measure variation between people.
* Compute each EV as the sum of payoff times probability using the original
  decimal values. `accuracy` counts either option on the nine exact EV ties
  and scores a failed attempt as zero. `ev_regret` is the best EV minus the
  chosen EV in table units for valid choices. This is a risk-neutral criterion.
  A risk-averse person can rationally prefer the smaller EV.

For example, row 8 has EVs of −2465 and −2420. A model that chooses B every
time maximizes EV but matches the observed 72.5% choice of A poorly. Its
similarity is 0.275. Choosing A three times out of four yields 0.975 similarity
and EV accuracy of 0.25.

## Limits

The same students answered multiple questions. They revealed information
with a mouse and faced a monetary incentive. A text model sees the whole
problem and receives no payout. The comparison tests aggregate behavior in
this adaptation. It cannot identify cognitive mechanisms, affect, consciousness
or preferences in the general population. Published examples may have entered
model training. A local holdout cannot rule out contamination. Uncertainty
across problem families conditions on the published rates. Participant-level
uncertainty and dependence cannot be recovered from this table.

## Reproduce the data

No network access is needed to run E. To audit the conversion, run the following
from the repository root. The dated source snapshot retrieved on 2026-12-25
had SHA-256 `6e76120d6f87d98fd4ace095eeb36fccbdc4a4e83a1a61c3887589a0a8f719c1`.
The publisher can reformat the XML, so also compare the extracted CSV byte for
byte. This conversion drops the problem-type and EV-ratio columns and their
footnotes, adds stable one-based row numbers and normalizes Unicode minus signs.

```sh
tmpdir=$(mktemp -d)
curl --fail --location --silent --show-error \
  https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2013.00646/xml/nlm \
  -o "$tmpdir/pachur.xml"
python3 - "$tmpdir/pachur.xml" > "$tmpdir/pachur_d1.csv" <<'PY'
import csv
import sys
import xml.etree.ElementTree as ET

table = ET.parse(sys.argv[1]).find(".//table-wrap[label='Table D1']")
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow("row,a1,p_a1,a2,p_a2,b1,p_b1,b2,p_b2,pct_a,source".split(","))
for index, tr in enumerate(table.findall(".//tbody/tr"), 1):
    _, a, b, _, pct, source = ("".join(td.itertext()) for td in tr.findall("td"))
    numbers = f"{a}, {b}".replace("−", "-").replace("; ", ", ").split(", ")
    writer.writerow([index, *numbers, pct, source])
PY
cmp "$tmpdir/pachur_d1.csv" src/cognitionlab/data/pachur_d1.csv
shasum -a 256 "$tmpdir/pachur.xml" "$tmpdir/pachur_d1.csv"
```

The CSV SHA-256 is `cdc39ab029d820e8a3f88051c298d40fd07d52a598dcf6a730a3359b21f1b21e`.
