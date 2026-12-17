"""Bounded retrieval, stage handoff checks and whole-path interventions."""
from collections import Counter
from itertools import islice, product
from math import prod
import json
import re

from .store import require, string, strings


def compatible(out, inp):
    """All values describe one boundary; missing information stays unknown."""
    unknown = False
    for key in ('type', 'formats', 'location', 'access'):
        left, right = out.get(key), inp.get(key)
        if not left or not right or 'unknown' in (left, right):
            unknown = True
            continue
        a = left if isinstance(left, list) else [left]
        b = right if isinstance(right, list) else [right]
        if not set(a).intersection(b):
            return 'conflict'
    for k, v in inp.get('properties', {}).items():
        if k not in out.get('properties', {}):
            unknown = True
        elif v != out['properties'][k]:
            return 'conflict'
    return 'unknown' if unknown else 'compatible'


def tokens(text):
    terms = set(re.findall(r'[a-z0-9]+', text.lower()))
    for phrase in re.findall(r'[一-鿿]+', text):
        terms.update(phrase[i:i+2] for i in range(max(1,len(phrase)-1)))
    return terms


def legacy_operations(db):
    return {c['operation'] for c in db['capabilities'].values()
            if c['status']=='legacy_route' and not c.get('superseded_by')}


def retrieve(db, focus, multi, limit=20):
    terms = tokens(focus)
    def ranked(rows):
        return sorted(rows, key=lambda k: -len(terms & tokens(json.dumps(rows[k],ensure_ascii=False))))
    caps = {k:v for k,v in db['capabilities'].items() if not v.get('superseded_by')}
    usage = Counter(cid for t in db['tasks'].values() for st in t.get('stages', [])
                    for cid in st.get('source_ids', []))
    mode = 'compose' if multi else 'generate'
    exposure = Counter()
    for run in db['runs'].values():
        if run['mode'] != mode:
            continue
        exposure.update(run.get('retrieved_capabilities', []))
        for item in run['rejected']:
            row = item.get('record')
            if isinstance(row, dict) and isinstance(row.get('stages'), list):
                for stage in row['stages']:
                    if isinstance(stage, dict) and isinstance(stage.get('source_ids'), list):
                        exposure.update(k for k in stage['source_ids'] if isinstance(k, str))
    ordered = sorted(ranked(caps), key=lambda k: (-len(terms & tokens(
        caps[k]['operation']+' '+caps[k]['description'])), exposure[k], usage[k], caps[k]['status']=='legacy_route'))
    by_effect = {}
    for key in ordered:
        cap=caps[key]
        if cap.get('package') and cap['status']!='refuted':
            by_effect.setdefault(cap['operation'],[]).append(key)
    overlaps={op:keys for op,keys in by_effect.items()
              if len({caps[k]['package'] for k in keys})>=2}
    # Seed discovery with cross-app alternatives; reserve room for speculative
    # matches with different operation names and for fixed stages.
    covered=legacy_operations(db)
    if not multi:
        overlaps={op:keys for op,keys in overlaps.items() if op not in covered}
        if not terms:
            ordered.sort(key=lambda k: caps[k]['operation'] in covered)
    paired=[k for keys in overlaps.values() for k in keys[:4]]
    chosen=list(dict.fromkeys(paired[:limit//2]+ordered))[:limit]
    # Expansion may select an operation outside the topic shortlist.
    chains = []
    if multi:
        frontier = [[c] for c in chosen[:8]
                    if caps[c].get('package') and caps[c]['status'] != 'refuted']
        for depth in (2,3):
            next_paths = []
            for path in frontier:
                tail = caps[path[-1]]
                options = []
                for key in ordered:
                    cap = caps[key]
                    if not cap.get('package') or cap['package'] == tail['package']:
                        continue
                    if cap['operation'] in {caps[x]['operation'] for x in path} or cap['status']=='refuted':
                        continue
                    kind = compatible(tail['output'],cap['input'])
                    if kind != 'conflict':
                        typed = bool(tail['output'].get('type') and cap['input'].get('type'))
                        options.append(((kind != 'compatible', not typed),key,kind))
                for _,key,kind in sorted(options,key=lambda x:x[0])[:2]:
                    next_paths.append(path+[key])
                    chains.append({'capabilities':path+[key], 'last_handoff':kind})
                    if key not in chosen:
                        chosen.append(key)
            frontier = next_paths[:8]
    # Bring in alternative providers for the same operation even when they ranked lower.
    operations={caps[k]['operation'] for k in chosen}
    for key in ordered:
        if key not in chosen and caps[key]['operation'] in operations:
            chosen.append(key)
    groups = {}
    for key in chosen:
        groups.setdefault(caps[key]['operation'],[]).append(key)
    tasks = {k:db['tasks'][k] for k in ranked(db['tasks'])[:8]}
    task_info = {k:{f:t.get(f) for f in ('goal','status','initial_state','routes','strategies','stages','paths')
                    if f in t} for k,t in tasks.items()}
    for key,patch in db['patches'].items():
        if patch['decision']!='approved' or patch['kind'] not in ('method_attempt','path','mask'):
            continue
        validation=db['validations'][patch['source']]
        if validation['task_id'] in task_info:
            task_info[validation['task_id']].setdefault('human_observed_methods',[]).append({
                'kind':patch['kind'],'value':patch['value'],'scope':patch['scope'],
                'validation_id':patch['source'],'fixture_id':validation['fixture_id']})
    docs = {d for k in chosen for d in caps[k]['evidence_ids']}
    packages = {k:r.get('version') for k,r in db['apps'].items() if r['enabled']
                and (r.get('launcher_activities') or r.get('roles'))}
    observations = {k: {f:v[f] for f in ('observation','result','actor','mask','environment_id')}
                    for k,v in db['validations'].items() if k in docs or v['task_id'] in tasks}
    # Keep scoped counter-evidence alongside every selected operation.
    pairs={(caps[k].get('package'),caps[k]['operation']) for k in chosen}
    for k,c in caps.items():
        if k not in chosen and (c.get('package'),c['operation']) in pairs and c['status'] in ('refuted','uncertain','verified'):
            chosen.append(k)
            docs.update(c['evidence_ids'])
            for v in c['evidence_ids']:
                if v in db['validations']:
                    observations[v]=db['validations'][v]
    restrictions={k:c for k,c in caps.items() if c['status']=='refuted'}
    return {'cross_app_options':{op:[k for k in keys if k in chosen] for op,keys in overlaps.items()
                                 if len({caps[k]['package'] for k in keys if k in chosen})>=2},
            'scoped_restrictions':restrictions,'observations':observations,'capabilities': {k:caps[k] for k in chosen}, 'operation_groups':groups,
            'chain_hypotheses':chains, 'documents':{k:v for k,v in db['documents'].items() if k in docs},
            'task_examples':task_info, 'existing_goals':[r['goal'] for r in db['tasks'].values()],
            'experiences':{k:db['experiences'][k] for k in ranked(db['experiences'])[:10]},
            'packages':packages, 'environment_id':db['environment_id']}


def validate_path(p, db):
    for key in ('app_sequence','providers','required_packages'):
        xs=p.get(key)
        require(strings(xs) and xs and all(x in db['apps'] and db['apps'][x]['enabled'] for x in xs),
                f'Missing, disabled or unknown package in {key}')
    require(set(p['app_sequence']+p['providers']) <= set(p['required_packages']),
            'Dependencies must include visited packages and functional providers')
    require(string(p.get('entry')), 'Describe the entry')


def collapse(xs):
    return [x for i,x in enumerate(xs) if not i or x!=xs[i-1]]


def masks(paths, db, approved=False):
    result=[]
    for pkg,app in db['apps'].items():
        if not app.get('maskable') and (approved or app['system_app'] or not app['launcher_activities']):
            continue
        blocked=[i for i,p in enumerate(paths) if pkg in p['app_sequence']]
        remaining=[i for i,p in enumerate(paths) if pkg not in p['app_sequence']]
        if blocked and remaining:
            result.append(dict(package=pkg,blocked=blocked,remaining=remaining))
    return result


def candidate_record(row):
    """Project a model proposal into a reviewable record, keeping any original data."""
    fields = row if isinstance(row, dict) else {}

    def items(value):
        return value if isinstance(value, list) else []

    def text_items(value):
        return [item for item in items(value) if string(item)]

    def boundary(value):
        if string(value):
            return {'description': value}
        return value if isinstance(value, dict) else {}

    def step_record(step):
        return {**step, 'apps': text_items(step.get('apps')),
                'provider': step['provider'] if string(step.get('provider')) else None}

    goal = fields.get('goal', row)
    task = {
        'goal': goal if string(goal) else '模型未填写任务目标',
        'initial_state': '',
        'success_conditions': '',
        'questions': text_items(fields.get('questions')),
        'stages': [],
        'paths': [],
        'status': 'candidate',
    }
    for key in ('initial_state', 'success_conditions'):
        value = fields.get(key)
        if string(value):
            task[key] = value
    for stage in items(fields.get('stages')):
        if isinstance(stage, dict):
            record = {
                **stage,
                'goal': stage['goal'] if string(stage.get('goal')) else '模型未填写阶段目标',
                'source_ids': text_items(stage.get('source_ids')),
                'input': boundary(stage.get('input')),
                'output': boundary(stage.get('output')),
            }
            if 'options' in stage:
                record['options'] = [step_record(option) for option in items(stage['options'])
                                     if isinstance(option, dict)]
            task['stages'].append(record)
    for path in items(fields.get('paths')):
        if not isinstance(path, dict):
            continue
        steps = [step_record(step) for step in items(path.get('steps')) if isinstance(step, dict)]
        task['paths'].append({**path, 'app_sequence': text_items(path.get('app_sequence')), 'steps': steps})
    if not isinstance(row, dict) or any(task.get(key) != value for key, value in fields.items()):
        task['raw_model_output'] = row
    return task


def route_preview(stages, limit=20):
    """Expand a bounded preview of stage choices, keeping matching decisions advisory."""
    choices = [[(index, option) for index, option in enumerate(stage.get('options', []), 1)
                if option['apps']] for stage in stages]
    total = prod(map(len, choices)) if choices else 0
    routes = []
    for combination in islice(product(*choices), min(total, limit)):
        indexes, options = zip(*combination)
        handoffs = []
        for index, (left, right) in enumerate(zip(options, options[1:])):
            output = left.get('output', stages[index]['output'])
            next_input = right.get('input', stages[index+1]['input'])
            try:
                compatibility = compatible(output, next_input)
            except (AttributeError, TypeError):
                compatibility = 'unknown'
            handoffs.append({'compatibility': compatibility,
                             'same_provider': bool(left.get('provider') and left['provider'] == right.get('provider'))})
        routes.append({'option_indices': list(indexes),
                       'app_sequence': collapse([app for option in options for app in option['apps']]),
                       'handoffs': handoffs})
    return {'combinations': total, 'truncated': total > limit, 'routes': routes}


def signature(t):
    stages=t.get('stages',[])
    paths=t.get('paths',[])
    branching=[]
    for index,stage in enumerate(stages):
        options=stage.get('options') or [path['steps'][index] for path in paths if len(path['steps'])>index]
        branching.append(len({tuple(option['apps']) for option in options if option['apps']}))
    return {'functional':[s['goal'] for s in stages],
            'paths':sorted({tuple(collapse(p['app_sequence'])) for p in paths}),
            'flow':[(s['input'].get('type'),s['output'].get('type')) for s in stages],
            'branching':branching}
