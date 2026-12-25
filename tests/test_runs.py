import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from cognitionlab.design import Study, templates
from cognitionlab.runs import Run
from cognitionlab.web import application


def test_real_pause_resume_and_replay(tmp_path):
    plan = templates()["E"]
    run = Run.create(tmp_path, plan, set())
    run.work(set(), blocks=1)
    assert run.status()["state"] == "paused" and run.status()["done"] == 16
    first = run.rows()
    run = Run(tmp_path, run.uid)
    run.work(set())
    assert run.status()["state"] == "complete" and run.status()["done"] == 32
    rows = json.loads((run.path / "rows.json").read_text())
    assert rows[:16] == first and rows == run.rows()
    assert len(list((run.path / "logs").glob("*.eval"))) == 2
    run.work(set())
    assert run.rows() == rows
    assert json.loads((run.path / "summary.json").read_text())["comparisons"]
    assert Study.model_validate_json((run.path / "config.json").read_text()) == plan
    with run.connection() as db:
        db.execute("UPDATE results SET payload='{}' WHERE id='j000002'")
    with pytest.raises(ValueError, match="corrupted checkpoint"):
        run.work(set())


def test_worker_lock_and_interrupt(tmp_path):
    run = Run.create(tmp_path, templates()["A"], set())
    with run.lock(), ThreadPoolExecutor(1) as pool, pytest.raises(BlockingIOError):
        pool.submit(run.work, set()).result()
    run._state("running")
    assert run.status()["error"] == "worker_interrupted"
    run.stop()
    run.work(set())
    assert run.status()["done"] == 0 and run.status()["state"] == "paused"
    with run.connection() as db:
        db.execute("UPDATE state SET inflight='unknown'")
    with pytest.raises(ValueError, match="interrupted"):
        run.work(set())
    with run.connection() as db:
        db.execute("UPDATE plan SET checksum='broken'")
    with pytest.raises(ValueError, match="corrupted plan"):
        run.plan()


def test_live_spend_rejected_before_launch(tmp_path, monkeypatch):
    engine = {"id": "openai/none", "input_usd_m": 1, "output_usd_m": 2}
    config = templates()["E"].model_dump(mode="json") | {"models": [engine]}
    plan = Study.model_validate(config)
    with pytest.raises(PermissionError):
        Run.create(tmp_path, plan, set())
    with pytest.raises(ValueError, match="reservation"):
        Run.create(tmp_path, plan, {"openai/none"})
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="missing OPENAI_API_KEY"):
        Run.create(
            tmp_path, Study.model_validate(config | {"max_usd": 10}), {"openai/none"}
        ).work({"openai/none"})


def test_http_local_guards_and_exports(tmp_path):
    client = TestClient(application(tmp_path, set()), base_url="http://127.0.0.1")
    config = client.get("/api/templates").json()["templates"]["E"]
    assert client.post("/api/runs", json=config).status_code == 403
    client.headers.update({"X-Lab": "1"})
    assert (
        client.post(
            "/api/runs", json=config, headers={"Origin": "http://foreign.test"}
        ).status_code
        == 403
    )
    assert client.get("/api/templates", headers={"Host": "foreign.test"}).status_code == 400
    assert client.post("/api/estimate", json=config).json()["total"] == 32
    assert (
        client.post("/api/runs", json=config | {"models": [{"id": "ollama/local"}]}).status_code
        == 403
    )
    assert client.post("/api/runs", json=config | {"max_usd": -1}).status_code == 422
    assert client.get("/api/runs/bad/config").status_code == 404
    run = Run.create(tmp_path, templates()["E"], set())
    assert client.get("/api/runs").json() == [run.status()]
    assert client.get(f"/api/runs/{run.uid}/config").json() == config
    assert client.get(f"/api/runs/{run.uid}/rows").json() == []
    assert client.get(f"/api/runs/{run.uid}/summary").status_code == 409
    assert client.get(f"/api/runs/{run.uid}/worker.lock").status_code == 404


def test_unknown_usage_retains_reservation_and_invalid_config_redacted(tmp_path):
    from cognitionlab.runs import reserved_cost

    plan = Study.model_validate(
        templates()["A"].model_dump(mode="json")
        | {"models": [{"id": "deepseek/test", "input_usd_m": 3, "output_usd_m": 4}]}
    )
    unseen = {"model": "deepseek/test", "regime": "matched", "metrics": {}}
    assert reserved_cost(plan, unseen) == plan.limits.estimate(plan.models[0]) > 0
    client = TestClient(application(tmp_path, set()), base_url="http://localhost")
    result = client.post(
        "/api/estimate", headers={"X-Lab": "1"}, json={"api_key": "hidden-canary"}
    )
    assert result.status_code == 422 and "hidden-canary" not in result.text
