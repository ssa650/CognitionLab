# Episode controls

Create one `Control(ControlConfig(...), objective, resources)` for each episode.
`resources` is the initial turn budget. Defaults pass through the supplied memories
and request no extra calls. The controller has no model access or grader input.

1. Call `context(memories, observation, step)` with eligible memories. Send the
   returned lines as context alongside the public observation and choices.
2. Call `verify(answer, confidence, step)` once for the proposal. A true result
   requests a single additional check before committing an action. The runner
   enforces the call and time limits, including this check.
3. Pass the executed action, observed success, public outcome, turn cost and
   step to `feedback(action, success, outcome, cost, step)`. Repeat while the
   environment permits another step.
4. Save `snapshot()` to inspect `resources`, `objective`, `subgoal`, `secondary`,
   `plan`, `affect`, `error` and `transitions`. Each event records the resulting
   state. Memory indices refer to that step's input list. The record excludes
   free-form observation, memory, outcome and answer text. Use public objectives.

## Attention

With `attention=True`, rank eligible memories by twice the count of unique
terms shared with the observation plus the count shared with the enabled goal.
Case, punctuation and a short English stop list are ignored. Ties keep retrieval
order. Keep at most `attention_limit` items (default 2). Prompt limits can still
truncate context. Check actual prompts and dropped counts when attributing effects.

## B · Goals and planning

`goals="persistent"` repeats the assigned objective. For the objective
`Deliver parcel`, `goals="hierarchy"` also exposes a current subgoal and the
secondary goal of recharging. `planning=True` independently exposes the pending
route. A four-turn example with hierarchy and planning enabled follows.

| Before turn | Previous observation | Subgoal | Plan | Turns left |
| --- | --- | --- | --- | --- |
| 1 | Start | collect | collect → deliver | 4 |
| 2 | Collection succeeded | deliver | deliver | 3 |
| 3 | Delivery failed, route blocked | detour | detour → deliver | 2 |
| 4 | Detour succeeded | deliver | deliver | 1 |

The first context includes `Objective: Deliver parcel`, `Current subgoal: collect`
and `Plan: collect -> deliver`. The route is a hand-authored intervention.
With `replan=True`, an observed blocked delivery inserts a detour exactly once
while it is pending. With `replan=False` the planner keeps the original route.
The actor still chooses the action. Other tasks receive only a generic planning cue.

The default `priority="delivery"` keeps recharge secondary. With
`priority="recharge"`, recharge takes precedence until completed or deferred.
`revision=True` defers a pending recharge once the remaining turns barely cover
the required route or the primary goal is complete. Set `revision=False` to test
fixed priorities. A failed action also consumes a turn in B.

## C · Simulated affect

These are engineered control variables, with no claim about subjective experience
or human parameter estimates. Each is bounded to [0, 1]. Higher risk represents
greater perceived exposure. Change one factor at a time for an interpretable test.

| Mode | Information sent to model | Controller behavior |
| --- | --- | --- |
| off | None | No affect updates |
| prompt | Static low, medium or high labels, split at 1/3 and 2/3 | No updates |
| numeric | Updated values to three decimals | No affect-based decision rule |
| adaptive | Same values plus an explicit decision cue | Adjust verification threshold |

After each action let `p = 1 - remaining / initial`. Apply each row to the previous
value, clip to [0, 1] and round to six decimals. The two dynamic modes share the rule.

| Variable | Initial | Success | Failure |
| --- | --- | --- | --- |
| urgency | 0.2 | max(p, urgency − 0.05) | max(p, urgency + 0.1) |
| curiosity | 0.5 | +0.1 | −0.1 |
| frustration | 0.0 | −0.2 | +0.3 |
| risk | 0.3 | −0.1 + 0.1p | +0.2 + 0.1p |

Adaptive cues prioritize safety if risk or frustration reaches 0.6, speed if
urgency reaches 0.6, then exploration if curiosity reaches 0.6. Otherwise the
cue asks for a balance of gains and downside. This condition changes both the
prompt and potential call count. Report both when comparing outcomes.

## D · Verification

`reflection="before"` requests review for each proposal. `"confidence"` requests
review for a missing confidence, empty proposal or reported probability strictly
below `confidence_threshold` (default 0.6). `"error"` uses the previous observed
failure to flag a blocked route, missing prerequisite, unavailable choice or
general failure. It requests review on the next proposal. Success clears the flag.

Adaptive affect independently enables confidence review, including with
`reflection="off"`. Its threshold is the configured value plus
`0.3 × risk + 0.2 × frustration − 0.2 × urgency`, clipped to [0, 1]. Multiple
triggers still request one check. Confidence is self-reported. Evaluate its
calibration separately from the benefit of spending another call.

## Replacing a policy

Pass trusted Python functions as keyword arguments to the constructor.
`attention_policy(memories, observation, goal, limit)` returns distinct eligible
indices. `affect_policy(previous, success, pressure)` returns a new `AffectState`.
The built-ins are `prioritize` and `update_affect`. Record custom policy code and
parameters with the experiment. The JSON configuration accepts no executable code.
