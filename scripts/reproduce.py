"""Replicate the offline memory comparison from its exported configuration."""

import argparse
import json
from pathlib import Path

from cognitionlab.design import Study, templates
from cognitionlab.runs import Run


def observable(run: Run) -> list[dict]:
    rows = run.rows()
    for row in rows:
        row["metrics"].pop("seconds")
        for call in row["calls"]:
            call.pop("seconds")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("runs"))
    options = parser.parse_args()
    original = Run.create(options.root, templates()["A"], set())
    original.work(set())
    plan = Study.model_validate_json((original.path / "config.json").read_text())
    replay = Run.create(options.root, plan, set())
    replay.work(set())
    rows = observable(original)
    if (
        len(rows) != 84
        or any(row["status"] != "ok" for row in rows)
        or rows != observable(replay)
    ):
        raise RuntimeError(f"Replication mismatch. Inspect {original.uid} and {replay.uid}")
    print(f"Matched {len(rows)} rows, excluding latency. {original.uid}  {replay.uid}")
    report = json.loads((original.path / "summary.json").read_text())
    for group in report["groups"]:
        print(group["arm"], group["metrics"]["accuracy"]["mean"])


if __name__ == "__main__":
    main()
