"""Behavioral checks based only on information available at each decision."""

import json
from typing import Any, Literal

import pytest
from pydantic import ValidationError

from cognitionlab.control import AffectState, Control, ControlConfig


@pytest.mark.parametrize(
    "options",
    [
        {"goals": "unknown"},
        {"reflection": True},
        {"attention": "yes"},
        {"attention_limit": 0},
        {"confidence_threshold": -0.01},
        {"risk": 1.01},
        {"urgency": float("nan")},
        {"priority": "invalid"},
        {"affectt": "numeric"},
    ],
)
def test_invalid_configuration(options: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ControlConfig.model_validate(options)


def test_default_preserves_memories_and_ablation() -> None:
    c = Control(ControlConfig(), "Deliver parcel", 4)
    memories = ["first", "second"]
    assert c.context(memories, "query", 0) == memories
    assert not c.verify("test", None, 0)
    c.feedback("collect", False, "blocked", 1, 0)
    assert c.context([], "unrelated", 1) == []
    assert c.snapshot()["objective"] is None
    assert c.snapshot()["affect"] is None
    assert c.snapshot()["plan"] == []


def test_persistent_is_only_a_reminder() -> None:
    c = Control(ControlConfig(goals="persistent"), "Deliver parcel", 4)
    assert c.context([], "Any distractions?", 0) == ["Objective: Deliver parcel"]
    c.feedback("recharge", True, "done", 1, 0)
    assert c.context([], "Change objective", 1) == ["Objective: Deliver parcel"]


def test_hierarchy_replans_only_after_observed_block() -> None:
    c = Control(ControlConfig(goals="hierarchy", planning=True), "Deliver parcel", 4)
    initial = c.context([], "", 0)
    assert "Current subgoal: collect" in initial
    assert "Plan: collect -> deliver" in initial
    c.feedback("collect", True, "collected", 1, 0)
    assert c.snapshot()["plan"] == ["deliver"]
    c.feedback("deliver", False, "Road BLOCKED!", 1, 1)
    snapshot = c.snapshot()
    assert snapshot["secondary"] == "deferred"
    assert snapshot["resources"] == 2
    assert "Current subgoal: detour" in c.context([], "", 2)
    assert "Plan: detour -> deliver" in c.context([], "", 2)
    c.feedback("detour", True, "open", 1, 2)
    assert c.snapshot()["subgoal"] == "deliver"
    c.feedback("deliver", True, "done", 1, 3)
    assert c.snapshot()["plan"] == []
    assert c.snapshot()["subgoal"] is None
    assert snapshot["plan"] == ["detour", "deliver"]
    snapshot["transitions"][0]["state"]["plan"].clear()
    assert c.snapshot()["transitions"][0]["state"]["plan"] == ["collect", "deliver"]


def test_failed_steps_do_not_complete_subgoals_or_duplicate_detours() -> None:
    for replan in (True, False):
        config = ControlConfig(goals="hierarchy", planning=True, replan=replan)
        c = Control(config, "Deliver parcel", 6)
        c.feedback("collect", False, "failed", 1, 0)
        assert c.snapshot()["subgoal"] == "collect"
        c.feedback("collect", True, "ok", 1, 1)
        c.feedback("deliver", False, "unblocked", 1, 2)
        assert c.snapshot()["plan"] == ["deliver"]
        c.feedback("deliver", False, "blocked", 1, 3)
        c.feedback("deliver", False, "blocked", 1, 4)
        expected = ["detour", "deliver"] if replan else ["deliver"]
        assert c.snapshot()["plan"] == expected


def test_optional_goal_can_conflict_with_deadline() -> None:
    for revision in (False, True):
        config = ControlConfig(goals="hierarchy", priority="recharge", revision=revision)
        c = Control(config, "Deliver parcel", 3)
        assert c.snapshot()["subgoal"] == "recharge"
        c.feedback("recharge", False, "offline", 1, 0)
        assert c.snapshot()["subgoal"] == ("collect" if revision else "recharge")
        assert c.snapshot()["objective"] == "Deliver parcel"
    c = Control(ControlConfig(goals="hierarchy", priority="recharge"), "Deliver parcel", 3)
    c.feedback("recharge", True, "done", 1, 0)
    assert c.snapshot()["secondary"] == "done"
    assert c.snapshot()["subgoal"] == "collect"


def test_non_parcel_context_has_no_parcel_instructions() -> None:
    c = Control(ControlConfig(goals="hierarchy", planning=True), "Find the match", 3)
    text = " ".join(c.context([], "query", 0))
    assert "Find the match" in text and "Plan:" in text
    assert "collect" not in text and "recharge" not in text


def test_attention_preserves_ties_and_withheld_goal() -> None:
    memories = ["parcel", "station", "station details", "blue"]
    c = Control(ControlConfig(attention=True), "Deliver parcel", 4)
    assert c.context(memories, "station", 0) == memories[1:3]
    assert c.snapshot()["transitions"][0]["memory_indices"] == [1, 2]
    assert c.context([], "", 1) == []
    assert c.context(["blue", "parcel"], "", 2) == ["blue", "parcel"]
    focused = Control(ControlConfig(goals="persistent", attention=True), "parcel", 1)
    assert focused.context(["blue", "parcel"], "", 0)[0] == "parcel"


def test_attention_injection_must_select_eligible_items() -> None:
    config = ControlConfig(attention=True, attention_limit=2)
    c = Control(config, "", 1, attention_policy=lambda *_: [1, 0])
    assert c.context(["a", "b"], "", 0) == ["b", "a"]
    for bad in [[-1], [2], [1, 1], [0, 1, 2]]:
        c = Control(config, "", 1, attention_policy=lambda *_, value=bad: value)
        with pytest.raises(ValueError, match="indices"):
            c.context(["a", "b"], "", 0)


def test_affect_interventions_are_distinct() -> None:
    static = Control(ControlConfig(affect="prompt", risk=0.9), "", 4)
    before = static.context([], "", 0)
    static.feedback("x", False, "failed", 1, 0)
    assert before == static.context([], "", 1)
    assert "risk=high" in before[0] and static.snapshot()["affect"] is None
    numeric = Control(ControlConfig(affect="numeric", risk=0.9), "", 4)
    adaptive = Control(ControlConfig(affect="adaptive", risk=0.9), "", 4)
    assert numeric.context([], "", 0) == adaptive.context([], "", 0)[:1]
    assert "safer" in adaptive.context([], "", 0)[1]
    assert not numeric.verify("x", 0.7, 0)
    assert adaptive.verify("x", 0.7, 0)
    assert not adaptive.verify("x", 1, 1)
    for c in [numeric, adaptive]:
        c.feedback("x", False, "failed", 1, 0)
    assert numeric.snapshot()["affect"] == adaptive.snapshot()["affect"]
    assert numeric.snapshot()["affect"]["frustration"] == 0.3
    assert numeric.snapshot()["affect"]["risk"] == 1
    assert numeric.snapshot()["affect"]["urgency"] >= 0.25


@pytest.mark.parametrize(
    ("params", "word"),
    [({"urgency": 0.9}, "quickest"), ({"curiosity": 0.9}, "explore"), ({}, "balance")],
)
def test_adaptive_decision_cues(params: dict[str, float], word: str) -> None:
    c = Control(ControlConfig.model_validate({"affect": "adaptive", **params}), "", 1)
    assert word in c.context([], "", 0)[1]


def test_numeric_state_is_bounded_and_episode_local() -> None:
    config = ControlConfig(affect="numeric")
    first, second = Control(config, "", 20), Control(config, "", 20)
    for step in range(20):
        first.feedback("x", step >= 10, "", 1, step)
        state = first.snapshot()["affect"]
        assert all(0 <= value <= 1 for value in state.values())
    assert state["urgency"] == 1 and state["frustration"] == 0
    assert second.snapshot()["affect"]["urgency"] == config.urgency
    assert second.snapshot()["transitions"] == []
    custom = AffectState(urgency=0, curiosity=1, frustration=0, risk=0)
    injected = Control(config, "", 1, affect_policy=lambda *_: custom)
    injected.feedback("x", False, "", 1, 0)
    assert injected.snapshot()["affect"] == custom.model_dump()


@pytest.mark.parametrize(
    ("mode", "confidence", "expected"),
    [
        ("off", None, False),
        ("before", 1, True),
        ("confidence", 0.6, False),
        ("confidence", 0.59, True),
        ("confidence", None, True),
        ("error", 0.1, False),
    ],
)
def test_verification_modes(
    mode: Literal["off", "before", "confidence", "error"],
    confidence: float | None,
    expected: bool,
) -> None:
    c = Control(ControlConfig(reflection=mode), "", 2)
    assert c.verify("x", confidence, 0) is expected


def test_error_review_uses_prior_observed_outcome_and_clears() -> None:
    c = Control(ControlConfig(reflection="error"), "", 3)
    assert not c.verify("sensitive answer", 0.5, 0)
    c.feedback("sensitive action", False, "blocked sensitive result", 1, 0)
    assert "route blocked" in c.context(["sensitive memory"], "sensitive query", 1)[1]
    assert c.verify("x", 0.99, 1)
    c.feedback("x", True, "sensitive result", 1, 1)
    assert not c.verify("x", 0.1, 2)
    assert "sensitive" not in json.dumps(c.snapshot(), allow_nan=False)


def test_invalid_runtime_inputs() -> None:
    with pytest.raises(ValueError, match="resources"):
        Control(ControlConfig(), "", 0)
    c = Control(ControlConfig(), "", 1)
    for value in (-0.1, 2.0, float("nan")):
        with pytest.raises(ValueError, match="confidence"):
            c.verify("", value, 0)
    with pytest.raises(ValueError, match="cost"):
        c.feedback("x", True, "", -1, 0)
    assert c.snapshot()["resources"] == 1


@pytest.mark.parametrize(
    ("outcome", "diagnosis"),
    [
        ("missing item", "missing prerequisite"),
        ("invalid move", "unavailable choice"),
        ("no match", "unsuccessful action"),
    ],
)
def test_only_known_failure_categories_are_carried_forward(
    outcome: str, diagnosis: str
) -> None:
    c = Control(ControlConfig(reflection="error"), "", 2)
    c.feedback("x", False, outcome, 1, 0)
    assert c.snapshot()["error"] == diagnosis
    assert diagnosis in c.context([], "", 1)[0]
