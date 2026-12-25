import json
import random
from copy import deepcopy

import pytest

from cognitionlab.longmem import items


def _records():
    fields = [
        ("single-session-user", "birch"),
        ("single-session-assistant", "octagon"),
        ("temporal-reasoning", 21),
        ("multi-session", "planet"),
        ("knowledge-update", "ocean"),
        ("single-session-preference", "secret rubric"),
        ("single-session-user", "secret explanation"),
    ]
    return [
        {
            "question_id": "hidden_0_abs" if i == 6 else f"hidden_{i}",
            "question_type": task,
            "question": f"Probe {i}?",
            "question_date": "2024/02/09 (Fri) 16:45",
            "answer": answer,
            "haystack_session_ids": ["answer_2", "hidden_1"],
            "answer_session_ids": ["answer_2"],
            "haystack_dates": ["2024/02/09 (Fri) 12:45", "2024/02/08 (Thu) 13:00"],
            "haystack_sessions": [
                [{"role": "user", "content": "latest", "has_answer": True}],
                [
                    {"role": "user", "content": "hello", "hidden": "answer_2"},
                    {"role": "assistant", "content": "hello back", "has_answer": False},
                ],
            ],
        }
        for i, (task, answer) in enumerate(fields)
    ]


def _options(row):
    return dict(line.split(". ", 1) for line in row["prompt"].splitlines()[2:])


def test_split_is_deterministic_opaque_and_has_no_hidden_annotations():
    records = _records()
    original = deepcopy(records)
    state = random.getstate()
    result = items(records, 3)
    assert records == original
    assert state == random.getstate()
    assert result == items(list(reversed(records)), 3)
    assert result != items(records, 4)
    assert len(result) == 6
    assert len({row["id"] for row in result}) == 6
    rows = {row["query"]: row for row in result}
    assert rows["Probe 0?"]["cluster"] == rows["Probe 6?"]["cluster"]
    assert {row["category"] for row in result} == {
        "recall",
        "abstention",
        "temporal",
        "update",
        "interference",
    }
    payload = json.dumps(result)
    for marker in ("hidden", "_abs", "answer_2", "has_answer", "secret", "preference"):
        assert marker not in payload
    for row in result:
        assert set(row) == {
            "id",
            "cluster",
            "prompt",
            "query",
            "options",
            "target",
            "category",
            "history",
        }
        assert row["history"] == [
            "[2024/02/08 (Thu) 13:00] user — hello",
            "[2024/02/08 (Thu) 13:00] assistant — hello back",
            "[2024/02/09 (Fri) 12:45] user — latest",
        ]
        assert row["prompt"].startswith(f"[2024/02/09 (Fri) 16:45] {row['query']}")
        options = _options(row)
        assert list(options) == row["options"] == list("ABCD")
        assert len({value.casefold() for value in options.values()}) == 4
        assert "Unknown from the history" in options.values()
        source = next(record for record in records if record["question"] == row["query"])
        expected = (
            "Unknown from the history"
            if row["category"] == "abstention"
            else str(source["answer"])
        )
        assert options[row["target"]] == expected


def test_same_date_stability_normalization_and_ignored_annotations():
    records = _records()[:3]
    records[0]["haystack_dates"] = ["2024-02-09T12:00:00"] * 2
    records[0]["question_date"] = "2024-02-09"
    records[0]["answer"] = "birch\n \t leaf"
    result = items(records, 7)
    first = next(item for item in result if item["query"] == "Probe 0?")
    assert first["history"][0].endswith("latest")
    assert _options(first)[first["target"]] == "birch leaf"
    records[0]["answer_session_ids"] = ["unrelated"]
    records[0]["haystack_sessions"][0][0]["has_answer"] = False
    assert result == items(records, 7)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("question_date", "2024/02/08"),
        ("question_date", "2024/02/09 (Fri) 03:00"),
        ("question_date", "2024/02/31"),
        ("question_date", "2024/02-09"),
        ("question_date", "2024/02/09 (Fri) 35:00"),
        ("question_id", " "),
        ("question_type", "unsupported"),
        ("question", "x" * 8193),
        ("answer", True),
        ("answer", float("nan")),
        ("answer", "UNKNOWN"),
        ("answer", ["yes"]),
        ("haystack_dates", ["2024/02/08"]),
        ("haystack_sessions", [[], []]),
        ("haystack_sessions", [[{"role": "system", "content": "x"}], []]),
    ],
)
def test_invalid_rows_fail_without_disclosing_private_text(field, value):
    records = _records()
    records[0][field] = value
    with pytest.raises(ValueError, match="row 1") as err:
        items(records, 1)
    assert "hidden" not in str(err.value)
    assert "Probe" not in str(err.value)


def test_rejects_unusable_pools_and_split_limits():
    records = _records()
    with pytest.raises(ValueError, match="distinct"):
        items(records[:2], 2)
    records[1]["answer"] = "BIRCH "
    with pytest.raises(ValueError, match="distinct"):
        items(records[:3], 2)
    with pytest.raises(ValueError, match="repeated"):
        items(records + [records[0]], 2)
    with pytest.raises(ValueError, match="500"):
        items(records * 72, 2)
    with pytest.raises(ValueError, match="500"):
        items([], 2)
    with pytest.raises(ValueError, match="row 1"):
        items(json.loads("[null]"), 2)
    with pytest.raises(ValueError, match="seed"):
        items(records, True)
