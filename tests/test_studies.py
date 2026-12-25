import json

import pytest
from pydantic import ValidationError

from cognitionlab.design import Study, estimate, schedule, stimuli, templates
from cognitionlab.episodes import Episode, fixture
from cognitionlab.runtime import connect
from cognitionlab.stats import summarize


def test_schedule_validation_and_pairing():
    base = templates()["A"].model_dump(mode="json")
    for patch in (
        {"seed": -1},
        {"trials": 0},
        {"phase": "confirmatory"},
        {"arms": base["arms"] * 2},
        {"models": base["models"] * 2},
        {"split": "test"},
        {"regimes": []},
        {"limits": {"calls": 0}},
    ):
        with pytest.raises(ValidationError):
            Study.model_validate(base | patch)
    plan = Study.model_validate(base | {"trials": 2, "regimes": ["matched", "unrestricted"]})
    jobs = schedule(plan)
    assert jobs == schedule(plan)
    assert len({job.key for job in jobs}) == len(jobs) == 336
    assert len({job.seed for job in jobs}) == 24
    assert estimate(plan, jobs) == {"calls": 168 * (6 + 10), "usd": 0, "total": 336}
    for study in templates().values():
        other = study.model_copy(update={"split": "heldout"})
        assert not {i["cluster"] for i in stimuli(study, 0)} & {
            i["cluster"] for i in stimuli(other, 0)
        }


@pytest.mark.asyncio
@pytest.mark.parametrize("letter", "ABCDE")
async def test_protocol(letter):
    plan = templates()[letter]
    model = connect(plan.models[0], fixture)
    rows = [await Episode(plan, job, model).run() for job in schedule(plan)]
    assert all(r["status"] == "ok" for r in rows), [
        r["error"] for r in rows if r["status"] != "ok"
    ]
    assert all(
        0 < len(r["calls"]) <= plan.limits.calls and r["metrics"]["cost_usd"] == 0 for r in rows
    )
    report = summarize(rows, plan.seed)
    assert report["comparisons"]
    json.dumps([report, rows], allow_nan=False)
    if letter == "A":
        assert all(
            r["calls"][0]["response"]["answer"] == "unknown" for r in rows if r["baseline"]
        )
        assert all(r["metrics"]["accuracy"] == 1 for r in rows if r["arm"] == "Full history")
    if letter == "B":
        assert any(e["action"] == "detour" for r in rows for e in r["events"])
        assert any("recovery" in r["metrics"] for r in rows)
    if letter == "C":
        assert any(e["control"]["affect"] for r in rows for e in r["events"])
    if letter == "D":
        assert all(r["metrics"]["transfer"] == 1 for r in rows if r["arm"] == "Lessons")
        assert any(r["metrics"]["transfer"] == 0 for r in rows if r["baseline"])
    if letter == "E":
        assert all("human_similarity" in g["metrics"] for g in report["groups"])
        assert all("human_a" not in c["prompt"] for r in rows for c in r["calls"])


@pytest.mark.asyncio
async def test_budget_failure_is_visible():
    plan = templates()["D"]
    plan = plan.model_copy(update={"limits": plan.limits.model_copy(update={"calls": 1})})
    job = next(j for j in schedule(plan) if j.arm.name == "Review")
    row = await Episode(plan, job, connect(plan.models[0], fixture)).run()
    assert row["status"] == "budget" and row["metrics"]["accuracy"] == 0
    assert len(row["calls"]) == 1 and row["events"][0]["action"] == ""
    assert row["metrics"]["verification"] == 0
