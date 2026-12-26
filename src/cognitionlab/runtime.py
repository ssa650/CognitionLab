"""Public Inspect interfaces. Only validated action records leave the model boundary."""

import asyncio
import json
import os
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from inspect_ai import Task
from inspect_ai import eval as inspect_eval
from inspect_ai.dataset import Sample
from inspect_ai.model import (
    ChatMessageUser,
    GenerateConfig,
    Model,
    ModelOutput,
    ModelUsage,
    get_model,
)
from inspect_ai.scorer import Score, Scorer, Target, accuracy, scorer
from inspect_ai.solver import Generate, Solver, TaskState, solver
from pydantic import BaseModel, ConfigDict, Field, model_validator

OFFLINE = "mockllm/cognitionlab"
KEYS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "google": "GOOGLE_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openai-api": "LAB_API_KEY",
    "ollama": "",
}


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)


class Engine(Schema):
    id: str = Field(
        default=OFFLINE, max_length=140, pattern=r"^[a-z-]+/[a-zA-Z0-9][a-zA-Z0-9._:/-]*$"
    )
    temperature: float | None = Field(default=None, ge=0, le=2)
    reasoning: Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"] | None = None
    send_seed: bool = False
    input_usd_m: float = Field(default=0, ge=0, le=1e5)
    output_usd_m: float = Field(default=0, ge=0, le=1e5)

    @property
    def provider(self) -> str:
        return self.id.split("/")[0]

    @model_validator(mode="after")
    def valid(self) -> "Engine":
        if self.provider == "mockllm" and self.id == OFFLINE:
            if self.input_usd_m or self.output_usd_m:
                raise ValueError("offline costs are zero")
            return self
        if self.provider not in KEYS or ".." in self.id or "//" in self.id:
            raise ValueError("unsupported provider or invalid model identifier")
        if self.provider == "openai-api" and not re.match(r"openai-api/lab/[\w]", self.id):
            raise ValueError("use openai-api/lab/MODEL with LAB_BASE_URL and LAB_API_KEY")
        if self.provider != "ollama" and min(self.input_usd_m, self.output_usd_m) <= 0:
            raise ValueError("set both provider prices per million tokens")
        return self

    def price(self, inputs: int, outputs: int) -> float:
        return (inputs * self.input_usd_m + outputs * self.output_usd_m) / 1e6


class Limits(Schema):
    context: int = Field(default=384, ge=48, le=32768)
    output: int = Field(default=64, ge=16, le=4096)
    calls: int = Field(default=6, ge=1, le=64)
    timeout: int = Field(default=45, ge=1, le=300)

    def estimate(self, engine: Engine) -> float:
        # Each prompt is also checked against this UTF-8 byte envelope.
        return self.calls * engine.price(self.context * 12 + 256, self.output)


class Answer(Schema):
    answer: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    confidence: float | None = Field(default=None, ge=0, le=1, strict=True)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("ambiguous response")
    return obj


class Halt(Exception):
    def __init__(self, status: str, code: str):
        self.status, self.code = status, code
        super().__init__(code)


def connect(
    engine: Engine, fixture: Callable[[str], Answer], *, allow_live: bool = False
) -> Model:
    if engine.id == OFFLINE:

        def respond(messages: list[Any], *args: Any) -> ModelOutput:
            prompt = messages[-1].text
            body = fixture(prompt).model_dump_json()
            result = ModelOutput.from_content(OFFLINE, body)
            n, m = len(prompt.split()), len(body.split())
            result.usage = ModelUsage(input_tokens=n, output_tokens=m, total_tokens=n + m)
            return result

        return get_model(OFFLINE, custom_outputs=respond, memoize=False)
    if not allow_live:
        raise PermissionError("live model disabled")
    key = KEYS[engine.provider]
    if key and not os.getenv(key):
        raise ValueError(f"missing {key}")
    if engine.provider == "openai-api" and not os.getenv("LAB_BASE_URL"):
        raise ValueError("missing LAB_BASE_URL")
    return get_model(engine.id, memoize=False)


@dataclass
class Session:
    engine: Engine
    limits: Limits
    model: Model
    seed: int
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def ask(self, question: str, context: list[str], options: list[str]) -> Answer:
        if len(self.calls) >= self.limits.calls:
            raise Halt("budget", "call_limit")
        request = (
            f"{question}\nChoices: {' | '.join(options)}\n"
            'Return only JSON {"answer":"choice","confidence":0.5}. '
            "Use the exact choice and your probability of correctness. No explanation."
        )
        count = self.limits.context - len(request.split())
        allowance = self.limits.context * 12 - len(request.encode())
        if count < 0 or allowance < 0:
            raise Halt("budget", "question_too_long")
        # Keep the end of the ordered evidence. Never truncate the decision or schema.
        words = " ".join(context).split()
        kept = []
        for word in reversed(words[-count:] if count else []):
            allowance -= len(word.encode()) + 1
            if allowance < 0:
                break
            kept.append(word)
        prompt = " ".join(reversed(kept)) + "\n" + request if kept else request
        cfg = GenerateConfig(
            max_tokens=self.limits.output,
            max_retries=0,
            timeout=self.limits.timeout,
            attempt_timeout=self.limits.timeout,
            temperature=self.engine.temperature,
            reasoning_effort=self.engine.reasoning,
            reasoning_summary="none",
            reasoning_history="none",
            seed=self.seed if self.engine.send_seed else None,
            cache=False,
        )
        call: dict[str, Any] = {
            "prompt": prompt,
            "dropped": len(words) - len(kept),
            "index": len(self.calls) + 1,
            "usage": None,
            "estimated_usd": None,
        }
        self.calls.append(call)
        start = time.perf_counter()
        try:
            async with asyncio.timeout(self.limits.timeout):
                result = await self.model.generate(
                    [ChatMessageUser(content=prompt)], config=cfg
                )
        except TimeoutError:
            raise Halt("error", "timeout") from None
        except Exception:  # noqa: BLE001 - redact exceptions across provider SDKs
            # Provider errors can contain sensitive request fields.
            raise Halt("error", "provider_failure") from None
        finally:
            call["seconds"] = time.perf_counter() - start
        # ModelOutput can resolve a provider alias. Keep only identifier-shaped labels.
        call["reported_model"] = (
            result.model
            if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,199}", result.model)
            and "//" not in result.model
            and ".." not in result.model
            else None
        )
        u = result.usage
        if u is not None:
            call["usage"] = {
                "input": u.input_tokens,
                "output": u.output_tokens,
                "cache_read": u.input_tokens_cache_read or 0,
                "cache_write": u.input_tokens_cache_write or 0,
                "total": u.total_tokens,
            }
            call["estimated_usd"] = self.engine.price(
                u.input_tokens
                + (u.input_tokens_cache_read or 0)
                + (u.input_tokens_cache_write or 0),
                u.output_tokens,
            )
        if not result.choices or result.stop_reason != "stop":
            raise Halt("invalid", "generation_stopped")
        try:
            parsed = Answer.model_validate(
                json.loads(result.message.text, object_pairs_hook=_unique)
            )
        except (ValueError, RecursionError):
            raise Halt("invalid", "response_schema") from None
        if parsed.answer not in options:
            raise Halt("invalid", "unknown_action")
        call["response"] = parsed.model_dump()
        return parsed


Execute = Callable[[str, Model], Awaitable[dict[str, Any]]]


@scorer(metrics=[accuracy()])
def outcome() -> Scorer:
    async def score(state: TaskState, target: Target) -> Score:
        return Score(value=state.store.get("accuracy"))

    return score


def evaluate(
    keys: list[str], model: Model, execute: Execute, log_dir: Path, *, offline: bool
) -> None:
    """Run a serial block. The callback checkpoints each independent trial."""
    if not keys:
        return
    if not offline:
        # Do not create native sample transcripts for untrusted provider output.
        async def live() -> None:
            async with model:
                for key in keys:
                    await execute(key, model)

        asyncio.run(live())
        return

    @solver
    def episode() -> Solver:
        async def solve(state: TaskState, generate: Generate) -> TaskState:
            row = await execute(str(state.sample_id), get_model())
            state.store.set("accuracy", row["metrics"]["accuracy"])
            state.store.set("trajectory", row["events"])
            state.output = ModelOutput.from_content(OFFLINE, json.dumps(row["status"]))
            return state

        return solve

    task = Task(
        name="cognitionlab",
        dataset=[Sample(id=k, input="Run simulated episode") for k in keys],
        solver=episode(),
        scorer=outcome(),
    )
    log = inspect_eval(
        task,
        model=model,
        display="none",
        max_samples=1,
        log_model_api=False,
        log_dir=str(log_dir),
        log_realtime=False,
        fail_on_error=True,
    )[0]
    if log.status != "success":
        raise RuntimeError("Inspect evaluation interrupted or failed")
