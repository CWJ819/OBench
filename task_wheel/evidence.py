"""Only approved, scoped assertions become reusable knowledge."""
import hashlib
from pathlib import PurePosixPath

from .design import validate_path, masks
from .store import now, uid, require, string, strings


def observe(db, task, text, result, mask, actor='human', attempt=None):
    require(task in db['tasks'] and string(text),'Unknown task or empty observation')
    require(all(p in db['apps'] for p in mask),'Unknown masked package')
    t=db['tasks'][task]
    item=dict(task_id=task, observation=text,result=result,mask=sorted(set(mask)),actor=actor,
              environment_id=db['environment_id'],fixture_id=t.get('fixture_id'),
              revision=uid('revision',[t['goal'],t['initial_state']]), attempt=attempt)
    key=uid('val',item)
    db['validations'].setdefault(key,{**item,'created_at':now()})
    return key


def boundary(b):
    require(isinstance(b,dict),'Boundary must be an object')
    for k in ('type','location','access'):
        require(k not in b or string(b[k]),f'Invalid {k}')
    require(strings(b.get('formats',[])) and isinstance(b.get('properties',{}),dict),'Invalid formats/properties')
    return {k:b[k] for k in ('type','formats','location','access','properties') if k in b}


def propose(db, source, p):
    val=db['validations'].get(source)
    doc=db['documents'].get(source)
    require(val or doc,'Unknown evidence')
    quote=p.get('quote')
    require(string(quote) and quote in (val['observation'] if val else doc['excerpt']),
            'Quote must occur in the original source')
    kind=p.get('kind')
    require(kind in ('capability','experience','method_attempt','path','mask','disposition'),'Unknown patch kind')
    require(string(p.get('scope')) and string(p.get('reason')),'Scope and reason required')
    v=p['value']
    require(isinstance(v,dict),'Expected value object')
    if kind=='capability':
        status=v.get('status')
        allowed={'documented','hypothesized'} if doc else {'verified','refuted','uncertain','hypothesized'}
        if val and val['actor']!='human':
            allowed={'uncertain','hypothesized'}
        require(status in allowed and string(v.get('operation')) and string(v.get('description')),
                'Invalid capability or unsupported evidence strength')
        require(v.get('package') in db['apps'] or v.get('package') is None,'Unknown package')
        require(status not in ('verified','refuted') or v.get('package') in db['apps'],'Confirmed capability outcomes need package binding')
        require(not val or val['result']!='rejected_quality' or status in ('uncertain','hypothesized'),
                'A quality rejection cannot establish capability outcomes')
        v={**{k:v.get(k) for k in ('operation','description','package','status')},
           'input':boundary(v['input']),'output':boundary(v['output']),
           'entry':v.get('entry'), 'constraints':v.get('constraints',{}),
           'required_packages':v.get('required_packages',[]),'effects':v.get('effects',[])}
        require(strings(v['required_packages']) and set(v['required_packages'])<=db['apps'].keys()
                and strings(v['effects']) and isinstance(v['constraints'],dict),'Invalid dependencies/effects')
    elif kind=='experience':
        require(string(v.get('rule')),'Missing generation preference')
        v={'rule':v['rule'],'strength':'preference'}
    else:
        require(val and val['actor']=='human','Requires a human validation')
        if kind=='method_attempt':
            require(string(v.get('method')) and v.get('result') in ('success','failed','partial','uncertain'),
                    'Each attempt needs a method and its own result')
            require(string(v.get('outcome')), 'Describe observed outcome or failed step')
            attempt={k:v[k] for k in ('method','result','outcome')}
            if 'path' in v:
                validate_path(v['path'],db)
                attempt['path']={k:v['path'][k] for k in ('entry','providers','app_sequence','required_packages')}
            v=attempt
        elif kind=='path':
            require(val['result']=='success','Complete path needs a successful observation')
            validate_path(v,db)
            v={k:v[k] for k in ('entry','providers','app_sequence','required_packages')}
        elif kind=='mask':
            require(val['result']=='success' and len(val['mask'])==1,'Mask test needs successful masked run')
            require(v.get('package')==val['mask'][0] and string(v.get('blocked_observation')),
                    'Record observed blocked route and surviving route')
            validate_path(v['survivor'],db)
            require(v['package'] not in v['survivor']['app_sequence'],'Mask blocks survivor')
        else:
            require(v.get('status') in ('adopted','rejected_quality','deferred'),'Unknown disposition')
            v={'status':v['status']}
    payload=dict(source=source,kind=kind,scope=p['scope'],quote=quote,reason=p['reason'],value=v)
    target=p.get('target_id')
    if target:
        require(kind=='capability' and target in db['capabilities'],'Unknown capability target')
        payload['target_id']=target
        # A negative result for a narrower scope must never retire a broad capability.
        payload['replace_in_scope']=bool(p.get('replace_in_scope') is True and
            db['capabilities'][target].get('scope')==p['scope'] and
            db['capabilities'][target].get('package')==v.get('package') and
            db['capabilities'][target].get('operation')==v['operation'] and
            all(db['capabilities'][target].get(k)==v.get(k) for k in ('input','output','entry','constraints')))
    k=uid('patch',payload)
    db['patches'].setdefault(k,{**payload,'decision':'pending'})
    return k


def decide(db,key,decision):
    p=db['patches'][key]
    if p['decision']==decision:
        return
    require(p['decision']=='pending','Already decided')
    if decision=='approved':
        kind,v=p['kind'],p['value']
        if kind in ('capability','experience'):
            table='capabilities' if kind=='capability' else 'experiences'
            # Conflicting scoped observations coexist; neither erases the other.
            target=uid(kind,[v,p['scope'],db['environment_id']])
            item=db[table].setdefault(target,{**v,'scope':p['scope'],'environment_id':db['environment_id'],
                                              'evidence_ids':[]})
            if p.get('target_id') and target!=p['target_id']:
                item['related_to']=p['target_id']
                if p['replace_in_scope']:
                    db[table][p['target_id']]['superseded_by']=target
            if p['source'] not in item['evidence_ids']:
                item['evidence_ids'].append(p['source'])
        elif kind=='disposition':
            val=db['validations'][p['source']]
            t=db['tasks'][val['task_id']]
            require(val['revision']==uid('revision',[t['goal'],t['initial_state']]),'Task revision changed')
            t['status']=v['status']
    p.update(decision=decision,decided_at=now())


def register_fixture(db,task,spec):
    import re
    require(string(spec.get('snapshot')) and re.fullmatch(r'[A-Za-z0-9_.-]+',spec['snapshot']),
            'Named clean AVD snapshot required')
    require(string(spec.get('avd')) and isinstance(spec.get('files'),list),'Provide avd and files')
    def relative(name):
        return string(name) and not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts and name not in ('.','')
    names=set()
    for f in spec['files']:
        require(relative(f['path']) and f['path'] not in names and re.fullmatch('[a-f0-9]{64}',f['sha256']),
                'Invalid fixture path/hash')
        names.add(f['path'])
    s=spec['scorer']
    require(s['type'] in ('file_sha256','text_equals','answer_equals','file_absent','image_size'),
            'Unsupported scorer type')
    if s['type']!='answer_equals':
        require(relative(s['path']),'Scorer path must be relative to workspace')
    if s['type']=='file_sha256':
        require(re.fullmatch('[a-f0-9]{64}',s['expected']),'Invalid expected hash')
    if s['type'] in ('text_equals','answer_equals'):
        require(string(s.get('expected')),'Expected text required')
    if s['type']=='image_size':
        require(isinstance(s['expected'],list) and len(s['expected'])==2 and
                all(type(x) is int and x>0 for x in s['expected']),'Expected [width,height]')
    if s['type']=='file_absent':
        require(s['path'] in names,'Deletion scorer requires initial file')
    key=uid('fixture',[db['environment_id'],spec])
    db['fixtures'][key]=spec
    db['tasks'][task]['fixture_id']=key
    return key


def export(db,task):
    t=db['tasks'][task]
    require(t['status']=='adopted','Export requires an adopted task')
    fixture=t.get('fixture_id')
    require(fixture in db['fixtures'],'Register a reproducible fixture before verification')
    paths,observed_masks=[],[]
    for k,p in db['patches'].items():
        if p['decision']!='approved' or p['kind'] not in ('method_attempt','path','mask'):
            continue
        v=db['validations'][p['source']]
        if (v['task_id'],v['fixture_id'],v['revision'],v['environment_id'])!=(
            task,fixture,uid('revision',[t['goal'],t['initial_state']]),db['environment_id']):
            continue
        item={**p['value'],'validation_id':p['source']}
        if p['kind']=='path' and not v['mask']:
            paths.append(item)
        elif p['kind']=='method_attempt' and not v['mask'] and item['result']=='success' and 'path' in item:
            paths.append({**item['path'],'validation_id':p['source']})
        elif p['kind']=='mask':
            observed_masks.append(item)
    usable=[]
    for m in masks(paths,db,approved=True):
        for test in observed_masks:
            if test['package']!=m['package']:
                continue
            for i in m['remaining']:
                if all(paths[i][k]==test['survivor'][k] for k in ('providers','app_sequence','required_packages')):
                    usable.append({**m,'validation_id':test['validation_id']})
                    break
    require(usable,'Missing two independent baseline paths and matching verified package intervention')
    return {'public':{'task_id':task,'goal':t['goal']},'private':{'task_id':task,'goal_hash':hashlib.sha256(t['goal'].encode()).hexdigest(),'environment_id':db['environment_id'],
            'fixture':db['fixtures'][fixture],'paths':paths,'masks':usable}}
