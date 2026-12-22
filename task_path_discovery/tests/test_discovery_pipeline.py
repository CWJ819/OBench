import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import discovery
import scheduler


def decision(goal_id, relation, *, task=None, goal=None, reason="判断理由"):
    return {"goal_id": goal_id, "relation": relation,
            "matched_task_id": task, "matched_goal_id": goal,
            "reason": reason}


class SchedulerChannelTests(unittest.TestCase):
    def state(self):
        return {"opportunities": {
            "object-transfer/task_01": {"mode": "object-transfer", "seed": "task_01", "weight": 100},
            "scenario-intent/task_01": {"mode": "scenario-intent", "seed": "task_01", "weight": 100},
            "capability-to-task/cap_1": {"mode": "capability-to-task", "seed": "cap_1", "weight": 100},
            "task-to-path/task_01": {"mode": "task-to-path", "seed": "task_01", "weight": 100},
            "capability-to-path/cap_1": {"mode": "capability-to-path", "seed": "cap_1", "weight": 100},
        }, "batches": {}}

    def test_each_output_channel_has_its_own_budget(self):
        state = self.state()
        legal = set(state["opportunities"])
        batch = scheduler.draw(state, legal, {"task": 2, "path": 1}, "fixed")
        self.assertEqual(["task", "task", "path"], [job["channel"] for job in batch["jobs"]])
        self.assertEqual({"task": 2, "path": 1}, batch["budgets"])
        first = scheduler.draw(self.state(), legal, {"task": 2, "path": 1}, "fixed")
        self.assertEqual(batch, first)

    def test_task_generation_is_not_consumed_by_path_slots(self):
        state = self.state()
        legal = set(state["opportunities"])
        task_only = scheduler.draw(state, legal, {"task": 1, "path": 0}, "fixed")
        self.assertEqual(["task"], [job["channel"] for job in task_only["jobs"]])
        path_only = scheduler.draw(state, legal, {"task": 0, "path": 1}, "fixed")
        self.assertEqual(["path"], [job["channel"] for job in path_only["jobs"]])

    def test_every_mode_has_exactly_one_output_channel(self):
        channels = {mode: scheduler.output_channel(mode) for channel in scheduler.OUTPUT_MODES
                    for mode in scheduler.OUTPUT_MODES[channel]}
        self.assertEqual(6, len(channels))
        self.assertEqual("task", channels["capability-to-task"])
        self.assertEqual("path", channels["task-to-path"])

    def test_legacy_budget_splits_into_both_channels(self):
        args = argparse.Namespace(budget=5, task_budget=None, path_budget=None)
        self.assertEqual({"task": 3, "path": 2}, discovery.schedule_budgets(args))
        args = argparse.Namespace(budget=None, task_budget=4, path_budget=1)
        self.assertEqual({"task": 4, "path": 1}, discovery.schedule_budgets(args))


class GoalAnonymizationTests(unittest.TestCase):
    apps = [
        {"package": "net.gsantner.markor", "name": "Markor"},
        {"package": "com.google.android.apps.photos", "name": "Google Photos"},
    ]

    def test_identities_are_removed_without_damaging_field_names(self):
        text = ("Markor 能新建文件；Google Photos 能查看图片；"
                "net.gsantner.markor 的 workspace_files 字段保持不变。")
        clean = discovery.anonymous_text(text, self.apps)
        self.assertNotIn("Markor", clean)
        self.assertNotIn("Google Photos", clean)
        self.assertNotIn("net.gsantner.markor", clean)
        self.assertIn("workspace_files", clean)
        discovery.assert_anonymous_goal_input({"description": clean}, self.apps)
        with self.assertRaises(ValueError):
            discovery.assert_anonymous_goal_input({"description": text}, self.apps)

    def test_goal_generation_gets_sanitized_seed_and_capability_knowledge(self):
        captured = {}

        def fake_ask(folder, name, prompt, context, replay=None):
            captured.update(context)
            return {"tasks": [{"seed_id": "task_01", "goal": "做一件事",
                               "initial_state": "无文件", "success_criteria": "得到结果",
                               "rationale": "有独立需求"}]}

        args = argparse.Namespace(mode="object-transfer", response=None)
        context = {
            "apps": self.apps,
            "seeds": [{"task_id": "task_01", "goal": "用 Markor 写字",
                       "initial_state": "无文件", "success_conditions": "得到结果"}],
        }
        knowledge = {"verified_capabilities": ["Google Photos 能查看图片。"],
                     "unverified_capability_hints": ["Markor 能导出纯文本。"]}
        with tempfile.TemporaryDirectory() as temp, patch.object(discovery, "ask", fake_ask):
            discovery.generate_goals(args, Path(temp), context, None, knowledge)
        rendered = json.dumps(captured, ensure_ascii=False)
        for name in ("Markor", "Google Photos", "net.gsantner.markor"):
            self.assertNotIn(name, rendered)
        self.assertIn("某应用", rendered)

    def test_capability_seed_is_sanitized_for_goal_generation(self):
        captured = {}

        def fake_ask(folder, name, prompt, context, replay=None):
            captured.update(context)
            captured["prompt"] = prompt
            return {"tasks": []}

        args = argparse.Namespace(mode="capability-to-task", response=None)
        capability = {"capability": "能将 Google Photos 中的图片导出为 PDF。"}
        with tempfile.TemporaryDirectory() as temp, patch.object(discovery, "ask", fake_ask):
            discovery.generate_goals(args, Path(temp), {"apps": self.apps, "seeds": []},
                                     capability, {"verified_capabilities": []})
        self.assertNotIn("Google Photos", captured["capability"])
        self.assertIn("某应用", captured["capability"])
        self.assertIn("风格示例", captured["prompt"])
        self.assertIn("不要为了显得完整", captured["prompt"])

    def test_style_examples_do_not_change_task_to_task_prompt(self):
        captured = {}

        def fake_ask(folder, name, prompt, context, replay=None):
            captured["prompt"] = prompt
            return {"tasks": []}

        args = argparse.Namespace(mode="object-transfer", response=None)
        context = {"apps": self.apps, "seeds": [
            {"task_id": "task_01", "goal": "目标", "initial_state": "初态",
             "success_conditions": "结果"}]}
        with tempfile.TemporaryDirectory() as temp, patch.object(discovery, "ask", fake_ask):
            discovery.generate_goals(args, Path(temp), context, None,
                                     {"verified_capabilities": []})
        self.assertNotIn("风格示例", captured["prompt"])


class TaskRelationTests(unittest.TestCase):
    def setUp(self):
        self.goals = {"G01": {"goal": "甲"}, "G02": {"goal": "乙"}, "G03": {"goal": "丙"}}
        self.catalog = [{"task_id": "task_09", "goal": "已有任务"}]

    def test_relation_labels_and_references_are_validated(self):
        raw = {"decisions": [
            decision("G01", "near_variant", task="task_09"),
            decision("G02", "duplicate", goal="G01"),
            decision("G03", "new"),
        ]}
        self.assertEqual(raw["decisions"],
                         discovery.validate_task_screen(raw, self.goals, self.catalog))

    def test_blocking_relation_requires_exactly_one_reference(self):
        raw = {"decisions": [decision("G01", "duplicate"), decision("G02", "new"),
                             decision("G03", "new")]}
        with self.assertRaises(ValueError):
            discovery.validate_task_screen(raw, self.goals, self.catalog)
        raw["decisions"][0] = decision("G01", "duplicate", task="task_09", goal="G02")
        with self.assertRaises(ValueError):
            discovery.validate_task_screen(raw, self.goals, self.catalog)

    def test_only_earlier_goals_can_be_referenced(self):
        raw = {"decisions": [decision("G01", "near_variant", goal="G02"),
                             decision("G02", "new"), decision("G03", "new")]}
        with self.assertRaises(ValueError):
            discovery.validate_task_screen(raw, self.goals, self.catalog)


class RouteOutcomeTests(unittest.TestCase):
    def routes(self, raw):
        args = argparse.Namespace(mode="object-transfer", routes_response=None, response=None)
        context = {"apps": [], "seeds": []}
        goals = {"G01": {"goal": "做一张图"}, "G02": {"goal": "做一份文件"}}
        with tempfile.TemporaryDirectory() as temp, patch.object(
                discovery, "ask", return_value=raw):
            return discovery.generate_routes(args, Path(temp), context, goals, None, {}, {})

    def route(self, goal_id):
        return {"goal_id": goal_id, "apps": ["app.one"], "mechanism": "做",
                "basis": "能做", "check": "检查产物", "unknown": "没确认条件"}

    def test_route_and_no_path_cover_each_goal(self):
        results, outcomes = self.routes({
            "routes": [self.route("G01")],
            "no_path": [{"goal_id": "G02", "reason": "没有完整路线",
                         "blocking_requirements": ["app.two 待验证"]}],
        })
        self.assertEqual(["G01"], [item["goal_id"] for item in results])
        self.assertEqual({"G01": "route_proposed", "G02": "no_path"},
                         {item["target_id"]: item["status"] for item in outcomes})

    def test_explicit_empty_routes_is_a_valid_outcome(self):
        results, outcomes = self.routes({
            "routes": [],
            "no_path": [{"goal_id": "G01", "reason": "缺前提"},
                        {"goal_id": "G02", "reason": "没有可用路线"}],
        })
        self.assertEqual([], results)
        self.assertEqual({"no_path"}, {item["status"] for item in outcomes})

    def test_multiple_routes_for_the_same_target_are_allowed(self):
        first = self.route("G01")
        second = self.route("G01")
        second["apps"] = ["app.two"]
        second["mechanism"] = "换一个应用完成同一目标"
        results, outcomes = self.routes({
            "routes": [first, second],
            "no_path": [{"goal_id": "G02", "reason": "没有可信路线"}],
        })
        self.assertEqual(2, len(results))
        self.assertEqual(["G01", "G01"], [item["goal_id"] for item in results])
        self.assertEqual(["route_proposed", "route_proposed"],
                         [item["status"] for item in outcomes if item["target_id"] == "G01"])

    def test_missing_older_style_target_is_marked_not_proposed(self):
        results, outcomes = self.routes({"routes": [self.route("G01")]})
        self.assertEqual(["G02"], [item["target_id"] for item in outcomes
                                   if item["status"] == "not_proposed"])

    def test_a_target_cannot_be_both_proposed_and_declined(self):
        with self.assertRaises(ValueError):
            self.routes({"routes": [self.route("G01")],
                         "no_path": [{"goal_id": "G01", "reason": "重复"}]})

    def test_existing_task_path_generation_has_the_same_no_path_exit(self):
        args = argparse.Namespace(mode="task-to-path", routes_response=None, response=None)
        seed = {"task_id": "task_99", "goal": "已有任务", "initial_state": "无文件",
                "success_conditions": "得到结果",
                "verified_paths": [{"path_id": "P01",
                                    "apps": ["com.example.one"]}]}
        raw = {"routes": [], "no_path": [{
            "seed_id": "task_99", "reason": "没有可信路线",
            "blocking_requirements": ["缺少交接能力"]}]}
        with tempfile.TemporaryDirectory() as temp, patch.object(
                discovery, "ask", return_value=raw):
            results, outcomes = discovery.generate_routes(
                args, Path(temp), {"apps": [], "seeds": [seed]}, {}, None, {}, {})
        self.assertEqual([], results)
        self.assertEqual("task", outcomes[0]["target_type"])
        self.assertEqual("task_99", outcomes[0]["target_id"])
        self.assertEqual("no_path", outcomes[0]["status"])


class ExpandPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "knowledge.json").write_text(json.dumps({
            "capabilities": {}, "leads": {}, "tasks": {}, "decisions": {},
            "paths": {"seed-task_01": {
                "task_id": "task_01", "apps": ["com.google.android.apps.maps"],
                "mechanism": "查地图", "evidence": "人工确认", "status": "verified",
                "path_id": "seed-task_01", "source_round": None, "candidate_id": None,
            }},
        }, ensure_ascii=False), encoding="utf-8")
        self.output = self.project / "rounds" / "R90"
        self.args = argparse.Namespace(
            project=self.project, round="R90", mode="object-transfer", capability=None,
            task=["task_01"], seed_count=1,
            inventory=HERE.parent / "task_discovery/data/inventory.json",
            response=None, routes_response=None, task_match_response=None,
            output_dir=self.output,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_early_near_variant_never_reaches_route_generation(self):
        goals = {
            "G01": {"seed_id": "task_01", "goal": "旧题换文件名", "initial_state": "无文件",
                    "success_criteria": "得到文件", "rationale": "理由一"},
            "G02": {"seed_id": "task_01", "goal": "全新目标", "initial_state": "无文件",
                    "success_criteria": "得到另一个结果", "rationale": "理由二"},
        }
        args_seen = {}
        route_args = {}
        second = {
            "goal_id": "G02", "apps": ["com.google.android.apps.maps"], "mechanism": "做",
            "basis": "依据", "check": "检查", "unknown": "条件", "type": "task_expansion",
            "seed_id": "task_01", "goal": "全新目标", "initial_state": "无文件",
            "success_criteria": "得到另一个结果", "rationale": "理由二",
        }

        def fake_routes(args, folder, context, passed_goals, capability, facts, leads):
            route_args["passed"] = set(passed_goals)
            return [second], [{"target_type": "goal", "target_id": "G02",
                               "status": "route_proposed"}]

        def fake_screen(args, folder, passed_goals, catalog):
            args_seen["goals"] = set(passed_goals)
            return [decision("G01", "near_variant", task="task_01", reason="只改了文件名"),
                    decision("G02", "new")]

        with patch.object(discovery, "generate_goals", return_value=goals), \
                patch.object(discovery, "screen_goals", fake_screen), \
                patch.object(discovery, "generate_routes", fake_routes):
            drafts = discovery._expand(self.args)

        self.assertEqual({"G01", "G02"}, args_seen["goals"])
        self.assertEqual({"G02"}, route_args["passed"])
        self.assertEqual(1, len(drafts))
        self.assertEqual("全新目标", drafts[0]["goal"])
        candidates = json.loads((self.output / "candidates.json").read_text())
        self.assertEqual(["G02"], [item["goal_id"] for item in candidates])
        matches = json.loads((self.output / "task_matches.json").read_text())
        self.assertEqual({"G01": "near_variant", "G02": "new"},
                         {item["goal_id"]: item["relation"] for item in matches})
        self.assertFalse(any("G01" == item["goal_id"] for item in candidates))

    def test_post_route_match_does_not_call_a_second_task_classifier(self):
        goals = {"G01": {"seed_id": "task_01", "goal": "目标", "initial_state": "无文件",
                         "success_criteria": "得到结果", "rationale": "理由"}}
        second = {"goal_id": "G01", "apps": ["com.google.android.apps.maps"],
                  "mechanism": "做", "basis": "依据", "check": "检查", "unknown": "条件",
                  "type": "task_expansion", "seed_id": "task_01", "goal": "目标",
                  "initial_state": "无文件", "success_criteria": "得到结果", "rationale": "理由"}
        with patch.object(discovery, "generate_goals", return_value=goals), \
                patch.object(discovery, "screen_goals",
                             return_value=[decision("G01", "new")]), \
                patch.object(discovery, "generate_routes",
                             return_value=([second], [{"target_type": "goal",
                                                       "target_id": "G01",
                                                       "status": "route_proposed"}])), \
                patch.object(discovery, "ask", side_effect=AssertionError("task match called again")):
            discovery._expand(self.args)
            discovery.match(argparse.Namespace(project=self.project, round="R90", response=None))
        self.assertEqual([], json.loads((self.output / "matches.json").read_text()))

    def test_human_reject_records_one_of_the_three_analysis_labels(self):
        goals = {"G01": {"seed_id": "task_01", "goal": "目标", "initial_state": "无文件",
                         "success_criteria": "得到结果", "rationale": "理由"}}
        second = {"goal_id": "G01", "apps": ["com.google.android.apps.maps"],
                  "mechanism": "做", "basis": "依据", "check": "检查", "unknown": "条件",
                  "type": "task_expansion", "seed_id": "task_01", "goal": "目标",
                  "initial_state": "无文件", "success_criteria": "得到结果", "rationale": "理由"}
        with patch.object(discovery, "generate_goals", return_value=goals), \
                patch.object(discovery, "screen_goals",
                             return_value=[decision("G01", "new")]), \
                patch.object(discovery, "generate_routes",
                             return_value=([second], [])):
            discovery._expand(self.args)
        discovery.reject(argparse.Namespace(
            project=self.project, round="R90", candidate="C01",
            reason="unnatural", reason_note="像是先有工具再拼需求"))
        db = json.loads((self.project / "knowledge.json").read_text())
        record = db["task_decisions"]["R90/C01"]
        self.assertEqual("reject", record["decision"])
        self.assertEqual("unnatural", record["reason"])
        self.assertEqual("像是先有工具再拼需求", record["reason_note"])
        self.assertEqual("rejected", json.loads(
            (self.output / "candidates.json").read_text())[0]["status"])

    def test_reject_reason_is_available_after_plan_and_for_any_candidate_type(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            round_dir = project / "rounds" / "R96"
            round_dir.mkdir(parents=True)
            (round_dir / "candidates.json").write_text(json.dumps([{
                "id": "C01", "type": "path_expansion", "status": "pending",
            }]), encoding="utf-8")
            (round_dir / "requirements.json").write_text("{}", encoding="utf-8")
            discovery.reject(argparse.Namespace(
                project=project, round="R96", candidate="C01",
                reason="impossible", reason_note="在当前环境下没有可行路径"))
            db = json.loads((project / "knowledge.json").read_text())
            record = db["task_decisions"]["R96/C01"]
            self.assertEqual("impossible", record["reason"])
            self.assertEqual("after_plan", record["stage"])
            self.assertEqual("rejected", json.loads(
                (round_dir / "candidates.json").read_text())[0]["status"])


class ScheduledDraftDedupeTests(unittest.TestCase):
    def test_an_earlier_job_enters_the_next_jobs_task_screen_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "project"
            project.mkdir()
            seed_path = lambda task_id: {
                "task_id": task_id, "apps": ["com.google.android.apps.maps"],
                "mechanism": "已有做法", "evidence": "人工确认", "status": "verified",
                "path_id": f"seed-{task_id}", "source_round": None, "candidate_id": None,
            }
            batch = {
                "random_seed": "R91", "budget": 2, "budgets": {"task": 2, "path": 0},
                "pool": [], "published": False,
                "jobs": [
                    {"id": "E01", "mode": "object-transfer", "seed": "task_01",
                     "opportunity": "object-transfer/task_01", "weight": 100,
                     "channel": "task", "status": "reserved"},
                    {"id": "E02", "mode": "object-transfer", "seed": "task_02",
                     "opportunity": "object-transfer/task_02", "weight": 100,
                     "channel": "task", "status": "reserved"},
                ],
            }
            (project / "knowledge.json").write_text(json.dumps({
                "capabilities": {}, "leads": {}, "tasks": {}, "decisions": {},
                "paths": {"seed-task_01": seed_path("task_01"),
                          "seed-task_02": seed_path("task_02")},
                "scheduler": {"opportunities": {}, "batches": {"R91": batch},
                              "seen_positive": [], "recoveries": []},
            }, ensure_ascii=False), encoding="utf-8")
            folder = project / "rounds" / "R91"
            folder.mkdir(parents=True)
            route_goals = []

            def fake_goals(args, folder, context, capability, knowledge):
                which = args.task[0]
                return {"G01": {
                    "seed_id": which, "goal": "全新目标" if which == "task_01" else "旧目标加约束",
                    "initial_state": "无文件", "success_criteria": "得到结果", "rationale": "理由",
                }}

            def fake_screen(args, folder, goals, catalog):
                if goals["G01"]["goal"] == "全新目标":
                    return [decision("G01", "new")]
                drafts = [row for row in catalog if row["source"] == "this_round"]
                self.assertEqual(1, len(drafts))
                return [decision("G01", "near_variant", task=drafts[0]["task_id"])]

            def fake_routes(args, folder, context, goals, capability, facts, leads):
                route_goals.extend(goals)
                if not goals:
                    return [], []
                goal = goals["G01"]
                candidate = {**goal, "goal_id": "G01",
                             "apps": ["com.google.android.apps.maps"],
                             "mechanism": "做", "basis": "依据", "check": "检查",
                             "unknown": "条件", "type": "task_expansion"}
                return [candidate], [{"target_type": "goal", "target_id": "G01",
                                       "status": "route_proposed"}]

            args = argparse.Namespace(
                project=project, round="R91",
                inventory=HERE.parent / "task_discovery/data/inventory.json",
            )
            with patch.object(discovery, "generate_goals", fake_goals), \
                    patch.object(discovery, "screen_goals", fake_screen), \
                    patch.object(discovery, "generate_routes", fake_routes):
                discovery.execute_batch(args, folder, batch, [
                    {"package": "com.google.android.apps.maps",
                     "name": "Google Maps"}])

            candidates = json.loads((folder / "candidates.json").read_text())
            self.assertEqual(1, len(candidates))
            self.assertEqual("全新目标", candidates[0]["goal"])
            self.assertEqual(1, len(route_goals))
            matches = json.loads((folder / "task_matches.json").read_text())
            self.assertEqual({("E01", "new"), ("E02", "near_variant")},
                             {(item["expansion_id"], item["relation"]) for item in matches})
            db = json.loads((project / "knowledge.json").read_text())
            stored = {job["id"]: job for job in db["scheduler"]["batches"]["R91"]["jobs"]}
            self.assertEqual(["C01"], stored["E01"]["candidate_ids"])
            self.assertEqual([], stored["E02"]["candidate_ids"])
            self.assertEqual("settled", stored["E02"]["status"])
            self.assertEqual(50, stored["E02"]["weight_after"])


class PlanCapabilityReuseTests(unittest.TestCase):
    app = "com.google.android.documentsui"
    old_key = "d704cc6893be9ba4cec9"
    old_capability = "能把可访问的共享目录中的文件复制到 workspace。"

    def test_referenced_fact_is_reused_when_wording_differs(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            round_dir = project / "rounds" / "R93"
            round_dir.mkdir(parents=True)
            (project / "knowledge.json").write_text(json.dumps({
                "capabilities": {self.app: {self.old_key: {
                    "capability": self.old_capability, "verdict": "yes", "sources": ["R02/H02"]}}},
                "leads": {}, "tasks": {}, "decisions": {}, "paths": {}, "task_decisions": {},
            }, ensure_ascii=False), encoding="utf-8")
            (round_dir / "matches.json").write_text("[]", encoding="utf-8")
            (round_dir / "context.json").write_text(json.dumps({
                "mode": "object-transfer", "seeds": [],
                "apps": [{"package": self.app, "name": "Files"}],
            }), encoding="utf-8")
            (round_dir / "candidates.json").write_text(json.dumps([{
                "id": "C04", "type": "path_expansion", "status": "pending",
                "seed_id": "task_01", "apps": [self.app], "goal": "复制文件",
                "mechanism": "复制", "check": "检查文件", "requirements": None,
            }], ensure_ascii=False), encoding="utf-8")
            raw = {"requirements": [{
                "candidate_id": "C04", "app": self.app,
                "capability": "能把选中的文件复制到指定目录并保留原件。",
                "question": "能否把 workspace/raw/note.txt 复制到 workspace/final？",
                "check": "确认目标文件可读、原件仍在。",
                "fact_id": self.old_key, "lead_id": None,
            }]}
            with patch.object(discovery, "ask", return_value=raw):
                discovery.plan(argparse.Namespace(
                    project=project, round="R93", response=None, docs=None))

            self.assertEqual({"C04": [self.old_key]},
                             json.loads((round_dir / "requirements.json").read_text()))
            self.assertEqual([], json.loads((round_dir / "tickets.json").read_text()))
            db = json.loads((project / "knowledge.json").read_text())
            self.assertEqual(self.old_capability,
                             db["capabilities"][self.app][self.old_key]["capability"])

    def test_referenced_lead_keeps_canonical_wording_on_its_shared_ticket(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            round_dir = project / "rounds" / "R94"
            round_dir.mkdir(parents=True)
            lead_key = "ef8b69dc56331c27cf26"
            lead = "可以在文件管理器中将选中的图片移动到指定目录。"
            (project / "knowledge.json").write_text(json.dumps({
                "capabilities": {}, "leads": {self.app: {lead_key: {
                    "capability": lead, "sources": [{"decision": "R04/H07", "quote": "移动到某目录"}]}}},
                "tasks": {}, "decisions": {}, "paths": {}, "task_decisions": {},
            }, ensure_ascii=False), encoding="utf-8")
            (round_dir / "matches.json").write_text("[]", encoding="utf-8")
            (round_dir / "context.json").write_text(json.dumps({
                "mode": "object-transfer", "seeds": [],
                "apps": [{"package": self.app, "name": "Files"}],
            }), encoding="utf-8")
            (round_dir / "candidates.json").write_text(json.dumps([{
                "id": "C05", "type": "path_expansion", "status": "pending",
                "seed_id": "task_01", "apps": [self.app], "goal": "移动文件",
                "mechanism": "移动", "check": "检查文件", "requirements": None,
            }], ensure_ascii=False), encoding="utf-8")
            raw = {"requirements": [{
                "candidate_id": "C05", "app": self.app,
                "capability": "能把文件移到一个指定目录。",
                "question": "能否移动 demo.mp4？", "check": "检查原位置和目标位置。",
                "fact_id": None, "lead_id": lead_key,
            }]}
            with patch.object(discovery, "ask", return_value=raw):
                discovery.plan(argparse.Namespace(
                    project=project, round="R94", response=None, docs=None))

            tickets = json.loads((round_dir / "tickets.json").read_text())
            self.assertEqual(1, len(tickets))
            self.assertEqual(lead_key, tickets[0]["key"])
            self.assertEqual(lead, tickets[0]["capability"])

    def test_a_fact_from_another_app_is_not_reused(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            round_dir = project / "rounds" / "R95"
            round_dir.mkdir(parents=True)
            other = "com.android.chrome"
            (project / "knowledge.json").write_text(json.dumps({
                "capabilities": {self.app: {self.old_key: {
                    "capability": self.old_capability, "verdict": "yes", "sources": []}}},
                "leads": {}, "tasks": {}, "decisions": {}, "paths": {}, "task_decisions": {},
            }, ensure_ascii=False), encoding="utf-8")
            (round_dir / "matches.json").write_text("[]", encoding="utf-8")
            (round_dir / "context.json").write_text(json.dumps({
                "mode": "object-transfer", "seeds": [],
                "apps": [{"package": self.app}, {"package": other}],
            }), encoding="utf-8")
            (round_dir / "candidates.json").write_text(json.dumps([{
                "id": "C06", "type": "path_expansion", "status": "pending",
                "seed_id": "task_01", "apps": [other], "goal": "复制文件",
                "mechanism": "复制", "check": "检查文件", "requirements": None,
            }], ensure_ascii=False), encoding="utf-8")
            raw = {"requirements": [{
                "candidate_id": "C06", "app": other,
                "capability": "能把文件复制到指定目录。",
                "question": "能否复制？", "check": "检查文件。",
                "fact_id": self.old_key, "lead_id": None,
            }]}
            with patch.object(discovery, "ask", return_value=raw), \
                    self.assertRaisesRegex(ValueError, "same app"):
                discovery.plan(argparse.Namespace(
                    project=project, round="R95", response=None, docs=None))


class NoPathAdoptionTests(unittest.TestCase):
    def test_a_candidate_can_become_an_accepted_task_without_a_verified_path(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            round_dir = project / "rounds" / "R97"
            round_dir.mkdir(parents=True)
            (round_dir / "candidates.json").write_text(json.dumps([{
                "id": "C01", "type": "task_expansion", "status": "pending",
                "goal": "确认两个城市的会议时间换算", "initial_state": "只有当地时间",
                "success_criteria": "给出对应时间",
            }], ensure_ascii=False), encoding="utf-8")
            (round_dir / "matches.json").write_text("[]", encoding="utf-8")
            # A blocked capability dependency must not prevent the human from
            # accepting the task goal itself.
            (round_dir / "requirements.json").write_text(json.dumps({
                "C01": ["blocked_capability"],
            }), encoding="utf-8")
            with discovery.database(project) as db:
                db.setdefault("capabilities", {})["blocked_capability"] = {
                    "app": "com.example.app", "capability": "某项能力",
                    "verdict": "no", "sources": [],
                }
            discovery.adopt(argparse.Namespace(
                project=project, round="R97", candidate="C01",
                task_id="task_50", without_path=True))

            db = json.loads((project / "knowledge.json").read_text())
            self.assertEqual("no_verified_path", db["tasks"]["task_50"]["path_status"])
            self.assertEqual("no_verified_path",
                             db["task_decisions"]["R97/C01"]["path_status"])
            self.assertEqual([], [p for p in db["paths"].values() if p.get("task_id") == "task_50"])

            args = argparse.Namespace(project=project, task=["task_50"], seed_count=1)
            with discovery.database(project) as db:
                seeds = discovery.select_task_seeds(args, db, {})
            self.assertEqual("task_50", seeds[0]["task_id"])
            self.assertEqual([], seeds[0]["verified_paths"])

            args = argparse.Namespace(project=project, task=[], seed_count=1)
            with discovery.database(project) as db:
                seeds = discovery.select_task_seeds(args, db, {})
            self.assertEqual("task_01", seeds[0]["task_id"])
            self.assertEqual([], seeds[0]["verified_paths"])


class IngestExtraObservationTests(unittest.TestCase):
    app = "net.gsantner.markor"
    key = "capability-key"
    spec = {"app": app, "capability": "可以把 TXT 文件分享为 PDF。"}
    sources = [{"decision": "R16/H10", "quote": "pdf"}]

    def test_pending_observation_can_be_confirmed_directly_without_a_group(self):
        db = {"capabilities": {}, "leads": {}}
        discovery.apply_lead_choice(db, self.key, self.spec, "pending", self.sources)
        self.assertNotIn(self.key, db["capabilities"])
        self.assertEqual(self.sources, db["leads"][self.key]["sources"])
        discovery.apply_lead_choice(db, self.key, self.spec, "yes", self.sources)
        self.assertNotIn(self.key, db["leads"])
        self.assertEqual("yes", db["capabilities"][self.key]["verdict"])
        self.assertEqual(["R16/H10"], db["capabilities"][self.key]["sources"])
        self.assertEqual(self.sources, db["capabilities"][self.key]["observations"])

    def test_four_way_choice_distinguishes_yes_no_pending_and_discard(self):
        for answer, expected in (("yes", "yes"), ("no", "no")):
            db = {"capabilities": {}, "leads": {}}
            discovery.apply_lead_choice(db, self.key, self.spec, answer, self.sources)
            self.assertEqual(expected, db["capabilities"][self.key]["verdict"])
            self.assertEqual({}, db["leads"])
        for answer in ("pending",):
            db = {"capabilities": {}, "leads": {}}
            discovery.apply_lead_choice(db, self.key, self.spec, answer, self.sources)
            self.assertIn(self.key, db["leads"])
            self.assertEqual({}, db["capabilities"])
        db = {"capabilities": {}, "leads": {}}
        discovery.apply_lead_choice(db, self.key, self.spec, "discard", self.sources)
        self.assertEqual({"capabilities": {}, "leads": {}}, db)
        self.assertEqual({"1": "yes", "2": "no", "3": "pending", "4": "discard"},
                         discovery.LEAD_CHOICES)

    def test_direct_confirmation_does_not_reverse_an_existing_verdict(self):
        db = {"capabilities": {self.key: {
            **self.spec, "verdict": "no", "sources": ["old"], "observations": []}},
            "leads": {}}
        with self.assertRaisesRegex(ValueError, "Conflicting capability conclusion"):
            discovery.apply_lead_choice(db, self.key, self.spec, "yes", self.sources)


if __name__ == "__main__":
    unittest.main()
