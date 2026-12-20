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
import capability_groups
import scheduler

PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+")
ID = re.compile(r"[A-Za-z0-9_-]+")
SCOPE = ("app", "operation", "input", "output", "conditions")
TASK_VARIATION_GUIDANCE = """只扩展出有独立用户需求的新任务：新增的操作、对象或约束必须源于实际使用场景，并实质改变用户想得到的结果。若去掉差异后，用户的目的和有用的交付结果仍然相同，就跳过该候选。"""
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
用自然语言说明各条路线需要的软件能力，随后由独立环节决定哪些能力需要实测。""" + "\n" + TASK_VARIATION_GUIDANCE
PLAN_PROMPT = """为已经生成的候选找必要的应用能力前提，从提供的能力事实中选匹配的记录。
返回 {"requirements":[...]}。每项包含 candidate_id、app（安装包名）、capability、
question、check、fact_id（已验证记录 ID 或 null）、lead_id（待验证记录 ID 或 null）。
capability 是一句能让人听懂、可以验证的自然语言描述。仅在文件格式、入口或保存位置
会影响结果时才在同一句话中保留这些条件。不要拆成对象、操作和输出。
共享前提使用同一能力描述。若引用已有的能或不能，使用该条的 ID，并复制它的 capability 原文。
若待验证线索与本次前提的应用、操作及约束一致，填写 lead_id 并复制其 capability 原文。仍须生成工单。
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
        capability_groups.sync(data, capability_text)
        yield data
        capability_groups.sync(data, capability_text)
        if "scheduler" in data:
            scheduler.reconcile(data, project)
            verified_tasks = {row["task_id"] for row in data["paths"].values()
                              if row["status"] == "verified" and task_exists(data, row["task_id"])}
            scheduler.sync_opportunities(data["scheduler"], verified_tasks, scheduler.positive_ids(data))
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


TASK_DIRECTIONS = {
    "object-transfer": "保留核心操作效果，迁移到另一类对象。解释迁移后的需求为何成立。",
    "capability-transfer": "保留主要对象类别，探索另一项有独立用途的操作。避免仅调整参数。",
    "scenario-intent": "从种子推断合理使用场景，提出同一场景中的独立需求。允许改变对象和操作。",
    "capability-to-task": "从给定能力描述联想能够独立成立的用户需求。能力可以是核心功能或前提。",
}
EXPAND_MODES = ("baseline", *TASK_DIRECTIONS, "capability-to-path", "task-to-path")
GOAL_PROMPT = """你负责生成单阶段任务目标。每条写 goal、initial_state、success_criteria、rationale。
任务种子必须逐字复制 seeds 中对应的 task_id 到 seed_id。只有能力种子使用 null。目标、初态和验收条件保持应用无关，
不得指定品牌、包名、应用私有位置或操作步骤。返回 {"tasks":[...]}，整轮最多三条。
已验证能力可用于联想，待验证线索只是假设。题目仍须另行搜索路径。没有合理任务时返回空列表。""" + "\n" + TASK_VARIATION_GUIDANCE
ROUTE_PROMPT = """你负责搜索完整的 Android 实现路径。只使用清单中的已安装应用包名。
检视已有路径，避免相同应用序列或仅追加无关应用。不要改动输入目标、初态或验收条件。
unverified_leads 是待验证线索，可以据此提议路线，但需注明未知前提。允许找不到合理路径。
对新任务，返回 {"routes":[{"goal_id":"G01","apps":[...],"mechanism":"...",
"basis":"...","check":"...","unknown":"..."}]}，每个 goal_id 最多一条完整路径。
对已有任务，使用 seed_id 替代 goal_id。seed_id 必须逐字复制 target_tasks 中的 task_id，
例如 task_06，不能填写 verified_paths 中的 path_id。整轮最多三条。
如果提供了驱动本次搜索的能力，解释它在完整路径中的作用，并将该能力所属应用列入 apps。"""
TARGET_PROMPT = """从任务索引中选择具体能力有望支持的已有任务。中间交接也可以相关。
只返回 {"task_ids":[...]}，最多三个。没有合理目标时返回空列表。"""


def task_context(db, task_id, paths):
    task = db["tasks"].get(task_id)
    if task is None:
        directory = ROOT / "tasks" / task_id
        task = read_json(directory / "config.json")
        workspace = directory / "workspace"
        files = sorted(path.relative_to(workspace).as_posix()
                       for path in workspace.rglob("*") if path.is_file())
        task = {**task, "initial_state": {"workspace_files": files},
                "success_criteria": task["success"]}
    return {"task_id": task_id, "goal": task["goal"], "initial_state": task["initial_state"],
            "success_conditions": task["success_criteria"], "verified_paths": paths}


def select_task_seeds(args, db, verified):
    selected = [f"task_{int(value):02}" if value.isdecimal() else checked_id(value)
                for value in args.task]
    if len(selected) != len(set(selected)):
        raise ValueError("Duplicate seed ID")
    if not selected:
        eligible = [task_id for task_id in verified if task_exists(db, task_id)]
        if not eligible:
            raise ValueError("No task with a confirmed route is available as a seed")
        previous = (read_json(prior) for prior in (args.project / "rounds").glob("*/context.json"))
        uses = Counter(seed["task_id"] for round_context in previous
                       if round_context.get("mode") != "capability-to-path"
                       for seed in round_context["seeds"])
        selected = sorted(eligible, key=lambda task_id: (uses[task_id], task_id))[:args.seed_count]
    for task_id in selected:
        if not task_exists(db, task_id) or task_id not in verified:
            raise ValueError(f"Seed {task_id} has no confirmed route")
    print(f"种子任务 {', '.join(selected)}")
    return [task_context(db, task_id, verified[task_id]) for task_id in selected]


def anonymous_text(text, apps):
    # Remove known names and package identifiers without changing the persisted facts.
    identities = {value for app in apps for value in (app["package"], app["name"]) if value}
    identities.update({"Google 相册", "Google Photos", "Chrome", "Simple Gallery", "Pocket Paint",
                       "Joplin", "Markor", "Collabora Office", "OsmAnd", "Google Maps", "Files"})
    pattern = "|".join(re.escape(name) for name in sorted(identities, key=lambda name: (-len(name), name)))
    return re.sub(pattern, "某应用", text, flags=re.IGNORECASE)


def goal_seeds(seeds, apps):
    """Prepare task-only inputs for goal generation."""
    return [{key: (anonymous_text(seed[key], apps) if isinstance(seed[key], str)
                   else json.loads(anonymous_text(json.dumps(seed[key], ensure_ascii=False), apps)))
             for key in ("task_id", "goal", "initial_state", "success_conditions")}
            for seed in seeds]


def generate_goals(args, folder, context, capability, knowledge):
    if capability:
        inputs = {"seed_id": None, "capability": capability["capability"]}
    else:
        inputs = {"seeds": goal_seeds(context["seeds"], context["apps"])}
    inputs.update(knowledge)
    raw = ask(folder, "goals", f"{GOAL_PROMPT}\n{TASK_DIRECTIONS[args.mode]}", inputs, args.response)
    goals = raw["tasks"]
    if not isinstance(goals, list) or len(goals) > 3:
        raise ValueError("Expected at most three task goals")
    seed_ids = {seed["task_id"] for seed in context["seeds"]} if not capability else {None}
    result = {}
    for index, goal in enumerate(goals, 1):
        seed_id = goal.get("seed_id")
        if seed_id is None and len(seed_ids) == 1:
            seed_id = next(iter(seed_ids))
        if seed_id not in seed_ids:
            raise ValueError(f"Unknown task goal seed {seed_id!r}; expected one of {sorted(map(str, seed_ids))}")
        nonempty(goal, "goal", "rationale")
        validate_task_spec(goal)
        result[f"G{index:02}"] = {"seed_id": seed_id, **{key: goal[key] for key in (
            "goal", "rationale", "initial_state", "success_criteria")}}
    return result


def generate_routes(args, folder, context, goals, capability, facts, leads):
    if not (goals or context["seeds"]):
        return []
    grounded = {"available_apps": context["apps"],
                "confirmed_capabilities": by_app(facts),
                "unverified_leads": by_app(leads)}
    if capability:
        grounded["source_capability"] = capability
    if goals:
        grounded["goals"] = goals
    else:
        grounded["target_tasks"] = context["seeds"]
    replay = args.routes_response if goals or args.mode == "capability-to-path" else args.response
    routes = ask(folder, "routes", ROUTE_PROMPT, grounded, replay)["routes"]
    if not isinstance(routes, list) or len(routes) > 3:
        raise ValueError("Expected at most three candidate routes")
    results = []
    used_goals = set()
    seeds = {seed["task_id"]: seed for seed in context["seeds"]}
    path_owners = {path["path_id"]: seed["task_id"] for seed in seeds.values()
                   for path in seed["verified_paths"]}
    for route in routes:
        if goals:
            goal_id = route["goal_id"]
            if goal_id not in goals or goal_id in used_goals:
                raise ValueError("Each generated goal can have at most one route")
            used_goals.add(goal_id)
            task = goals[goal_id]
            kind = "task_expansion"
        else:
            seed_id = route["seed_id"]
            if seed_id not in seeds:
                seed_id = path_owners.get(seed_id, seed_id)
            if seed_id not in seeds:
                raise ValueError(f"Unknown route target task {seed_id!r}; expected one of {', '.join(seeds)}")
            task = {"goal": seeds[seed_id]["goal"], "seed_id": seed_id}
            kind = "path_expansion"
        fields = {key: route[key] for key in ("apps", "mechanism", "basis", "check", "unknown")}
        if args.mode == "capability-to-path" and capability["app"] not in fields["apps"]:
            print(f"跳过 {seed_id} 的候选路径：未使用来源能力所属应用 {capability['app']}。")
            continue
        results.append({**task, **fields, "type": kind})
    return results


def expand(args):
    if args.seed_count < 1:
        raise ValueError("--seed-count must be positive")
    uses_capability = args.mode.startswith("capability-to-")
    if uses_capability != bool(args.capability):
        raise ValueError("Use --capability with capability-to-task or capability-to-path only")
    if uses_capability and args.task:
        raise ValueError("Capability modes take a capability seed and select their own task targets")
    if args.routes_response and args.mode in {"baseline", "task-to-path"}:
        raise ValueError("This mode takes a single --response")
    folder = getattr(args, "output_dir", None) or args.project / "rounds" / checked_id(args.round)
    if (folder / "candidates.json").exists() or (folder / "schedule.json").exists():
        raise ValueError("This round already has candidates; choose a new round ID")
    context = build_context(None, args.inventory, (), seed_records=[], allow_empty=True)
    context.pop("previous_rounds", None)
    context.pop("confirmed_updates", None)
    available = {app["package"] for app in context["apps"]}
    capability = None
    with database(args.project) as db:
        if not getattr(args, "output_dir", None) and args.round in db.get("scheduler", {}).get("batches", {}):
            raise ValueError("This round is reserved by schedule")
        verified = {}
        for path in db["paths"].values():
            if path["status"] == "verified":
                verified.setdefault(path["task_id"], []).append(path)
        facts = {key: item for key, item in db["capabilities"].items()
                 if capability_text(item)["app"] in available}
        leads = {key: item for key, item in db["leads"].items()
                 if key not in facts and capability_text(item)["app"] in available}
        goal_knowledge = capability_groups.goal_context(db["capability_groups"], facts, leads)
        if uses_capability:
            item = facts.get(args.capability)
            if not item or item["verdict"] != "yes":
                raise ValueError("Choose a positively verified capability for an installed app")
            capability = {"id": args.capability, **capability_text(item),
                          "verdict": item["verdict"], "sources": item.get("sources", [])}
        else:
            context["seeds"] = select_task_seeds(args, db, verified)
        targets = {}
        if args.mode == "capability-to-path":
            target_ids = {path.parent.name for path in (ROOT / "tasks").glob("task_*/config.json")}
            target_ids.update(db["tasks"])
            targets = {task_id: task_context(db, task_id, verified.get(task_id, []))
                       for task_id in sorted(target_ids)}
    folder.mkdir(parents=True, exist_ok=True)
    context["mode"] = args.mode
    if args.mode == "baseline":
        originals = ask(folder, "expand", DISCOVERY_PROMPT, context, args.response)["candidates"]
    elif args.mode in TASK_DIRECTIONS:
        goals = generate_goals(args, folder, context, capability, goal_knowledge)
        originals = generate_routes(args, folder, context, goals, capability, facts, leads) if goals else []
    else:
        if args.mode == "capability-to-path":
            index = [{key: target[key] for key in ("task_id", "goal", "success_conditions")}
                     for target in targets.values()]
            selected = ask(folder, "targets", TARGET_PROMPT,
                           {"capability": capability, "tasks": index}, args.response)["task_ids"]
            if (not isinstance(selected, list) or len(selected) > 3 or len(set(selected)) != len(selected)
                    or any(task_id not in targets for task_id in selected)):
                raise ValueError("Expected up to three distinct existing task IDs")
            context["seeds"] = [targets[task_id] for task_id in selected]
        originals = generate_routes(args, folder, context, {}, capability, facts, leads)
    for item in originals:
        if isinstance(item.get("check"), (dict, list)) and item["check"]:
            item["check"] = json.dumps(item["check"], ensure_ascii=False)
    candidates = candidates_from(json.dumps({"candidates": originals}), context,
                                 allow_unseeded_tasks=args.mode == "capability-to-task")
    for candidate, original in zip(candidates, originals):
        origin = {"mode": args.mode}
        if capability:
            origin["capability_id"] = args.capability
        elif candidate["seed_id"]:
            origin["task_id"] = candidate["seed_id"]
        candidate["origin"] = origin
        if candidate["type"] == "task_expansion":
            validate_task_spec(original)
            candidate.update({key: original[key] for key in ("initial_state", "success_criteria")})
            if "rationale" in original:
                candidate["rationale"] = original["rationale"]
    if capability:
        context["capability_id"] = args.capability
    store(folder / "context.json", context)
    store(folder / "candidates.json", candidates)
    print(folder / "candidates.json")


def schedule(args):
    """Preview or execute one weighted, multi-expansion round."""
    if args.budget < 1:
        raise ValueError("--budget must be positive")
    round_id = checked_id(args.round)
    folder = args.project / "rounds" / round_id
    inventory = build_context(None, args.inventory, (), seed_records=[], allow_empty=True)["apps"]
    available = {app["package"] for app in inventory}
    with database(args.project) as db:
        state = db.setdefault("scheduler", {"opportunities": {}, "batches": {},
                                            "seen_positive": sorted(scheduler.positive_ids(db)),
                                            "recoveries": []})
        scheduler.reconcile(db, args.project)
        batch = state["batches"].get(round_id)
        if batch is None:
            if (folder / "candidates.json").exists():
                raise ValueError("This round already has manually generated candidates")
            tasks = {path["task_id"] for path in db["paths"].values()
                     if path["status"] == "verified" and task_exists(db, path["task_id"])}
            capabilities = {key for key in scheduler.positive_ids(db)
                            if capability_text(db["capabilities"][key])["app"] in available}
            legal = scheduler.sync_opportunities(state, tasks, capabilities)
            batch = scheduler.draw(state, legal, args.budget, args.random_seed or round_id)
            if args.run and batch["jobs"]:
                state["batches"][round_id] = batch
    print(f"{round_id} · 随机种子 {batch['random_seed']} · 选中 {len(batch['jobs'])} 个组合")
    for job in batch["jobs"]:
        print(f"{job['id']}  {job['mode']}  {job['seed']}  权重 {job['weight'] / 100:.2f}")
    if not args.run or not batch["jobs"]:
        return
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".schedule.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with database(args.project) as db:
            batch = db["scheduler"]["batches"][round_id]
        if batch["published"]:
            print(folder / "candidates.json")
            return
        if (folder / "candidates.json").exists() and not (folder / "schedule.json").exists():
            raise ValueError("This round already has manually generated candidates")
        store(folder / "schedule.json", batch)
        return execute_batch(args, folder, batch, inventory)


def execute_batch(args, folder, batch, inventory):
    attempts = []
    failures = {}
    for job in batch["jobs"]:
        output = folder / "expansions" / job["id"]
        mode = job["mode"]
        capability = job["seed"] if mode in scheduler.CAPABILITY_MODES else None
        if not (output / "candidates.json").exists():
            try:
                expand(argparse.Namespace(
                    project=args.project, round=args.round, mode=mode, capability=capability,
                    task=[] if capability else [job["seed"]], seed_count=1, inventory=args.inventory,
                    response=None, routes_response=None, output_dir=output,
                ))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
                failures[job["id"]] = str(exc)
                print(f"{job['id']} 扩展失败：{exc}")
                continue
        attempts.append((job["id"], read_json(output / "context.json"),
                         read_json(output / "candidates.json")))

    seeds, candidates, assignments = scheduler.merge_attempts(attempts)
    store(folder / "context.json", {"mode": "scheduled", "apps": inventory, "seeds": seeds})
    store(folder / "candidates.json", candidates)
    with database(args.project) as db:
        stored = db["scheduler"]["batches"][args.round]
        for job in stored["jobs"]:
            if job["id"] in failures:
                job.update(status="system_failed", error=failures[job["id"]])
            else:
                job.update(status="waiting", candidate_ids=assignments[job["id"]])
        stored["published"] = True
    print(folder / "candidates.json")
    if failures:
        print(f"{len(failures)} 个组合调用失败，权重未扣减。")
    if not attempts:
        return 1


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
    needs_match = (context.get("mode", "baseline") != "baseline"
                   or any(item["type"] == "task_expansion" for item in candidates))
    if candidates and needs_match and not (folder / "matches.json").exists():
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
        fact_id = item.get("fact_id")
        lead_id = item.get("lead_id")
        if fact_id and lead_id:
            raise ValueError("A requirement can cite either a fact or a lead")
        key = fact_id or lead_id
        if key:
            records = facts if fact_id else leads
            if key not in records or capability_text(records[key]) != spec:
                raise ValueError("Referenced capability must have the same app and wording")
        else:
            key = next((record_id for record_id, record in {**leads, **facts}.items()
                        if capability_text(record) == spec), capability_id(spec))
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
                pending = db["leads"].pop(key, {})
                db["capabilities"][key] = {
                    **(old or {}), **capability_text(ticket), "verdict": verdict,
                    "sources": sorted(set((old or {}).get("sources", []) + [source])),
                }
                if pending.get("sources"):
                    db["capabilities"][key]["observations"] = pending["sources"]
        known = {capability_id(capability_text(item)): key for group in ("leads", "capabilities")
                 for key, item in db[group].items()}

    leads = {}
    for item in extracted:
        spec = capability_text(item)
        ticket_id = item["ticket_id"]
        nonempty(item, "quote")
        if ticket_id not in extras or item["quote"] not in extras[ticket_id] or spec["app"] not in available:
            raise ValueError("A lead must cite an extra observation and name an installed app")
        key = capability_id(spec)
        row = leads.setdefault(key, {"id": f"L{len(leads)+1:02}", **spec, "sources": []})
        record = {"decision": f"{folder.name}/{ticket_id}", "quote": item["quote"]}
        if record not in row["sources"]:
            row["sources"].append(record)

    for key, (verdict, _) in results.items():
        print(f"{key}  " + {"yes": "能", "no": "不能", None: "待确认"}[verdict])
    if not leads:
        print("没有新的待定能力。")
        return
    kept = rejected = 0
    new_rows = [row for key, row in leads.items() if key not in known]
    discarded = rejected_leads(folder, new_rows, args.lead_feedback) if args.lead_feedback and new_rows else set()
    for key, row in leads.items():
        spec = {field: value for field, value in row.items() if field != "id"}
        if key in known:
            with database(args.project) as db:
                capability_groups.add_observation(db, known[key], spec, None, capability_text)
            continue
        if row["id"] in discarded:
            rejected += 1
            continue
        group_id = None
        if args.lead_feedback is None:
            try:
                keep, group_id = choose_capability_group(args.project, row)
            except (EOFError, KeyboardInterrupt):
                print("\n已停止，尚未确认的条目不会入库。")
                break
            if not keep:
                rejected += 1
                continue
        with database(args.project) as db:
            capability_groups.add_observation(db, key, spec, group_id, capability_text)
        kept += 1
    print(f"保留待定能力 {kept} 条，丢弃 {rejected} 条。")


def choose_capability_group(project, row):
    print(f"{row['id']}  {row['app']}  {row['capability']}")
    for source in row["sources"]:
        print(f"     来源 {source['decision']}，引用片段：{source['quote']}")
    with database(project) as db:
        groups, facts, leads = (db[key] for key in ("capability_groups", "capabilities", "leads"))
    query = row["capability"]
    records = {**leads, **facts}
    labels = {"verified": "已验证", "unverified": "待验证", "negative": "已有否定结论"}
    while True:
        matches = capability_groups.search(query, groups, records, capability_text)
        if not matches:
            print("没有检索到相近条目。")
        for index, key in enumerate(matches, 1):
            group = groups[key]
            label = labels[capability_groups.group_status(group, facts, leads)]
            owners = sorted({capability_text(records[member])["app"] for member in group["members"]
                             if member in records})
            print(f"  {index}. {group['description']}（{label}，{key}）")
            print(f"     已关联应用 {'、'.join(owners)}")
        answer = input("编号归并 / y 新建 / n 丢弃 / /关键词 搜索 ").strip()
        if answer.lower() in {"y", "n"}:
            return answer.lower() == "y", None
        if answer in groups:
            return True, answer
        if answer in {str(number) for number in range(1, len(matches) + 1)}:
            return True, matches[int(answer) - 1]
        if answer.startswith("/") and answer[1:].strip():
            query = answer[1:].strip()
        else:
            print("请输入列表编号、能力组编号、y、n 或 /关键词。")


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
    if (folder / "schedule.json").exists():
        with database(args.project):
            pass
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
        seed = seeds.get(candidate["seed_id"])
        existing_task = candidate["type"] == "path_expansion"
        initial = seed["initial_state"] if existing_task else candidate["initial_state"]
        criteria = seed["success_conditions"] if existing_task else candidate["success_criteria"]
        source = candidate.get("origin", {}).get("capability_id") or candidate["seed_id"]
        print(f"\n{cid} · {'替代路径' if existing_task else '新任务候选'} · 来源 {source}")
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
        if answer == "y" and not existing_task:
            while (decision := input("收录新任务？[y/n/s 暂缓] ").strip().lower()) not in {"y", "n", "s"}:
                print("请输入 y、n 或 s。")
            if decision == "n":
                reject(argparse.Namespace(project=args.project, round=args.round, candidate=cid,
                                          verified_evidence=evidence))
                continue
            if decision == "y" and adopt_verified_record(args.project, folder, candidate, record):
                continue
        with database(args.project) as db:
            require_unblocked(folder, cid, db)
            if f"{folder.name}/{cid}" in db.get("task_decisions", {}):
                raise ValueError("Candidate already has a task decision")
            if identifier in db["paths"]:
                raise ValueError(f"Path ID already in use: {identifier}")
            db["paths"][identifier] = record
        if answer == "y" and not existing_task:
            print(f"已记录 {identifier}，实测通过，待采纳。")
        else:
            print(f"已记录 {identifier}，实测{'通过' if answer == 'y' else '失败'}。")


def adopt_verified_record(project, folder, candidate, record):
    while True:
        requested = input("正式任务编号（留空暂缓采纳） ").strip()
        if not requested:
            return False
        if not ID.fullmatch(requested):
            print("任务编号只能包含英文字母、数字、下划线和连字符。")
            continue
        with database(project) as db:
            if requested in db["tasks"] or task_exists(db, requested):
                print(f"任务编号 {requested} 已使用。")
                continue
            if record["path_id"] in db["paths"]:
                raise ValueError(f"Path ID already in use: {record['path_id']}")
            db["paths"][record["path_id"]] = record
            adopt_candidate(db, folder, candidate, requested)
        print(f"已采纳 {requested}，验证路径 {record['path_id']}。")
        return True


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


def adopt_candidate(db, folder, candidate, task_id):
    cid = candidate["id"]
    if candidate["type"] != "task_expansion":
        raise ValueError("Only new task candidates can be adopted")
    if not (folder / "matches.json").is_file():
        raise ValueError("Generate the post-discovery matching suggestions first")
    if cid in matched_candidates(folder):
        raise ValueError("Candidate matches an existing task")
    task = {key: candidate[key] for key in ("goal", "initial_state", "success_criteria")}
    decision_id = f"{folder.name}/{cid}"
    decisions = db.setdefault("task_decisions", {})
    if decision_id in decisions:
        raise ValueError("Candidate already has a task decision")
    require_unblocked(folder, cid, db)
    paths = [path for path in db["paths"].values()
             if path["source_round"] == folder.name and path["candidate_id"] == cid
             and path["task_id"] in (cid, task_id)
             and path["status"] == "verified"
             and path["initial_state"] == task["initial_state"]
             and path["success_criteria"] == task["success_criteria"]]
    if not paths:
        raise ValueError("Record an end-to-end verified path with the adopted initial state and criteria")
    if task_exists(db, task_id):
        raise ValueError("Task ID already exists; use record-path to add to an existing task")
    if any(t["source_round"] == folder.name and t["candidate_id"] == cid
           for t in db["tasks"].values()):
        raise ValueError("Candidate already adopted")
    db["tasks"][task_id] = {
        **task, "task_id": task_id,
        "source_round": folder.name, "candidate_id": cid,
    }
    for path in paths:
        path["task_id"] = task_id
    decisions[decision_id] = {"decision": "accept", "task_id": task_id}


def adopt(args):
    folder = round_path(args)
    candidate = candidate_from(folder, args.candidate)
    task_id = checked_id(args.task_id)
    with database(args.project) as db:
        adopt_candidate(db, folder, candidate, task_id)
    print(task_id)


def reject(args):
    folder = round_path(args)
    candidate = candidate_from(folder, args.candidate)
    decision_id = f"{folder.name}/{args.candidate}"
    with database(args.project) as db:
        decisions = db.setdefault("task_decisions", {})
        previous = decisions.get(decision_id)
        if (previous and previous["decision"] != "reject") or any(
            task["source_round"] == folder.name and task["candidate_id"] == args.candidate
            for task in db["tasks"].values()
        ):
            raise ValueError("Candidate already has a task decision")
        verified_evidence = getattr(args, "verified_evidence", None)
        decisions[decision_id] = {"decision": "reject", **(previous or {})}
        if candidate["type"] == "task_expansion":
            for path_id, path in list(db["paths"].items()):
                if (path["source_round"] == folder.name and path["candidate_id"] == args.candidate
                        and path["task_id"] == args.candidate and path["status"] == "verified"):
                    verified_evidence = verified_evidence or path["evidence"]
                    del db["paths"][path_id]
        if verified_evidence is not None:
            decisions[decision_id].update(path_status="verified", evidence=verified_evidence)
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
    for operation in (expand, plan, ingest, review, match, progress, report, record_path, adopt, reject, export, register_seed, schedule):
        command = commands.add_parser(operation.__name__.replace("_", "-"))
        command.set_defaults(operation=operation)
        if operation not in (export, register_seed):
            command.add_argument("round")
        if operation in (expand, plan, ingest, match):
            command.add_argument("--response", type=Path)
        if operation is expand:
            command.add_argument("--mode", choices=EXPAND_MODES, default="baseline")
            command.add_argument("--capability", help="Verified capability ID for a capability-driven mode")
            command.add_argument("--routes-response", type=Path, help="Replay the separate route-search response")
            command.add_argument("--task", action="append", default=[], help="Override automatic selection with a task ID; repeat to add seeds")
            command.add_argument("--seed-count", type=int, default=1, help="Maximum number of seeds to select automatically")
            command.add_argument("--inventory", type=Path, default=ROOT / "task_discovery/data/inventory.json")
        if operation is schedule:
            command.add_argument("--budget", type=int, default=4, help="Maximum number of expansion combinations")
            command.add_argument("--random-seed", help="Sampling seed (defaults to the round ID)")
            command.add_argument("--run", action="store_true", help="Execute the sampled batch")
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
