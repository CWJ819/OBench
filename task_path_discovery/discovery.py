"""Task and path discovery with one human decision per capability ticket."""

import argparse
from collections import Counter
from contextlib import contextmanager
import fcntl
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

from plan import HERE, ROOT, build_context, candidates_from, read_json, request_candidates

PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+")
ID = re.compile(r"[A-Za-z0-9_-]+")
SCOPE = ("app", "operation", "input", "output", "conditions")
DISCOVERY_PROMPT = """根据种子和可用应用，独立扩展新任务和旧任务的替代路径。
只提可操作的候选，不判定任务或路径成功，不生成 mask。
返回 {"candidates":[...]}，每条包含 type（task_expansion 或 path_expansion）、
seed_id、goal、apps（实际预计经过的已安装包名序列）、mechanism、basis、check、unknown。
goal、mechanism、basis、check、unknown 均为非空字符串，check 用自然语言写。
每类最多三条。保持任务目标自然，路径扩展保持原目标和验收条件。
任务扩展还要写 initial_state、success_criteria。围绕种子替换操作对象、目标功能或必要约束，
生成单阶段任务。多阶段组合属于后续环节；不要把保留原任务再追加一个独立目标当成任务扩展。
goal、initial_state、success_criteria 只写用户目标、任务初态与可验收结果，
不指定应用、包名、应用私有位置或操作步骤。具体应用与操作只写入所提路线及其验证说明。
用自然语言说明各条路线需要的软件能力，随后由独立环节决定哪些能力需要实测。"""
PLAN_PROMPT = """为已经生成的候选找必要的应用能力前提，从提供的能力事实中选匹配的记录。
返回 {"requirements":[...]}。每项包含 candidate_id、app（安装包名）、capability、
question、check、fact_id（匹配的记录 ID 或 null）。
capability 是一句能让人听懂、可以验证的自然语言描述。仅在文件格式、入口或保存位置
会影响结果时才在同一句话中保留这些条件。不要拆成对象、操作和输出。
共享前提使用同一能力描述。若引用已有的能或不能，使用该条的 ID，并复制它的 capability 原文。
待验证线索只能作为提出工单的依据。
候选路线上的各应用分工要明确，能力通过不能证明整条路线通过。
不把看到入口当成跑通，不将应用清单或文档当成实测。"""
FEEDBACK_PROMPT = """解析一个能力工单的人工反馈。返回
{"verdict":"yes"|"no"|null,"quote":"逐字证据","leads":[...]}。
只判断原工单的问题。无法确定、仅看到入口或未测试时使用 null。
额外观察分别写入 leads；每条含 app、operation、input、output、conditions、quote，
quote 必须逐字出现在反馈中。额外观察只是待验证线索，不给它们结论。"""
MATCH_PROMPT = """候选已独立生成。现在才对照正式题库和已采纳的任务。
返回 {"matches":[{"candidate_id":"...", "task_id":null, "reason":"..."}]}。
task_id 填现有等价任务 ID 或 null。按目标、初态和验收条件判断，说明有意义的差异。
只有目标、初始条件和验收要求等价时才返回已有任务 ID。
1:1 与 16:9 不等价；明确要求保留原图、指定副本名称等约束若现有题未要求，也不等价。
仅更换应用或实现机制不产生新任务。不要把任意的素材文件名变化当成新任务。若信息不足以确定等价，返回 null 并说明原因。
程序将排除匹配成功的候选，请只返回高置信度的等价匹配。"""


def store(path, value):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def checked_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError(f"Invalid identifier: {value!r}")
    return value


def nonempty(item, *keys):
    for key in keys:
        if not isinstance(item.get(key), str) or not item[key].strip():
            raise ValueError(f"Missing or empty {key}")


def validate_task_spec(item):
    for key in ("initial_state", "success_criteria"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            continue
        if isinstance(value, (dict, list)) and value:
            continue
        raise ValueError(f"Missing or empty {key}")


def scope(item):
    nonempty(item, *SCOPE)
    if not PACKAGE.fullmatch(item["app"]):
        raise ValueError(f"Invalid app package: {item['app']}")
    return {key: " ".join(item[key].split()) for key in SCOPE}


def scoped_id(spec, version):
    data = json.dumps([spec, version], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()[:20]


def capability_text(item):
    """Read natural-language records and translate old structured evidence."""
    if "capability" in item:
        nonempty(item, "app", "capability")
        if not PACKAGE.fullmatch(item["app"]):
            raise ValueError(f"Invalid app package: {item['app']}")
        return {"app": item["app"], "capability": " ".join(item["capability"].split())}
    old = item.get("scope", item)
    spec = scope(old)
    conditions = spec["conditions"].strip("。")
    text = item.get("question") or spec["operation"].strip("。")
    if not item.get("question") and "verdict" in item:
        text += f"。验证使用 {spec['input']}，预期结果为 {spec['output']}"
    if conditions not in {"未说明", "无"}:
        text = f"{text.rstrip('。')}。条件：{conditions}"
    return {"app": spec["app"], "capability": text}


def capability_id(spec):
    data = json.dumps(spec, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()[:20]


def by_app(records):
    grouped = {}
    for key, item in records.items():
        spec = capability_text(item)
        entry = {k: v for k, v in item.items() if k not in {"scope", "version", "app"}}
        entry["capability"] = spec["capability"]
        grouped.setdefault(spec["app"], {})[key] = entry
    return grouped


@contextmanager
def database(project):
    project.mkdir(parents=True, exist_ok=True)
    with (project / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = project / "knowledge.json"
        data = read_json(path) if path.exists() else {
            "capabilities": {}, "leads": {}, "tasks": {}, "paths": {}, "decisions": {},
        }
        for group in ("capabilities", "leads"):
            entries = data[group]
            if entries and all(PACKAGE.fullmatch(key) for key in entries):
                data[group] = {key: {"app": app, **item}
                               for app, records in entries.items() for key, item in records.items()}
        yield data
        store(path, {**data, **{group: by_app(data[group]) for group in ("capabilities", "leads")}})


def ask(folder, name, prompt, context, replay=None):
    messages = [{"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)}]
    store(folder / f"{name}_messages.json", messages)
    if replay is not None:
        raw = read_json(replay)
        if "choices" in raw:
            raw = json.loads(raw["choices"][0]["message"]["content"])
    else:
        model = os.environ.get("OPENAI_MODEL")
        if not model or not os.environ.get("OPENAI_API_KEY"):
            raise ValueError("Set OPENAI_MODEL and OPENAI_API_KEY")
        response = request_candidates(messages, model)
        store(folder / f"{name}_response.json", response)
        raw = json.loads(response["choices"][0]["message"]["content"])
    return raw


def round_path(args):
    path = args.project / "rounds" / checked_id(args.round)
    if not path.is_dir():
        raise ValueError(f"Unknown round: {path}")
    return path


def register_seed(args):
    """Register a manually verified route for an existing task."""
    task_id = f"task_{int(args.task):02}" if args.task.isdecimal() else checked_id(args.task)
    if not args.evidence.strip() or not args.mechanism.strip() or any(not PACKAGE.fullmatch(app) for app in args.apps):
        raise ValueError("Provide application package names and the observed result")
    with database(args.project) as db:
        if not task_exists(db, task_id):
            raise ValueError(f"Unknown task {task_id}")
        identifier = f"manual-{task_id}-{capability_id(args.apps)}"
        record = {"task_id": task_id, "apps": args.apps, "evidence": args.evidence.strip(),
                  "mechanism": args.mechanism.strip(), "status": "verified",
                  "path_id": identifier, "source_round": None, "candidate_id": None}
        existing = db["paths"].get(identifier)
        if existing is not None and existing != record:
            raise ValueError("This application sequence already has a registered record")
        db["paths"][identifier] = record
    print(identifier)


def expand(args):
    """Free generation receives selected seeds only, along with app inventory."""
    selected = [f"task_{int(value):02}" if value.isdecimal() else checked_id(value)
                for value in args.task]
    if args.seed_count < 1:
        raise ValueError("--seed-count must be positive")
    if len(selected) != len(set(selected)):
        raise ValueError("Duplicate seed ID")
    context = build_context(None, args.inventory, (), seed_records=[], allow_empty=True)
    with database(args.project) as db:
        verified = {}
        for path in db["paths"].values():
            if path["status"] == "verified":
                verified.setdefault(path["task_id"], []).append(path)
        if not selected:
            eligible = [task_id for task_id in verified if task_exists(db, task_id)]
            if not eligible:
                raise ValueError("No task with a confirmed route is available as a seed")
            uses = Counter(seed["task_id"]
                           for prior in (args.project / "rounds").glob("*/context.json")
                           for seed in read_json(prior)["seeds"])
            selected = sorted(eligible, key=lambda task_id: (uses[task_id], task_id))[:args.seed_count]
        print(f"种子任务 {', '.join(selected)}")
        for task_id in selected:
            task = db["tasks"].get(task_id)
            if task is None:
                if not re.fullmatch(r"task_\d+", task_id):
                    raise ValueError(f"Unknown task {task_id}")
                directory = ROOT / "tasks" / task_id
                task = read_json(directory / "config.json")
                files = sorted(path.relative_to(directory / "workspace").as_posix()
                               for path in (directory / "workspace").rglob("*") if path.is_file())
                task = {**task, "initial_state": {"workspace_files": files},
                        "success_criteria": task["success"]}
            paths = verified.get(task_id, [])
            if not paths:
                raise ValueError(f"Seed {task_id} has no confirmed route")
            context["seeds"].append({"task_id": task_id, "goal": task["goal"],
                                     "initial_state": task["initial_state"],
                                     "success_conditions": task["success_criteria"],
                                     "verified_paths": paths})
    context.pop("previous_rounds", None)
    context.pop("confirmed_updates", None)
    folder = args.project / "rounds" / checked_id(args.round)
    if (folder / "candidates.json").exists():
        raise ValueError("This round already has candidates; choose a new round ID")
    folder.mkdir(parents=True, exist_ok=True)
    raw = ask(folder, "expand", DISCOVERY_PROMPT, context, args.response)
    for item in raw["candidates"]:
        if isinstance(item.get("check"), (dict, list)) and item["check"]:
            item["check"] = json.dumps(item["check"], ensure_ascii=False)
    candidates = candidates_from(json.dumps(raw), context)
    for candidate, original in zip(candidates, raw["candidates"]):
        if candidate["type"] == "task_expansion":
            validate_task_spec(original)
            candidate.update({key: original[key] for key in ("initial_state", "success_criteria")})
    store(folder / "context.json", context)
    store(folder / "candidates.json", candidates)
    print(folder / "candidates.json")


def matched_candidates(folder):
    path = folder / "matches.json"
    if not path.exists():
        return set()
    return {item["candidate_id"] for item in read_json(path) if item["task_id"] is not None}


TICKET_FEEDBACK = "### 人工反馈"
EMPTY_FEEDBACK = "结果：\n描述：\n额外观察："
FEEDBACK_INSTRUCTIONS = "结果填写能、不能或未确认。失败时填写描述，有额外观察时填写最后一行。"


def ticket_feedback(folder):
    path = folder / "tickets.md"
    if path.exists():
        sections = feedback_sections(path)
        if FEEDBACK_INSTRUCTIONS in path.read_text(encoding="utf-8").splitlines():
            return {key: section.partition(TICKET_FEEDBACK)[2].strip()
                    for key, section in sections.items()}
    legacy = folder / "feedback.md"
    return feedback_sections(legacy) if legacy.exists() else {}


def save_tickets(folder, tickets):
    feedback = ticket_feedback(folder)
    lines = ["# 能力工单", "", f"当前清单共 {len(tickets)} 张工单，沿用原编号。",
             "", FEEDBACK_INSTRUCTIONS]
    for ticket in tickets:
        lines.extend(["", f"## {ticket['id']}", "", ticket["question"], "",
                      f"- 包名 {capability_text(ticket)['app']}",
                      f"- 相关候选 {', '.join(ticket['candidate_ids'])}",
                      f"- 验收 {ticket['check']}", "",
                      TICKET_FEEDBACK, "", feedback.get(ticket["id"]) or EMPTY_FEEDBACK])
    store(folder / "tickets.json", tickets)
    (folder / "tickets.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def prune_plan(folder, duplicates, *, backup=True):
    if not duplicates or not (folder / "tickets.json").exists():
        return
    tickets = read_json(folder / "tickets.json")
    requirements = read_json(folder / "requirements.json")
    removed = duplicates.intersection(requirements)
    if not removed:
        return
    if backup:
        store(folder / "requirements_before_match.json", requirements)
        store(folder / "tickets_before_match.json", tickets)
    active = []
    for ticket in tickets:
        related = [name for name in ticket["candidate_ids"] if name not in duplicates]
        if related:
            active.append({**ticket, "candidate_ids": related})
    store(folder / "requirements.json", {key: value for key, value in requirements.items()
                                         if key not in duplicates})
    save_tickets(folder, active)


def plan(args):
    folder = round_path(args)
    if (folder / "tickets.json").exists():
        save_tickets(folder, read_json(folder / "tickets.json"))
        print(folder / "tickets.md")
        return
    context = read_json(folder / "context.json")
    candidates = [item for item in read_json(folder / "candidates.json")
                  if item["status"] != "rejected"]
    if any(item["type"] == "task_expansion" for item in candidates) and not (folder / "matches.json").exists():
        raise ValueError("Run match before planning capability tickets")
    duplicates = matched_candidates(folder)
    candidates = [item for item in candidates if item["id"] not in duplicates]
    ids = {item["id"] for item in candidates}
    if not candidates:
        store(folder / "requirements.json", {})
        save_tickets(folder, [])
        print(folder / "tickets.md")
        return
    available = {app["package"] for app in context["apps"]}
    docs = []
    if args.docs:
        for app in available:
            source = args.docs / app / "feature_summary.json"
            if source.is_file():
                docs.append({"app": app, "source": str(source), "content": read_json(source)})
    with database(args.project) as db:
        facts = {key: item for key, item in db["capabilities"].items()
                 if capability_text(item)["app"] in available}
        leads = {key: item for key, item in db["leads"].items()
                 if capability_text(item)["app"] in available}
    raw = ask(folder, "plan", PLAN_PROMPT, {
        "candidates": candidates, "seeds": context["seeds"], "available_apps": context["apps"],
        "confirmed_capabilities": by_app(facts), "unverified_leads": by_app(leads), "application_documents": docs,
    }, args.response)
    requirements = {}
    tickets = {}
    for item in raw["requirements"]:
        candidate = item["candidate_id"]
        if candidate not in ids:
            raise ValueError(f"Unknown candidate: {candidate}")
        spec = capability_text(item)
        app = spec["app"]
        route = next(c for c in candidates if c["id"] == candidate)
        if app not in available or app not in route["apps"]:
            raise ValueError(f"Capability app must be installed and on candidate route: {app}")
        key = item.get("fact_id")
        if key is not None:
            if key not in facts or capability_text(facts[key]) != spec:
                raise ValueError("Referenced fact must have the same app and capability wording")
        else:
            key = next((fid for fid, fact in facts.items() if capability_text(fact) == spec),
                       capability_id(spec))
        requirements.setdefault(candidate, set()).add(key)
        if key not in facts:
            nonempty(item, "question", "check")
            ticket = tickets.setdefault(key, {"id": f"H{len(tickets)+1:02}", "key": key,
                **spec, "question": item["question"],
                "check": item["check"], "candidate_ids": []})
            if candidate not in ticket["candidate_ids"]:
                ticket["candidate_ids"].append(candidate)
    if ids != requirements.keys():
        raise ValueError("The plan must state capability requirements for every candidate")
    store(folder / "requirements.json", {k: sorted(v) for k, v in requirements.items()})
    blocked = {candidate for candidate, keys in requirements.items()
               if any(facts.get(key, {}).get("verdict") == "no" for key in keys)}
    save_tickets(folder, [
        {**ticket, "candidate_ids": active}
        for ticket in tickets.values()
        if (active := [candidate for candidate in ticket["candidate_ids"] if candidate not in blocked])
    ])
    print(folder / "tickets.md")


FEEDBACK_HEADER = re.compile(r"(?m)^#{2,3}[ \t]+(H\d+)[ \t]*$")


def feedback_sections(path):
    text = path.read_text(encoding="utf-8")
    headers = list(FEEDBACK_HEADER.finditer(text))
    sections = {}
    for i, match in enumerate(headers):
        key = match[1]
        if key in sections:
            raise ValueError(f"Duplicate feedback for {key}")
        sections[key] = text[match.end():headers[i+1].start() if i+1 < len(headers) else len(text)].strip()
    return sections


def has_feedback(text):
    placeholders = r"(?m)^[ \t]*(?:结果|描述|额外观察)[ \t]*[:：][ \t]*$"
    return bool(re.sub(placeholders, "", text).strip())


def ingest_one(args):
    folder = round_path(args)
    tickets = {t["id"]: t for t in read_json(folder / "tickets.json")}
    if args.ticket not in tickets:
        raise ValueError(f"Unknown ticket {args.ticket}")
    ticket = tickets[args.ticket]
    feedback = ticket_feedback(folder).get(args.ticket)
    if not has_feedback(feedback or ""):
        raise ValueError(f"Write feedback under ## {args.ticket}")
    digest = hashlib.sha256(feedback.encode()).hexdigest()
    key = f"{args.ticket}_{digest[:12]}"
    review_folder = folder / "reviews" / key
    proposal_path = review_folder / "proposal.json"
    if proposal_path.exists():
        print(proposal_path)
        return
    review_folder.mkdir(parents=True, exist_ok=True)
    raw = ask(review_folder, "extract", FEEDBACK_PROMPT, {"ticket": ticket, "feedback": feedback}, args.response)
    if raw["verdict"] not in ("yes", "no", None):
        raise ValueError("Expected yes, no, or null")
    quote = raw["quote"]
    if not isinstance(quote, str) or (raw["verdict"] and (not quote.strip() or quote not in feedback)):
        raise ValueError("Verdict needs a literal feedback quote")
    leads = []
    for item in raw.get("leads", []):
        spec = scope(item)
        nonempty(item, "quote")
        if item["quote"] not in feedback:
            raise ValueError("Lead needs a literal feedback quote")
        leads.append({"scope": spec, "quote": item["quote"]})
    (review_folder / "feedback.md").write_text(feedback + "\n", encoding="utf-8")
    store(proposal_path, {"ticket": ticket, "feedback_sha256": digest,
                          "verdict": raw["verdict"], "quote": quote, "leads": leads})
    print(proposal_path)


LEADS_PROMPT = """只根据每张工单反馈中明确标为额外观察的文字，提取待验证的应用能力。
不要判断工单结果，不要提取作为工单验收对象的能力，不要补造应用、条件或步骤。
输出 {"leads":[...]}。每项只包含 ticket_id、app（包名）、capability、quote。
capability 是一句自然语言，只写观察支持的能力，例如“在涂鸦工具内切换画笔颜色”。
把每项改写成完整、可独立理解的能力句，例如“可以在图片编辑器中调整图片的阴影亮度。”
只有原话明确给出且会影响结果时才写条件。quote 必须逐字引用该工单的额外观察，
选取支持当前能力的最短连续片段。并列列举时，例如“亮度, 对比度, 高光亮度”，
对比度这一条只引用“对比度”，不用从句首开始引用。
没有额外观察就返回空列表。"""


def ticket_verdict(feedback):
    status = re.search(r"(?m)^\s*(?:[-*]\s*)?结果[ \t]*[:：][ \t]*([^\n]+)", feedback)
    if status is None:
        return None, ""
    value = re.split(r"[。！!，,；;]", status[1], maxsplit=1)[0].strip().casefold()
    if value in {"能", "是", "可以", "成功", "yes", "pass"}:
        return "yes", status[0].strip()
    if value in {"否", "不能", "不可以", "no"}:
        return "no", status[0].strip()
    return None, status[0].strip()


def rejected_leads(folder, leads, feedback):
    if not feedback.strip() or feedback.strip().casefold() in {"都保留", "全部保留", "保留全部", "all"}:
        return set()
    # Common replies such as “删掉 L02 和 L04” need no model call.
    simple = re.sub(r"L\d+", "", feedback, flags=re.I)
    simple = re.sub(r"删掉|删除|去掉|移除|不要|和|及|、|，|,|。|\s", "", simple)
    if not simple:
        rejected = set(re.findall(r"L\d+", feedback.upper()))
    else:
        response = ask(folder, "lead_filter",
            '根据用户意见，只返回要丢弃的条目 ID。输出 {"drop":["L01"]}。有歧义则少删。',
            {"leads": leads, "feedback": feedback})
        rejected = set(response["drop"])
    if not rejected <= {lead["id"] for lead in leads}:
        raise ValueError("Feedback refers to a lead outside this batch")
    return rejected


def ingest(args):
    if args.ticket is not None:
        return ingest_one(args)
    folder = round_path(args)
    tickets = {ticket["id"]: ticket for ticket in read_json(folder / "tickets.json")}
    if FEEDBACK_INSTRUCTIONS not in (folder / "tickets.md").read_text(encoding="utf-8").splitlines():
        save_tickets(folder, list(tickets.values()))
    sections = {key: text for key, text in ticket_feedback(folder).items() if has_feedback(text)}
    if not sections or not sections.keys() <= tickets.keys():
        raise ValueError("tickets.md must contain answers for existing ticket IDs")
    available = {app["package"] for app in read_json(folder / "context.json")["apps"]}
    results = {key: ticket_verdict(text) for key, text in sections.items()}
    extras = {}
    for key, text in sections.items():
        match = re.search(r"(?m)^\s*(?:[-*]\s*)?额外(?:观察|发现)[ \t]*[:：][ \t]*(.*)", text)
        if match and text[match.start(1):].strip():
            extras[key] = text[match.start(1):].strip()

    if extras:
        raw = ask(folder, "batch_leads", LEADS_PROMPT,
                  {"feedback": {key: {"app": capability_text(tickets[key])["app"], "extra": text}
                                for key, text in extras.items()}}, args.response)
        extracted = raw["leads"]
    else:
        extracted = []

    with database(args.project) as db:
        # Save the ticket answers even when the user leaves lead review unfinished.
        for ticket_id, (verdict, quote) in results.items():
            ticket = tickets[ticket_id]
            key = ticket["key"]
            source = f"{folder.name}/{ticket_id}"
            previous = db["decisions"].get(source)
            old = db["capabilities"].get(key)
            if verdict and ((previous and previous["verdict"] not in (None, verdict))
                            or (old and old["verdict"] != verdict)):
                raise ValueError(f"Conflicting capability conclusion for {ticket_id}")
            if previous and previous["verdict"] and verdict is None:
                continue
            db["decisions"][source] = {"source": str((folder / "tickets.md").relative_to(args.project)),
                                       "verdict": verdict, "quote": quote}
            if verdict:
                db["capabilities"][key] = {
                    **capability_text(ticket), "verdict": verdict,
                    "sources": sorted(set((old or {}).get("sources", []) + [source])),
                }
                db["leads"].pop(key, None)
        known = {capability_id(capability_text(item)) for group in ("capabilities", "leads")
                 for item in db[group].values()}

    leads = {}
    for item in extracted:
        spec = capability_text(item)
        ticket_id = item["ticket_id"]
        nonempty(item, "quote")
        if ticket_id not in extras or item["quote"] not in extras[ticket_id] or spec["app"] not in available:
            raise ValueError("A lead must cite an extra observation and name an installed app")
        key = capability_id(spec)
        if key not in known:
            row = leads.setdefault(key, {"id": f"L{len(leads)+1:02}", **spec, "sources": []})
            record = {"decision": f"{folder.name}/{ticket_id}", "quote": item["quote"]}
            if record not in row["sources"]:
                row["sources"].append(record)

    for key, (verdict, _) in results.items():
        print(f"{key}  " + {"yes": "能", "no": "不能", None: "待确认"}[verdict])
    if not leads:
        print("没有新的待定能力。")
        return
    rows = list(leads.values())
    kept = set()
    rejected = set()
    for row in rows:
        print(f"{row['id']}  {row['app']}")
        print(f"     能力描述：{row['capability']}")
        for source in row["sources"]:
            print(f"     来源 {source['decision']}，引用片段：{source['quote']}")
        if args.lead_feedback is not None:
            continue
        try:
            while True:
                answer = input("保留这条待定能力？[y/n] ").strip().lower()
                if answer in {"y", "n"}:
                    break
                print("请输入 y 或 n。")
        except (EOFError, KeyboardInterrupt):
            print("\n已停止，尚未确认的条目不会入库。")
            break
        (kept if answer == "y" else rejected).add(row["id"])
    if args.lead_feedback is not None:
        rejected = rejected_leads(folder, rows, args.lead_feedback)
        kept = {row["id"] for row in rows} - rejected
    with database(args.project) as db:
        for key, row in leads.items():
            if row["id"] in kept and key not in db["capabilities"]:
                db["leads"].setdefault(key, {k: v for k, v in row.items() if k != "id"})
    print(f"保留待定能力 {len(kept)} 条，丢弃 {len(rejected)} 条。")


def review(args):
    folder = round_path(args)
    path = args.proposal.resolve()
    if path.parent.parent != (folder / "reviews").resolve() or path.name != "proposal.json":
        raise ValueError("Select a proposal from this round")
    proposal = read_json(path)
    ticket = proposal["ticket"]
    feedback = ticket_feedback(folder).get(ticket["id"], "")
    if hashlib.sha256(feedback.encode()).hexdigest() != proposal["feedback_sha256"]:
        raise ValueError("Feedback changed; ingest it before reviewing")
    versions = {app["package"]: app["version"] for app in read_json(folder / "context.json")["apps"]}
    decision_id = f"{folder.name}/{ticket['id']}"
    verdict = proposal["verdict"] if args.decision == "accept" else args.decision
    quote = args.quote if args.quote is not None else proposal["quote"]
    if verdict in ("yes", "no") and (not quote.strip() or quote not in feedback):
        raise ValueError("A yes/no decision needs a literal feedback quote")
    source = str(path.relative_to(args.project.resolve()))
    with database(args.project) as db:
        previous = db["decisions"].get(decision_id)
        if previous and previous["verdict"] in ("yes", "no"):
            if previous["verdict"] != verdict or previous["source"] != source:
                raise ValueError("Ticket already has a final reviewed decision")
            print(decision_id)
            return
        old = db["capabilities"].get(ticket["key"])
        if verdict in ("yes", "no") and old and old["verdict"] != verdict:
            raise ValueError(f"Conflicting conclusion for capability {ticket['key']}")
        db["decisions"][decision_id] = {"source": source, "verdict": verdict, "quote": quote}
        if verdict in ("yes", "no"):
            db["capabilities"][ticket["key"]] = {
                **capability_text(ticket), "verdict": verdict,
                "sources": sorted(set((old or {}).get("sources", []) + [decision_id])),
            }
            db["leads"].pop(ticket["key"], None)
        for lead in proposal["leads"]:
            spec = lead["scope"]
            if spec["app"] not in versions:
                continue
            version = versions[spec["app"]]
            key = scoped_id(spec, version)
            if key in db["capabilities"]:
                continue
            known = db["leads"].setdefault(key, {"scope": spec, "version": version, "sources": []})
            record = {"decision": decision_id, "quote": lead["quote"]}
            if record not in known["sources"]:
                known["sources"].append(record)
    print(decision_id)


def match(args):
    folder = round_path(args)
    output = folder / "matches.json"
    candidates = [item for item in read_json(folder / "candidates.json")
                  if item["status"] != "rejected"]
    task_candidates = [item for item in candidates if item["type"] == "task_expansion"]
    existing = read_json(output) if output.exists() else []
    previous_tasks = [item for item in existing if item.get("type") != "path_expansion"]
    with database(args.project) as db:
        adopted = list(db["tasks"].values())
        verified = {(path["task_id"], tuple(path["apps"])) for path in db["paths"].values()
                    if path["status"] == "verified"}
    if output.exists() and args.response is None:
        task_matches = previous_tasks
    else:
        catalog = []
        for path in sorted((ROOT / "tasks").glob("task_*/config.json")):
            task = read_json(path)
            catalog.append({key: task[key] for key in ("task_id", "goal", "success")})
        catalog.extend(adopted)
        task_matches = []
        if task_candidates:
            raw = ask(folder, "match", MATCH_PROMPT,
                      {"candidates": task_candidates, "catalog": catalog}, args.response)
            task_matches = raw["matches"]
        ids = {item["id"] for item in task_candidates}
        task_ids = {task["task_id"] for task in catalog}
        if len(task_matches) != len(ids) or {item["candidate_id"] for item in task_matches} != ids:
            raise ValueError("Expected one match suggestion per new-task candidate")
        for item in task_matches:
            nonempty(item, "reason")
            if item["task_id"] is not None and item["task_id"] not in task_ids:
                raise ValueError("Unknown matched task")
        if output.exists() and (folder / "tickets.json").exists() and task_matches != previous_tasks:
            raise ValueError("Matching is already recorded for this planned round")
    path_matches = []
    for item in candidates:
        if item["type"] == "path_expansion" and (item["seed_id"], tuple(item["apps"])) in verified:
            path_matches.append({"candidate_id": item["id"], "type": "path_expansion",
                                 "task_id": item["seed_id"],
                                 "reason": "与种子的已验证路径具有相同的应用包名序列。"})
    store(output, task_matches + path_matches)
    duplicates = matched_candidates(folder)
    prune_plan(folder, duplicates)
    print(output)
    print(f"Excluded from planning: {', '.join(sorted(duplicates)) or 'none'}")


def report(args):
    folder = round_path(args)
    candidates = read_json(folder / "candidates.json")
    tickets = read_json(folder / "tickets.json") if (folder / "tickets.json").exists() else []
    with database(args.project) as db:
        decisions = {name: row for name, row in db["decisions"].items()
                     if name.startswith(folder.name + "/")}
        paths = [row for row in db["paths"].values() if row["source_round"] == folder.name]
        tasks = [row for row in db["tasks"].values() if row["source_round"] == folder.name]
    output = {"round": folder.name,
              "candidates": {kind: sum(c["type"] == kind for c in candidates)
                             for kind in ("task_expansion", "path_expansion")},
              "tickets": len(tickets),
              "yes": sum(row["verdict"] == "yes" for row in decisions.values()),
              "no": sum(row["verdict"] == "no" for row in decisions.values()),
              "verified_paths": [row["path_id"] for row in paths if row["status"] == "verified"],
              "adopted_tasks": [row["task_id"] for row in tasks]}
    output["pending"] = output["tickets"] - output["yes"] - output["no"]
    store(folder / "report.json", output)
    print(json.dumps(output, ensure_ascii=False, indent=2))


def route_status(requirements, facts):
    verdicts = [facts.get(key, {}).get("verdict") for key in requirements]
    if "no" in verdicts:
        return "blocked"
    return "ready" if all(verdict == "yes" for verdict in verdicts) else "pending"


def require_unblocked(folder, candidate, db):
    path = folder / "requirements.json"
    if path.exists():
        keys = read_json(path).get(candidate, [])
        if route_status(keys, db["capabilities"]) == "blocked":
            raise ValueError(f"{candidate} 已淘汰，至少一项必需能力验证为不能")


def resolve_route_apps(entries, available):
    packages = []
    for entry in entries:
        if entry in available:
            packages.append(entry)
            continue
        matches = sorted(package for package in available
                         if package.rsplit(".", 1)[-1].casefold() == entry.casefold())
        if not matches:
            raise ValueError(f"未找到应用 {entry}，请检查简称或输入完整包名。")
        if len(matches) > 1:
            raise ValueError(f"简称 {entry} 对应多个应用，请输入完整包名：{', '.join(matches)}")
        packages.append(matches[0])
    return packages


def progress(args):
    folder = round_path(args)
    requirements = read_json(folder / "requirements.json")
    candidates = read_json(folder / "candidates.json")
    context = read_json(folder / "context.json")
    seeds = {seed["task_id"]: seed for seed in context["seeds"]}
    available = {app["package"] for app in context["apps"]}
    with database(args.project) as db:
        statuses = {candidate: route_status(keys, db["capabilities"])
                    for candidate, keys in requirements.items()}
        reviewed = {path["candidate_id"] for path in db["paths"].values()
                    if path["source_round"] == folder.name and path["status"] != "unknown"}
        reviewed.update(candidate for candidate in statuses
                        if f"{folder.name}/{candidate}" in db.get("task_decisions", {}))
    print(f"能力不满足，已淘汰 {list(statuses.values()).count('blocked')} 条。")
    print(f"等待能力验证 {list(statuses.values()).count('pending')} 条。")
    for candidate in candidates:
        cid = candidate["id"]
        if statuses.get(cid) != "ready" or cid in reviewed:
            continue
        seed = seeds[candidate["seed_id"]]
        existing_task = candidate["type"] == "path_expansion"
        initial = seed["initial_state"] if existing_task else candidate["initial_state"]
        criteria = seed["success_conditions"] if existing_task else candidate["success_criteria"]
        print(f"\n{cid} · {'替代路径' if existing_task else '新任务候选'} · 种子 {seed['task_id']}")
        print("任务目标", candidate["goal"])
        print("建议应用序列", " → ".join(candidate["apps"]))
        print("操作步骤", candidate["mechanism"])
        print("初始状态", json.dumps(initial, ensure_ascii=False))
        print("验收条件", criteria if isinstance(criteria, str) else json.dumps(criteria, ensure_ascii=False))
        print("候选验证方法", candidate["check"])
        if not args.verify:
            continue
        while (answer := input("整条路径实测通过？[y/n/s 跳过] ").strip().lower()) not in {"y", "n", "s"}:
            print("请输入 y、n 或 s。")
        if answer == "s":
            continue
        apps = candidate["apps"]
        if answer == "y":
            while True:
                actual = input("实际应用序列（包名末段或完整包名，空格分隔，回车确认建议序列） ").split()
                try:
                    apps = resolve_route_apps(actual, available) if actual else candidate["apps"]
                except ValueError as exc:
                    print(exc)
                    continue
                break
        evidence = ""
        while not evidence:
            evidence = input("记录实际结果或失败原因 ").strip()
        identifier = f"{folder.name}-{cid}"
        record = {
            "task_id": seed["task_id"] if existing_task else cid,
            "apps": apps if answer == "y" else [],
            "mechanism": candidate["mechanism"], "evidence": evidence,
            "initial_state": initial, "success_criteria": criteria,
            "status": "verified" if answer == "y" else "failed",
            "path_id": identifier, "source_round": folder.name, "candidate_id": cid,
        }
        with database(args.project) as db:
            require_unblocked(folder, cid, db)
            if identifier in db["paths"]:
                raise ValueError(f"Path ID already in use: {identifier}")
            db["paths"][identifier] = record
        print(f"已记录 {identifier}，实测{'通过' if answer == 'y' else '失败'}。")


def task_exists(db, task_id):
    return task_id in db["tasks"] or (
        re.fullmatch(r"task_\d+", task_id) and (ROOT / "tasks" / task_id / "config.json").is_file())


def candidate_from(folder, candidate_id):
    for candidate in read_json(folder / "candidates.json"):
        if candidate["id"] == candidate_id:
            return candidate
    raise ValueError(f"Unknown candidate {candidate_id}")


def record_path(args):
    folder = round_path(args)
    candidate = candidate_from(folder, args.candidate)
    if candidate["status"] == "rejected" or args.candidate in matched_candidates(folder):
        raise ValueError("Candidate has been rejected or excluded by matching")
    record = read_json(args.record)
    nonempty(record, "task_id", "mechanism", "evidence")
    validate_task_spec(record)
    if record["status"] not in ("verified", "failed", "unknown"):
        raise ValueError("Invalid path status")
    apps = record["apps"]
    available = {a["package"] for a in read_json(folder / "context.json")["apps"]}
    if not isinstance(apps, list) or not apps or any(app not in available for app in apps):
        raise ValueError("Provide the actual application sequence using packages from the round")
    if candidate["type"] == "path_expansion" and record["task_id"] != candidate["seed_id"]:
        raise ValueError("Path expansion belongs to its seed task")
    identifier = checked_id(args.path_id)
    path = {key: record[key] for key in ("task_id", "apps", "mechanism", "evidence", "initial_state",
                                          "success_criteria", "status")}
    path.update({"path_id": identifier, "source_round": folder.name, "candidate_id": args.candidate})
    with database(args.project) as db:
        require_unblocked(folder, args.candidate, db)
        if not task_exists(db, path["task_id"]):
            if candidate["type"] != "task_expansion" or path["task_id"] != args.candidate:
                raise ValueError("New-task paths use the candidate ID until the task is adopted")
        if identifier in db["paths"] and db["paths"][identifier] != path:
            raise ValueError("Path ID is already in use; use a new ID for new evidence")
        db["paths"][identifier] = path
    print(identifier)


def adopt(args):
    folder = round_path(args)
    candidate = candidate_from(folder, args.candidate)
    if candidate["type"] != "task_expansion":
        raise ValueError("Only new task candidates can be adopted")
    if not (folder / "matches.json").is_file():
        raise ValueError("Generate the post-discovery matching suggestions first")
    if args.candidate in matched_candidates(folder):
        raise ValueError("Candidate matches an existing task")
    task_id = checked_id(args.task_id)
    task = {key: candidate[key] for key in ("goal", "initial_state", "success_criteria")}
    decision_id = f"{folder.name}/{args.candidate}"
    with database(args.project) as db:
        decisions = db.setdefault("task_decisions", {})
        if decision_id in decisions:
            raise ValueError("Candidate already has a task decision")
        require_unblocked(folder, args.candidate, db)
        paths = [path for path in db["paths"].values()
                 if path["source_round"] == folder.name and path["candidate_id"] == args.candidate
                 and path["task_id"] in (args.candidate, task_id)
                 and path["status"] == "verified"
                 and path["initial_state"] == task["initial_state"]
                 and path["success_criteria"] == task["success_criteria"]]
        if not paths:
            raise ValueError("Record an end-to-end verified path with the adopted initial state and criteria")
        if task_exists(db, task_id):
            raise ValueError("Task ID already exists; use record-path to add to an existing task")
        if any(t["source_round"] == folder.name and t["candidate_id"] == args.candidate
               for t in db["tasks"].values()):
            raise ValueError("Candidate already adopted")
        db["tasks"][task_id] = {
            **task, "task_id": task_id,
            "source_round": folder.name, "candidate_id": args.candidate,
        }
        for path in paths:
            path["task_id"] = task_id
        decisions[decision_id] = {"decision": "accept", "task_id": task_id}
    print(task_id)


def reject(args):
    folder = round_path(args)
    candidate_from(folder, args.candidate)
    decision_id = f"{folder.name}/{args.candidate}"
    with database(args.project) as db:
        decisions = db.setdefault("task_decisions", {})
        previous = decisions.get(decision_id)
        if (previous and previous["decision"] != "reject") or any(
            task["source_round"] == folder.name and task["candidate_id"] == args.candidate
            for task in db["tasks"].values()
        ):
            raise ValueError("Candidate already has a task decision")
        decisions[decision_id] = {"decision": "reject"}
    candidates = read_json(folder / "candidates.json")
    for item in candidates:
        if item["id"] == args.candidate:
            item["status"] = "rejected"
    store(folder / "candidates.json", candidates)
    prune_plan(folder, {args.candidate}, backup=False)
    print(decision_id)


def export(args):
    """Export discovery records and optionally compute known-path equivalence classes."""
    task_id = checked_id(args.task_id)
    with database(args.project) as db:
        if not task_exists(db, task_id):
            raise ValueError(f"Unknown task {task_id}")
        task = db["tasks"].get(task_id)
        if task is None:
            task = read_json(ROOT / "tasks" / task_id / "config.json")
        paths = [path for path in db["paths"].values() if path["task_id"] == task_id]
    if args.seeds:
        for entry in read_json(args.seeds):
            if entry["task_id"] == task_id:
                for i, path in enumerate(entry["verified_paths"], 1):
                    paths.append({**path, "path_id": f"seed_{i}", "status": "verified"})
    output = {"task": task, "paths": paths}
    if args.environments:
        verified = [path for path in paths if path["status"] == "verified"]
        if not verified:
            raise ValueError("Environment grouping needs verified paths")
        dependencies = {path["path_id"]: set(path["apps"]) for path in verified}
        if len(dependencies) != len(verified):
            raise ValueError("Duplicate path identifiers")
        universe = sorted(set().union(*dependencies.values()))
        groups = {}
        for size in range(len(universe) + 1):
            for combination in combinations(universe, size):
                available = set(combination)
                feasible = tuple(sorted(pid for pid, apps in dependencies.items() if apps <= available))
                group = groups.setdefault(feasible, {"known_feasible_paths": feasible, "class_size": 0,
                                                      "available_apps": combination})
                group["class_size"] += 1
                if len(combination) > len(group["available_apps"]):
                    group["available_apps"] = combination
        output["environments"] = [
            {**group, "masked_apps": sorted(set(universe) - set(group["available_apps"]))}
            for group in groups.values()
        ]
    if args.output.exists():
        raise ValueError(f"Output already exists: {args.output}")
    store(args.output, output)
    print(args.output)


ROUND_FILES = {"candidates": "candidates.json", "matches": "matches.json", "tickets": "tickets.md"}


def open_round_file(args):
    path = round_path(args) / ROUND_FILES[args.file]
    if not path.is_file():
        raise ValueError(f"Round file does not exist: {path}")
    editor = shlex.split(os.environ.get("EDITOR") or "vim")
    if not editor:
        raise ValueError("EDITOR must name an editor")
    return subprocess.run([*editor, str(path.resolve())]).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path,
                        help="Project directory. Defaults to the project environment variable or the sole local project.")
    commands = parser.add_subparsers(dest="command", required=True)
    for operation in (expand, plan, ingest, review, match, progress, report, record_path, adopt, reject, export, register_seed):
        command = commands.add_parser(operation.__name__.replace("_", "-"))
        command.set_defaults(operation=operation)
        if operation not in (export, register_seed):
            command.add_argument("round")
        if operation in (expand, plan, ingest, match):
            command.add_argument("--response", type=Path)
        if operation is expand:
            command.add_argument("--task", action="append", default=[], help="Override automatic selection with a task ID; repeat to add seeds")
            command.add_argument("--seed-count", type=int, default=1, help="Maximum number of seeds to select automatically")
            command.add_argument("--inventory", type=Path, default=ROOT / "task_discovery/data/inventory.json")
        if operation is progress:
            command.add_argument("--verify", action="store_true", help="Record interactive end-to-end path results")
        if operation is plan:
            command.add_argument("--docs", type=Path)
        if operation is ingest:
            command.add_argument("ticket", nargs="?", help="Legacy single-ticket mode")
            command.add_argument("--lead-feedback", help="One reply for the entire lead list")
        if operation is review:
            command.add_argument("proposal", type=Path)
            command.add_argument("decision", choices=("accept", "yes", "no", "pending"))
            command.add_argument("--quote")
        if operation in (record_path, adopt, reject):
            command.add_argument("candidate")
        if operation is adopt:
            command.add_argument("task_id")
        if operation is record_path:
            command.add_argument("record", type=Path)
            command.add_argument("path_id")
        if operation is register_seed:
            command.add_argument("task")
            command.add_argument("--apps", nargs="+", required=True)
            command.add_argument("--mechanism", required=True)
            command.add_argument("--evidence", required=True)
        if operation is export:
            command.add_argument("task_id")
            command.add_argument("output", type=Path)
            command.add_argument("--seeds", type=Path)
            command.add_argument("--environments", action="store_true")
    open_command = commands.add_parser("open", help="Open a round file in your editor")
    open_command.add_argument("round")
    open_command.add_argument("file", choices=ROUND_FILES)
    open_command.set_defaults(operation=open_round_file)
    args = parser.parse_args()
    if args.project is None:
        project_env = os.environ.get("project")
        if project_env:
            args.project = ROOT / project_env
        else:
            projects = sorted(path.parent for path in HERE.glob("*/knowledge.json"))
            if len(projects) > 1:
                parser.error("Multiple local projects found. Set the project environment variable or use --project.")
            args.project = projects[0] if projects else HERE / "project"
    try:
        status = args.operation(args)
        if status:
            raise SystemExit(status)
    except (OSError, KeyError, ValueError, TypeError, EOFError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
