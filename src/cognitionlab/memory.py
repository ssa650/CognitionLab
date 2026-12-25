"""Sample-local, deterministic memory with explicit reads and inspectable provenance."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

Kind = Literal["observation", "action", "outcome", "lesson"]
WorkingMode = Literal["off", "full", "rolling", "summary"]


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)


class MemoryConfig(_Frozen):
    working: WorkingMode = "off"
    tokens: int = Field(default=128, gt=0)
    episodic: bool = False
    semantic: bool = False
    procedural: bool = False
    vector: bool = False
    consolidate: bool = False
    prioritize: bool = False
    summary_tokens: int = Field(default=16, gt=0)
    top_k: int = Field(default=5, gt=0)
    decay: float = Field(default=0.95, ge=0, le=1)


class Event(_Frozen):
    """Sequence IDs are one-based and meaningful only inside one sample."""

    id: int = Field(gt=0)
    text: str
    step: int = Field(ge=0)
    source: str
    kind: Kind = "observation"
    importance: float = Field(default=0.5, ge=0, le=1)
    confidence: float = Field(default=1.0, ge=0, le=1)

    @field_validator("text", "source")
    @classmethod
    def _nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("memory records require nonempty text and source")
        return value


@dataclass(frozen=True)
class Cue:
    """A candidate read. A derived cue cites all contributing event IDs."""

    event: Event
    text: str
    evidence: tuple[int, ...]

    @classmethod
    def raw(cls, event: Event) -> Cue:
        return cls(event, event.text, (event.id,))


def _words(text: str) -> Counter[str]:
    return Counter(re.findall(r"[^\W_]+", text.casefold()))


def _cosine(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(count * right[term] for term, count in left.items())
    squared = sum(x * x for x in left.values()) * sum(x * x for x in right.values())
    return dot / math.sqrt(squared)


def _fact(event: Event) -> tuple[str, str] | None:
    if event.kind not in ("observation", "outcome"):
        return None
    match = re.fullmatch(r"([^=\n]+)=([^=\n]+)", event.text.strip())
    if not match:
        return None
    key = " ".join(match[1].casefold().split())
    value = match[2].strip()
    return (key, value) if key and value else None


@dataclass
class SemanticMemory:
    facts: dict[str, Cue] = field(default_factory=dict)
    contradictions: list[dict[str, Any]] = field(default_factory=list)

    def observe(self, event: Event) -> None:
        pair = _fact(event)
        if not pair:
            return
        key, value = pair
        previous = self.facts.get(key)
        evidence: tuple[int, ...] = (event.id,)
        if previous:
            if previous.text == value:
                evidence = (*previous.evidence, event.id)
            else:
                self.contradictions.append(
                    {
                        "key": key,
                        "previous_id": previous.event.id,
                        "replacement_id": event.id,
                        "before": previous.text,
                        "after": value,
                        "evidence": list(previous.evidence),
                        "source": previous.event.source,
                        "confidence": previous.event.confidence,
                        "valid_until_step": event.step,
                    }
                )
        self.facts[key] = Cue(event, value, evidence)

    def candidates(self) -> list[Cue]:
        return [
            Cue(cue.event, f"{key} = {cue.text}", cue.evidence)
            for key, cue in self.facts.items()
        ]


def _describe(cue: Cue) -> dict[str, Any]:
    return {
        "id": cue.event.id,
        "step": cue.event.step,
        "source": cue.event.source,
        "text": cue.text,
        "importance": cue.event.importance,
        "confidence": cue.event.confidence,
        "evidence": list(cue.evidence),
    }


def _compact(events: Sequence[Event]) -> list[Cue]:
    """Keep last occurrences, combining evidence only for equivalent records."""
    unique: dict[tuple[str, ...], Cue] = {}
    for event in events:
        fact = _fact(event)
        key = ("fact", fact[0]) if fact else (event.kind, event.source, event.text)
        previous = unique.get(key)
        evidence: tuple[int, ...] = (event.id,)
        if previous and (not fact or _fact(previous.event) == fact):
            evidence = (*previous.evidence, event.id)
        unique[key] = Cue(event, event.text, evidence)
    return sorted(unique.values(), key=lambda cue: cue.event.id)


def _workflows(events: Sequence[Event]) -> list[Cue]:
    """An observed sequence is an association, never an inferred success label."""
    actions: list[Event] = []
    lessons: list[Cue] = []
    for event in events:
        if event.kind == "action":
            actions.append(event)
        elif event.kind == "outcome" and actions:
            text = " -> ".join(action.text for action in actions)
            evidence = (*[action.id for action in actions], event.id)
            lessons.append(Cue(event, f"{text} => {event.text}", evidence))
            actions.clear()
    return lessons


@dataclass(frozen=True)
class Consolidation:
    episodes: list[Cue]
    workflows: list[Cue]


def consolidate(events: Sequence[Event]) -> Consolidation:
    """Rebuild a compact index offline without mutating or deleting source records."""
    return Consolidation(_compact(events), _workflows(events))


def _working(events: Sequence[Event], config: MemoryConfig) -> list[Cue]:
    if config.working != "summary":
        return [Cue.raw(event) for event in events]
    result = []
    for cue in _compact(events):
        first = re.split(r"(?<=[.!?])\s+", cue.text.strip(), maxsplit=1)[0]
        summary = " ".join(first.split()[: config.summary_tokens])
        result.append(Cue(cue.event, summary, cue.evidence))
    return result


@dataclass
class Index:
    """Replay only the visible interval so later updates cannot leak into early reads."""

    events: Sequence[Event]
    config: MemoryConfig
    semantic: SemanticMemory = field(default_factory=SemanticMemory)
    episodes: list[Cue] = field(default_factory=list)
    lessons: list[Cue] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.config.semantic:
            for event in self.events:
                self.semantic.observe(event)
        if self.config.procedural:
            self.lessons = [Cue.raw(e) for e in self.events if e.kind == "lesson"]
        if self.config.consolidate and (
            self.config.episodic or self.config.vector or self.config.procedural
        ):
            compact = consolidate(self.events)
            if self.config.episodic or self.config.vector:
                self.episodes = compact.episodes
            if self.config.procedural:
                self.lessons = [c for c in compact.episodes if c.event.kind == "lesson"]
                self.lessons.extend(compact.workflows)
                self.lessons.sort(key=lambda c: c.event.id)
        elif self.config.episodic or self.config.vector:
            self.episodes = [Cue.raw(e) for e in self.events]


Adapter = Callable[[Index], Sequence[Cue]]
_DEFAULTS: dict[str, Adapter] = {
    "working": lambda view: _working(view.events, view.config),
    "semantic": lambda view: view.semantic.candidates(),
    "procedural": lambda view: view.lessons,
    "episodic": lambda view: view.episodes,
    "vector": lambda view: view.episodes,
}


class Storage(Protocol):
    """Explicit checkpoints only. pathlib.Path implements this protocol."""

    def write_text(self, data: str, *, encoding: str) -> object: ...
    def read_text(self, *, encoding: str) -> str: ...


class _Read(_Frozen):
    observed: int = Field(ge=0)
    query: str
    step: int = Field(ge=0)
    since: int = Field(default=0, ge=0)


class _Checkpoint(_Frozen):
    version: Literal[1]
    config: MemoryConfig
    events: tuple[Event, ...]
    last_read: _Read | None


def _rank(cue: Cue, component: str, read: _Read, config: MemoryConfig) -> dict[str, Any]:
    query = _words(read.query)
    words = _words(cue.text)
    if component == "vector":
        relevance = _cosine(query, words)
    else:
        relevance = len(query.keys() & words.keys()) / max(1, len(query))
    recency = config.decay ** (read.step - cue.event.step)
    # All three terms lie in [0, 1]. Relevance dominates for a perfect match.
    score = 0.6 * relevance + 0.2 * recency + 0.2 * cue.event.importance
    return {
        **_describe(cue),
        "component": component,
        "score": score,
        "relevance": relevance,
        "recency": recency,
    }


class Memory:
    def __init__(self, config: MemoryConfig, *, adapters: Mapping[str, Adapter] | None = None):
        self.config = config
        self._events: list[Event] = []
        self._last_read: _Read | None = None
        self._retrieval: dict[str, Any] = {}
        self._adapters = _DEFAULTS.copy()
        if adapters:
            if adapters.keys() - self._adapters.keys():
                raise ValueError("unknown memory adapter")
            self._adapters.update(adapters)

    @property
    def events(self) -> tuple[Event, ...]:
        return tuple(self._events)

    def observe(
        self,
        text: str,
        step: int,
        source: str,
        kind: str = "observation",
        importance: float = 0.5,
        *,
        confidence: float = 1.0,
    ) -> None:
        event = Event.model_validate(
            {
                "id": len(self._events) + 1,
                "text": text,
                "step": step,
                "source": source,
                "kind": kind,
                "importance": importance,
                "confidence": confidence,
            }
        )
        if self._events and step < self._events[-1].step:
            raise ValueError("observation steps must be nondecreasing")
        if any(self._enabled(name) for name in self._adapters):
            self._events.append(event)

    def _enabled(self, name: str) -> bool:
        if name == "working":
            return self.config.working != "off"
        return bool(getattr(self.config, name))

    def _cues(self, name: str, view: Index) -> Sequence[Cue]:
        if not self._enabled(name):
            return ()
        cues = self._adapters[name](view)
        valid = {event.id: event for event in view.events}
        for cue in cues:
            if (
                valid.get(cue.event.id) != cue.event
                or cue.event.id not in cue.evidence
                or any(i not in valid or i > cue.event.id for i in cue.evidence)
                or not cue.text.strip()
            ):
                raise ValueError("cue must cite visible evidence and end at its source event")
        return cues

    def recall(self, query: str, step: int, *, since: int = 0) -> list[str]:
        """Return chronological text, restricting all components to [since, step]."""
        read = _Read(query=query, step=step, since=since, observed=len(self._events))
        if since > step:
            raise ValueError("since cannot exceed step")
        return self._read(read)

    def _read(self, read: _Read) -> list[str]:
        window = [e for e in self._events[: read.observed] if read.since <= e.step <= read.step]
        view = Index(window, self.config)
        ranked = []
        for name in ("semantic", "procedural", "episodic", "vector"):
            for cue in self._cues(name, view):
                hit = _rank(cue, name, read, self.config)
                if name != "vector" or hit["relevance"] > 0:
                    ranked.append(hit)
        ranked.sort(key=lambda hit: (hit["score"], hit["id"]), reverse=True)
        working = [
            {**_describe(cue), "component": "working"} for cue in self._cues("working", view)
        ]
        working.sort(
            key=lambda hit: (hit["importance"] if self.config.prioritize else 0, hit["id"]),
            reverse=True,
        )
        selected: list[dict[str, Any]] = []
        seen: set[tuple[int, str]] = set()
        remaining = self.config.tokens

        def include(hit: dict[str, Any]) -> bool:
            nonlocal remaining
            key = (hit["id"], hit["text"])
            if key in seen:
                return False
            words = hit["text"].split()
            if len(words) > remaining and self.config.working != "full":
                if hit["component"] != "working" or remaining == 0:
                    return False
                words = words[-remaining:]
                hit = {**hit, "text": " ".join(words), "truncated": True}
            seen.add(key)
            selected.append(hit)
            remaining -= len(words)
            return True

        for hit in ranked:
            include(hit)
            if len(selected) >= self.config.top_k:
                break
        for hit in working:
            include(hit)
        selected.sort(key=lambda hit: hit["id"])
        shown = {hit["id"] for hit in selected}
        candidates = {hit["id"] for hit in ranked + working}
        self._retrieval = {
            **read.model_dump(),
            "ranked": ranked,
            "selected": selected,
            "tokens": self.config.tokens - remaining,
            "dropped_ids": sorted(candidates - shown),
            "filtered_ids": sorted({event.id for event in window} - candidates),
        }
        self._last_read = read
        return [hit["text"] for hit in selected]

    def snapshot(self) -> dict[str, Any]:
        """Return detached JSON values for diagnostics, never prompt construction."""
        view = Index(self.events, self.config)
        return {
            "config": self.config.model_dump(),
            "events": [e.model_dump() for e in self._events],
            "facts": {
                key: {
                    **_describe(cue),
                    "valid_from_step": self._events[cue.evidence[0] - 1].step,
                }
                for key, cue in view.semantic.facts.items()
            },
            "contradictions": view.semantic.contradictions,
            "lessons": [_describe(cue) for cue in self._cues("procedural", view)],
            "consolidations": [
                _describe(cue) for cue in view.episodes + view.lessons if len(cue.evidence) > 1
            ],
            "retrieval": deepcopy(self._retrieval),
        }

    def evaluate_strategy(self, lesson_id: int, outcomes: Mapping[int, bool]) -> dict[str, Any]:
        """Summarize explicitly attributed later outcomes without changing retrieval."""
        view = Index(self.events, self.config)
        lesson = next(
            (c for c in self._cues("procedural", view) if c.event.id == lesson_id), None
        )
        if lesson is None or not outcomes:
            raise ValueError("evaluation requires a known lesson and later outcomes")
        for event_id, success in outcomes.items():
            if (
                type(event_id) is not int
                or not lesson_id < event_id <= len(self._events)
                or self._events[event_id - 1].kind != "outcome"
                or not isinstance(success, bool)
            ):
                raise ValueError("expected a subsequent outcome ID and a boolean result")
        wins = sum(outcomes.values())
        return {
            "lesson": _describe(lesson),
            "outcome_ids": sorted(outcomes),
            "successes": wins,
            "trials": len(outcomes),
            "success_rate": wins / len(outcomes),
        }

    def save(self, storage: Storage) -> None:
        checkpoint = _Checkpoint(
            version=1, config=self.config, events=self.events, last_read=self._last_read
        )
        storage.write_text(checkpoint.model_dump_json(), encoding="utf-8")

    @classmethod
    def load(cls, storage: Storage, *, adapters: Mapping[str, Adapter] | None = None) -> Memory:
        data = _Checkpoint.model_validate_json(storage.read_text(encoding="utf-8"))
        memory = cls(data.config, adapters=adapters)
        for event in data.events:
            memory.observe(
                event.text,
                event.step,
                event.source,
                event.kind,
                event.importance,
                confidence=event.confidence,
            )
            if event.id != len(memory._events):
                raise ValueError("invalid checkpoint event sequence")
        if data.last_read:
            read = data.last_read
            if read.observed > len(memory._events) or read.since > read.step:
                raise ValueError("invalid checkpoint read")
            memory._read(read)
        return memory
