"""Episode-local controls. Inputs are public observations and outcomes only."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from copy import deepcopy
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Unit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class ControlConfig(BaseModel):
    """Independent interventions. Defaults leave the supplied context unchanged."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    goals: Literal["off", "persistent", "hierarchy"] = "off"
    planning: bool = False
    reflection: Literal["off", "before", "confidence", "error"] = "off"
    affect: Literal["off", "prompt", "numeric", "adaptive"] = "off"
    attention: bool = False
    attention_limit: int = Field(default=2, ge=1)
    confidence_threshold: Unit = 0.6
    revision: bool = True
    replan: bool = True
    priority: Literal["delivery", "recharge"] = "delivery"
    urgency: Unit = 0.2
    curiosity: Unit = 0.5
    frustration: Unit = 0.0
    risk: Unit = 0.3


class AffectState(BaseModel):
    """Simulation variables. Higher risk denotes higher perceived exposure."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    urgency: Unit
    curiosity: Unit
    frustration: Unit
    risk: Unit


def _clamp(value: float) -> float:
    return round(max(0.0, min(1.0, value)), 6)


def update_affect(previous: AffectState, success: bool, pressure: float) -> AffectState:
    """Apply a bounded heuristic using only the last outcome and resource pressure."""
    return AffectState(
        urgency=_clamp(max(pressure, previous.urgency + (-0.05 if success else 0.1))),
        curiosity=_clamp(previous.curiosity + (0.1 if success else -0.1)),
        frustration=_clamp(previous.frustration + (-0.2 if success else 0.3)),
        risk=_clamp(previous.risk + (-0.1 if success else 0.2) + 0.1 * pressure),
    )


def _terms(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold())) - {"the", "a", "an", "in", "is", "to", "of"}


def prioritize(memories: list[str], observation: str, goal: str, limit: int) -> list[int]:
    """Rank eligible memories only. Preserve the upstream order on ties."""
    cue, objective = _terms(observation), _terms(goal)

    def relevance(index: int) -> int:
        tokens = _terms(memories[index])
        return 2 * len(tokens & cue) + len(tokens & objective)

    return sorted(range(len(memories)), key=relevance, reverse=True)[:limit]


AttentionPolicy = Callable[[list[str], str, str, int], list[int]]
AffectPolicy = Callable[[AffectState, bool, float], AffectState]


class Control:
    """Create one controller per episode. It never executes an action or calls a model."""

    def __init__(
        self,
        config: ControlConfig,
        objective: str,
        resources: int,
        *,
        attention_policy: AttentionPolicy = prioritize,
        affect_policy: AffectPolicy = update_affect,
    ) -> None:
        if type(resources) is not int or resources <= 0:
            raise ValueError("resources must be positive")
        self.config = config
        self._attention = attention_policy
        self._update = affect_policy
        self._objective = objective
        self._initial = self._remaining = resources
        self._parcel = objective.strip().casefold() == "deliver parcel" and (
            config.goals == "hierarchy" or config.planning
        )
        self._pending = ["collect", "deliver"] if self._parcel else []
        self._secondary = "pending" if self._parcel and config.goals == "hierarchy" else "off"
        self._revise()
        self._affect = AffectState(
            urgency=config.urgency,
            curiosity=config.curiosity,
            frustration=config.frustration,
            risk=config.risk,
        )
        self._error: str | None = None
        self._transitions: list[dict[str, Any]] = []

    def _revise(self) -> None:
        if (
            self._secondary == "pending"
            and self.config.revision
            and (not self._pending or self._remaining <= len(self._pending))
        ):
            self._secondary = "deferred"

    def _agenda(self) -> list[str]:
        if self._secondary == "pending" and self.config.priority == "recharge":
            return ["recharge", *self._pending]
        return self._pending.copy()

    def _state(self) -> dict[str, Any]:
        agenda = self._agenda()
        return {
            "resources": self._remaining,
            "objective": self._objective if self.config.goals != "off" else None,
            "subgoal": agenda[0] if self.config.goals == "hierarchy" and agenda else None,
            "secondary": self._secondary,
            "plan": agenda if self.config.planning else [],
            "affect": self._affect.model_dump()
            if self.config.affect in ("numeric", "adaptive")
            else None,
            "error": self._error,
        }

    def _record(self, event: str, step: int, **details: Any) -> None:
        self._transitions.append(
            {"event": event, "step": step, **details, "state": self._state()}
        )

    def snapshot(self) -> dict[str, Any]:
        """Return an independent JSON-compatible record without response or observation text."""
        return {**self._state(), "transitions": deepcopy(self._transitions)}

    def _affect_context(self) -> list[str]:
        c, state = self.config, self._affect
        if c.affect == "off":
            return []
        if c.affect == "prompt":

            def level(value: float) -> str:
                return "low" if value < 1 / 3 else "high" if value >= 2 / 3 else "medium"

            values = [f"{key}={level(value)}" for key, value in state.model_dump().items()]
        else:
            values = [f"{key}={value:.3f}" for key, value in state.model_dump().items()]
        result = ["Simulated affect: " + ", ".join(values)]
        if c.affect == "adaptive":
            if max(state.risk, state.frustration) >= 0.6:
                result.append(
                    "Decision rule: favor the safer option and avoid repeating failures."
                )
            elif state.urgency >= 0.6:
                result.append("Decision rule: prioritize the quickest feasible option.")
            elif state.curiosity >= 0.6:
                result.append("Decision rule: explore an unfamiliar option when available.")
            else:
                result.append("Decision rule: balance potential gains against downside risk.")
        return result

    def context(self, memories: list[str], observation: str, step: int) -> list[str]:
        """Select already retrieved memories and add only enabled interventions."""
        c = self.config
        goal = self._objective if c.goals != "off" else ""
        indices = list(range(len(memories)))
        if c.attention:
            indices = self._attention(memories.copy(), observation, goal, c.attention_limit)
            if (
                len(indices) > c.attention_limit
                or any(type(i) is not int or not 0 <= i < len(memories) for i in indices)
                or len(set(indices)) != len(indices)
            ):
                raise ValueError("attention must select distinct eligible memory indices")
        lines = [memories[i] for i in indices]
        if goal:
            lines.append(f"Objective: {goal}")
        agenda = self._agenda()
        if c.goals == "hierarchy" and agenda:
            lines.append(f"Current subgoal: {agenda[0]}")
            lines.append(
                f"Secondary goal: recharge ({self._secondary}). Turns left: {self._remaining}."
            )
        if c.planning:
            if agenda:
                lines.append("Plan: " + " -> ".join(agenda))
            elif not self._parcel:
                lines.append(
                    "Plan: compare options, choose one action, then check its outcome."
                )
        if self._error is not None:
            lines.append(
                f"Previous action failed ({self._error}). Check feasibility before retrying."
            )
        lines.extend(self._affect_context())
        self._record("context", step, memory_indices=indices.copy())
        return lines

    def verify(self, answer: str, confidence: float | None, step: int) -> bool:
        """Request at most one review from the runtime for this proposal."""
        if confidence is not None and (
            not math.isfinite(confidence) or not 0 <= confidence <= 1
        ):
            raise ValueError("confidence must lie in [0, 1]")
        mode, state = self.config.reflection, self._affect
        threshold = self.config.confidence_threshold
        adaptive = self.config.affect == "adaptive"
        if adaptive:
            threshold = _clamp(
                threshold + 0.3 * state.risk + 0.2 * state.frustration - 0.2 * state.urgency
            )
        uncertain = confidence is None or confidence < threshold or not answer.strip()
        reasons = []
        if mode == "before":
            reasons.append("before")
        if mode == "error" and self._error:
            reasons.append("error")
        if mode == "confidence" and uncertain:
            reasons.append("confidence")
        if adaptive and uncertain:
            reasons.append("adaptive")
        self._record(
            "verify", step, confidence=confidence, threshold=threshold, reasons=reasons
        )
        return bool(reasons)

    def feedback(self, action: str, success: bool, outcome: str, cost: int, step: int) -> None:
        """Consume one observed transition. No grader target is an input."""
        if type(cost) is not int or cost < 0:
            raise ValueError("cost must be nonnegative")
        self._remaining = max(0, self._remaining - cost)
        action = action.strip().casefold()
        blocked = not success and "blocked" in _terms(outcome)
        if self._parcel:
            if success and action == "recharge" and self._secondary != "off":
                self._secondary = "done"
            if success and self._pending and self._pending[0] == action:
                self._pending.pop(0)
            if (
                blocked
                and action in {"route", "deliver"}
                and self.config.planning
                and self.config.replan
                and self._pending == ["deliver"]
            ):
                self._pending.insert(0, "detour")
            self._revise()
        self._error = None
        if not success and self.config.reflection == "error":
            terms = _terms(outcome)
            if blocked:
                self._error = "route blocked"
            elif terms & {"missing", "requires", "prerequisite"}:
                self._error = "missing prerequisite"
            elif terms & {"invalid", "unavailable", "illegal"}:
                self._error = "unavailable choice"
            else:
                self._error = "unsuccessful action"
        if self.config.affect in ("numeric", "adaptive"):
            self._affect = self._update(
                self._affect, success, 1.0 - self._remaining / self._initial
            )
        token = (
            action
            if self._parcel and action in {"collect", "deliver", "recharge", "detour"}
            else "other"
        )
        self._record(
            "feedback", step, action=token, success=success, blocked=blocked, cost=cost
        )
