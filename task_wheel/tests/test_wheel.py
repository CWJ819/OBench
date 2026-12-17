import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from task_wheel.__main__ import parser, run
from task_wheel.benchmark import score
from task_wheel.design import compatible, masks, retrieve
from task_wheel.evidence import export
from task_wheel.store import dump


class WheelTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.home=self.root/'data'
        self.cli('init')
        self.a='org.catrobat.paintroid'
        self.b='com.simplemobiletools.draw.pro'

    def cli(self,*args):
        return run(parser().parse_args(['--dir',str(self.home),*map(str,args)]))

    def file(self,name,value):
        path=self.root/name
        if isinstance(value,str):
            path.write_text(value)
        else:
            dump(path,value)
        return path

    def state(self):
        return json.loads((self.home/'wheel.json').read_text())

    def path(self,p):
        return dict(entry=p,app_sequence=[p],providers=[p],required_packages=[p])

    def task(self):
        return self.cli('task',self.file('manual.json',dict(goal='制作标注图片',initial_state='图片已提供')))

    def patch(self,tid,text,kind,value,mask=None,result='success',actor='human'):
        args=['--mask',mask] if mask else []
        vid=self.cli('observe',tid,self.file('note.txt',text),'--result',result,'--actor',actor,*args)
        p=dict(quote=text,reason='实测',scope='此环境及输入',kind=kind,value=value)
        f=self.file('patch.json',{'patches':[p]})
        r=self.cli('extract',vid,'--response',f)
        if r['rejected']:
            return None
        k=r['accepted'][0]
        self.cli('review',k,'approved')
        self.cli('review',k,'approved')
        return k

    def test_human_task_interface_keeps_details_and_direct_decisions(self):
        from unittest.mock import patch
        data = {
            'goal': '把图片插入报告并交付',
            'initial_state': '已有本地图片和文档',
            'success_conditions': '交付报告',
            'stages': [{'goal': '准备图片', 'output': '图片'},
                       {'goal': '插图', 'input': '图片'}],
            'paths': [[{'app': 'Pocket Paint', 'action': '导出图片'},
                       {'app': 'Collabora Office', 'action': '插图'}]],
            'questions': ['确认当前版本的入口。'],
        }
        added = self.cli('task', 'add', self.file('task.json', data))
        self.assertRegex(added['task_id'], r'^[0-9]{4}$')
        detail = self.cli('task', 'show', added['task_id'])
        self.assertEqual(detail['status'], 'adopted')
        self.assertEqual(detail['paths'][0]['app_sequence'], [self.a, 'com.collabora.libreoffice.snapshot'])
        self.assertEqual(detail['stages'][0]['output']['description'], '图片')
        self.assertEqual(detail['questions'], data['questions'])

        pending = [t['id'] for t in self.cli('task', 'list', '--status', 'candidate')]
        with patch('task_wheel.__main__.request', side_effect=OSError('test network failure')) as request:
            rejected = self.cli('task', 'reject', pending[0], '--reason', '与手工题重复', '--model', 'test')
        self.assertEqual(request.call_count, 1)
        self.assertEqual(rejected['status'], 'rejected_quality')
        self.assertEqual(rejected['capability_ids'], [])
        self.assertIn('test network failure', rejected['extraction_errors'][0]['error'])
        detail = self.cli('task', 'show', pending[0])
        self.assertEqual(detail['feedback'][0]['reason'], '与手工题重复')
        self.assertEqual({item['status'] for item in self.cli('task','list')}, {'adopted'})
        self.assertNotIn(pending[0], {item['id'] for item in self.cli('task','list')})
        self.assertIn(pending[0], {item['id'] for item in self.cli('task','list','--status','rejected_quality')})
        self.assertIn(pending[0], {item['id'] for item in self.cli('task','list','--status','all')})

        edited = self.file('edit.json', {'goal': '改写过的任务目标'})
        with patch('task_wheel.__main__.request', return_value=({'patches': []}, None)) as request:
            adopted = self.cli('task', 'accept', pending[1], '--edit', edited,
                               '--note', '两条路线都已确认', '--model', 'test')
        self.assertEqual(adopted['task_id'], pending[1])
        self.assertEqual(adopted['status'], 'adopted')
        self.assertIn('两条路线都已确认', request.call_args.args[0])
        self.assertEqual(self.cli('task', 'show', pending[1])['goal'], '改写过的任务目标')

    def test_human_capability_ids_and_named_inputs(self):
        from unittest.mock import patch
        note = '将共享图片保存为PNG。'
        payload = {'patches': [{
            'kind': 'capability', 'quote': note, 'reason': '实测', 'scope': '当前设备',
            'value': {'operation': 'save_shared_png', 'description': note, 'package': self.a,
                      'input': {'type': 'image'}, 'output': {'formats': ['png']}, 'status': 'verified'},
        }]}
        with patch('task_wheel.__main__.request', return_value=(payload, None)):
            proposed = self.cli('capability', 'propose', '--note', note, '--model', 'test')
        key, = proposed['capability_ids']
        self.assertRegex(key, r'^[0-9]{4}$')
        self.assertEqual(self.cli('capability', 'show', key)['decision'], 'pending')
        accepted = self.cli('capability', 'accept', key)
        self.assertEqual(accepted['capability_id'], key)
        self.assertEqual(self.cli('capability', 'accept', key)['capability_id'], key)
        self.assertEqual(self.cli('capability', 'show', key)['status'], 'verified')
        self.cli('coverage')

        manual = {
            'package': self.a, 'operation': 'combine_images', 'result': 'supported',
            'input': {'base': {'type': 'image'}, 'overlay': {'formats': ['png']}},
            'output': {'type': 'image', 'formats': ['png']}, 'note': '合成两张图',
        }
        new = self.cli('capability', 'add', self.file('capability.json', manual))
        detail = self.cli('capability', 'show', new['capability_id'])
        self.assertEqual(detail['input'], manual['input'])
        self.assertEqual(detail['output'], manual['output'])

        second = copy.deepcopy(payload)
        second['patches'][0]['value']['operation'] = 'other_candidate'
        with patch('task_wheel.__main__.request', return_value=(second, None)):
            another = self.cli('capability', 'propose', '--note', note, '--reason', '补充观察',
                               '--model', 'test')['capability_ids'][0]
        with patch('task_wheel.__main__.request', return_value=({'patches': []}, None)) as request:
            self.cli('capability', 'reject', another, '--reason', '入口描述过宽', '--model', 'test')
        self.assertIn('入口描述过宽', request.call_args.args[0])
        self.assertEqual(self.cli('capability', 'show', another)['decision'], 'rejected')

    def test_human_document_add_extracts_in_one_command(self):
        from unittest.mock import patch
        text = '文档介绍本地图片的预览。'
        file = self.file('input.txt', text)
        answer = {'patches': [{
            'kind': 'capability', 'quote': text, 'scope': '当前文档', 'reason': '文档明确说明',
            'value': {'operation': 'preview_local_image', 'description': text, 'package': self.a,
                      'input': {'type': 'image'}, 'output': {}, 'status': 'documented'},
        }]}
        with patch('task_wheel.__main__.request', return_value=(answer, None)) as request:
            args = ['document', 'add', file, '--app', 'pocket_paint', '--source', 'local', '--model', 'test']
            doc = self.cli(*args)
            self.assertEqual(self.cli(*args), doc)
        self.assertEqual(request.call_count, 1)
        self.assertRegex(doc['document_id'], r'^[0-9]{4}$')
        self.assertEqual(doc['status'], 'parsed')
        self.assertEqual(self.cli('document', 'show', doc['document_id'])['capability_ids'],
                         doc['capability_ids'])

    def test_public_model_run_ids_return_candidate_ids(self):
        from task_wheel.human import present_legacy
        empty = self.file('answer.json', {'tasks': []})
        args = parser().parse_args(['--dir', str(self.home), 'compose', '--response', str(empty)])
        result = run(args)
        public = present_legacy(args, result)
        self.assertRegex(public['run'], r'^[0-9]{4}$')
        self.assertEqual(public['candidates'], [])
        self.assertNotIn('rejected',public)
        self.assertIn(result['run'], self.state()['runs'])
        self.assertEqual(self.cli('run', 'show', public['run'])['response'], {'tasks': []})

    def test_immediate_task_review_in_terminal(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from task_wheel.__main__ import main

        for mode in ('generate', 'compose'):
            response = self.file(f'{mode}.json', {'tasks': [{'goal': f'{mode} 候选 {n}'} for n in range(4)]})
            argv = ['task_wheel', '--dir', str(self.home), mode, '--response', str(response), '--model', 'test']
            output = StringIO()
            with (patch('sys.argv', argv), redirect_stdout(output),
                  patch('sys.stdin.isatty', return_value=True), patch.object(output, 'isatty', return_value=True),
                  patch('builtins.input', side_effect=['yes','reject 不适合','skip','quit']) as ask,
                  patch('task_wheel.__main__.request',return_value=({'patches': []}, None)) as request):
                main()
            self.assertEqual(ask.call_count, 4)
            self.assertEqual(request.call_count, 1)
            saved, _ = json.JSONDecoder().raw_decode(output.getvalue())
            ids = saved['candidates']
            details = [self.cli('task','show',key) for key in ids]
            self.assertEqual([row['status'] for row in details],
                             ['adopted','rejected_quality','candidate','candidate'])
            self.assertEqual(details[1]['feedback'][0]['reason'], '不适合')
            self.assertIn(f'{mode} 候选 0',output.getvalue())

    def test_terminal_review_retries_invalid_utf8(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from task_wheel.__main__ import main

        response = self.file('review.json', {'tasks': [{'goal': '输入异常后继续审核'}]})
        argv = ['task_wheel', '--dir', str(self.home), 'generate', '--response', str(response), '--model', 'test']
        invalid = UnicodeDecodeError('utf-8', b'\xe5', 0, 1, 'incomplete sequence')
        output, errors = StringIO(), StringIO()
        with (patch('sys.argv', argv), redirect_stdout(output), redirect_stderr(errors),
              patch('sys.stdin.isatty', return_value=True), patch.object(output, 'isatty', return_value=True),
              patch('builtins.input', side_effect=[invalid, 'n \udce5', 'n 理由\x1b[D', 'n 最终理由']) as ask,
              patch('task_wheel.__main__.request', return_value=({'patches': []}, None))):
            main()
        self.assertEqual(ask.call_count, 4)
        self.assertEqual(errors.getvalue().count('无法按 UTF-8'), 2)
        self.assertIn('未处理的方向键序列', errors.getvalue())
        result, _ = json.JSONDecoder().raw_decode(output.getvalue())
        task = self.cli('task', 'show', result['candidates'][0])
        self.assertEqual(task['status'], 'rejected_quality')
        self.assertEqual([item['reason'] for item in task['feedback']], ['最终理由'])

    def test_immediate_capability_review_in_terminal(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from task_wheel.__main__ import main

        note = '实测支持编辑图像'
        model_reply = {'patches': [
            {'kind': 'capability', 'scope': '此版本', 'quote': note, 'reason': note,
             'value': {'operation': operation, 'description': note, 'package': self.a,
                       'status': 'verified', 'input': {}, 'output': {}}}
            for operation in ('open_image', 'edit_image')
        ]}
        argv = ['task_wheel','--dir',str(self.home),'capability','propose','--note',note,'--model','test']
        output = StringIO()
        with (patch('sys.argv',argv), redirect_stdout(output),
              patch('sys.stdin.isatty',return_value=True), patch.object(output,'isatty',return_value=True),
              patch('builtins.input',side_effect=['n','accept']),
              patch('task_wheel.__main__.request',side_effect=[(model_reply,None),({'patches': []},None)])):
            main()
        review, _ = json.JSONDecoder().raw_decode(output.getvalue())
        rejected, accepted = [self.cli('capability','show',key) for key in review['capability_ids']]
        self.assertEqual(rejected['decision'],'rejected')
        self.assertEqual(rejected['feedback'][0]['reason'],'人工拒绝')
        self.assertEqual(accepted['status'],'verified')

    def test_terminal_reviews_capabilities_after_repeating_task_rejection(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from task_wheel.__main__ import main

        key = self.cli('task','list','--status','candidate')[0]['id']
        reason = '两个应用的队列互不相通'
        model_reply = {'patches': [
            {'kind':'capability','scope':'当前版本','quote':reason,'reason':reason,
             'value':{'operation':'share_queue','description':reason,'package':app,
                      'status':'refuted','input':{},'output':{}}}
            for app in (self.a, self.b)
        ]}
        args = ['task','reject',key,'--reason',reason,'--model','test']
        output = StringIO()
        with patch('task_wheel.__main__.request',side_effect=[(model_reply,None),({'patches':[]},None)]) as request:
            original = self.cli(*args)
            with (patch('sys.argv',['task_wheel','--dir',str(self.home),*args]), redirect_stdout(output),
                  patch('sys.stdin.isatty',return_value=True), patch.object(output,'isatty',return_value=True),
                  patch('builtins.input',side_effect=['y','reject 证据不足']) as ask):
                main()
        self.assertEqual(ask.call_count,2)
        self.assertEqual(request.call_count,2)
        self.assertEqual(self.cli('task','show',key)['status'],'rejected_quality')
        first, second = original['capability_ids']
        self.assertIn(f'[1/2] 能力候选 {first}',output.getvalue())
        self.assertIn(f'[2/2] 能力候选 {second}',output.getvalue())
        self.assertEqual(self.cli('capability','show',first)['status'],'refuted')
        self.assertEqual(self.cli('capability','show',second)['decision'],'rejected')

    def test_quitting_feedback_review_leaves_next_generated_task_pending(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from task_wheel.__main__ import main

        file = self.file('feedback-review.json', {'tasks':[{'goal':'候选一'},{'goal':'候选二'}]})
        reason = '这个入口不支持图片'
        model_reply = {'patches':[{
            'kind':'capability','quote':reason,'reason':reason,'scope':'当前版本',
            'value':{'operation':'open_image','description':reason,'package':self.a,
                     'status':'refuted','input':{},'output':{}},
        }]}
        argv = ['task_wheel','--dir',str(self.home),'compose','--response',str(file),'--model','test']
        output = StringIO()
        with (patch('sys.argv',argv), redirect_stdout(output),
              patch('sys.stdin.isatty',return_value=True), patch.object(output,'isatty',return_value=True),
              patch('builtins.input',side_effect=['reject '+reason,'quit']) as ask,
              patch('task_wheel.__main__.request',return_value=(model_reply,None))):
            main()
        self.assertEqual(ask.call_count,2)
        self.assertIn('能力候选',output.getvalue())
        self.assertNotIn('候选二',output.getvalue())
        ids = json.JSONDecoder().raw_decode(output.getvalue())[0]['candidates']
        self.assertEqual([self.cli('task','show',key)['status'] for key in ids],
                         ['rejected_quality','candidate'])

    def test_noninteractive_output_has_one_json_object(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from task_wheel.__main__ import main

        file = self.file('response.json',{'tasks':[{'goal':'待审任务'}]})
        argv = ['task_wheel','--dir',str(self.home),'compose','--response',str(file)]
        for tty, extra in ((False,[]),(True,['--no-review'])):
            output = StringIO()
            with (patch('sys.argv',argv+extra), redirect_stdout(output),
                  patch('sys.stdin.isatty',return_value=tty), patch.object(output,'isatty',return_value=tty),
                  patch('builtins.input') as ask):
                main()
            ask.assert_not_called()
            key, = json.loads(output.getvalue())['candidates']
            self.assertEqual(self.cli('task','show',key)['status'],'candidate')

    def test_feedback_cycle(self):
        t=self.task()
        text='当前版本能从共享目录读取并标注 PNG。'
        v=dict(operation='annotate_png',description=text,status='verified',package=self.a,
               input={'type':'shared_file','formats':['png']},output={'type':'shared_file','formats':['png']})
        self.assertIsNone(self.patch(t,text,'capability',v,actor='agent'))
        k=self.patch(t,text,'capability',v)
        self.assertEqual(k,self.patch(t,text,'capability',v))
        p=self.root/'preview'
        self.cli('compose','--focus','annotate_png','--prompt-only',p)
        self.assertIn(text,p.read_text())
        self.assertEqual(len(self.state()['validations']),2)
        self.assertEqual(len(self.state()['patches']),1)
        self.assertTrue(any(c['status']=='verified' and c['input']==v['input'] for c in self.state()['capabilities'].values()))

    def test_end_to_end_export(self):
        t=self.task()
        spec={'avd':'AndroidWorldAvd','snapshot':'base','files':[],
              'scorer':{'type':'text_equals','path':'result.txt','expected':'ok'}}
        self.cli('fixture',t,self.file('fixture.json',spec))
        self.cli('allow-mask',self.a)
        self.patch(t,'人工基线 A 成功','path',self.path(self.a))
        self.patch(t,'人工独立发现 B 路径成功','path',self.path(self.b))
        with self.assertRaises(ValueError):
            export(self.state(),t)
        self.patch(t,'屏蔽 A 后 A 无法启动，B 仍可完成','mask',dict(package=self.a,
                   blocked_observation='A 无法启动',survivor=self.path(self.b)),self.a)
        out=self.root/'export'
        self.cli('export',t,out)
        self.assertEqual(set(json.loads((out/'public.json').read_text())),{'goal','task_id'})
        self.assertTrue(score(spec['scorer'],b'ok',None))
        self.assertFalse(score(spec['scorer'],None,None))
        spec['snapshot']='different'
        self.cli('fixture',t,self.file('fixture.json',spec))
        with self.assertRaises(ValueError):
            export(self.state(),t)

    def test_generation_does_not_replay_manual_fixture(self):
        from task_wheel.model import make_prompt
        db=self.state()
        args=parser().parse_args(['generate'])
        prompt,refs=make_prompt(db,args)
        context=json.loads(prompt.split('资料：\n')[-1])
        self.assertNotIn('The Pacific Ocean',prompt)
        self.assertNotIn('text_to_image',context['cross_app_options'])
        self.assertIn('text_to_image',context['manual_operations'])
        db['runs']['previous']={'mode':'generate','rejected':[],
                                'retrieved_capabilities':sorted(refs & db['capabilities'].keys())}
        _,next_refs=make_prompt(db,args)
        self.assertTrue((next_refs-refs) & db['capabilities'].keys())

    def test_docs_only_prompt_independent_of_manual_tasks(self):
        from task_wheel.model import make_prompt
        args=parser().parse_args(['generate','--docs-only'])
        db=self.state()
        before,allowed=make_prompt(db,args)
        db['tasks'].clear()
        db['experiences'].clear()
        db['documents']={k:v for k,v in db['documents'].items() if v.get('source_type')!='legacy_seed'}
        db['capabilities']={k:v for k,v in db['capabilities'].items() if v.get('status')=='documented'}
        self.assertEqual((before,allowed),make_prompt(db,args))
        data=json.loads(before.split('资料：\n')[-1])
        self.assertTrue(data['capabilities'])
        self.assertNotIn('existing_goals',data)
        self.assertNotIn('manual_operations',before)
        self.assertTrue(all(set(c['evidence_ids'])<=data['documents'].keys()
                            for c in data['capabilities'].values()))

    def test_compose_stores_options_and_previews_application_sequences(self):
        prompt=self.root/'compose-options.txt'
        self.cli('compose','--prompt-only',prompt)
        schema=json.loads(next(line for line in prompt.read_text().splitlines()
                               if line.startswith('{"tasks":')))['tasks'][0]
        self.assertNotIn('paths',schema)
        self.assertEqual([len(stage['options']) for stage in schema['stages']],[2,1])

        files='com.google.android.documentsui'
        png={'type':'image','formats':['png'],'location':'workspace','access':'shared'}
        jpg={**png,'formats':['jpg']}
        draft={'goal':'处理图片并另存为 PDF','initial_state':'本地已有图片','success_conditions':'得到 PDF',
               'stages':[
                   {'goal':'生成副本','input':png,'output':png,'options':[
                       {'apps':[self.a],'provider':self.a,'action':'另存 PNG'},
                       {'apps':[self.b],'provider':self.b,'action':'另存 JPG','output':jpg},
                   ]},
                   {'goal':'导出','input':png,'output':{'formats':['pdf']},'options':[
                       {'apps':[files,self.b],'provider':self.b,'action':'从 Files 交给应用导出'},
                   ]},
               ]}
        answer=self.file('stage-answer.json',{'tasks':[draft]})
        generated=self.cli('compose','--response',answer)
        key,=generated['accepted']
        task=self.cli('task','show',key,'--routes')
        self.assertEqual(task['paths'],[])
        self.assertEqual(task['status'],'candidate')
        self.assertEqual(task['route_preview']['combinations'],2)
        first,second=task['route_preview']['routes']
        self.assertEqual(first['app_sequence'],[self.a,files,self.b])
        self.assertEqual(first['handoffs'],[{'compatibility':'compatible','same_provider':False}])
        self.assertEqual(second['option_indices'],[2,1])
        self.assertEqual(second['handoffs'],[{'compatibility':'conflict','same_provider':True}])
        self.assertEqual(self.cli('coverage')['signatures'][key]['branching'],[2,1])
        queue=self.root/'stage-queue.md'
        self.cli('queue',queue)
        self.assertIn('从 Files 交给应用导出',queue.read_text())

    def test_manual_single_stage_options_can_be_reused_by_compose(self):
        task={'goal':'手动录入图片编辑','initial_state':'存在图片','success_conditions':'生成副本',
              'stages':[{'goal':'编辑一张图片','input':'本地 PNG','output':'处理后的 PNG','options':[
                  {'app':self.a,'action':'用画布处理图片'},
                  {'app':self.b,'action':'用另一应用处理图片'},
              ]}]}
        result=self.cli('task','add',self.file('manual-options.json',task))
        shown=self.cli('task','show',result['task_id'],'--routes')
        self.assertEqual(shown['route_preview']['combinations'],2)
        prompt=self.root/'compose-reuse.txt'
        self.cli('compose','--prompt-only',prompt)
        context=json.loads(prompt.read_text().split('资料：\n')[-1])
        stage=next(stage for stage in context['available_stages'].values() if stage['goal']==task['goal'])
        self.assertEqual([option['provider'] for option in stage['options']],[self.a,self.b])

    def test_compose_keeps_conflicting_handoff_and_same_app_routes(self):
        prompt=self.root/'prompt'
        self.cli('compose','--prompt-only',prompt)
        context=json.loads(prompt.read_text().split('资料：\n')[-1])
        for chain in context['chain_hypotheses']:
            providers=[context['capabilities'][key]['package'] for key in chain['capabilities']]
            self.assertTrue(all(a != b for a,b in zip(providers,providers[1:])))
        source=next(iter(context['capabilities']))
        stage=dict(goal='读写文件',source_ids=[source],input={'type':'shared_file'},output={'type':'shared_file'})
        paths=[]
        for app in (self.a,self.b):
            p=self.path(app)
            p.update(app_sequence=[self.b,app,self.b],required_packages=list({app,self.b}),
                     steps=[dict(action='处理',handoff='交接文件',apps=[x]) for x in (self.b,app,self.b)])
            paths.append(p)
        # Independent middle providers; shared reader is a third package.
        reader='net.gsantner.markor'
        for p in paths:
            p['app_sequence']=[reader,p['providers'][0],reader]
            p['required_packages']=[reader,p['providers'][0]]
            for s,a in zip(p['steps'],p['app_sequence']):
                s.update(apps=[a],provider=a,source_ids=[],hypothesis='测试假设',operation='edit',entry='应用内')
            p['providers']=list(dict.fromkeys(p['app_sequence']))
        task=dict(goal='取标记再构造输出',initial_state='图片及编号',success_conditions='交付文件',
                  stages=[stage]*3,paths=paths,questions=['共享入口能读取吗？'])
        bad=copy.deepcopy(task)
        bad['stages']=[copy.deepcopy(stage) for _ in range(3)]
        bad['stages'][1]['input']={'type':'internal_note'}
        same_app=copy.deepcopy(task)
        first=same_app['paths'][0]
        first['app_sequence']=[reader,reader,self.a]
        first['steps'][1].update(apps=[reader],provider=reader)
        first['steps'][2].update(apps=[self.a],provider=self.a)
        result=self.cli('compose','--response',self.file('answer',dict(tasks=[bad,same_app,task])))
        self.assertEqual(len(set(result['accepted'])),3)
        self.assertEqual(result['rejected'],[])
        drafts=[self.state()['tasks'][key] for key in result['accepted']]
        self.assertTrue(all(task['status']=='candidate' for task in drafts))
        self.assertEqual(drafts[0]['stages'][1]['input'],{'type':'internal_note'})
        self.assertEqual(drafts[1]['paths'][0]['app_sequence'],[reader,reader,self.a])
        self.assertNotIn(reader,[m['package'] for m in masks(paths,self.state())])
        self.assertEqual(compatible({},{}),'unknown')
        report=self.cli('coverage')
        self.assertIn('[1, 2, 1]',report['strategy_structures'])

    def test_shared_provider_without_class_and_idempotent_init(self):
        before=self.state()
        self.cli('init')
        self.assertEqual(before,self.state())
        ctx=retrieve(before,'绘图',False)
        src=next(iter(ctx['capabilities']))
        p=self.path(self.a)
        p['steps']=[dict(provider=self.a,operation='draw',entry='应用内',hypothesis='待测',action='打开画布',handoff='编辑完成',apps=[self.a])]
        other=dict(p,entry='从应用内快捷入口打开')
        t=dict(goal='准备本地图稿',initial_state='有画布',success_conditions='画布保存',
               stages=[dict(goal='完成',input={},output={},source_ids=[src])],
               paths=[p,other],questions=['入口可用？'])
        r=self.cli('generate','--focus','绘图','--response',self.file('response',{'tasks':[t]}))
        self.assertEqual(r['rejected'],[])
        self.assertEqual(self.state()['tasks'][r['accepted'][0]]['paths'],[p,other])

    def test_device_sequence_with_stubbed_adb(self):
        from unittest.mock import patch
        from argparse import Namespace
        from task_wheel.benchmark import execute
        t=self.task()
        spec={'avd':'AndroidWorldAvd','snapshot':'clean','files':[],
              'scorer':{'type':'answer_equals','expected':'42'}}
        self.cli('fixture',t,self.file('fixture.json',spec))
        bundle=self.root/'bundle'
        self.cli('rehearse',t,bundle)
        private=json.loads((bundle/'private.json').read_text())
        snapshots=[]
        def adb(cmd,timeout):
            parts=cmd[3:]
            if parts==['emu','avd','name']:
                return b'AndroidWorldAvd\nOK'
            if parts[:3]==['emu','avd','snapshot']:
                snapshots.append(parts[-1])
                return b'OK'
            if parts[-1].startswith('dumpsys package '):
                pkg=parts[-1].split()[-1]
                return ('versionName='+private['package_versions'][pkg]).encode()
            if parts[-1]=='getprop sys.boot_completed':
                return b'1'
            return b''
        args=Namespace(bundle=bundle,serial='emulator-5554',materials=self.root,mask=None,
                       restore_snapshot='clean',adb='adb',output=self.root/'runs',human=True)
        with patch('subprocess.check_output',side_effect=adb), patch('builtins.input',side_effect=['','42','人工看到 42']):
            result=execute(args)/'result.json'
        self.assertEqual(snapshots,['clean','clean'])
        self.assertTrue(json.loads(result.read_text())['passed'])
        key=self.cli('observe-run',result)
        self.assertEqual(self.state()['validations'][key]['actor'],'human')
        self.assertEqual(self.cli('observe-run',result),key)

    def test_document_boundaries_require_citations_and_allow_unknown(self):
        from task_wheel.doc_boundaries import apply, pending
        db=self.state()
        key='doc_pocket_paint_resize_image'
        records={key:pending(db)[key]}
        row={'source_id':'docs_pocket_paint','input':{'type':'image'},
             'input_quote':'并不存在的引文','output':{}}
        result=apply(db,records,{'capabilities':{key:row}},'first')
        self.assertIn(key,result['errors'])
        self.assertEqual(db['capabilities'][key]['input'],{})
        row['input_quote']='调整大小'
        result=apply(db,records,{'capabilities':{key:row}},'second')
        self.assertEqual(result['updated'],[key])
        self.assertEqual(db['capabilities'][key]['output'],{})
        self.assertNotIn(key,pending(db))

    def test_document_extraction_to_generation(self):
        doc=self.cli('document',self.file('doc.txt','文档明确提及读纯文本。'),'--app','markor','--location','local')
        response={'patches':[dict(kind='capability',scope='此版本文档',quote='读纯文本',reason='原文明确',
                    value=dict(status='documented',operation='read_text_example',description='读纯文本',
                    package='net.gsantner.markor',input={},output={}))]}
        key=self.cli('extract',doc,'--response',self.file('response',response))['accepted'][0]
        self.cli('review',key,'approved')
        ctx=retrieve(self.state(),'read_text_example 纯文本',False)
        self.assertIn(doc,ctx['documents'])
        self.assertIn('read_text_example',ctx['operation_groups'])

    def test_generation_keeps_duplicate_and_malformed_drafts_for_review(self):
        from task_wheel.human import present_legacy
        db=self.state()
        cap='limit'
        db['capabilities'][cap]=dict(package=self.a,status='refuted',entry='save_image',
            operation='save_image',description='直接保存不支持PDF',input={},output={},scope='保存菜单',
            evidence_ids=[])
        dump(self.home/'wheel.json',db)
        draft={'goal':db['tasks']['manual_002']['goal'], 'stages':[{'source_ids':[cap,'unknown']}],
               'paths':[{'steps':[{'provider':self.a,'action':'直接保存PDF'}]}], 'questions':False}
        response={'tasks':[draft,draft,{'goal':17,'paths':'未编写'},'另一条提议',None]}
        file=self.file('drafts.json',response)
        args=parser().parse_args(['--dir',str(self.home),'generate','--count','1','--response',str(file)])
        result=run(args)
        public=present_legacy(args,result)
        self.assertEqual(result['rejected'],[])
        self.assertEqual(len(set(public['candidates'])),5)
        self.assertNotIn('rejected',public)
        first=self.cli('task','show',public['candidates'][0])
        self.assertEqual(first['status'],'candidate')
        self.assertEqual(first['raw_model_output']['questions'],False)
        self.assertEqual(first['stages'][0]['source_ids'][1],'unknown')
        self.assertEqual(self.cli('task','show',public['candidates'][3])['goal'],'另一条提议')
        self.assertIsNone(self.cli('task','show',public['candidates'][4])['raw_model_output'])
        self.cli('coverage')
        self.cli('queue',self.root/'queue.md')
        self.cli('compose','--prompt-only',self.root/'prompt.txt')
        self.assertIn(cap,json.loads((self.root/'prompt.txt').read_text().split('资料：\n')[-1])['scoped_restrictions'])
        replay=run(args)
        self.assertTrue(set(replay['accepted']).isdisjoint(result['accepted']))
        with self.assertRaisesRegex(ValueError,'Expected list: tasks'):
            self.cli('generate','--response',self.file('invalid.json',{'tasks':None}))
