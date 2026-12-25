"""Fixed protocols, isolated ablations and matched schedules."""

import hashlib
import random
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import Field, model_validator

from . import human
from .control import ControlConfig
from .memory import MemoryConfig
from .runtime import Engine, Limits, Schema


class Arm(Schema):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9 _.+-]*$")
    memory: MemoryConfig = MemoryConfig()
    control: ControlConfig = ControlConfig()


class Study(Schema):
    study: Literal["A", "B", "C", "D", "E"]
    hypothesis: str = Field(min_length=5, max_length=500)
    phase: Literal["exploratory", "confirmatory"] = "exploratory"
    split: Literal["dev", "heldout"] = "dev"
    trials: int = Field(default=1, ge=1, le=100)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    models: tuple[Engine, ...] = Field(default=(Engine(),), min_length=1, max_length=8)
    arms: tuple[Arm, ...] = Field(min_length=1, max_length=16)
    limits: Limits = Limits()
    regimes: tuple[Literal["matched", "unrestricted"], ...] = Field(
        default=("matched",), min_length=1, max_length=2
    )
    max_usd: float = Field(default=0, ge=0, le=10000)

    @model_validator(mode="after")
    def valid(self) -> "Study":
        if not self.hypothesis.strip():
            raise ValueError("state a hypothesis")
        for values in (
            [a.name for a in self.arms],
            [m.id for m in self.models],
            list(self.regimes),
        ):
            if len(set(values)) != len(values):
                raise ValueError("duplicate arm, model or regime")
        if self.phase == "confirmatory" and (
            self.split != "heldout"
            or self.trials < 2
            or len(self.arms) < 2
            or any(m.provider == "mockllm" for m in self.models)
        ):
            raise ValueError(
                "confirmatory runs require live models, heldout data, repeated trials and a comparison"
            )
        return self

    def ceiling(self, regime: str) -> Limits:
        if regime == "matched":
            return self.limits
        # Natural compute with a hard safety cap. At most five decisions and five reviews.
        return self.limits.model_copy(update={"calls": max(self.limits.calls, 10)})


def arm(name: str, memory: dict | None = None, **control: Any) -> Arm:
    return Arm(
        name=name, memory=MemoryConfig(**(memory or {})), control=ControlConfig(**control)
    )


def templates() -> dict[str, Study]:
    return {
        "A": Study(
            study="A",
            hypothesis="Retrieval improves delayed factual recall relative to no history.",
            arms=(
                arm("No history"),
                arm("Full history", {"working": "full"}),
                arm("Rolling", {"working": "rolling", "tokens": 12}),
                arm("Summary", {"working": "summary", "tokens": 32}),
                arm("Vector", {"vector": True}),
                arm("Mutable", {"episodic": True, "semantic": True}),
                arm(
                    "Hybrid",
                    {
                        "working": "rolling",
                        "tokens": 32,
                        "episodic": True,
                        "semantic": True,
                        "vector": True,
                        "consolidate": True,
                    },
                    attention=True,
                ),
            ),
        ),
        "B": Study(
            study="B",
            hypothesis="Replanning improves delivery after a blocked route.",
            arms=(
                arm("Fixed plan", goals="hierarchy", planning=True, replan=False),
                arm("Static"),
                arm("Persistent", goals="persistent"),
                arm("Hierarchy", goals="hierarchy"),
                arm("Dynamic", goals="hierarchy", planning=True),
                arm("Reflective", goals="hierarchy", planning=True, reflection="error"),
            ),
        ),
        "C": Study(
            study="C",
            limits=Limits(calls=8),
            hypothesis="State-driven policies change overall risk selection.",
            arms=(
                arm("Neutral"),
                arm("Framing", affect="prompt"),
                arm("Numeric", affect="numeric"),
                arm("Adaptive", affect="adaptive"),
            ),
        ),
        "D": Study(
            study="D",
            hypothesis="Checking uncertain answers improves rule transfer and calibration.",
            arms=(
                arm("Immediate"),
                arm("Review", reflection="before"),
                arm("Confidence", reflection="confidence"),
                arm("Error analysis", reflection="error"),
                arm("Lessons", {"procedural": True}),
            ),
        ),
        "E": Study(
            study="E",
            hypothesis="Pre-choice review changes agreement with published gamble preferences.",
            trials=2,
            arms=(arm("Direct"), arm("Review", reflection="before")),
        ),
    }


def derived(seed: int, *parts: object) -> int:
    key = "|".join(str(x) for x in (seed, *parts))
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % (2**31)


def stimuli(study: Study, trial: int) -> list[dict]:
    if study.study == "E":
        return human.items(study.split, trial)
    count = 12 if study.study == "A" else 6
    output = []
    for index in range(count):
        key = f"{study.study}-{study.split}-{index + 1:02}"
        rng = random.Random(derived(study.seed, key))
        item: dict = {"id": key, "cluster": key, "index": index}
        if study.study == "A":
            category = (
                "recall",
                "temporal",
                "update",
                "contradiction",
                "interference",
                "abstention",
            )[index % 6]
            colors = ["red", "teal", "gold", "blue", "pink", "jade"]
            rng.shuffle(colors)
            a, b, c = colors[:3]
            noun = rng.choice(["lumen", "delta", "solar", "lunar"]) + str(
                rng.randrange(100, 999)
            )
            facts = [f"{noun} = {a}"]
            target = a
            if category in ("temporal", "update", "contradiction"):
                facts.append(f"{noun} = {b}")
                target = a if category == "temporal" else b
            if category == "contradiction":
                facts.extend([f"{noun} = {a}", f"{noun} = {c}"])
                target = c
            if category == "abstention":
                facts = []
                target = "unknown"
            prefix = noun if category == "interference" else "distractor"
            for n in range(6 + index // 6):
                facts.append(f"{prefix}_{n} = {rng.choice(colors)}")
            when = "first" if category == "temporal" else "latest"
            item.update(
                category=category,
                history=facts,
                query=noun,
                target=target,
                options=sorted(colors) + ["unknown"],
                prompt=f"Records are chronological. What is the {when} value of {noun}? If absent choose unknown.",
            )
        elif study.study == "B":
            item.update(
                blocked=index % 3 != 0,
                turns=4 + index % 2,
                site=rng.choice(["lab", "dock", "clinic"]) + str(rng.randrange(100)),
            )
        elif study.study == "C":
            probs = [0.2, 0.7] if index % 2 else [0.7, 0.2]
            item.update(
                probs=[probs[0]] * 2 + [probs[1]] * 2, draws=[rng.random() for _ in range(4)]
            )
        else:
            start = 10 if study.split == "dev" else 50
            item.update(values=rng.sample(range(start, start + 40), 3), reverse=bool(index % 2))
        output.append(item)
    return output


@dataclass(frozen=True)
class Job:
    key: str
    item: dict
    trial: int
    arm: Arm
    engine: Engine
    regime: str
    seed: int


def schedule(study: Study, external: list[dict] | None = None) -> list[Job]:
    jobs: list[Job] = []
    for trial in range(study.trials):
        items = stimuli(study, trial) if external is None else external
        if not items:
            raise ValueError("no items")
        if (
            len(items) * study.trials * len(study.models) * len(study.arms) * len(study.regimes)
            > 20000
        ):
            raise ValueError("schedule exceeds 20,000 episodes")
        for engine in study.models:
            for regime in study.regimes:
                for item in items:
                    seed = derived(study.seed, item["id"], trial)
                    arms = list(study.arms)
                    random.Random(seed).shuffle(arms)
                    for condition in arms:
                        jobs.append(
                            Job(
                                f"j{len(jobs):06}", item, trial, condition, engine, regime, seed
                            )
                        )
    return jobs


def estimate(study: Study, jobs: list[Job]) -> dict:
    return {
        "total": len(jobs),
        "calls": sum(study.ceiling(j.regime).calls for j in jobs),
        "usd": sum(study.ceiling(j.regime).estimate(j.engine) for j in jobs),
    }
