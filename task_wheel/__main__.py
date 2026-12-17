"""python -m task_wheel --help"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import uuid

from . import human
from .design import signature
from .doc_boundaries import enrich
from .evidence import decide, export, observe, register_fixture
from .model import COMPOSE_VERSION, DEFAULT_FOCUS, VERSION, accept, make_prompt, request
from .store import ROOT, dump, initialize, now, require, string, transaction, uid


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def report(db):
    sig={k:signature(t) for k,t in db['tasks'].items()
         if t.get('stages') and not t.get('legacy')
         and all(len(p.get('steps', [])) >= len(t['stages']) for p in t['paths'])}
    counts=lambda xs:dict(Counter(xs))
    checked={v['task_id'] for v in db['validations'].values()
             if v['actor']=='human' and v['task_id'] in db['tasks']}
    return {'environment_id':db['environment_id'],'counts':{k:len(db[k]) for k in
        ('apps','documents','capabilities','tasks','validations','patches','experiences')},
        'capability_status':counts(c['status'] for c in db['capabilities'].values()),
        'task_status':counts(t['status'] for t in db['tasks'].values()),
        'observed_tasks':len(checked),'observed_adopted':sum(db['tasks'][k]['status']=='adopted' for k in checked),
        'validation_outcomes':counts(v['result'] for v in db['validations'].values()),
        'pending_patches':sum(v['decision']=='pending' for v in db['patches'].values()),
        'scoring_methods':counts(f['scorer']['type'] for f in db['fixtures'].values()),
        'operations':counts(c['operation'] for c in db['capabilities'].values()),
        'stage_counts':counts(str(len(s['flow'])) for s in sig.values()),
        'app_combinations':counts(str(s['paths']) for s in sig.values()),
        'strategy_structures':counts(str(s['branching']) for s in sig.values()),
        'rejection_reasons':counts(item['reason'] for r in db['runs'].values() for item in r['rejected']),
        'signatures':sig}


def queue(db, public_ids=False):
    lines=['# 人工验证队列','']
    rows=[(k,t) for k,t in db['tasks'].items() if t['status']=='candidate']
    def rank(item):
        return {'promising':0,'uncertain':1,'low':2}.get(item[1].get('critic',{}).get('rating'),1)
    for k,t in sorted(reversed(rows),key=rank):
        task_id=human.public_id(db,'tasks',k) if public_ids else k
        lines += [f"## {task_id} · {t['goal']}",'',t['initial_state'],'',t.get('success_conditions','终态待明确')]
        if t.get('critic'):
            lines += [t['critic']['reason'],t['critic']['first_check']]
        lines.extend('- '+q for q in t.get('questions',[]))
        methods={}
        stages=t.get('stages',[])
        paths=t.get('paths') or t.get('strategies',[])
        if any(stage.get('options') for stage in stages):
            methods['stages']=stages
        if paths:
            methods['paths']=paths
        if methods:
            lines += ['','<details><summary>模型建议方法</summary>','',
                      json.dumps(methods,ensure_ascii=False,indent=2),'','</details>','']
    return '\n'.join(lines)


def parser():
    p=argparse.ArgumentParser(description='Task Wheel · 带证据的 Android 任务发现')
    p.add_argument('--dir',type=Path,default=ROOT/'task_wheel/data')
    sub=p.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init'); init.add_argument('--project',type=Path,default=ROOT)
    human.add_commands(sub)
    for mode in ('generate','compose','critic','extract'):
        q=sub.add_parser(mode)
        if mode in ('generate','compose'):
            q.add_argument('--no-review',action='store_true',help='Skip immediate terminal review')
            q.add_argument('--no-thinking',action='store_true',help='Disable thinking on a DeepSeek-compatible API')
        if mode=='generate':
            q.add_argument('--docs-only',action='store_true',help='Discover from app documentation without task history')
        if mode=='extract':
            q.add_argument('source')
            q.add_argument('--source-type',choices=['document','observation'])
            q.add_argument('--capabilities-only',action='store_true')
        q.add_argument('--focus',default=DEFAULT_FOCUS)
        q.add_argument('--count',type=int,default=3);q.add_argument('--model',default=os.getenv('OPENAI_MODEL'))
        q.add_argument('--max-tokens',type=int,default=8000)
        g=q.add_mutually_exclusive_group();g.add_argument('--prompt-only',type=Path);g.add_argument('--response',type=Path)
    q=sub.add_parser('observe');q.add_argument('task');q.add_argument('file',type=Path)
    q.add_argument('--result',choices=['success','failed','partial','uncertain','rejected_quality'],default='partial')
    q.add_argument('--actor',choices=['human','agent'],default='human')
    q.add_argument('--mask',action='append',default=[]);q.add_argument('--attempt')
    q=sub.add_parser('review');q.add_argument('patch',nargs='?');q.add_argument('decision',nargs='?',choices=['approved','rejected'])
    q=sub.add_parser('observe-run');q.add_argument('file',type=Path)
    q=sub.add_parser('fixture');q.add_argument('task');q.add_argument('file',type=Path)
    q=sub.add_parser('allow-mask');q.add_argument('package')
    q=sub.add_parser('export');q.add_argument('task');q.add_argument('directory',type=Path)
    q.add_argument('--normal',action='store_true',help='Export adopted task and baseline observations')
    q=sub.add_parser('queue');q.add_argument('output',type=Path)
    q=sub.add_parser('rehearse');q.add_argument('task');q.add_argument('directory',type=Path)
    q.add_argument('--mask',action='append',default=[])
    q=sub.add_parser('enrich-docs',help='Extract missing capability inputs and outputs from stored documents')
    q.add_argument('--recheck',action='store_true',help='Recheck previously extracted fields against the document')
    q.add_argument('--model',default=os.getenv('OPENAI_MODEL'))
    sub.add_parser('coverage')
    return p


def run(args):
    if human.handles(args):
        return human.run(args,run)
    human.resolve_legacy_args(args)
    cmd=args.command
    if cmd=='enrich-docs':
        return enrich(args)
    if cmd in ('generate','compose','extract','critic'):
        require(args.count>0 and args.max_tokens>0,'Positive count and token budget required')
        db=read(args.dir/'wheel.json')
        prompt,allowed=make_prompt(db,args)
        if args.prompt_only:
            args.prompt_only.write_text(prompt,encoding='utf-8')
            return str(args.prompt_only)
        cache=uid('extraction',[VERSION,args.capabilities_only,args.source,db['documents'].get(args.source) or db['validations'].get(args.source),args.model]) if cmd=='extract' else None
        if cache and not args.response:
            for rid,r in db['runs'].items():
                if r.get('extraction_key')==cache and not r['rejected'] and r['accepted']:
                    return {'run':rid,'cached':True,'accepted':r['accepted'],'rejected':[]}
        runid='run_'+uuid.uuid4().hex
        logfile=args.dir/'runs'/(runid+'.json')
        record={'mode':cmd,'prompt_version':COMPOSE_VERSION if cmd=='compose' else VERSION,
                'created_at':now(),'input_hash':uid('input',prompt),
                'model':args.model,'prompt':prompt,'focus':args.focus,'count':args.count,'max_tokens':args.max_tokens}
        if getattr(args,'docs_only',False):
            record['docs_only']=True
        no_thinking=getattr(args,'no_thinking',False)
        if no_thinking:
            record['thinking']='disabled'
        dump(logfile,record)
        try:
            answer,usage=(read(args.response),None) if args.response else request(
                prompt,args.model,args.max_tokens,no_thinking=no_thinking)
            record.update(response=answer,usage=usage)
            dump(logfile,record)
            with transaction(args.dir) as db:
                results=accept(db,args,answer,allowed,run_id=runid)
                db['runs'][runid]={'created_at':record['created_at'],'mode':cmd,'extraction_key':cache if not args.response else None,**results}
                if record.get('docs_only'):
                    db['runs'][runid]['docs_only']=True
                if cmd in ('generate','compose'):
                    db['runs'][runid]['retrieved_capabilities']=sorted(allowed & db['capabilities'].keys())
            record.update(results)
            dump(logfile,record)
            return {'run':runid,**results}
        except Exception as exc:
            record['error']=str(exc)
            dump(logfile,record)
            raise
    if cmd in ('queue','coverage','export','rehearse') or cmd=='review' and not args.decision:
        db=read(args.dir/'wheel.json')
        if cmd=='queue':
            if getattr(args,'public',False):
                with transaction(args.dir) as state:
                    human.assign_ids(state)
                    content=queue(state,public_ids=True)
            else:
                content=queue(db)
            args.output.write_text(content,encoding='utf-8')
            return str(args.output)
        if cmd=='coverage':return report(db)
        if cmd=='review':
            return db['patches'][args.patch] if args.patch else {k:v for k,v in db['patches'].items() if v['decision']=='pending'}
        if cmd=='export' and args.normal:
            t=db['tasks'][args.task]
            require(t['status']=='adopted','Expected an adopted task')
            revision=uid('revision',[t['goal'],t['initial_state']])
            notes={k:v for k,v in db['validations'].items() if v['task_id']==args.task and
                   v['revision']==revision and not v['mask'] and v['actor']=='human'}
            methods=[p for p in db['patches'].values() if p['source'] in notes and
                     p['decision']=='approved' and p['kind'] in ('path','method_attempt')]
            target=args.directory/'task.json'
            dump(target,{'task_id':args.task,'goal':t['goal'],'initial_state':t['initial_state'],
                         'success_conditions':t.get('success_conditions'),'observations':notes,'methods':methods})
            return str(target)
        if cmd=='rehearse':
            import hashlib
            t=db['tasks'][args.task]
            require(t.get('fixture_id') in db['fixtures'],'Register a fixture first')
            require(all(db['apps'][k]['maskable'] for k in args.mask),'Explicit mask approval required')
            bundle={'public':{'task_id':args.task,'goal':t['goal']},
                    'private':{'purpose':'rehearsal','task_id':args.task,'environment_id':db['environment_id'],
                               'goal_hash':hashlib.sha256(t['goal'].encode()).hexdigest(),
                               'fixture':db['fixtures'][t['fixture_id']],
                               'masks':[{'package':k} for k in args.mask]}}
        else:
            bundle=export(db,args.task)
        t=db['tasks'][args.task]
        bundle['private'].update(fixture_id=t['fixture_id'],revision=uid('revision',[t['goal'],t['initial_state']]),
            package_versions={p:a['version'] for p,a in db['apps'].items() if a['enabled'] and a.get('version')
                              and (a['launcher_activities'] or a.get('roles'))})
        for name,contents in bundle.items():dump(args.directory/(name+'.json'),contents)
        return str(args.directory)
    with transaction(args.dir) as db:
        if cmd=='init':
            initialize(db,args.project)
            return report(db)['counts']
        require('environment_id' in db,'Run init first')
        if cmd=='document':
            require(not (args.note or args.reason),'Use document add FILE for feedback')
            k=human.document_record(db,args,Path(args.action))
        elif cmd=='observe':
            k=observe(db,args.task,args.file.read_text(),args.result,args.mask,args.actor,args.attempt)
        elif cmd=='observe-run':
            r=read(args.file)
            t=db['tasks'][r['task_id']]
            require(r['environment_id']==db['environment_id'] and r.get('fixture_id')==t.get('fixture_id')
                    and r.get('revision')==uid('revision',[t['goal'],t['initial_state']]),
                    'Execution environment, fixture or task revision differs')
            require(r.get('status')=='scored' and type(r.get('passed')) is bool and r.get('actor') in ('human','agent'),
                    'Expected a completed task-wheel execution')
            text=r.get('observation') or ('Scorer passed' if r['passed'] else 'Scorer failed')
            k=observe(db,r['task_id'],text,'success' if r['passed'] else 'failed',
                      [r['mask']] if r['mask'] else [],r['actor'],r['start'])
            db['validations'][k].setdefault('artifact',str(args.file.resolve()))
        elif cmd=='review':
            decide(db,args.patch,args.decision)
            k=args.patch
        elif cmd=='allow-mask':
            app=db['apps'][args.package]
            require(app['enabled'] and not app['system_app'] and app['launcher_activities'],
                    'Only enabled non-system launchable apps supported for device masking')
            app['maskable']=True
            k=args.package
        elif cmd=='fixture':
            k=register_fixture(db,args.task,read(args.file))
        elif cmd=='task':
            require(not (args.note or args.reason),'Use task add FILE for feedback')
            t=read(Path(args.action))
            require(string(t.get('goal')) and string(t.get('initial_state')),'Need goal and initial_state')
            refs=t.get('source_candidate_ids',[])
            require(isinstance(refs,list) and all(k in db['tasks'] for k in refs),'Unknown inspiration ID')
            k=uid('manual',[t['goal'],t['initial_state']])
            k=next((tid for tid,old in db['tasks'].items() if tid.startswith('manual_')
                    and old['goal']==t['goal'] and old['initial_state']==t['initial_state']),k)
            db['tasks'].setdefault(k,{**{f:t[f] for f in ('goal','initial_state')},
                'source_candidate_ids':refs,'status':'adopted','paths':[],'success_conditions':t.get('success_conditions','')})
        return k


def main():
    try:
        args=parser().parse_args()
        args.public=True
        result=run(args)
        if not human.handles(args):
            result=human.present_legacy(args,result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        human.review_immediately(args,result,run)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        sys.exit(f'Error: {exc}')


if __name__=='__main__':
    main()
