"""Run the selected tasks and their named mask cases sequentially."""

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

from task_environment.config import load, load_run

ANDROID_WORLD = Path(__file__).resolve().parent
ROOT = ANDROID_WORLD.parent


def plan(run_path, tasks_dir):
    jobs = []
    for task_id in load_run(run_path)["tasks"]:
        path = tasks_dir / task_id / "config.json"
        raw = json.loads(path.read_text())
        if raw["task_id"] != task_id:
            raise ValueError(f"Task ID mismatch in {path}")
        cases = raw.get("mask_cases", {None: None})
        if not isinstance(cases, dict) or not cases:
            raise ValueError(f"Expected named mask cases in {path}")
        for name in cases:
            jobs.append((path, load(path, run_path, name)))
    return jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-config", type=Path, required=True)
    parser.add_argument("--tasks-dir", type=Path, default=ROOT / "tasks")
    parser.add_argument("--output", type=Path, default=ANDROID_WORLD / "batch-runs")
    parser.add_argument("--max-steps", type=int, default=50)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.max_steps < 1:
        parser.error("--max-steps must be positive")
    run_path = args.run_config.resolve()
    try:
        jobs = plan(run_path, args.tasks_dir.resolve())
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    for _, cfg in jobs:
        print(json.dumps({key: cfg[key] for key in ("task_id", "mask_case", "mask")}, ensure_ascii=False), flush=True)
    if args.dry_run:
        return
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error("Set OPENAI_API_KEY in the environment")

    output = args.output.resolve() / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    output.mkdir(parents=True)
    summary = output / "summary.json"
    results = []
    for task_path, cfg in jobs:
        case = cfg["mask_case"]
        target = output / cfg["task_id"] / (case or "default")
        command = [
            sys.executable, str(ANDROID_WORLD / "free_run.py"),
            "--task-config", str(task_path), "--run-config", str(run_path),
            "--max-steps", str(args.max_steps), "--output", str(target),
        ]
        if case is not None:
            command.extend(("--mask-case", case))
        process = subprocess.run(command, cwd=ANDROID_WORLD, check=False)
        result = next(target.glob("*/result.json"), None)
        status = json.loads(result.read_text())["status"] if result else "error"
        results.append({
            "task_id": cfg["task_id"], "mask_case": case, "mask": cfg["mask"],
            "status": status, "exit_code": process.returncode,
            "result": str(result.relative_to(output)) if result else None,
        })
        tmp = summary.with_suffix(".tmp")
        tmp.write_text(json.dumps({"counts": Counter(row["status"] for row in results),
                                   "runs": results}, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(summary)
    print(f"Batch summary: {summary}", flush=True)
    if any(row["status"] == "error" or row["exit_code"] for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
