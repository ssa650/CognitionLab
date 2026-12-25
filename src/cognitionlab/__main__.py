"""Local CLI. Model access is opt-in on each invocation."""

import argparse
import json
from pathlib import Path

from .design import Study, estimate, schedule, templates
from .longmem import items
from .runs import Run, encode


def main() -> None:
    parser = argparse.ArgumentParser(prog="cognitionlab")
    parser.add_argument(
        "action", choices=["template", "estimate", "run", "resume", "stop", "status", "serve"]
    )
    parser.add_argument("target", nargs="?", help="Study A-E, config JSON path or run ID")
    parser.add_argument("--root", type=Path, default=Path("runs"))
    parser.add_argument(
        "--longmem", type=Path, help="authorized local LongMemEval JSON for study A"
    )
    parser.add_argument(
        "--allow-model", action="append", default=[], help="explicit exact live ID"
    )
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    allowed = set(args.allow_model)
    if args.action == "serve":
        import uvicorn

        from .web import application

        uvicorn.run(
            application(args.root, allowed),
            host="127.0.0.1",
            port=args.port,
            proxy_headers=False,
        )
        return
    if not args.target:
        parser.error("specify a study, config or run ID")
    if args.action in ("template", "estimate", "run"):
        study = templates().get(args.target)
        if not study:
            study = Study.model_validate_json(Path(args.target).read_text())
        if args.action == "template":
            print(study.model_dump_json(indent=2))
            return
        external = None
        if args.longmem:
            if args.longmem.stat().st_size > 256 * 1024**2:
                parser.error("split file exceeds 256 MiB")
            external = items(json.loads(args.longmem.read_text()), study.seed)
        if args.action == "estimate":
            print(encode(estimate(study, schedule(study, external))))
            return
        run = Run.create(args.root, study, allowed, external)
        print(f"Run {run.uid}", flush=True)
    else:
        run = Run(args.root, args.target)
    if args.action in ("run", "resume"):
        run.work(allowed)
    elif args.action == "stop":
        run.stop()
    print(encode(run.status()))


if __name__ == "__main__":
    main()
