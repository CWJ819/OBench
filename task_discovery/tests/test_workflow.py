import copy
import json
from argparse import Namespace
from pathlib import Path
import tempfile
import unittest

from task_discovery.__main__ import ROOT, accept_result, generation_context, prompt, sync_candidates
from task_discovery.core import read_jsonl, write_jsonl


class FlywheelTest(unittest.TestCase):
    def test_composition_and_feedback_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'task_discovery'
            data = root / 'data'
            data.mkdir(parents=True)
            (data / 'apps.json').write_text('{}')
            (root.parent / 'tasks').mkdir()
            manual = {'task_id': 'manual_001', 'goal': '人工改题', 'workspace': '素材'}
            (root.parent / 'tasks/tasks_manual.json').write_text(json.dumps([manual]))
            base = json.loads((ROOT / 'data/candidates.json').read_text())[0]
            base.update(task_id='unused', verify='FAIL')
            sync_candidates(root, [base])
            write_jsonl(data / 'feedback.jsonl', [dict(task_id='unused', status='passed',
                        strategy='局部路线', notes='可读文本')])
            write_jsonl(data / 'evidence/records.jsonl', [dict(evidence_id='doc', app_id='reader',
                        capabilities=[['read', '读取']], source_location='test', version='1', excerpt='text')])
            apps = ['org.example.reader', 'org.example.writer', 'org.example.editor', 'org.example.files']
            (data / 'inventory.json').write_text(json.dumps({'apps': [{'package_name': a} for a in apps]}))
            args = Namespace(root=root, mode='compose', count=1, focus='文件')
            ctx = generation_context(args)
            self.assertIn('manual_001', prompt(args))
            obs = ctx['feedback'][0]['observation_id']
            refs = ['doc_reader_read', 'unused', 'manual_001', obs]
            row = dict(goal='读取编号并交付记录', initial_state='workspace 有编号文件',
                       questions=['输出能否被最后一步接收？'], evidence_ids=refs,
                       stages=[dict(source_ids=[ref], input='上步材料', output='新材料',
                                    adjustment='保留格式') for ref in refs[:3]], strategies=[])
            for alt in apps[1:3]:
                chain = [apps[0], alt, apps[3]]
                row['strategies'].append(dict(description=alt, app_sequence=chain,
                    steps=[dict(operation='操作', handoff='交接文件', app_sequence=[a]) for a in chain]))
            row['strategies'][0]['entry_restrictions'] = [dict(entry='导出', restriction='隐藏入口',
                    alternative='从另一编辑器保存', alternative_route=2)]
            bad = copy.deepcopy(row)
            bad['strategies'][1]['steps'].pop()
            accept_result(args, {'candidates': [bad, row]})
            self.assertEqual(len(read_jsonl(data / 'rejections.jsonl')), 1)
            saved = json.loads((data / 'candidates.json').read_text())
            self.assertEqual(saved[-1]['stages'], row['stages'])
            self.assertIsNone(saved[-1]['verify'])
            self.assertIn('局部路线', (root / 'reports/task_candidates.md').read_text())
            args.mode = 'generate'
            single = prompt(args)
            for value in [obs, manual['goal'], saved[-1]['task_id'], 'doc_reader_read']:
                self.assertIn(value, single)
