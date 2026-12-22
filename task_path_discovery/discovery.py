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
import scheduler

PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+")
ID = re.compile(r"[A-Za-z0-9_-]+")
SCOPE = ("app", "operation", "input", "output", "conditions")
TASK_REJECT_REASONS = ("unclear", "near_variant", "unnatural", "impossible", "out_of_scope")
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
PLAN_PROMPT = """为已经生成的候选找必要的应用能力前提，优先复用提供的能力事实和待验证线索。
返回 {"requirements":[...]}。每项包含 candidate_id、app（安装包名）、capability、
question、check、fact_id（已验证记录 ID 或 null）、lead_id（待验证记录 ID 或 null）。

capability 写应用一般能完成的、可跨任务复用的能力，不写只属于当前任务的实例。
把源文件名、具体子目录、数量、像素尺寸等本次参数放进 question 和 check；
只有真正限制能力是否成立的条件（输入输出格式、离线要求、权限等）才保留在 capability 中。
不要为了抽象而扩大已验证范围：只确认过“复制到 workspace”，不等于确认了“复制到任意目录”。

已有能或不能的 fact_id 覆盖本次的一般能力和适用范围时，直接填该 ID；不要因为具体目录、
文件名或措辞不同，就把同一能力另建一条。引用 fact_id 时，capability 仍必须是一般能力描述，
但不必复制旧记录原文；程序以 fact_id 对应记录为准，本次实例细节写在 question/check。
待验证线索覆盖本次需求时，直接填 lead_id 并沿用该线索的 capability 原文，仍须生成共享工单。
如果只是相似、不能确定已有记录是否覆盖，就令 fact_id 和 lead_id 为 null，提出新的能力验证，
不要硬引用，也不要假设它已经成立。fact_id 和 lead_id 只能来自输入提供的记录，且应用必须相同。
共享的未知前提使用同一条 capability 描述和同一个 ID。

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

TASK_MATCH_PROMPT = """候选任务目标已经生成，路径还没有搜索。先只判断每个目标与已有任务、
本轮更早保留的目标之间是什么关系，再决定是否进入路径搜索。
不要判断能不能实现，不要考虑应用能力、可用应用或可能的路线。

返回 {"decisions":[{"goal_id":"G01","relation":"duplicate|near_variant|new|uncertain",
"matched_task_id":null,"matched_goal_id":null,"reason":"..."}]}。每个 goal_id 恰好一条。

- duplicate：目标、初态和成功结果实质相同，只是措辞或无关紧要的表述不同。
- near_variant：去掉不必要的细节后，用户想要的结果还是同一个任务模板。像素尺寸、颜色、文件名、
  保存目录、输出格式、是否保留原文件、多一个可选约束等，常只是模板内的细节变化。不要因为字面上
  不完全相同就放行。
- new：对象、操作、期望结果或必要约束有实质变化，用户会把它当作一件不同的需求。
- uncertain：不能有把握地区分上述情况。

duplicate 和 near_variant 必须指出 matched_task_id 或 matched_goal_id 恰好一个：
前者来自 catalog，后者来自本次 goals 中更早编号的目标。new 和 uncertain 的这两个字段都为 null。
new 也要写清楚为什么不是仅增加或更换细节。只返回判断，不修订候选。"""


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
        data.pop("capability_groups", None)
        yield data
        if "scheduler" in data:
            scheduler.reconcile(data, project)
            scheduler.sync_opportunities(data["scheduler"], seed_task_ids(data),
                                         scheduler.positive_ids(data))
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
CAPABILITY_TO_TASK_STYLE = """以下只是已有任务的表达风格示例，不是本轮要生成的任务；只模仿它们的简洁程度和粒度，不要照抄对象、素材或约束：
- 请告诉我 workspace 中图片 202211111111.png 的拍摄日期和时间，精确到分钟，并用 JSON 格式回答。
- 请告诉我 workspace 目录下的文件 note.txt 中的总单词数是多少，用 JSON 格式回答。
- 将 workspace 目录下的文件 note.txt 中的内容以 .pdf 的格式导出到原目录。
- 将 workspace 中的 jan.csv 和 feb.csv 中的内容按顺序合并为 sum.csv 并保存到原目录。
- 开启暗色模式。

能力种子模式的具体风格要求：
- 优先写成普通用户会直接提出的一两句简洁请求，讲清目标、必要输入和结果即可。
- "源于实际使用场景"不要求编造人物、职业、赛事、课程、拍摄计划或项目背景；只写理解或验收这个需求所必需的最少事实。
- 不要为了显得完整、新颖或可验收，额外增加复杂的时间表、统计规则、多步流程或交付物。
- 如果一种需求只能靠编写这些非必要细节才成立，或只是把示例换个说法，就少提或返回空列表，不要为凑满三条扩写故事。"""
EXPAND_MODES = ("baseline", *TASK_DIRECTIONS, "capability-to-path", "task-to-path")
GOAL_PROMPT = """你负责生成单阶段任务目标。每条写 goal、initial_state、success_criteria、rationale。
任务种子必须逐字复制 seeds 中对应的 task_id 到 seed_id。只有能力种子使用 null。目标、初态和验收条件保持应用无关，
不得指定品牌、包名、应用私有位置或操作步骤。返回 {"tasks":[...]}，整轮最多三条。
已验证能力可用于联想，待验证线索只是假设。题目仍须另行搜索路径。没有合理任务时返回空列表。""" + "\n" + TASK_VARIATION_GUIDANCE
ROUTE_PROMPT = """你负责搜索完整的 Android 实现路径。只使用清单中的已安装应用包名。
检视已有路径，避免相同应用序列或仅追加无关应用。不要改动输入目标、初态或验收条件。
unverified_leads 是待验证线索，可以据此提议路线，但需注明未知前提。允许找不到合理路径。
对新任务，返回 {"routes":[{"goal_id":"G01","apps":[...],"mechanism":"...",
"basis":"...","check":"...","unknown":"..."}]}；同一个 goal_id 可以有多条不同的完整路径。
对已有任务，使用 seed_id 替代 goal_id。seed_id 必须逐字复制 target_tasks 中的 task_id，
例如 task_06，不能填写 verified_paths 中的 path_id。整轮最多三条。
如果提供了驱动本次搜索的能力，解释它在完整路径中的作用，并将该能力所属应用列入 apps。

routes 整轮最多三条。对同一个目标，如果确实存在两条或三条在应用集合或关键能力链上实质不同的
完整路径，请在同一次返回的 routes 中尽可能一次全部列出（最多三条），不要每轮只给一条；
若确实只有一条可信路径，就只列这一条。不要靠改顺序、重复往返或增加无关步骤凑数量。
每个目标可以有一条或多条 routes，也可以在没有可信完整路径时放一条 no_path，但同一个目标不能
同时出现在两边。没有可信路径时，不要为了凑路线而添加无关应用；把它放进 no_path，并写明原因。返回：
{"routes":[...],"no_path":[{"goal_id":"G02","reason":"...",
"blocking_requirements":["应用包名和待验证的前提；如果没有可具体指出的前提，写空列表"]}]}。
对已有任务，no_path 的条目也使用 seed_id 代替 goal_id。blocking_requirements 只是待验证假设，
不是已经证实的能力结论。全部没有合适路径时 routes 为空列表。"""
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


def seed_task_ids(db):
    """Every task in the bank or adopted task store can seed exploration."""
    return ({path.parent.name for path in (ROOT / "tasks").glob("task_*/config.json")}
            | set(db["tasks"]))


def select_task_seeds(args, db, verified):
    selected = [f"task_{int(value):02}" if value.isdecimal() else checked_id(value)
                for value in args.task]
    if len(selected) != len(set(selected)):
        raise ValueError("Duplicate seed ID")
    if not selected:
        eligible = sorted(seed_task_ids(db))
        if not eligible:
            raise ValueError("No accepted task is available as a seed")
        previous = (read_json(prior) for prior in (args.project / "rounds").glob("*/context.json"))
        uses = Counter(seed["task_id"] for round_context in previous
                       if round_context.get("mode") != "capability-to-path"
                       for seed in round_context["seeds"])
        selected = sorted(eligible, key=lambda task_id: (uses[task_id], task_id))[:args.seed_count]
    for task_id in selected:
        if task_id not in seed_task_ids(db):
            raise ValueError(f"Unknown task seed: {task_id}")
    print(f"种子任务 {', '.join(selected)}")
    return [task_context(db, task_id, verified.get(task_id, [])) for task_id in selected]


GOAL_APP_ALIASES = (
    "Google 相册", "Google Photos", "Google 地图", "Google Maps", "Google 助理",
    "Google 文件极客", "Google 文件", "Google Drive", "Google Docs", "Google Sheets",
    "Chrome", "Simple Gallery", "SimpleGallergy", "Pocket Paint", "Joplin", "Markor",
    "Collabora Office", "OsmAnd", "Gmail",
)


def goal_identity_names(apps):
    """Names that must not be visible to the task-goal call."""
    names = {value for app in apps for value in (app.get("package"), app.get("name")) if value}
    names.update(GOAL_APP_ALIASES)
    return names


def identity_pattern(name):
    escaped = re.escape(name)
    if name and name[0].isascii() and (name[0].isalnum() or name[0] == "_"):
        escaped = r"(?<![A-Za-z0-9_])" + escaped
    if name and name[-1].isascii() and (name[-1].isalnum() or name[-1] == "_"):
        escaped += r"(?![A-Za-z0-9_])"
    return escaped


def anonymous_text(text, apps):
    """Replace app identities in the ephemeral goal-generation view only."""
    identities = goal_identity_names(apps)
    pattern = "|".join(identity_pattern(name)
                       for name in sorted(identities, key=lambda name: (-len(name), name)))
    return re.sub(pattern, "某应用", text, flags=re.IGNORECASE)


def anonymous_goal_value(value, apps):
    if isinstance(value, str):
        return anonymous_text(value, apps)
    if isinstance(value, list):
        return [anonymous_goal_value(item, apps) for item in value]
    if isinstance(value, dict):
        return {key: anonymous_goal_value(item, apps) for key, item in value.items()}
    return value


def assert_anonymous_goal_input(payload, apps):
    """Fail closed if a known app identity still reaches task-goal generation."""
    rendered = json.dumps(payload, ensure_ascii=False)
    leaked = sorted(name for name in goal_identity_names(apps)
                    if re.search(identity_pattern(name), rendered, flags=re.IGNORECASE))
    if leaked:
        raise ValueError("App identity leaked into task-goal input: " + ", ".join(leaked))


def goal_seeds(seeds, apps):
    """Prepare task-only inputs for goal generation."""
    return [{key: (anonymous_text(seed[key], apps) if isinstance(seed[key], str)
                   else json.loads(anonymous_text(json.dumps(seed[key], ensure_ascii=False), apps)))
             for key in ("task_id", "goal", "initial_state", "success_conditions")}
            for seed in seeds]


def generate_goals(args, folder, context, capability, knowledge):
    if capability:
        inputs = {"seed_id": None,
                  "capability": anonymous_text(capability["capability"], context["apps"])}
    else:
        inputs = {"seeds": goal_seeds(context["seeds"], context["apps"])}
    inputs.update(anonymous_goal_value(knowledge, context["apps"]))
    assert_anonymous_goal_input(inputs, context["apps"])
    prompt = f"{GOAL_PROMPT}\n{TASK_DIRECTIONS[args.mode]}"
    if args.mode == "capability-to-task":
        prompt += "\n\n" + CAPABILITY_TO_TASK_STYLE
    raw = ask(folder, "goals", prompt, inputs, args.response)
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


def task_catalog(db):
    """Compact, path-free task index used by task-level matching."""
    catalog = []
    for path in sorted((ROOT / "tasks").glob("task_*/config.json")):
        task = read_json(path)
        workspace = path.parent / "workspace"
        files = sorted(item.relative_to(workspace).as_posix()
                       for item in workspace.rglob("*") if item.is_file())
        catalog.append({
            "task_id": task["task_id"], "goal": task["goal"],
            "initial_state": {"workspace_files": files},
            "success_criteria": task["success"], "source": "task_bank",
        })
    for task in db["tasks"].values():
        catalog.append({
            "task_id": task["task_id"], "goal": task["goal"],
            "initial_state": task["initial_state"],
            "success_criteria": task["success_criteria"], "source": "adopted",
        })
    return catalog


def validate_task_screen(raw, goals, catalog):
    """Validate the pre-path task relation labels and verify their references."""
    if not isinstance(raw, dict) or not isinstance(raw.get("decisions"), list):
        raise ValueError("Expected a task-screen decisions array")
    goal_ids = list(goals)
    goal_index = {goal_id: index for index, goal_id in enumerate(goal_ids)}
    catalog_ids = {row["task_id"] for row in catalog}
    decisions = raw["decisions"]
    seen = set()
    for item in decisions:
        goal_id = item.get("goal_id")
        if goal_id not in goals or goal_id in seen:
            raise ValueError(f"Expected exactly one task-screen decision per goal: {goal_id!r}")
        seen.add(goal_id)
        relation = item.get("relation")
        if relation not in {"duplicate", "near_variant", "new", "uncertain"}:
            raise ValueError(f"Unknown task relation for {goal_id}: {relation!r}")
        nonempty(item, "reason")
        matched_task = item.get("matched_task_id")
        matched_goal = item.get("matched_goal_id")
        if matched_task is not None and matched_task not in catalog_ids:
            raise ValueError(f"Unknown matched task for {goal_id}: {matched_task!r}")
        if matched_goal is not None:
            if matched_goal not in goal_index or goal_index[matched_goal] >= goal_index[goal_id]:
                raise ValueError(f"Matched goal must be an earlier goal in this batch: {matched_goal!r}")
        if relation in {"duplicate", "near_variant"}:
            if (matched_task is None) == (matched_goal is None):
                raise ValueError(f"{relation} needs exactly one matched task or earlier goal")
        elif matched_task is not None or matched_goal is not None:
            raise ValueError(f"{relation} must not claim a duplicate reference")
    if seen != set(goal_ids):
        raise ValueError("Task screen must return one decision for every generated goal")
    return decisions


def screen_goals(args, folder, goals, catalog):
    """Run the relation-only gate after task generation and before route search."""
    payload = {
        "goals": {goal_id: {key: goal[key] for key in
                            ("goal", "initial_state", "success_criteria")}
                  for goal_id, goal in goals.items()},
        "catalog": catalog,
    }
    raw = ask(folder, "task_match", TASK_MATCH_PROMPT, payload,
              getattr(args, "task_match_response", None))
    return validate_task_screen(raw, goals, catalog)


def route_targets(route, goals, seeds, path_owners):
    """Normalize a route's target, accepting path IDs for task-to-path replies."""
    if goals:
        goal_id = route.get("goal_id")
        if goal_id not in goals:
            raise ValueError(f"Unknown generated goal target: {goal_id!r}")
        return goal_id, goals[goal_id], "task_expansion"
    seed_id = route.get("seed_id")
    if seed_id not in seeds:
        seed_id = path_owners.get(seed_id, seed_id)
    if seed_id not in seeds:
        raise ValueError(f"Unknown route target task {seed_id!r}; expected one of {', '.join(seeds)}")
    return seed_id, {"goal": seeds[seed_id]["goal"], "seed_id": seed_id}, "path_expansion"


def generate_routes(args, folder, context, goals, capability, facts, leads):
    if not (goals or context["seeds"]):
        return [], []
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
    raw = ask(folder, "routes", ROUTE_PROMPT, grounded, replay)
    routes = raw.get("routes", [])
    if not isinstance(routes, list) or len(routes) > 3:
        raise ValueError("Expected at most three candidate routes")
    declined = raw.get("no_path", [])
    if not isinstance(declined, list):
        raise ValueError("Expected no_path to be a list")
    results = []
    outcomes = []
    seen_routes = set()
    declined_targets = set()
    seeds = {seed["task_id"]: seed for seed in context["seeds"]}
    targets = set(goals) if goals else set(seeds)
    path_owners = {path["path_id"]: seed["task_id"] for seed in seeds.values()
                   for path in seed["verified_paths"]}

    for route in routes:
        target, task, kind = route_targets(route, goals, seeds, path_owners)
        fields = {key: route[key] for key in ("apps", "mechanism", "basis", "check", "unknown")}
        if args.mode == "capability-to-path" and capability["app"] not in fields["apps"]:
            outcomes.append({
                "target_type": "goal" if goals else "task", "target_id": target,
                "status": "source_app_not_used",
                "reason": f"路线未使用来源能力所属应用 {capability['app']}",
            })
            print(f"跳过 {target} 的候选路径：未使用来源能力所属应用 {capability['app']}。")
            continue
        seen_routes.add(target)
        outcomes.append({"target_type": "goal" if goals else "task", "target_id": target,
                         "status": "route_proposed"})
        candidate = {**task, **fields, "type": kind}
        if goals:
            candidate["goal_id"] = target
        results.append(candidate)

    for item in declined:
        target, _, _ = route_targets(item, goals, seeds, path_owners)
        if target in seen_routes or target in declined_targets:
            raise ValueError("A target cannot have both routes and no_path, or more than one no_path entry")
        declined_targets.add(target)
        nonempty(item, "reason")
        blockers = item.get("blocking_requirements", [])
        if not isinstance(blockers, list) or any(not isinstance(entry, str) or not entry.strip()
                                                 for entry in blockers):
            raise ValueError("blocking_requirements must be a list of non-empty strings")
        outcomes.append({
            "target_type": "goal" if goals else "task", "target_id": target,
            "status": "no_path", "reason": item["reason"], "blocking_requirements": blockers,
        })

    # Older replay responses did not have an explicit no_path list.  Preserve them,
    # but make the fact that no path was supplied visible instead of silently losing it.
    reported = {item["target_id"] for item in outcomes}
    for target in sorted(targets - reported):
        outcomes.append({
            "target_type": "goal" if goals else "task", "target_id": target,
            "status": "not_proposed", "reason": "模型没有为这个目标提出路径，也没有给出拒绝原因。",
        })
    return results, sorted(outcomes, key=lambda item: (item["target_id"], item["status"]))


def _expand(args, draft_tasks=()):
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
        goal_knowledge = {
            "verified_capabilities": [
                capability_text(item)["capability"]
                for item in facts.values() if item.get("verdict") == "yes"
            ],
            "unverified_capability_hints": [
                capability_text(item)["capability"] for item in leads.values()
            ],
        }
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
    decisions = []
    route_outcomes = []
    kept_drafts = []
    goals = {}
    if args.mode == "baseline":
        originals = ask(folder, "expand", DISCOVERY_PROMPT, context, args.response)["candidates"]
    elif args.mode in TASK_DIRECTIONS:
        goals = generate_goals(args, folder, context, capability, goal_knowledge)
        with database(args.project) as db:
            catalog = task_catalog(db)
        catalog.extend(draft_tasks)
        decisions = screen_goals(args, folder, goals, catalog) if goals else []
        decision_by_goal = {item["goal_id"]: item for item in decisions}
        goals_doc = []
        for goal_id, goal in goals.items():
            goals_doc.append({"goal_id": goal_id, **goal,
                              "task_match": decision_by_goal[goal_id]})
        store(folder / "goals.json", goals_doc)
        store(folder / "task_matches.json", decisions)
        kept = {goal_id: goal for goal_id, goal in goals.items()
                if decision_by_goal[goal_id]["relation"] in {"new", "uncertain"}}
        originals, route_outcomes = (generate_routes(
            args, folder, context, kept, capability, facts, leads) if kept else ([], []))
        outcome_by_target = {item["target_id"]: item for item in route_outcomes}
        for goal in goals_doc:
            goal["route_outcome"] = outcome_by_target.get(
                goal["goal_id"], {"status": "stopped_before_path",
                                  "reason": goal["task_match"]["relation"]})
        store(folder / "goals.json", goals_doc)
        store(folder / "route_outcomes.json", route_outcomes)
        for goal_id, goal in kept.items():
            kept_drafts.append({
                "task_id": f"draft/{args.round}/{folder.name}/{goal_id}",
                "goal": goal["goal"], "initial_state": goal["initial_state"],
                "success_criteria": goal["success_criteria"], "source": "this_round",
            })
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
        originals, route_outcomes = generate_routes(
            args, folder, context, {}, capability, facts, leads)
        store(folder / "route_outcomes.json", route_outcomes)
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
            if original.get("goal_id"):
                candidate["goal_id"] = original["goal_id"]
                candidate["task_match"] = next(
                    item for item in decisions if item["goal_id"] == original["goal_id"])
    if capability:
        context["capability_id"] = args.capability
    store(folder / "context.json", context)
    store(folder / "candidates.json", candidates)
    print(folder / "candidates.json")
    return kept_drafts


def expand(args):
    _expand(args)


def schedule_budgets(args):
    total = getattr(args, "budget", None)
    task = getattr(args, "task_budget", None)
    path = getattr(args, "path_budget", None)
    if total is not None and (task is not None or path is not None):
        raise ValueError("Use either legacy --budget or --task-budget/--path-budget, not both")
    if total is not None:
        if total < 1:
            raise ValueError("--budget must be positive")
        return {"task": (total + 1) // 2, "path": total // 2}
    budgets = {"task": 2 if task is None else task, "path": 2 if path is None else path}
    if any(value < 0 for value in budgets.values()) or sum(budgets.values()) < 1:
        raise ValueError("Channel budgets must be non-negative and at least one must be positive")
    return budgets


def schedule(args):
    """Preview or execute one weighted, multi-expansion round."""
    budgets = schedule_budgets(args)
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
            tasks = seed_task_ids(db)
            capabilities = {key for key in scheduler.positive_ids(db)
                            if capability_text(db["capabilities"][key])["app"] in available}
            legal = scheduler.sync_opportunities(state, tasks, capabilities)
            batch = scheduler.draw(state, legal, budgets, args.random_seed or round_id)
            if args.run and batch["jobs"]:
                state["batches"][round_id] = batch
    selected = batch.get("budgets", {"task": "?", "path": "?"})
    print(f"{round_id} · 随机种子 {batch['random_seed']} · 选中 {len(batch['jobs'])} 个组合"
          f" · 任务预算 {selected['task']} · 路径预算 {selected['path']}")
    for job in batch["jobs"]:
        channel = job.get("channel", scheduler.output_channel(job["mode"]))
        print(f"{job['id']}  [{channel}]  {job['mode']}  {job['seed']}  权重 {job['weight'] / 100:.2f}")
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
    draft_tasks = []
    all_task_matches = []
    all_route_outcomes = []
    early_relations = {}
    for job in batch["jobs"]:
        output = folder / "expansions" / job["id"]
        mode = job["mode"]
        capability = job["seed"] if mode in scheduler.CAPABILITY_MODES else None
        if not (output / "candidates.json").exists():
            try:
                _expand(argparse.Namespace(
                    project=args.project, round=args.round, mode=mode, capability=capability,
                    task=[] if capability else [job["seed"]], seed_count=1, inventory=args.inventory,
                    response=None, routes_response=None, task_match_response=None, output_dir=output,
                ), draft_tasks=tuple(draft_tasks))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
                failures[job["id"]] = str(exc)
                print(f"{job['id']} 扩展失败：{exc}")
                continue
        for goal in read_json(output / "goals.json") if (output / "goals.json").exists() else []:
            if goal["task_match"]["relation"] in {"new", "uncertain"}:
                draft_tasks.append({
                    "task_id": f"draft/{args.round}/{folder.name}/{goal['goal_id']}",
                    "goal": goal["goal"], "initial_state": goal["initial_state"],
                    "success_criteria": goal["success_criteria"], "source": "this_round",
                })
        for key, destination in (("task_matches.json", all_task_matches),
                                 ("route_outcomes.json", all_route_outcomes)):
            if (output / key).exists():
                destination.extend({**item, "expansion_id": job["id"]}
                                   for item in read_json(output / key))
        early_relations[job["id"]] = {
            item["goal_id"]: item["relation"]
            for item in (read_json(output / "task_matches.json")
                         if (output / "task_matches.json").exists() else [])
        }
        attempts.append((job["id"], read_json(output / "context.json"),
                         read_json(output / "candidates.json")))

    seeds, candidates, assignments = scheduler.merge_attempts(attempts)
    store(folder / "context.json", {"mode": "scheduled", "apps": inventory, "seeds": seeds})
    store(folder / "candidates.json", candidates)
    store(folder / "task_matches.json", all_task_matches)
    store(folder / "route_outcomes.json", all_route_outcomes)
    with database(args.project) as db:
        stored = db["scheduler"]["batches"][args.round]
        for job in stored["jobs"]:
            if job["id"] in failures:
                job.update(status="system_failed", error=failures[job["id"]])
            else:
                job.update(status="waiting", candidate_ids=assignments[job["id"]],
                           early_task_relations=early_relations.get(job["id"], {}))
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


def attach_candidate_details(matches, candidates):
    by_id = {candidate["id"]: candidate for candidate in candidates}
    enriched = []
    for match in matches:
        candidate_id = match["candidate_id"]
        candidate = by_id.get(candidate_id)
        if candidate is None:
            raise ValueError(f"Match refers to unknown candidate {candidate_id!r}")
        row = {
            "candidate_id": candidate_id,
            "goal": candidate["goal"],
            "mechanism": candidate["mechanism"],
        }
        row.update({key: value for key, value in match.items()
                    if key not in {"candidate_id", "goal", "mechanism"}})
        enriched.append(row)
    return enriched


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
            if key not in records:
                raise ValueError(f"Unknown referenced capability: {key!r}")
            record_spec = capability_text(records[key])
            if record_spec["app"] != app:
                raise ValueError("Referenced capability must have the same app")
            # The model chooses the capability ID; wording is not identity.
            # Keep the existing canonical sentence (and use it for a lead's
            # shared ticket) instead of letting a paraphrase rewrite the record.
            spec = record_spec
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


LEAD_CHOICES = {"1": "yes", "2": "no", "3": "pending", "4": "discard"}


def apply_lead_choice(db, key, spec, choice, sources):
    """Apply the human's four-way decision to one extracted observation."""
    if choice == "discard":
        return
    old = db["capabilities"].get(key)
    if choice in {"yes", "no"}:
        if old and old.get("verdict") not in (None, choice):
            raise ValueError(f"Conflicting capability conclusion for {key}")
        pending = db["leads"].pop(key, {})
        record = {**(old or {}), **spec, "verdict": choice}
        values = list(record.get("sources", []))
        for source in sources:
            if source["decision"] not in values:
                values.append(source["decision"])
        record["sources"] = sorted(values)
        observations = list((old or {}).get("observations", []))
        for source in pending.get("sources", []) + sources:
            if source not in observations:
                observations.append(source)
        if observations:
            record["observations"] = observations
        db["capabilities"][key] = record
        return
    if old:
        observations = old.setdefault("observations", [])
        for source in sources:
            if source not in observations:
                observations.append(source)
        return
    lead = db["leads"].setdefault(key, {**spec, "sources": []})
    for source in sources:
        if source not in lead["sources"]:
            lead["sources"].append(source)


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
    confirmed = kept = rejected = 0
    for key, row in leads.items():
        spec = {field: value for field, value in row.items() if field != "id"}
        print(f"{row['id']}  {row['app']}  {row['capability']}")
        for source in row["sources"]:
            print(f"     来源 {source['decision']}，引用片段：{source['quote']}")
        try:
            while (answer := input(
                    "1 已验证能 / 2 已验证不能 / 3 仅观察、待验证 / 4 丢弃：").strip()) not in LEAD_CHOICES:
                print("请输入 1、2、3 或 4。")
        except (EOFError, KeyboardInterrupt):
            print("\n已停止，尚未确认的条目不会入库。")
            break
        choice = LEAD_CHOICES[answer]
        if choice == "discard":
            rejected += 1
            continue
        with database(args.project) as db:
            apply_lead_choice(db, key, spec, choice, row["sources"])
        if choice == "pending":
            kept += 1
        else:
            confirmed += 1
    print(f"直接确认能力 {confirmed} 条，保留待定能力 {kept} 条，丢弃 {rejected} 条。")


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
    all_candidates = read_json(folder / "candidates.json")
    candidates = [item for item in all_candidates if item["status"] != "rejected"]
    task_candidates = [item for item in candidates if item["type"] == "task_expansion"]
    existing = read_json(output) if output.exists() else []
    previous_tasks = [item for item in existing if item.get("type") != "path_expansion"]
    with database(args.project) as db:
        verified = {(path["task_id"], tuple(path["apps"])) for path in db["paths"].values()
                    if path["status"] == "verified"}
        catalog = task_catalog(db)
    screened = (folder / "task_matches.json").exists()
    if screened:
        # New task goals were already matched before route generation.  This
        # command now only does the post-route path match.
        if args.response is not None:
            raise ValueError("Task matching already finished before route generation; --response is not used here")
        task_matches = []
    elif output.exists() and args.response is None:
        task_matches = previous_tasks
    else:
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
    store(output, attach_candidate_details(task_matches + path_matches, all_candidates))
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
        task_decisions = {name: row for name, row in db.get("task_decisions", {}).items()
                          if name.startswith(folder.name + "/")}
        paths = [row for row in db["paths"].values() if row["source_round"] == folder.name]
        tasks = [row for row in db["tasks"].values() if row["source_round"] == folder.name]
    task_matches = read_json(folder / "task_matches.json") if (folder / "task_matches.json").exists() else []
    route_outcomes = read_json(folder / "route_outcomes.json") if (folder / "route_outcomes.json").exists() else []
    output = {"round": folder.name,
              "candidates": {kind: sum(c["type"] == kind for c in candidates)
                             for kind in ("task_expansion", "path_expansion")},
              "task_match": dict(Counter(item["relation"] for item in task_matches)),
              "route_outcomes": dict(Counter(item["status"] for item in route_outcomes)),
              "task_reject_reasons": dict(Counter(
                  item["reason"] for item in task_decisions.values() if item.get("reason"))),
              "tickets": len(tickets),
              "yes": sum(row["verdict"] == "yes" for row in decisions.values()),
              "no": sum(row["verdict"] == "no" for row in decisions.values()),
              "verified_paths": [row["path_id"] for row in paths if row["status"] == "verified"],
              "adopted_tasks": [row["task_id"] for row in tasks],
              "adopted_tasks_without_path": [
                  row["task_id"] for row in tasks if row.get("path_status") == "no_verified_path"]}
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
        status = statuses.get(cid)
        if cid in reviewed:
            continue
        if status != "ready":
            if (status == "blocked" and candidate["type"] == "task_expansion"
                    and candidate.get("status") != "rejected"):
                print(f"\n{cid} · 新任务候选 · 当前路径缺少可行能力，任务目标仍可保留")
                print("任务目标", candidate["goal"])
                print("初态", json.dumps(candidate["initial_state"], ensure_ascii=False))
                print("验收条件", candidate["success_criteria"]
                      if isinstance(candidate["success_criteria"], str)
                      else json.dumps(candidate["success_criteria"], ensure_ascii=False))
                if args.verify:
                    while (answer := input("保留为无路径正式任务？[a=保留 / s=跳过] ").strip().lower()) not in {"a", "s"}:
                        print("请输入 a 或 s；要拒绝任务请单独运行 reject 并填写原因。")
                    if answer == "a":
                        adopt_without_path_record(args.project, folder, candidate)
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


def adopt_without_path_record(project, folder, candidate):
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
            adopt_candidate(db, folder, candidate, requested, allow_no_path=True)
        print(f"已采纳 {requested}；当前没有已验证路径，等待补路径。")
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


def adopt_candidate(db, folder, candidate, task_id, *, allow_no_path=False):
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
    if candidate.get("status") == "rejected":
        raise ValueError("A rejected candidate cannot be adopted")
    if not allow_no_path:
        require_unblocked(folder, cid, db)
    paths = [path for path in db["paths"].values()
             if path["source_round"] == folder.name and path["candidate_id"] == cid
             and path["task_id"] in (cid, task_id)
             and path["status"] == "verified"
             and path["initial_state"] == task["initial_state"]
             and path["success_criteria"] == task["success_criteria"]]
    if paths and allow_no_path:
        raise ValueError("Verified paths already exist; adopt normally without --without-path")
    if not paths and not allow_no_path:
        raise ValueError("Record an end-to-end verified path with the adopted initial state and criteria")
    if task_exists(db, task_id):
        raise ValueError("Task ID already exists; use record-path to add to an existing task")
    if any(t["source_round"] == folder.name and t["candidate_id"] == cid
           for t in db["tasks"].values()):
        raise ValueError("Candidate already adopted")
    task_record = {
        **task, "task_id": task_id,
        "source_round": folder.name, "candidate_id": cid,
    }
    if allow_no_path:
        task_record["path_status"] = "no_verified_path"
        decisions[decision_id] = {
            "decision": "accept", "task_id": task_id,
            "path_status": "no_verified_path",
        }
    else:
        decisions[decision_id] = {"decision": "accept", "task_id": task_id}
    db["tasks"][task_id] = task_record
    for path in paths:
        path["task_id"] = task_id


def adopt(args):
    folder = round_path(args)
    candidate = candidate_from(folder, args.candidate)
    task_id = checked_id(args.task_id)
    with database(args.project) as db:
        adopt_candidate(db, folder, candidate, task_id,
                        allow_no_path=getattr(args, "without_path", False))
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
        reason = getattr(args, "reason", None)
        reason_note = getattr(args, "reason_note", None)
        if reason is not None:
            if reason not in TASK_REJECT_REASONS:
                raise ValueError(f"Unknown reject reason: {reason!r}")
            decisions[decision_id]["reason"] = reason
            decisions[decision_id]["stage"] = (
                "after_plan" if (folder / "requirements.json").exists() else "before_plan")
        if reason_note is not None:
            if not reason_note.strip():
                raise ValueError("--reason-note must not be empty")
            decisions[decision_id]["reason_note"] = reason_note.strip()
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


ROUND_FILES = {
    "candidates": "candidates.json", "goals": "goals.json",
    "task-matches": "task_matches.json", "route-outcomes": "route_outcomes.json",
    "matches": "matches.json", "tickets": "tickets.md",
}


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
            command.add_argument("--task-match-response", type=Path,
                                 help="Replay the pre-route task relation decisions")
            command.add_argument("--task", action="append", default=[], help="Override automatic selection with a task ID; repeat to add seeds")
            command.add_argument("--seed-count", type=int, default=1, help="Maximum number of seeds to select automatically")
            command.add_argument("--inventory", type=Path, default=ROOT / "task_discovery/data/inventory.json")
        if operation is schedule:
            command.add_argument("--budget", type=int,
                                 help="Legacy total budget, split evenly between task and path output")
            command.add_argument("--task-budget", type=int,
                                 help="Maximum new task-generation opportunities this round (default 2)")
            command.add_argument("--path-budget", type=int,
                                 help="Maximum path-generation opportunities this round (default 2)")
            command.add_argument("--random-seed", help="Sampling seed (defaults to the round ID)")
            command.add_argument("--run", action="store_true", help="Execute the sampled batch")
            command.add_argument("--inventory", type=Path, default=ROOT / "task_discovery/data/inventory.json")
        if operation is progress:
            command.add_argument("--verify", action="store_true", help="Record interactive end-to-end path results")
        if operation is plan:
            command.add_argument("--docs", type=Path)
        if operation is ingest:
            command.add_argument("ticket", nargs="?", help="Legacy single-ticket mode")
        if operation is review:
            command.add_argument("proposal", type=Path)
            command.add_argument("decision", choices=("accept", "yes", "no", "pending"))
            command.add_argument("--quote")
        if operation in (record_path, adopt, reject):
            command.add_argument("candidate")
        if operation is reject:
            command.add_argument("--reason", choices=TASK_REJECT_REASONS,
                                 help="Optional analysis label for a human rejection at any stage")
            command.add_argument("--reason-note", help="Optional detail for the rejection label")
        if operation is adopt:
            command.add_argument("task_id")
            command.add_argument("--without-path", action="store_true",
                                 help="Accept the task goal without a verified path; it remains a seed awaiting paths")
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
