import csv
from collections import defaultdict
from decimal import Decimal
from importlib.resources import files

import pytest

from cognitionlab.human import items, score


def test_split_preserves_sign_reflected_problems() -> None:
    dev, held = items("dev", 0), items("heldout", 0)
    assert (len(dev), len(held)) == (8, 16)
    assert {i["cluster"] for i in dev}.isdisjoint({i["cluster"] for i in held})
    data = files("cognitionlab").joinpath("data", "pachur_d1.csv").read_text("ascii")
    by_distribution: dict[tuple, set[str]] = defaultdict(set)
    by_id = {i["id"]: i for i in dev + held}
    assert len(by_id) == 24
    for row in csv.DictReader(data.splitlines()):
        distribution = tuple(
            sorted(
                tuple(
                    sorted(
                        (abs(int(row[k + i])), Decimal(row["p_" + k + i])) for i in ("1", "2")
                    )
                )
                for k in ("a", "b")
            )
        )
        item = by_id[f"pachur-d1-{int(row['row']):02}"]
        by_distribution[distribution].add(item["cluster"])
        assert item["human_a"] == float(row["pct_a"]) / 100
    assert all(len(ids) == 1 for ids in by_distribution.values())
    assert len({i["cluster"] for i in dev + held}) == len(by_distribution) == 17


@pytest.mark.parametrize("split", ["dev", "heldout"])
def test_counterbalancing_remaps_ev_and_preference(split: str) -> None:
    for original, reverse in zip(items(split, 0), items(split, 1), strict=True):
        assert original["id"] == reverse["id"]
        assert original["flipped"] != reverse["flipped"]
        assert original["prompt"].splitlines()[1][3:] == reverse["prompt"].splitlines()[2][3:]
        assert "human" not in original["prompt"].lower()
        for answer, other in (("A", "B"), ("B", "A")):
            a, b = score(original, answer), score(reverse, other)
            assert a.pop("first_option") != b.pop("first_option")
            assert a == b


def test_ties_and_negative_ev() -> None:
    all_items = items("dev", 0) + items("heldout", 0)
    ties = [i for i in all_items if i["target"] == "AB"]
    assert len(ties) == 9
    for item in ties:
        for answer in ("A", "B"):
            result = score(item, answer)
            assert result["accuracy"] == 1 and result["ev_regret"] == 0
            assert "ev_accuracy_nontie" not in result
    row8 = next(i for i in all_items if i["id"] == "pachur-d1-08")
    result = score(row8, "B" if row8["flipped"] else "A")
    assert result["ev_regret"] == 45
    assert result["accuracy"] == 0
    assert result["choice_a"] == 1
    assert result["human_a"] == 0.725
    with pytest.raises(ValueError):
        score(row8, "")
    with pytest.raises(ValueError):
        items("other", 0)
