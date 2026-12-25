import json

import pytest

from cognitionlab.human import items, score
from cognitionlab.stats import summarize


def row(arm: str, item: int, trial: int = 0, accuracy: float = 0, **metrics: float) -> dict:
    return {
        "model": "example",
        "regime": "matched",
        "arm": arm,
        "baseline": arm == "base",
        "item": str(item),
        "trial": trial,
        "cluster": str(item),
        "metrics": {"accuracy": accuracy, **metrics},
        "status": "ok",
    }


def test_group_estimates_give_equal_weight_to_items() -> None:
    rows = [row("base", 1, trial, 1) for trial in range(5)]
    rows += [row("base", 2) | {"cluster": "1"}, row("base", 3)]
    report = summarize(rows, 42)
    group = report["groups"][0]
    assert (group["n_rows"], group["n_items"], group["n_clusters"]) == (7, 3, 2)
    estimate = group["metrics"]["accuracy"]
    assert estimate["mean"] == pytest.approx(1 / 3)
    # Cluster 1 contains both a success and a failure. No draw can exceed 0.5.
    assert estimate["ci95"] == [0.0, 0.5]


def test_sign_flips_and_adjustment_across_arms_and_metrics() -> None:
    rows: list[dict] = []
    for i in range(5):
        rows.extend(
            (
                row("base", i, calls=0),
                row("a", i, accuracy=1, calls=1),
                row("b", i, accuracy=1, calls=0),
            )
        )
    # Equal evidence in a second regime should not enlarge the first Holm family.
    rows += [r | {"regime": "unrestricted"} for r in rows]
    rows += [r | {"model": "other"} for r in rows]
    report = summarize(rows, 0)
    assert len(report["comparisons"]) == 16
    for result in report["comparisons"]:
        if result["arm"] == "b" and result["metric"] == "calls":
            assert result["p"] == result["p_holm"] == 1
        else:
            assert result["delta"] == 1
            assert result["p"] == 2 / 32
            assert result["p_holm"] == 4 * (2 / 32)


def test_pair_on_exact_trial_and_flip_whole_clusters() -> None:
    rows: list[dict] = []
    for i in range(6):
        for trial in (0, 1):
            rows.extend(
                row(a, i, trial, val) | {"cluster": str(i // 2)}
                for a, val in (("base", 1), ("other", 0))
            )
    rows.append(row("other", 0, 2, 1))
    report = summarize(rows, 23)
    (contrast,) = report["comparisons"]
    assert contrast["n_clusters"] == 3
    assert contrast["n_items"] == 6
    assert contrast["n_pairs"] == 12
    assert contrast["delta"] == -1
    assert contrast["ci95"] == [-1, -1]
    assert contrast["p"] == 2 / 8
    assert any("Trial sets differ" in msg for msg in report["warnings"])


def test_pooled_human_frequency_and_ev_on_real_item() -> None:
    rows: list[dict] = []
    for trial, original_choice in enumerate("AAAB"):
        stimulus = next(i for i in items("heldout", trial) if i["id"] == "pachur-d1-08")
        answer = original_choice
        if stimulus["flipped"]:
            answer = "A" if answer == "B" else "B"
        rows.append(row("base", 8, trial) | {"metrics": score(stimulus, answer)})
    metrics = summarize(rows, 23)["groups"][0]["metrics"]
    assert metrics["choice_a"]["mean"] == 0.75
    assert metrics["human_similarity"]["mean"] == pytest.approx(0.975)
    assert metrics["uniform_similarity"]["mean"] == pytest.approx(0.775)
    assert metrics["accuracy"]["mean"] == 0.25
    assert metrics["ev_regret"]["mean"] == 33.75


def test_paired_similarity_only_uses_jointly_valid_choices() -> None:
    rows = [
        row("base", 1, 0, 1, choice_a=1, human_a=0.75),
        row("base", 1, 1, 1, choice_a=0, human_a=0.75),
        row("other", 1, 0, 1, choice_a=0, human_a=0.75),
        row("other", 1, 1, 1, choice_a=1, human_a=0.75) | {"status": "invalid"},
        row("other", 2) | {"status": "budget", "metrics": {"calls": 2}},
        row("other", 3) | {"status": "error", "metrics": {}},
    ]
    report = summarize(rows, 3)
    other = report["groups"][1]
    assert other["status_counts"] == {"ok": 1, "invalid": 1, "budget": 1, "error": 1}
    assert other["metrics"]["accuracy"]["mean"] == pytest.approx(1 / 6)
    assert other["metrics"]["calls"]["mean"] == 2
    assert other["metrics"]["human_similarity"]["n_rows"] == 1
    contrasts = {c["metric"]: c for c in report["comparisons"]}
    assert set(contrasts) == {"accuracy", "choice_a", "human_similarity"}
    assert contrasts["accuracy"]["n_pairs"] == 2
    effect = contrasts["human_similarity"]
    assert effect["n_pairs"] == 1 and effect["delta"] == -0.5
    assert effect["ci95"] is effect["p"] is effect["p_holm"] is None
    assert any("no valid choices" in msg for msg in report["warnings"])


def test_seeded_monte_carlo_and_json_stable_under_reordering() -> None:
    rows = [row("base", i) for i in range(20)]
    rows.extend(row("other", i, accuracy=1) for i in range(20))
    result = summarize(rows, 122)
    assert result == summarize(list(reversed(rows)), 122)
    assert 1 / 4096 <= result["comparisons"][0]["p"] <= 1
    json.dumps(result, allow_nan=False)


def test_empty_missing_and_disjoint_inputs() -> None:
    assert summarize([], 42)["warnings"]
    missing = summarize([row("other", 0)], 42)
    assert not missing["comparisons"]
    assert any("No baseline" in w for w in missing["warnings"])
    assert not summarize([row("base", 0), row("other", 1)], 42)["comparisons"]


@pytest.mark.parametrize(
    "bad_row",
    [
        row("base", 1),
        row("base", 1, 1) | {"cluster": "changed"},
        row("base", 2) | {"status": "???"},
        row("base", 2) | {"metrics": {}},
        row("base", 2) | {"baseline": False},
        row("other", 1) | {"baseline": True},
        row("base", 1, 1, choice_a=0, human_a=0.9),
        row("base", 2, choice_a=0.2, human_a=0.4),
        row("base", 2, accuracy=float("nan")),
        row("base", 2, human_similarity=0.2),
    ],
)
def test_incoherent_inputs_rejected(bad_row: dict) -> None:
    with pytest.raises(ValueError):
        summarize([row("base", 1, choice_a=1, human_a=0.4), bad_row], 12)
