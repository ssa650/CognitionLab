import json
from itertools import product
from pathlib import Path

import pytest
from pydantic import ValidationError

from cognitionlab.memory import Cue, Index, Memory, MemoryConfig, consolidate


def test_default_discards_events_and_instances_are_independent():
    off = Memory(MemoryConfig())
    off.observe("amber", 0, "lab")
    assert off.recall("amber", 1) == []
    assert off.events == ()
    config = MemoryConfig(semantic=True)
    left, right = Memory(config), Memory(config)
    left.observe("token = amber", 0, "lab")
    assert right.recall("token", 1) == []
    assert not right.snapshot()["facts"]
    snapshot = left.snapshot()
    snapshot["events"].clear()
    assert left.recall("token", 1) == ["token = amber"]


@pytest.mark.parametrize(
    "bad",
    [
        {"working": "sliding"},
        {"vector": 1},
        {"unused": True},
        {"tokens": 0},
        {"decay": float("nan")},
        {"decay": 1.2},
        {"summary_tokens": -1},
        {"top_k": 0},
    ],
)
def test_config_rejects_invalid_controls(bad):
    with pytest.raises(ValidationError):
        MemoryConfig.model_validate(bad)


def test_invalid_events_cannot_silently_change_history():
    memory = Memory(MemoryConfig(episodic=True))
    memory.observe("ok", 3, "lab")
    for text, step, source, kind, importance in [
        (" ", 4, "lab", "observation", 0.5),
        ("x", 3, "", "observation", 0.5),
        ("x", 1, "lab", "observation", 0.5),
        ("x", 5, "lab", "mystery", 0.5),
        ("x", 4, "lab", "outcome", float("inf")),
    ]:
        with pytest.raises(ValueError):
            memory.observe(text, step, source, kind, importance)
    with pytest.raises(ValueError):
        memory.observe("x", 4, "lab", confidence=-0.1)
    with pytest.raises(ValueError):
        memory.recall("x", 1, since=2)
    assert len(memory.events) == 1


def test_rolling_interference_priority_and_full_reference():
    rows = []
    for config in [
        MemoryConfig(working="rolling", tokens=3),
        MemoryConfig(working="rolling", tokens=3, prioritize=True),
        MemoryConfig(working="full", tokens=3),
    ]:
        memory = Memory(config)
        memory.observe("code amber", 1, "lab", importance=1)
        memory.observe("irrelevant noisy text", 2, "lab", importance=0)
        rows.append(memory.recall("code", 3))
        if config.prioritize:
            trace = memory.snapshot()["retrieval"]
            assert trace["tokens"] == 3 and trace["selected"][1]["truncated"]
    assert rows == [
        ["irrelevant noisy text"],
        ["code amber", "text"],
        ["code amber", "irrelevant noisy text"],
    ]


def test_summary_compresses_and_cites_exact_support():
    memory = Memory(MemoryConfig(working="summary", summary_tokens=3))
    memory.observe("a = red", 1, "lab")
    memory.observe("a = blue", 2, "lab")
    memory.observe("a = blue", 3, "lab")
    memory.observe("Lift slowly. Stop immediately.", 4, "lab")
    memory.observe("one two three four", 4, "lab")
    assert memory.recall("", 4) == ["a = blue", "Lift slowly.", "one two three"]
    selected = memory.snapshot()["retrieval"]["selected"]
    assert selected[0]["evidence"] == [2, 3]
    assert memory.recall("", 1) == ["a = red"]


def test_temporal_facts_track_reassertions_conflicts_and_untrusted_actions():
    memory = Memory(MemoryConfig(semantic=True))
    memory.observe(" Lumen  = red ", 1, "sensor-1", confidence=0.8)
    memory.observe("lumen = red", 2, "sensor-2", confidence=0.9)
    memory.observe("lumen = blue", 3, "sensor-3", confidence=0.7)
    memory.observe("lumen = guessed", 4, "agent", "action")
    memory.observe("lumen = lesson", 4, "agent", "lesson")
    memory.observe("lumen == invalid", 5, "lab")
    assert memory.recall("lumen", 0) == []
    assert memory.recall("lumen", 2) == ["lumen = red"]
    assert memory.recall("lumen", 5) == ["lumen = blue"]
    assert memory.recall("lumen", 5, since=4) == []
    facts = memory.snapshot()["facts"]
    assert facts["lumen"]["source"] == "sensor-3"
    assert facts["lumen"]["valid_from_step"] == 3
    assert facts["lumen"]["confidence"] == 0.7
    (change,) = memory.snapshot()["contradictions"]
    assert change["evidence"] == [1, 2]
    assert change["valid_until_step"] == 3
    assert (change["before"], change["after"]) == ("red", "blue")


def test_episodic_ranking_and_chronology_are_distinct():
    memory = Memory(MemoryConfig(episodic=True, top_k=2, decay=0.5))
    memory.observe("go north", 0, "agent", "action")
    memory.observe("gate shut", 1, "lab", "outcome")
    memory.observe("go south", 2, "agent", "action")
    assert memory.recall("north", 2) == ["go north", "go south"]
    trace = memory.snapshot()["retrieval"]
    assert trace["dropped_ids"] == [2]
    assert trace["ranked"][0]["recency"] == 0.25
    assert trace["ranked"][0]["relevance"] == 1
    assert memory.recall("south", 2) == ["gate shut", "go south"]
    assert memory.snapshot()["retrieval"]["ranked"][0]["id"] == 3


def test_local_vector_is_cosine_with_term_frequency_and_no_zero_hits():
    memory = Memory(MemoryConfig(vector=True, top_k=1))
    memory.observe("blue blue square", 1, "lab")
    memory.observe("blue square square", 1, "lab")
    assert memory.recall("BLUE!", 1) == ["blue blue square"]
    first = memory.snapshot()["retrieval"]["ranked"][0]
    assert first["relevance"] == pytest.approx(2 / (5**0.5))
    assert memory.recall("triangle", 1) == []
    assert memory.recall("", 1) == []


def test_offline_consolidation_links_workflows_without_deleting_observations():
    memory = Memory(MemoryConfig(episodic=True, procedural=True, consolidate=True))
    memory.observe("lumen = red", 0, "lab")
    memory.observe("lumen = blue", 1, "lab")
    memory.observe("lumen = blue", 2, "lab")
    memory.observe("open", 3, "agent", "action")
    memory.observe("push", 4, "agent", "action")
    memory.observe("gate unlocked", 4, "lab", "outcome")
    source = memory.events
    index = consolidate(source)
    assert source == memory.events
    assert index.episodes[0].evidence == (2, 3)
    assert index.workflows[0].evidence == (4, 5, 6)
    assert "open -> push => gate unlocked" in memory.recall("push", 4)
    assert "lumen = red" not in memory.recall("lumen", 4)
    assert memory.recall("lumen", 0) == ["lumen = red"]
    assert len(memory.snapshot()["consolidations"]) == 2


def test_procedural_lessons_and_outcome_evaluation_are_separate():
    memory = Memory(MemoryConfig(procedural=True))
    memory.observe("initial", 0, "lab", "outcome")
    memory.observe("inspect the gate", 1, "teacher", "lesson")
    memory.observe("inspect", 2, "agent", "action")
    memory.observe("ok", 2, "lab", "outcome")
    memory.observe("failed", 3, "lab", "outcome")
    assert memory.recall("gate", 3) == ["inspect the gate"]
    before = memory.snapshot()
    evaluation = memory.evaluate_strategy(2, {4: True, 5: False})
    assert evaluation["success_rate"] == 0.5
    assert evaluation["outcome_ids"] == [4, 5]
    assert memory.snapshot() == before
    for event_id in (1, 3, 9):
        with pytest.raises(ValueError):
            memory.evaluate_strategy(2, {event_id: True})
    with pytest.raises(ValueError):
        memory.evaluate_strategy(3, {4: True})


def test_checkpoint_replays_last_read_even_before_same_step_update(tmp_path: Path):
    memory = Memory(MemoryConfig(semantic=True, vector=True))
    memory.observe("lumen = red", 1, "sensor")
    assert memory.recall("lumen", 1) == ["lumen = red"]
    memory.observe("lumen = blue", 1, "sensor")
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    memory.save(first)
    restored = Memory.load(first)
    restored.save(second)
    assert first.read_bytes() == second.read_bytes()
    assert restored.snapshot() == memory.snapshot()
    assert json.loads(json.dumps(restored.snapshot())) == memory.snapshot()
    restored.observe("lumen = green", 2, "lab")
    assert len(memory.events) == 2
    tampered = json.loads(first.read_text())
    tampered["events"][0]["id"] = 4
    first.write_text(json.dumps(tampered))
    with pytest.raises(ValueError):
        Memory.load(first)


def test_replaceable_adapter_cannot_cite_future_event():
    def first_only(index: Index):
        return [Cue.raw(index.events[0])]

    memory = Memory(MemoryConfig(episodic=True), adapters={"episodic": first_only})
    memory.observe("one", 1, "lab")
    memory.observe("two", 2, "lab")
    assert memory.recall("", 2) == ["one"]
    future = memory.events[1]
    invalid = Memory(
        MemoryConfig(episodic=True), adapters={"episodic": lambda _: [Cue.raw(future)]}
    )
    invalid.observe("one", 1, "lab")
    with pytest.raises(ValueError, match="visible evidence"):
        invalid.recall("", 1)


def test_all_bounded_combinations_respect_one_shared_budget_and_replay():
    for working, flags, tokens in product(
        ("off", "summary", "rolling"), product((True, False), repeat=5), (1, 3, 8)
    ):
        config = MemoryConfig.model_validate(
            {
                "working": working,
                "tokens": tokens,
                **dict(
                    zip(("semantic", "episodic", "procedural", "vector", "consolidate"), flags)
                ),
            }
        )
        memory = Memory(config)
        memory.observe("a = red", 1, "lab")
        memory.observe("go north", 2, "agent", "action")
        memory.observe("a = blue", 2, "lab", "outcome")
        memory.observe("find an exit", 3, "teacher", "lesson")
        read = memory.recall("a blue", 3)
        assert read == memory.recall("a blue", 3)
        assert sum(len(s.split()) for s in read) <= tokens
        selected = memory.snapshot()["retrieval"]["selected"]
        ids = [c["id"] for c in selected]
        assert ids == sorted(ids)


def test_diagnostic_filters_are_distinct_from_budget_drops():
    memory = Memory(MemoryConfig(vector=True, tokens=2))
    memory.observe("blue", 1, "lab")
    memory.observe("red contains several words", 2, "lab")
    memory.observe("red", 3, "lab")
    assert memory.recall("red", 3) == ["red"]
    trace = memory.snapshot()["retrieval"]
    assert trace["filtered_ids"] == [1]
    assert trace["dropped_ids"] == [2]


def test_adapted_storage_and_merged_lessons_replay():
    class Buffer:
        def write_text(self, data: str, *, encoding: str) -> None:
            self.data = data.encode(encoding)

        def read_text(self, *, encoding: str) -> str:
            return self.data.decode(encoding)

    memory = Memory(MemoryConfig(procedural=True, consolidate=True))
    memory.observe("rotate clockwise", 1, "lab", "lesson")
    memory.observe("rotate clockwise", 2, "lab", "lesson")
    assert memory.recall("rotate", 2) == ["rotate clockwise"]
    assert memory.snapshot()["lessons"][0]["evidence"] == [1, 2]
    storage = Buffer()
    memory.save(storage)
    assert Memory.load(storage).snapshot() == memory.snapshot()
