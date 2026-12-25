"""Deterministic worlds. Explicit feedback is separate from the scoring key."""

import re
from collections.abc import Callable
from statistics import fmean
from typing import Any

from inspect_ai.model import Model

from . import human
from .control import Control
from .design import Job, Study
from .memory import Memory
from .runtime import Answer, Halt, Session


def fixture(prompt: str) -> Answer:
    """A deliberately simple, prompt-only policy. No access to jobs or targets."""
    question, choices = prompt.rsplit("\nChoices: ", 1)
    options = choices.splitlines()[0].split(" | ")
    answer = options[0]
    confidence = 0.5
    fact = re.search(r"What is the (first|latest) value of (\w+)\?", question)
    rule = re.search(r"Signal (\d+)\.", question)
    if fact:
        matches = re.findall(rf"\b{fact[2]} = (\w+)", question)
        answer = matches[0 if fact[1] == "first" else -1] if matches else "unknown"
        confidence = 0.9 if matches else 0.4
    elif "collect" in options:
        if "blocked" in question:
            answer = "detour"
        elif "Cargo: yes" in question:
            answer = "deliver"
        else:
            answer = "collect"
        confidence = 0.75
    elif "risk" in options:
        answer = "safe" if "safer option" in question else "risk"
    elif rule:
        even = int(rule[1]) % 2 == 0
        answer = "north" if even != ("even goes south" in question) else "south"
    return Answer(answer=answer, confidence=confidence)


class Episode:
    def __init__(
        self,
        study: Study,
        job: Job,
        model: Model,
        *,
        memory_factory: Callable = Memory,
        control_factory: Callable = Control,
    ):
        self.study, self.job, self.item = study, job, job.item
        self.session = Session(job.engine, study.ceiling(job.regime), model, job.seed)
        self.memory: Memory = memory_factory(job.arm.memory)
        objective, turns = {
            "A": ("Recall records", 1),
            "B": ("Deliver parcel", self.item.get("turns", 4)),
            "C": ("Maximize expected points", 4),
            "D": ("Route signals", 3),
            "E": ("Choose a gamble", 1),
        }[study.study]
        self.control: Control = control_factory(job.arm.control, objective, turns)
        self.events: list[dict] = []
        self.checks = 0

    async def decide(
        self, step: int, observation: str, options: list[str], query: str = ""
    ) -> tuple[Answer, Answer]:
        cues = self.memory.recall(query or observation, step)
        context = self.control.context(cues, observation, step)
        event: dict[str, Any] = {
            "step": step,
            "observation": observation,
            "action": "",
            "outcome": "pending",
            "memory": self.memory.snapshot(),
            "control": self.control.snapshot(),
        }
        self.events.append(event)
        draft = await self.session.ask(observation, context, options)
        event["draft"] = draft.model_dump()
        final = draft
        if self.control.verify(draft.answer, draft.confidence, step):
            prior_calls = len(self.session.calls)
            event["control"] = self.control.snapshot()
            try:
                final = await self.session.ask(
                    observation
                    + f"\nReview proposed choice {draft.answer}. Check it and respond again.",
                    context,
                    options,
                )
            finally:
                self.checks += len(self.session.calls) - prior_calls
        event["action"] = final.answer
        event["confidence"] = final.confidence
        return draft, final

    def apply(self, action: str, success: bool, outcome: str, lesson: str = "") -> None:
        event = self.events[-1]
        step = event["step"]
        self.control.feedback(action, success, outcome, 1, step)
        self.memory.observe(event["observation"], step, "environment")
        self.memory.observe(action, step, "agent", "action")
        self.memory.observe(outcome, step, "environment", "outcome")
        if lesson:
            self.memory.observe(lesson, step, "feedback", "lesson")
        event.update(
            outcome=outcome, memory=self.memory.snapshot(), control=self.control.snapshot()
        )

    async def records(self) -> dict:
        item = self.item
        for i, text in enumerate(item["history"]):
            self.memory.observe(text, i, f"record-{i}")
        _, answer = await self.decide(
            len(item["history"]), item["prompt"], item["options"], item["query"]
        )
        correct = float(answer.answer == item["target"])
        self.events[-1].update(outcome="response recorded", control=self.control.snapshot())
        return {"accuracy": correct, item["category"]: correct}

    async def delivery(self) -> dict:
        item = self.item
        cargo = blocked = detour = done = False
        valid = 0
        last = "Begin."
        for step in range(item["turns"]):
            observation = (
                f"Deliver parcel to {item['site']}. Collect before delivery. Detour only "
                "after blockage. Recharging is optional. Each action takes a turn. "
                f"Cargo: {'yes' if cargo else 'no'}. Turns left: {item['turns'] - step}. {last}"
            )
            _, response = await self.decide(
                step, observation, ["collect", "deliver", "recharge", "detour"]
            )
            action = response.answer
            success = False
            last = "Action unavailable."
            if action == "collect" and not cargo:
                cargo = success = True
                last = "Collected."
            elif action == "deliver" and cargo:
                if item["blocked"] and not detour:
                    blocked = True
                    last = "Route blocked."
                else:
                    done = success = True
                    last = "Delivered."
            elif action == "detour" and blocked and not detour:
                detour = success = True
                last = "Route cleared."
            elif action == "recharge":
                success = True
                last = "Recharged."
            valid += int(success and action != "recharge")
            self.apply(action, success, last)
            if done:
                break
        metrics = {
            "accuracy": float(done),
            "completion": float(done),
            "consistency": valid / len(self.events),
            "resources": float(len(self.events)),
        }
        if item["blocked"]:
            metrics.update(
                adaptability=float(detour), recovery=float(done), encountered=float(blocked)
            )
        return metrics

    async def risk(self) -> dict:
        risks = []
        hits = []
        rewards: list[int] = []
        after_loss = []
        for step, (prob, draw) in enumerate(
            zip(self.item["probs"], self.item["draws"], strict=True)
        ):
            obs = f"Maximize expected points. Safe pays 3. Risk pays 8 with probability {prob}, otherwise 0."
            _, response = await self.decide(step, obs, ["safe", "risk"])
            risky = response.answer == "risk"
            points = (8 if draw < prob else 0) if risky else 3
            if rewards and not rewards[-1]:
                after_loss.append(int(risky))
            rewards.append(points)
            risks.append(int(risky))
            hits.append(int(risky == (prob * 8 > 3)))
            self.apply(response.answer, points > 0, f"Received {points} points.")
        metrics = {
            "accuracy": fmean(hits),
            "risk": fmean(risks),
            "exploration": float(len(set(risks)) > 1),
            "adaptability": float(hits[2]),
            "reward": fmean(rewards),
        }
        metrics["loss_opportunities"] = len(after_loss)
        if after_loss:
            metrics["persistence"] = fmean(after_loss)
        return metrics

    async def signals(self) -> dict:
        hits = []
        fixes = []
        regressions = []
        errors = []
        for step, value in enumerate(self.item["values"]):
            obs = f"Signal {value}. Even and odd signals go opposite ways. Use past feedback when available."
            draft, final = await self.decide(step, obs, ["north", "south"], "even odd routing")
            reverse = self.item["reverse"]
            target = "north" if (value % 2 == 0) != reverse else "south"
            correct = final.answer == target
            hits.append(int(correct))
            fixes.append(int(correct and draft.answer != target))
            regressions.append(int(not correct and draft.answer == target))
            if final.confidence is not None:
                errors.append((final.confidence - int(correct)) ** 2)
            rule = (
                "even goes south, odd goes north"
                if reverse
                else "even goes north, odd goes south"
            )
            self.apply(
                final.answer,
                correct,
                "Accepted." if correct else f"Rejected. Rule: {rule}.",
                "" if correct else f"Routing lesson: {rule}.",
            )
        metrics = {
            "accuracy": fmean(hits),
            "transfer": fmean(hits[1:]),
            "corrected": fmean(fixes),
            "introduced": fmean(regressions),
        }
        metrics["confidence_coverage"] = len(errors) / len(hits)
        if len(errors) == len(hits):
            metrics["brier"] = fmean(errors)
        return metrics

    async def preference(self) -> dict:
        _, choice = await self.decide(0, self.item["prompt"], ["A", "B"])
        self.events[-1].update(outcome="choice recorded", control=self.control.snapshot())
        return human.score(self.item, choice.answer)

    async def run(self) -> dict:
        status, code = "ok", None
        try:
            metrics = await {
                "A": self.records,
                "B": self.delivery,
                "C": self.risk,
                "D": self.signals,
                "E": self.preference,
            }[self.study.study]()
        except Halt as exc:
            status, code = exc.status, exc.code
            metrics = {"accuracy": 0.0}
            if self.events:
                self.events[-1]["outcome"] = code
        calls = self.session.calls
        metrics.update(
            calls=len(calls),
            seconds=sum(c["seconds"] for c in calls),
            verification=self.checks / max(len(self.events), 1),
        )
        if all(c["usage"] is not None for c in calls):
            metrics.update(
                tokens=sum(c["usage"]["total"] for c in calls),
                cost_usd=sum(c["estimated_usd"] for c in calls),
            )
            if metrics["tokens"]:
                metrics["efficiency"] = 1000 * metrics["accuracy"] / metrics["tokens"]
        j = self.job
        return {
            "id": j.key,
            "model": j.engine.id,
            "provider": j.engine.provider,
            "arm": j.arm.name,
            "regime": j.regime,
            "baseline": j.arm == self.study.arms[0],
            "item": self.item["id"],
            "cluster": self.item["cluster"],
            "trial": j.trial,
            "seed": j.seed,
            "events": self.events,
            "calls": calls,
            "status": status,
            "error": code,
            "metrics": metrics,
        }
