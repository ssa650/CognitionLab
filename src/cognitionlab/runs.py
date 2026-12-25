"""Private run directories, transactional checkpoints and bounded resume."""

import fcntl
import hashlib
import json
import os
import platform
import re
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from inspect_ai.model import Model

from .design import Job, Study, estimate, schedule
from .episodes import Episode, fixture
from .runtime import OFFLINE, connect, evaluate
from .stats import summarize


def encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def fingerprint() -> dict:
    package = Path(__file__).parent
    files = sorted(package.glob("*.py")) + sorted(package.glob("data/*.csv"))
    providers: dict[str, str | None] = {}
    for name in ("openai", "anthropic", "google-genai"):
        try:
            providers[name] = version(name)
        except PackageNotFoundError:
            providers[name] = None
    return {
        "sdks": providers,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "versions": {
            p: version(p) for p in ("cognitionlab", "inspect-ai", "numpy", "pydantic")
        },
        "sources": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
    }


def authorize(study: Study, jobs: list[Job], allowed: set[str]) -> None:
    for engine in study.models:
        if engine.id != OFFLINE and engine.id not in allowed:
            raise PermissionError("model not explicitly authorized")
    if estimate(study, jobs)["usd"] > study.max_usd:
        raise ValueError("estimated reservation exceeds max_usd")


def reserved_cost(study: Study, row: dict) -> float:
    if "cost_usd" in row["metrics"]:
        return float(row["metrics"]["cost_usd"])
    model = next(m for m in study.models if m.id == row["model"])
    return study.ceiling(row["regime"]).estimate(model)


def atomic(path: Path, value: Any) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf8") as f:
        f.write(encode(value) + "\n")
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


class Run:
    def __init__(self, root: Path, uid: str):
        if not re.fullmatch("[0-9a-f]{32}", uid):
            raise ValueError("invalid run ID")
        self.path = root / uid
        self.uid = uid
        self.db = self.path / "checkpoints.sqlite"
        if self.path.is_symlink() or self.db.is_symlink():
            raise ValueError("unsafe run path")

    @classmethod
    def create(
        cls, root: Path, study: Study, allowed: set[str], external: list[dict] | None = None
    ) -> "Run":
        if external is not None and study.study != "A":
            raise ValueError("LongMemEval requires A")
        jobs = schedule(study, external)
        authorize(study, jobs, allowed)
        run = cls(root, uuid.uuid4().hex)
        run.path.mkdir(parents=True, mode=0o700)
        envelope = {
            "study": study.model_dump(mode="json"),
            "external": external,
            "environment": fingerprint(),
        }
        payload = encode(envelope)
        with closing(sqlite3.connect(run.db)) as db, db:
            db.executescript("""
              CREATE TABLE plan(payload TEXT NOT NULL, checksum TEXT NOT NULL);
              CREATE TABLE results(id TEXT PRIMARY KEY, payload TEXT NOT NULL, checksum TEXT NOT NULL);
              CREATE TABLE state(study TEXT,total INTEGER,phase TEXT,error TEXT,inflight TEXT);
            """)
            db.execute("INSERT INTO plan VALUES(?,?)", (payload, digest(payload)))
            db.execute(
                "INSERT INTO state VALUES(?,?,'paused',NULL,NULL)", (study.study, len(jobs))
            )
        atomic(run.path / "config.json", envelope["study"])
        atomic(
            run.path / "manifest.json",
            {
                "id": run.uid,
                "environment": envelope["environment"],
                "plan_sha256": digest(payload),
                "estimate": estimate(study, jobs),
                "stimuli_sha256": digest(
                    encode(
                        [
                            j.item
                            for j in jobs
                            if j.engine == study.models[0]
                            and j.arm == study.arms[0]
                            and j.regime == study.regimes[0]
                        ]
                    )
                )
                if external is None
                else digest(encode(external)),
                "benchmark": "built-in" if external is None else "LongMemEval adaptation",
            },
        )
        return run

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        if not self.db.is_file():
            raise FileNotFoundError("unknown run")
        with closing(sqlite3.connect(self.db, timeout=10)) as db, db:
            yield db

    def plan(self) -> tuple[Study, list[dict] | None, dict]:
        with self.connection() as db:
            payload, check = db.execute("SELECT payload,checksum FROM plan").fetchone()
        if digest(payload) != check:
            raise ValueError("corrupted plan")
        obj = json.loads(payload)
        return Study.model_validate(obj["study"]), obj["external"], obj["environment"]

    def rows(self) -> list[dict]:
        result = []
        with self.connection() as db:
            for key, payload, check in db.execute(
                "SELECT id,payload,checksum FROM results ORDER BY id"
            ):
                if digest(payload) != check or json.loads(payload)["id"] != key:
                    raise ValueError("corrupted checkpoint")
                result.append(json.loads(payload))
        return result

    @contextmanager
    def lock(self) -> Iterator[None]:
        with (self.path / "worker.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def status(self) -> dict:
        with self.connection() as db:
            study, total, state, error, done = db.execute(
                "SELECT study,total,phase,error,(SELECT COUNT(*) FROM results) FROM state"
            ).fetchone()
        if state == "running":
            try:
                with self.lock():
                    state, error = "paused", "worker_interrupted"
            except BlockingIOError:
                pass
        return {
            "id": self.uid,
            "study": study,
            "total": total,
            "state": state,
            "done": done,
            "error": error,
        }

    def stop(self) -> None:
        (self.path / "stop").touch()

    def _state(self, state: str, error: str | None = None) -> None:
        with self.connection() as db:
            db.execute("UPDATE state SET phase=?,error=?", (state, error))

    def work(self, allowed: set[str], *, blocks: int | None = None) -> None:
        with self.lock():
            study, external, environment = self.plan()
            if environment != fingerprint():
                raise ValueError("runtime changed; start a new replication")
            jobs = schedule(study, external)
            authorize(study, jobs, allowed)
            known = {r["id"] for r in self.rows()}
            pending = {j.key: j for j in jobs if j.key not in known}
            with self.connection() as db:
                if db.execute("SELECT inflight FROM state").fetchone()[0]:
                    raise ValueError("live request interrupted; automatic replay refused")
            if self.status()["state"] == "complete":
                return
            self._state("running")
            try:
                self._execute(study, pending, allowed, blocks)
            except (Exception, KeyboardInterrupt) as exc:
                self._state("failed", type(exc).__name__)
                raise

    def _execute(
        self, study: Study, pending: dict[str, Job], allowed: set[str], blocks: int | None
    ) -> None:
        class Paused(Exception):
            pass

        actual = sum(reserved_cost(study, row) for row in self.rows())

        async def execute(key: str, model: Model) -> dict:
            nonlocal actual
            job = pending[key]
            if job.engine.id != OFFLINE:
                if (self.path / "stop").exists():
                    (self.path / "stop").unlink()
                    raise Paused
                if actual + study.ceiling(job.regime).estimate(job.engine) > study.max_usd:
                    raise ValueError("spending estimate exhausted")
                with self.connection() as db:
                    db.execute("UPDATE state SET inflight=?", (key,))
            row = await Episode(study, job, model).run()
            payload = encode(row)
            with self.connection() as db:
                db.execute("INSERT INTO results VALUES(?,?,?)", (key, payload, digest(payload)))
                db.execute("UPDATE state SET inflight=NULL")
            actual += reserved_cost(study, row)
            if job.engine.id != OFFLINE and row["status"] == "error":
                raise RuntimeError("provider failure, inspect checkpoint before resuming")
            return row

        for engine in study.models:
            keys = [k for k, j in pending.items() if engine == j.engine]
            if not keys:
                continue
            model = connect(engine, fixture, allow_live=engine.id in allowed)
            offline = engine.id == OFFLINE
            size = 16 if offline else len(keys)
            for offset in range(0, len(keys), size):
                if (self.path / "stop").exists() or blocks == 0:
                    (self.path / "stop").unlink(missing_ok=True)
                    self._state("paused")
                    return
                try:
                    evaluate(
                        keys[offset : offset + size],
                        model,
                        execute,
                        self.path / "logs",
                        offline=offline,
                    )
                except Paused:
                    self._state("paused")
                    return
                if blocks is not None:
                    blocks -= 1
        rows = self.rows()
        if len(rows) != self.status()["total"]:
            raise ValueError("incomplete schedule")
        report = summarize(rows, study.seed)
        if any(m.id == OFFLINE for m in study.models):
            report["warnings"].append(
                "The mock model is a deterministic software fixture. No empirical inference."
            )
        atomic(self.path / "rows.json", rows)
        atomic(self.path / "summary.json", report)
        self._state("complete")
