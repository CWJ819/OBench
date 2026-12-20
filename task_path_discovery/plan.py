"""Generate candidate tasks and paths for one discovery round."""

import argparse
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TYPES = {"task_expansion", "path_expansion"}
PROMPT = """你为 Android GUI Agent benchmark 提出待人工验证的任务和路径。
只使用所给种子、实测路径、应用清单和往轮反馈。应用已安装不代表功能已验证。
分别提出至多三个新任务和三条现有种子任务的替代路径。证据不足时少提。
任务扩展可改变功能、对象或用户意图；路径扩展保持原目标及验收规则，
可以更换应用、操作机制或应用组合。经过应用的顺序和提供功能的应用分别记录。
不要用无意义的应用跳转制造不同路径。不要因为路径包含关系而排除候选。
目标描述不得给出应用名或操作步骤。说明已知依据和一次可执行的验证，
每项控制在约五至十分钟。将反馈中的失败限定在原条件下，不要重复已经失败的方案。
人工负责决定是否采纳、改写或验证。不要将任何输出标记为已验证，也不要设计 mask。
仅返回 JSON 对象 {"candidates": [...]}。每项必须包含：
type（task_expansion 或 path_expansion），seed_id（对应输入种子），
goal，apps（按访问顺序列出的已安装包名），mechanism，basis，
check（人工尝试及如何确认通过），unknown（尚未确认的事实）。
"""


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build_context(seeds_path, inventory_path, previous, reviewed=(), *, seed_records=None, allow_empty=False):
    seeds = read_json(seeds_path) if seed_records is None else seed_records
    if not isinstance(seeds, list) or (not seeds and not allow_empty):
        raise ValueError("Provide a nonempty seed list")
    ids = set()
    seed_context = []
    for seed in seeds:
        task_id = seed["task_id"]
        if not re.fullmatch(r"task_[0-9]+", task_id) or task_id in ids:
            raise ValueError(f"Invalid or duplicate seed: {task_id}")
        ids.add(task_id)
        task = ROOT / "tasks" / task_id
        config = read_json(task / "config.json")
        routes = seed["verified_paths"]
        if not isinstance(routes, list) or not routes:
            raise ValueError(f"{task_id} needs at least one confirmed route")
        for route in routes:
            if not all(route.get(key) for key in ("apps", "mechanism", "evidence")):
                raise ValueError(f"Incomplete confirmed route for {task_id}")
        seed_context.append({
            "task_id": task_id, "goal": config["goal"],
            "initial_state": seed["initial_state"],
            "workspace_files": sorted(p.relative_to(task / "workspace").as_posix()
                                      for p in (task / "workspace").rglob("*") if p.is_file()),
            "success_conditions": config["success"], "verified_paths": routes,
        })

    inventory = read_json(inventory_path)
    apps = [{"package": app["package_name"], "name": app.get("display_name"),
             "version": app.get("version")}
            for app in inventory["apps"] if app.get("enabled", True) and app.get("launcher_activities")]
    if not apps:
        raise ValueError("Inventory has no enabled launcher apps")

    feedback = []
    for folder in previous:
        text = (folder / "feedback.md").read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError(f"Missing human feedback for {folder}")
        feedback.append({"round": folder.name, "candidates": read_json(folder / "candidates.json"),
                         "human_feedback": text})
    confirmed = [
        item for folder in reviewed for item in read_json(folder / "reviewed.json")
        if item["decision"] in {"accept", "edit"} and item["kind"] != "match"
        and item["task_id"] in ids
    ]
    return {"seeds": seed_context, "apps": apps, "previous_rounds": feedback,
            "confirmed_updates": confirmed}


def candidates_from(raw, context, *, allow_unseeded_tasks=False):
    data = json.loads(raw)
    candidates = data["candidates"]
    if not isinstance(candidates, list):
        raise ValueError("Expected a candidates array")
    seeds = {seed["task_id"]: seed for seed in context["seeds"]}
    packages = {app["package"] for app in context["apps"]}
    counts = {kind: 0 for kind in TYPES}
    result = []
    for i, item in enumerate(candidates, 1):
        kind = item["type"]
        seed_id = item["seed_id"]
        unseeded = allow_unseeded_tasks and kind == "task_expansion" and seed_id is None
        if kind not in TYPES or (seed_id not in seeds and not unseeded):
            raise ValueError(f"Candidate {i}: unknown type or seed")
        counts[kind] += 1
        if counts[kind] > 3:
            raise ValueError(f"Too many {kind} candidates")
        if (not isinstance(item["apps"], list) or not item["apps"]
                or any(not isinstance(app, str) or app not in packages for app in item["apps"])):
            raise ValueError(f"Candidate {i}: invalid app sequence")
        strings = ("goal", "mechanism", "basis", "check", "unknown")
        if any(not isinstance(item[key], str) or not item[key].strip() for key in strings):
            raise ValueError(f"Candidate {i}: missing descriptive fields")
        result.append({
            "id": f"C{i:02}", "status": "pending", "type": kind, "seed_id": seed_id,
            "apps": item["apps"], **{key: item[key] for key in strings},
        })
        if kind == "path_expansion":
            result[-1]["goal"] = seeds[seed_id]["goal"]
    return result


def request_candidates(messages, model):
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    request = Request(
        base.rstrip("/") + "/chat/completions",
        data=json.dumps({"model": model, "messages": messages}).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
    )
    with urlopen(request, timeout=180) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--reviewed", type=Path, action="append", default=[])
    parser.add_argument("--previous", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--response", type=Path, help="Replay a saved raw JSON candidate response")
    args = parser.parse_args()
    context = build_context(args.seeds, args.inventory, args.previous, args.reviewed)
    messages = [{"role": "system", "content": PROMPT},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)}]
    model = os.environ.get("OPENAI_MODEL")
    if not (args.preview or args.response) and not (model and os.environ.get("OPENAI_API_KEY")):
        parser.error("Set OPENAI_MODEL and OPENAI_API_KEY")
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "messages.json").write_text(json.dumps(messages, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.preview:
        print(args.output / "messages.json")
        return
    if args.response:
        raw = args.response.read_text(encoding="utf-8")
    else:
        response = request_candidates(messages, model)
        (args.output / "api_response.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
        raw = response["choices"][0]["message"]["content"]
    (args.output / "response.txt").write_text(raw, encoding="utf-8")
    candidates = candidates_from(raw, context)
    (args.output / "candidates.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# 候选探索清单", "", "人工选最多四项尝试。实测结果、耗时和改写写入 feedback.md。"]
    for c in candidates:
        lines.extend(["", f"## {c['id']} · {c['type']} · {c['seed_id']}", "",
                      c["goal"], "", f"- 应用顺序 `{' → '.join(c['apps'])}`",
                      f"- 机制 {c['mechanism']}", f"- 依据 {c['basis']}",
                      f"- 待确认 {c['unknown']}", f"- 验证 {c['check']}"])
    (args.output / "tickets.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(args.output / "tickets.md")


if __name__ == "__main__":
    main()
