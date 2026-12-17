"""Extract and review updates after a task discovery round."""

import argparse
import json
import os
from pathlib import Path
import re

from plan import ROOT, read_json, request_candidates

PROMPT = """整理这一轮人工反馈。目录中的候选只提供背景，只有人工反馈能证明实测。
输出 JSON 对象 {"updates": [...]}。每条包含 kind、candidate_id、task_id、
statement、status、quote。quote 必须逐字引用 feedback 中的连续片段。
task_id 仅用于已存在的归属任务。新任务候选尚无正式任务 ID 时填 null，
用 candidate_id 保留来源；不要把新任务的实测结果归到它的种子任务。
match 用 matched_task_id 表明匹配目标。
kind=path 时还需要 apps（实际包名顺序）、mechanism、evidence，
status 为 verified/failed/unknown；只有反馈明确跑通并验收才用 verified。
kind=observation 时 status 为 verified/observed/unknown，
仅发现入口用 observed。每条事实独立记录。
kind=match 时将新任务候选与已有题库匹配，status 为 duplicate/distinct/uncertain。
只有目标和通过条件等价才用 duplicate，并给出 matched_task_id；未匹配用 null。
match 的 quote 可为空。statement 写匹配理由。匹配仅为建议，不代表人工采纳。
不得用候选里的计划步骤补全人工没报告的实际路径。
"""


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def ingest(folder, response_path):
    candidates = read_json(folder / "candidates.json")
    feedback = (folder / "feedback.md").read_text(encoding="utf-8").strip()
    if not feedback:
        raise ValueError("Write the round's human feedback first")
    proposals = folder / "review_proposals.json"
    if proposals.exists() or (folder / "review.md").exists():
        raise ValueError("This round already has review proposals")
    ids = {c["id"]: c for c in candidates}
    catalog = []
    for path in sorted((ROOT / "tasks").glob("task_*/config.json")):
        task = read_json(path)
        catalog.append({key: task[key] for key in ("task_id", "goal", "success")})
    context = {"candidates": candidates, "feedback": feedback, "catalog_for_matching": catalog}
    if response_path:
        raw = read_json(response_path)
    else:
        model = os.environ.get("OPENAI_MODEL")
        if not model or not os.environ.get("OPENAI_API_KEY"):
            raise ValueError("Set OPENAI_MODEL and OPENAI_API_KEY")
        messages = [{"role": "system", "content": PROMPT},
                    {"role": "user", "content": json.dumps(context, ensure_ascii=False)}]
        write_json(folder / "ingest_messages.json", messages)
        response = request_candidates(messages, model)
        write_json(folder / "ingest_response.json", response)
        raw = json.loads(response["choices"][0]["message"]["content"])
    if "choices" in raw:
        raw = json.loads(raw["choices"][0]["message"]["content"])
    updates = []
    task_ids = {item["task_id"] for item in catalog}
    for index, item in enumerate(raw["updates"], 1):
        if item["candidate_id"] not in ids:
            raise ValueError(f"Unknown candidate {item['candidate_id']}")
        try:
            validate(item, feedback, task_ids, ids[item["candidate_id"]])
        except ValueError as exc:
            raise ValueError(f"Update {index} ({item['candidate_id']}): {exc}") from exc
        updates.append({**item, "id": f"U{index:02}", "source_round": folder.name})
    write_json(proposals, updates)
    lines = ["# 人工审阅", "", "在决定行填 accept、reject 或 edit。edit 时修改下面的 JSON。"]
    for update in updates:
        lines.extend(["", f"## {update['id']} · {update['kind']} · {update['candidate_id']}", "",
                      "决定：", "", "```json", json.dumps(update, ensure_ascii=False, indent=2), "```"])
    (folder / "review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(folder / "review.md")


def validate(item, feedback, task_ids, candidate):
    statuses = {"path": {"verified", "failed", "unknown"},
                "observation": {"verified", "observed", "unknown"},
                "match": {"duplicate", "distinct", "uncertain"}}
    kind = item["kind"]
    if item["status"] not in statuses.get(kind, ()):
        raise ValueError(f"Invalid status {item['status']!r} for kind {kind!r}")
    task_id = item["task_id"]
    if task_id is None:
        if candidate["type"] != "task_expansion":
            raise ValueError("Only a new-task candidate may omit task_id")
    elif not isinstance(task_id, str) or task_id not in task_ids:
        raise ValueError(f"Unknown task_id {task_id!r}")
    if not isinstance(item["statement"], str) or not item["statement"].strip():
        raise ValueError("Missing statement")
    if kind != "match" and (not item["quote"].strip() or item["quote"] not in feedback):
        raise ValueError("Every observation and path needs an exact feedback quote")
    if kind == "match" and item["status"] == "duplicate" and item.get("matched_task_id") not in task_ids:
        raise ValueError("Duplicate match needs an existing task ID")
    if kind == "path" and (not isinstance(item["apps"], list) or not item["apps"]
            or any(not isinstance(app, str) or not re.fullmatch(r"[\w]+(?:\.[\w]+)+", app) for app in item["apps"])
            or not item["mechanism"].strip() or not item["evidence"].strip()):
        raise ValueError("Path needs actual package sequence, mechanism and evidence")


def review(folder):
    proposals = {item["id"]: item for item in read_json(folder / "review_proposals.json")}
    text = (folder / "review.md").read_text(encoding="utf-8")
    feedback = (folder / "feedback.md").read_text(encoding="utf-8")
    task_ids = {path.parent.name for path in (ROOT / "tasks").glob("task_*/config.json")}
    candidates = {item["id"]: item for item in read_json(folder / "candidates.json")}
    records = []
    for block in re.split(r"(?m)^## ", text)[1:]:
        identifier = block.split()[0]
        original = proposals[identifier]
        decision = re.search(r"(?m)^决定：[ \t]*(.*)$", block)[1].strip()
        if not decision:
            continue
        if decision not in {"accept", "reject", "edit"}:
            raise ValueError(f"Invalid decision for {identifier}")
        update = original
        if decision == "edit":
            update = json.loads(re.search(r"```json\n(.*?)\n```", block, re.S)[1])
            if any(update[key] != original[key] for key in ("id", "candidate_id", "source_round")):
                raise ValueError("Do not change the origin of an update")
        validate(update, feedback, task_ids, candidates[update["candidate_id"]])
        records.append({**update, "decision": decision})
    if len({item["id"] for item in records}) != len(records):
        raise ValueError("Duplicate review IDs")
    output = folder / "reviewed.json"
    write_json(output, records)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("ingest", "review"))
    parser.add_argument("round", type=Path)
    parser.add_argument("--response", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "ingest":
            ingest(args.round, args.response)
        else:
            review(args.round)
    except (OSError, TypeError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
