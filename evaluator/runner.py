"""Score saved trajectories, or call write_result at the end of a live run."""

import argparse
from collections import Counter
import json
from pathlib import Path
import time

from evaluator.tasks import artifacts, task_01

TASKS = {"task_01": task_01, **{f"task_{n:02}": artifacts for n in range(2, 45)}}


def write_result(folder, metadata, config):
    path = folder / "steps.jsonl"
    steps = []
    artifact_error = None
    try:
        if path.exists():
            steps = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        elif metadata["status"] in {"agent_stopped", "step_limit"}:
            raise ValueError("Completed run has no steps.jsonl")
    except (OSError, ValueError) as exc:
        artifact_error = str(exc)

    answers, sequence, blocked = [], [], []
    action_counts = Counter()
    parse_fail_steps = []
    execution_fail_steps = []
    for step in steps:
        action = step.get("action_output_json") or {}
        kind = action.get("action_type")
        if kind:
            action_counts[kind] += 1
        if kind == "answer":
            answers.append({"step": step["step"], "text": action.get("text")})
        if step.get("action_parse_fail"):
            parse_fail_steps.append(step["step"])
        if step.get("action_execution_fail"):
            execution_fail_steps.append(step["step"])
        for key in ("foreground_before", "foreground_after"):
            activity = step.get(key)
            if activity and "/" in activity:
                package = activity.split("/", 1)[0]
                if not sequence or sequence[-1] != package:
                    sequence.append(package)
        blocked.extend({**event, "step": step["step"]} for event in step.get("blocked_launches", []))

    answer = answers[-1]["text"] if answers else None
    started = time.monotonic()
    if artifact_error or metadata["status"] not in {"agent_stopped", "step_limit"}:
        evaluation = {"status": "error", "reason": artifact_error or metadata.get("error", metadata["status"])}
    else:
        try:
            if metadata.get("evidence_error"):
                raise ValueError(metadata["evidence_error"])
            evaluation = TASKS[config["task_id"]].evaluate(
                {"answer": answer, "root": folder / "evidence"}, config["success"]
            )
        except Exception as exc:
            evaluation = {"status": "error", "reason": str(exc)}
    result = {
        "task_id": config["task_id"], "run_id": folder.name,
        "model": metadata.get("model"), "goal": metadata.get("goal"),
        "run_status": metadata["status"], "status": evaluation["status"],
        "success": {"pass": True, "fail": False}.get(evaluation["status"]),
        "steps": len(steps), "max_steps": metadata.get("max_steps"),
        "elapsed_seconds": metadata.get("elapsed_seconds"),
        "prepare_seconds": metadata.get("prepare_seconds"),
        "agent_seconds": metadata.get("agent_seconds"),
        "evaluation_seconds": time.monotonic() - started,
        "action_counts": dict(action_counts), "action_parse_fail_steps": parse_fail_steps,
        "action_parse_fail_count": len(parse_fail_steps),
        "action_execution_fail_steps": execution_fail_steps,
        "action_execution_fail_count": len(execution_fail_steps),
        "answer_parse_fail": evaluation.get("parse_fail"),
        "answers": answers, "observed_package_sequence": sequence,
        "foreground_observation_missing_count": sum(
            not step.get(key) for step in steps for key in ("foreground_before", "foreground_after")
        ),
        "blocked_launches": blocked, "blocked_launch_count": len(blocked),
        "mask": config.get("mask"), "mask_case": config.get("mask_case"), "baseline": metadata.get("baseline"),
        "network_status": metadata.get("network_status"),
        "workspace_sha256": metadata.get("workspace_sha256"),
        "app_list_mode": config.get("app_list"),
        "evidence": "evidence/manifest.json" if (folder / "evidence/manifest.json").exists() else None,
        "evaluation": evaluation, "trajectory": "steps.jsonl" if path.exists() else None,
    }
    output = folder / "result.json"
    temporary = output.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trajectory", type=Path)
    parser.add_argument("task_config", type=Path, nargs="?")
    args = parser.parse_args()
    metadata = json.loads((args.trajectory / "metadata.json").read_text(encoding="utf-8"))
    config = metadata.get("task_environment") or {}
    if args.task_config:
        supplied = json.loads(args.task_config.read_text(encoding="utf-8"))
        if config.get("task_id", supplied["task_id"]) != supplied["task_id"]:
            parser.error("Task config does not match the archived run")
        config = {**supplied, **config}
    if "task_id" not in config or "success" not in config:
        parser.error("No archived scoring configuration. Provide the original task config.")
    TASKS[config["task_id"]].validate(config["success"])
    print(write_result(args.trajectory, metadata, config))
