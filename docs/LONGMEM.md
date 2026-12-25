# Local LongMemEval multiple-choice diagnostic

Use this adapter to ask whether memory helps a model recognize a choice under
a fixed prompt and history budget. **Do not report an official LongMemEval
score.** The [published benchmark](https://arxiv.org/abs/2410.10813) uses
open-ended questions. The [reference evaluator](https://github.com/xiaowu0162/LongMemEval/blob/9e0b455f4ef0e2ab8f2e582289761153549043fc/src/evaluation/evaluate_qa.py)
judges responses with task-specific instructions, including special treatment
for updates, dates, preferences and abstention.

## Input and privacy

Use a single authorized JSON array matching the
[release schema](https://github.com/xiaowu0162/LongMemEval/blob/9e0b455f4ef0e2ab8f2e582289761153549043fc/README.md).
The [cleaned dataset card](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/blob/98d7416c24c778c2fee6e6f3006e7a073259d48f/README.md)
declares MIT. Check the chosen split's sources, privacy terms and permitted
processing first. Keep the split, converted records, prompts, traces and
checkpoints out of source control. The function operates entirely in memory.
It never fetches data or calls a model. A downstream hosted model or shared
run log can expose histories and answer choices from several different rows.
Use synthetic data or an approved local environment for private records.
Opaque identifiers are stable pseudonyms and provide no anonymization.

Pass parsed records from one split to `cognitionlab.longmem.items(records, seed)`.
Do any train/test or participant separation **before** this call. Choices draw
from other rows in the same call. Record the split revision, file checksum,
seed, Python version, source count and retained count. Never combine oracle
and distractor histories in a single comparison.

```python
from cognitionlab.longmem import items

records = [
    {
        "question_id": f"demo-{i}",
        "question_type": "single-session-user",
        "question": "Which label did I choose?",
        "answer": label,
        "question_date": "2025/01/02",
        "haystack_dates": ["2025/01/01"],
        "haystack_sessions": [[{"role": "user", "content": f"I chose {label}."}]],
    }
    for i, label in enumerate(["birch", "maple", "cedar"])
]
cases = items(records, seed=7)
assert len(cases) == 3
assert all(case["target"] in case["options"] for case in cases)
```

## Conversion rules

- Sort sessions by calendar date and optional time. Keep input order across
  ties and within each session. Accept dates like `2024/02/09 (Fri) 16:45`
  and `2024-02-09`. The numeric date determines order. Times have no offset.
  A day-only question admits that entire day. Reject later history.
- Each history string contains only timestamp, role and normalized text for
  one user or assistant turn. Ignore session identifiers, answer flags and
  other annotations. The retrieval query contains the bare question. The
  prompt adds the question date and four labeled alternatives.
- Every case has three distinct reference answers and one unknown choice.
  Answerable cases use their reference plus two distractors. An `_abs`
  suffix makes unknown correct and suppresses the private explanation.
  Answerable `single-session-preference` rows contain grading rubrics and are
  excluded entirely. Choices are deduplicated after whitespace normalization
  and case folding. Use at least three distinct answerable references.
- The adapter orders cases by opaque ID and shuffles choices with a local
  per-item pseudorandom generator. The cluster key pairs matching source IDs
  with and without `_abs`. It cannot identify all shared participants or
  overlapping evidence. Keep `id`, `target`, `category` and `cluster` outside
  model inputs. Use the same converted cases across ablation arms.
- Input limits are 500 rows, 512 sessions and 20,000 turns per question,
  256,000 characters per turn and 8 million normalized history characters
  per question. Combined normalized history is limited to 512 million
  characters. Bound file size before parsing and use smaller authorized
  subsets when necessary. Invalid inputs fail without silent truncation.

| Source task | Diagnostic category |
| --- | --- |
| Single-session user or assistant | `recall` |
| Temporal reasoning | `temporal` |
| Knowledge update | `update` |
| Multi-session | `interference` |
| Any supported type with an `_abs` suffix | `abstention` |

The multi-session grouping is a proxy. A causal interference test requires
controlled distractor manipulation. Cross-question distractors can be
implausible, semantically equivalent or accidentally correct. Review them
before interpreting differences. Use a no-history arm to measure how much
the choices alone reveal, repeat across option orders and report abstention
separately. Validation here covers synthetic fixtures only.
