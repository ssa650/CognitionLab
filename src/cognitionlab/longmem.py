"""Local multiple-choice diagnostic adapted from the LongMemEval release schema."""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Any

_UNKNOWN = "Unknown from the history"
_LABELS = "ABCD"
_CATEGORIES = {
    "single-session-user": "recall",
    "single-session-assistant": "recall",
    "temporal-reasoning": "temporal",
    "knowledge-update": "update",
    "multi-session": "interference",
}
_DATE = re.compile(
    r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?: \((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\))?"
    r"(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?"
)


def _text(value: Any, field: str, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"invalid or oversized {field}")
    clean = " ".join(value.split())
    if not clean or re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", clean):
        raise ValueError(f"invalid {field} text")
    return clean


def _date(value: Any) -> tuple[datetime, str]:
    raw = _text(value, "date", 40)
    match = _DATE.fullmatch(raw)
    if not match or ("-" in raw and "/" in raw):
        raise ValueError("invalid date format")
    year, month, day, hour, minute, second = map(int, match.groups("0"))
    try:
        stamp = datetime(year, month, day, hour, minute, second)
    except ValueError:
        raise ValueError("invalid calendar date") from None
    return stamp, raw


def _history(record: dict, question_date: datetime, date_only: bool) -> list[str]:
    sessions = record.get("haystack_sessions")
    dates = record.get("haystack_dates")
    if (
        not isinstance(sessions, list)
        or not isinstance(dates, list)
        or not 1 <= len(sessions) <= 512
        or len(sessions) != len(dates)
    ):
        raise ValueError("expected 1 to 512 sessions with matching dates")
    ordered = []
    size = count = 0
    for date, turns in zip(dates, sessions, strict=True):
        stamp, when = _date(date)
        if stamp > question_date and not (date_only and stamp.date() == question_date.date()):
            raise ValueError("history occurs after the question")
        if not isinstance(turns, list) or not turns:
            raise ValueError("invalid session")
        count += len(turns)
        if count > 20_000:
            raise ValueError("too many turns per question")
        for turn in turns:
            if not isinstance(turn, dict) or turn.get("role") not in ("user", "assistant"):
                raise ValueError("invalid turn role")
            # Whitelist visible fields. Never serialize a whole session or turn.
            content = _text(turn.get("content"), "turn", 256_000)
            line = f"[{when}] {turn['role']} — {content}"
            size += len(line)
            if size > 8_000_000:
                raise ValueError("oversized history")
            ordered.append((stamp, line))
    ordered.sort(key=lambda pair: pair[0])
    return [line for _, line in ordered]


def _opaque(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()[:24]


@dataclass(frozen=True)
class _Item:
    uid: str
    cluster: str
    category: str
    question: str
    date: str
    history: list[str]
    answer: str


def _parse(record: dict) -> _Item | None:
    if not isinstance(record, dict):
        raise TypeError("expected a question object")
    key = _text(record.get("question_id"), "question ID", 512)
    task = _text(record.get("question_type"), "question type", 64)
    abstain = key.endswith("_abs")
    if task == "single-session-preference":
        if not abstain:
            return None  # The reference is a grading rubric, not an answer choice.
    elif task not in _CATEGORIES:
        raise ValueError("unsupported question type")
    if abstain:
        answer = _UNKNOWN  # Never display the evaluator's explanation.
    else:
        value = record.get("answer")
        if type(value) is int or (isinstance(value, float) and math.isfinite(value)):
            value = str(value)
        answer = _text(value, "answer", 4096)
        if answer.casefold() in (_UNKNOWN.casefold(), "unknown"):
            raise ValueError("ambiguous unknown answer")
    question = _text(record.get("question"), "question", 8192)
    stamp, date = _date(record.get("question_date"))
    return _Item(
        _opaque("item/" + key),
        _opaque("cluster/" + key.removesuffix("_abs")),
        "abstention" if abstain else _CATEGORIES[task],
        question,
        date,
        _history(record, stamp, ":" not in date),
        answer,
    )


def items(records: list[dict], seed: int) -> list[dict]:
    """Adapt one authorized split in memory. No downloads, judge or official score."""
    if not isinstance(records, list) or not 1 <= len(records) <= 500:
        raise ValueError("expected a JSON list of 1 to 500 questions")
    if type(seed) is not int:
        raise ValueError("expected an integer seed")
    parsed: dict[str, _Item] = {}
    total = 0
    for index, record in enumerate(records):
        try:
            item = _parse(record)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"row {index + 1}, {exc}") from None
        if item is None:
            continue
        if item.uid in parsed:
            raise ValueError(f"row {index + 1}, repeated question ID")
        total += sum(map(len, item.history))
        if total > 512_000_000:
            raise ValueError("oversized split")
        parsed[item.uid] = item

    pool = {}
    for uid in sorted(parsed):
        answer = parsed[uid].answer
        if answer != _UNKNOWN:
            pool[answer.casefold()] = answer
    if len(pool) < 3:
        raise ValueError("need at least three distinct non-rubric, answerable references")

    result = []
    for uid in sorted(parsed):
        item = parsed[uid]
        rng = random.Random(f"{seed}/{uid}")
        choices = [_UNKNOWN]
        if item.answer != _UNKNOWN:
            choices.append(item.answer)
        candidates = [v for k, v in pool.items() if k != item.answer.casefold()]
        rng.shuffle(candidates)
        choices.extend(candidates[: len(_LABELS) - len(choices)])
        rng.shuffle(choices)
        lines = [f"[{item.date}] {item.question}", "Choose one label."]
        lines.extend(f"{label}. {text}" for label, text in zip(_LABELS, choices, strict=True))
        result.append(
            {
                "id": uid,
                "cluster": item.cluster,
                "history": item.history,
                "prompt": "\n".join(lines),
                "query": item.question,
                "options": list(_LABELS),
                "target": _LABELS[choices.index(item.answer)],
                "category": item.category,
            }
        )
    return result
