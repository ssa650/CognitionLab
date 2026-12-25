"""Pachur et al. (2013), Table D1. See data/NOTICE.md for attribution."""

import csv
from decimal import Decimal
from importlib.resources import files

_DEV = {1, 5, 6, 10, 13, 14, 17, 20}
# Rows with exactly sign-reflected distributions share their positive row's ID.
_MIRROR = {5: 1, 7: 3, 9: 4, 17: 14, 18: 16, 23: 22, 24: 21}


def _gamble(row: dict[str, str], key: str) -> tuple[str, Decimal]:
    outcomes = [(row[f"{key}{i}"], row[f"p_{key}{i}"]) for i in (1, 2)]
    text = " or ".join(f"{x} euros with probability {p}" for x, p in outcomes)
    ev = sum((Decimal(x) * Decimal(p) for x, p in outcomes), Decimal(0))
    return text, ev


def items(split: str, trial: int) -> list[dict]:
    """Return the public prompt and private scoring fields. Only send prompt to a model."""
    if split not in ("dev", "heldout") or trial < 0:
        raise ValueError("Expected a dev or heldout split and a zero-based trial")
    table = files("cognitionlab").joinpath("data", "pachur_d1.csv").read_text("ascii")
    result: list[dict] = []
    for row in csv.DictReader(table.splitlines()):
        number = int(row["row"])
        if (number in _DEV) != (split == "dev"):
            continue
        flipped = bool((len(result) + trial) % 2)
        (a, ev_a), (b, ev_b) = (_gamble(row, key) for key in ("ba" if flipped else "ab"))
        result.append(
            {
                "id": f"pachur-d1-{number:02}",
                "cluster": f"pachur-d1-{_MIRROR.get(number, number):02}",
                "prompt": (
                    "Which gamble would you prefer? Negative amounts are losses.\n"
                    f"A. {a}\nB. {b}\nChoose A or B."
                ),
                "target": "AB" if ev_a == ev_b else ("A" if ev_a > ev_b else "B"),
                "ev_gap": float(abs(ev_a - ev_b)),
                "human_a": float(row["pct_a"]) / 100,
                "flipped": flipped,
            }
        )
    return result


def score(item: dict, answer: str) -> dict[str, float]:
    """Score a validated displayed choice. Human similarity requires pooled trials."""
    if answer not in ("A", "B"):
        raise ValueError("Expected a single A or B")
    best = float(answer in item["target"])
    result = {
        "accuracy": best,
        "ev_regret": item["ev_gap"] * (1 - best),
        "choice_a": float((answer == "A") != item["flipped"]),
        "first_option": float(answer == "A"),
        "human_a": item["human_a"],
    }
    if item["target"] != "AB":
        result["ev_accuracy_nontie"] = best
    return result
