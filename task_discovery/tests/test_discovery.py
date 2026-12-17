import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from argparse import Namespace

from task_discovery.core import import_seeds, seed_capabilities, validate_candidate, merge_candidates, read_jsonl
from task_discovery.__main__ import bootstrap, draft, feedback, accept_result, inventory
from task_discovery.drafts import local_drafts

LEGACY_SEEDS = """1. 请查询北京天安门的经纬度坐标

a. 地图
b. 浏览器

2. 请以图片的形式记录如下一条信息"The Pacific Ocean is the largest Ocean on Earth."

a. 备忘录
b. 图库
c. 画图
d. 短信

3. (拍摄一张照片), 并将图片旋转90度保存. 

a. 相机-图库
b. pocketPaint
c. 相机-pocketPaint
d. 文件-pocketPaint

4. (拍摄一张照片), 并将图片裁剪为大约1:1保存. 

a. 相机-图库
b. 相机-备忘录
c. 相机-文件-图库

5. 查看设备剩余电量

a. 上滑直接显示
b. 设置

6. (拍摄一张照片), 并将其设为锁屏与主页壁纸.

a. 相机-相册/图库/
b. 相机-文件
c. 长按屏幕..

7. (拍摄一张照片), 并在上面标注文字: "the weather is nice today."并保存.

8. 开启暗色模式

a. 下滑
b. settings

9. 请将Download目录下的文件task.txt中的内容以.pdf的格式导出.

a. markor(print)
b. collaboraOffice
c. file-chrome(print)

10. 请告诉我Download目录下的文件task.txt中第5次出现"ea"是在哪个单词中

a. markor
b. collaboraOffice

11. 请告诉我Download目录下的文件task.txt中的总单词数是多少.

a. markor
b. collaboraOffice"""


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        # Legacy role mappings are defined against the original 11 numbered seeds.
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.source = Path(fixture.name) / 'seeds.md'
        self.source.write_text(LEGACY_SEEDS, encoding='utf-8')
        self.seeds = import_seeds(self.source)

    def test_user_paths_and_unlisted_task(self):
        self.assertEqual(len(self.seeds), 11)
        self.assertEqual(sum(len(s['strategies']) for s in self.seeds), 27)
        self.assertEqual(self.seeds[6]['strategies'], [])
        self.assertEqual(self.seeds[6]['status'], 'user_verified')

    def test_shared_provider_different_entry_retained(self):
        rows = seed_capabilities(self.seeds)
        routes = [r for r in rows if r['target'] == 'crop_image']
        self.assertEqual(len(routes), 3)
        self.assertIn(['camera', 'files', 'gallery'], [r['app_ids'] for r in routes])
        self.assertIn(['camera', 'gallery'], [r['app_ids'] for r in routes])

    def test_untrusted_model_cannot_verify(self):
        row = local_drafts(self.seeds)[0]
        row['status'] = 'verified'
        row['strategies'][0]['verification'] = 'verified'
        result = validate_candidate(row, {'seed_003'})
        self.assertEqual(result['status'], 'candidate')
        self.assertEqual(result['strategies'][0]['verification'], 'candidate')

    def test_reject_unknown_evidence_and_duplicate_routes(self):
        row = local_drafts(self.seeds)[0]
        with self.assertRaises(ValueError):
            validate_candidate(row, set())
        row['strategies'][1] = copy.deepcopy(row['strategies'][0])
        with self.assertRaises(ValueError):
            validate_candidate(row, {'seed_003'})

    def test_model_paths_require_distinct_non_containing_app_sequences(self):
        row = local_drafts(self.seeds)[0]
        with self.assertRaisesRegex(ValueError, 'app_sequence'):
            validate_candidate(row, {'seed_003'}, require_app_sequences=True)
        first, second = row['strategies']
        first['app_sequence'] = ['org.catrobat.paintroid']
        second['app_sequence'] = ['org.catrobat.paintroid'] * 2
        with self.assertRaisesRegex(ValueError, 'same application sequence'):
            validate_candidate(row, {'seed_003'})
        second['app_sequence'].insert(0, 'com.android.documentsui')
        with self.assertRaisesRegex(ValueError, 'strictly contains'):
            validate_candidate(row, {'seed_003'})
        second['app_sequence'] = ['com.example.gallery']
        self.assertEqual(validate_candidate(row, {'seed_003'})['status'], 'candidate')

    def test_candidate_merge_preserves_original(self):
        rows = local_drafts(self.seeds)
        changed = copy.deepcopy(rows[0])
        changed['status'] = 'verified'
        result = merge_candidates(rows, [changed])
        self.assertEqual(len(result), len(rows))
        self.assertEqual(result[0]['status'], 'candidate')

    def test_end_to_end_and_incremental_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = Namespace(root=root, source=self.source)
            bootstrap(args)
            draft(args)
            candidates = read_jsonl(root / 'data/candidates.jsonl')
            self.assertEqual(len(candidates), 12)
            feedback(Namespace(root=root, task_id=candidates[0]['task_id'], status='partial', notes='route A worked, route B not tested', strategy='A'))
            bootstrap(args)
            draft(args)
            self.assertEqual(len(read_jsonl(root / 'data/candidates.jsonl')), 12)
            self.assertEqual(len(read_jsonl(root / 'data/feedback.jsonl')), 1)
            self.assertIn('partial', (root / 'reports/task_candidates.md').read_text())
            self.assertIn('相机-文件-图库', (root / 'reports/entry_matrix.md').read_text())

    def test_invalid_model_record_is_auditable(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = Namespace(root=Path(tmp), source=self.source, mode='generate')
            bootstrap(args)
            row = local_drafts(self.seeds)[0]
            row['evidence_ids'] = ['invented']
            accept_result(args, {'candidates': [row]})
            self.assertEqual(len(read_jsonl(args.root / 'data/rejections.jsonl')), 1)
            self.assertEqual(read_jsonl(args.root / 'data/candidates.jsonl'), [])

    def test_inventory_is_explicit_serial_and_read_only(self):
        outputs = iter(['device\n', 'package:com.example.app\npackage:com.android.systemui\n',
                        'package:com.android.systemui\n', '',
                        '  com.example.app/.MainActivity\n', 'versionName=1.2.3\n'])
        def run(command, **kwargs):
            self.assertEqual(command[:3], ['adb', '-s', 'emulator-5554'])
            self.assertFalse(any(x in command for x in ('disable', 'clear', 'install', 'uninstall')))
            return mock.Mock(returncode=0, stdout=next(outputs), stderr='')
        with tempfile.TemporaryDirectory() as tmp, mock.patch('subprocess.run', side_effect=run):
            root = Path(tmp)
            inventory(Namespace(root=root, adb='adb', serial='emulator-5554'))
            data = json.loads((root / 'data/inventory.json').read_text())
            app = next(a for a in data['apps'] if a['package_name'] == 'com.example.app')
            self.assertEqual(app['version'], '1.2.3')
            self.assertEqual(app['launcher_activities'], ['.MainActivity'])


if __name__ == '__main__':
    unittest.main()
