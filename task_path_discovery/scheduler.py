"""Weighted sampling and settlement for discovery batches."""

import json
from random import Random

PENALTY = 50
RECOVERY = 5
# Older state files call these task-seeded modes.  They are not the same thing
# as opportunities that produce new tasks; see OUTPUT_MODES below.
TASK_SEED_MODES = ("object-transfer", "capability-transfer", "scenario-intent", "task-to-path")
CAPABILITY_MODES = ("capability-to-task", "capability-to-path")
TASK_MODES = TASK_SEED_MODES

OUTPUT_MODES = {
    "task": ("object-transfer", "capability-transfer", "scenario-intent", "capability-to-task"),
    "path": ("task-to-path", "capability-to-path"),
}


def output_channel(mode):
    for channel, modes in OUTPUT_MODES.items():
        if mode in modes:
            return channel
    raise ValueError(f"Unknown exploration mode: {mode!r}")


def read_optional(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def positive_ids(db):
    return {key for key, row in db["capabilities"].items() if row["verdict"] == "yes"}


def opportunity_key(mode, seed):
    return f"{mode}/{seed}"


def settle(weight, results):
    if "adopt" in results:
        return 100
    if results and set(results) <= {"duplicate", "reject"}:
        return max(0, weight - PENALTY)
    return weight


def outcome(candidate, decision, duplicate, blocked, paths):
    if decision == "reject" or candidate["status"] == "rejected":
        return "reject"
    if decision == "accept" or (candidate["type"] == "path_expansion" and "verified" in paths):
        return "adopt"
    if duplicate:
        return "duplicate"
    if blocked:
        return "capability_failed"
    if "verified" not in paths and "failed" in paths:
        return "path_failed"
    return None


def reconcile(db, project):
    state = db["scheduler"]
    opportunities = state["opportunities"]
    for round_id, batch in state["batches"].items():
        waiting = [job for job in batch["jobs"] if job["status"] == "waiting"]
        if not waiting:
            continue
        folder = project / "rounds" / round_id
        candidates = {row["id"]: row for row in read_optional(folder / "candidates.json", [])}
        duplicates = {row["candidate_id"] for row in read_optional(folder / "matches.json", [])
                      if row["task_id"] is not None}
        requirements = read_optional(folder / "requirements.json", {})
        paths = {}
        for path in db["paths"].values():
            if path["source_round"] == round_id:
                paths.setdefault(path["candidate_id"], set()).add(path["status"])
        for job in waiting:
            results = {}
            for goal_id, relation in job.get("early_task_relations", {}).items():
                if relation in {"duplicate", "near_variant"}:
                    results[f"early:{goal_id}"] = "duplicate"
            for candidate_id in job["candidate_ids"]:
                keys = requirements.get(candidate_id, [])
                blocked = any(db["capabilities"].get(key, {}).get("verdict") == "no" for key in keys)
                decision = db.get("task_decisions", {}).get(f"{round_id}/{candidate_id}", {})
                results[candidate_id] = outcome(candidates[candidate_id], decision.get("decision"),
                                                candidate_id in duplicates, blocked,
                                                paths.get(candidate_id, set()))
            if None in results.values():
                continue
            opportunity = opportunities[job["opportunity"]]
            before = opportunity["weight"]
            after = settle(before, results.values())
            opportunity["weight"] = after
            job.update(status="settled", results=results, weight_before=before, weight_after=after)

    positive = positive_ids(db)
    added = sorted(positive - set(state["seen_positive"]))
    if added:
        for opportunity in opportunities.values():
            if opportunity["mode"] in TASK_SEED_MODES:
                opportunity["weight"] = min(100, opportunity["weight"] + RECOVERY * len(added))
        state["seen_positive"] = sorted(set(state["seen_positive"]) | positive)
        state["recoveries"].append(added)


def sync_opportunities(state, tasks, capabilities):
    legal = set()
    for modes, seeds in ((TASK_MODES, tasks), (CAPABILITY_MODES, capabilities)):
        for mode in modes:
            for seed in seeds:
                key = opportunity_key(mode, seed)
                legal.add(key)
                opportunity = state["opportunities"].setdefault(
                    key, {"mode": mode, "seed": seed, "weight": 100})
                opportunity["channel"] = output_channel(mode)
    return legal


def draw(state, legal, budgets, seed):
    """Sample each output channel from its own pool and with its own budget."""
    if not isinstance(budgets, dict) or set(budgets) != set(OUTPUT_MODES):
        raise ValueError("Budgets must be provided separately for task and path output")
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0
           for value in budgets.values()):
        raise ValueError("Each channel budget must be a non-negative integer")
    held = {job["opportunity"] for batch in state["batches"].values()
            for job in batch["jobs"] if job["status"] in {"reserved", "waiting"}}
    available = [{"opportunity": key, **state["opportunities"][key]} for key in sorted(legal - held)
                 if state["opportunities"][key]["weight"] > 0]
    rng = Random(seed)
    jobs = []
    for channel in OUTPUT_MODES:
        remaining = [row for row in available if output_channel(row["mode"]) == channel]
        for _ in range(budgets[channel]):
            if not remaining:
                break
            index = rng.choices(range(len(remaining)), weights=[row["weight"] for row in remaining])[0]
            row = remaining.pop(index)
            jobs.append({**row, "id": f"E{len(jobs) + 1:02}",
                         "channel": channel, "status": "reserved"})
    return {"random_seed": seed, "budget": sum(budgets.values()), "budgets": dict(budgets),
            "pool": available, "jobs": jobs, "published": False}


def candidate_identity(candidate):
    if candidate["type"] == "path_expansion":
        task = candidate["seed_id"]
    else:
        task = {name: candidate[name] for name in ("goal", "initial_state", "success_criteria")}
    return json.dumps([candidate["type"], task, candidate["apps"]], sort_keys=True, ensure_ascii=False)


def merge_attempts(attempts):
    seeds = {}
    merged = {}
    assignments = {}
    for job_id, context, candidates in attempts:
        for task in context["seeds"]:
            seeds.setdefault(task["task_id"], task)
        assignments[job_id] = []
        for candidate in candidates:
            identity = candidate_identity(candidate)
            origin = {**candidate["origin"], "expansion_id": job_id}
            if identity not in merged:
                merged[identity] = {**candidate, "id": f"C{len(merged) + 1:02}",
                                    "origin": origin, "origins": []}
            item = merged[identity]
            if origin not in item["origins"]:
                item["origins"].append(origin)
            if item["id"] not in assignments[job_id]:
                assignments[job_id].append(item["id"])
    return list(seeds.values()), list(merged.values()), assignments
