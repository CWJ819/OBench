"""Human CLI and the adapter to the existing Task Wheel records."""
from argparse import Namespace
from importlib import import_module
from pathlib import Path
import json
import os
import re
import sys

from .design import route_preview
from .evidence import boundary, decide, observe, propose
from .model import DEFAULT_FOCUS
from .store import now, require, string, strings, transaction, uid


TABLES = ('tasks', 'capabilities', 'documents', 'validations', 'patches', 'runs', 'fixtures', 'experiences')
LEGACY_ID_ARGS = {
    'observe': {'task': ('tasks',)},
    'review': {'patch': ('patches',)},
    'extract': {'source': ('documents', 'validations')},
    'fixture': {'task': ('tasks',)},
    'export': {'task': ('tasks',)},
    'rehearse': {'task': ('tasks',)},
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def add_commands(sub):
    # A single positional also preserves the old `task FILE` / `document FILE` forms.
    for name, actions in (
        ('task', ('add', 'accept', 'reject', 'list', 'show')),
        ('capability', ('propose', 'accept', 'reject', 'add', 'list', 'show')),
        ('document', ('add', 'list', 'show')),
    ):
        parser = sub.add_parser(name, help=' / '.join(actions))
        parser.add_argument('action', choices=actions if name == 'capability' else None,
                            metavar='{' + ','.join(actions) + '}')
        parser.add_argument('target', nargs='?', help='ID or JSON/document file, depending on the action')
        parser.add_argument('--model', default=os.getenv('OPENAI_MODEL'))
        parser.add_argument('--note')
        parser.add_argument('--reason')
        if name in ('task', 'capability'):
            parser.add_argument('--edit', type=Path, metavar='JSON', help='Corrections to apply while accepting')
            parser.add_argument('--no-review', action='store_true', help='Skip immediate capability review')
        if name == 'task':
            parser.add_argument('--status', choices=('adopted','candidate','rejected_quality','deferred','all'),
                                default='adopted', help='Filter task list by state (default: adopted)')
            parser.add_argument('--routes', action='store_true', help='Preview app sequences from stage options in task show')
        if name == 'capability':
            parser.add_argument('--task', help='Optional task ID for the observation')
        if name == 'document':
            parser.add_argument('--app')
            parser.add_argument('--source', '--location', dest='location')
            parser.add_argument('--version', default='unknown')
    parser = sub.add_parser('run', help='Show a model run and its recorded response')
    parser.add_argument('action', choices=['show'])
    parser.add_argument('target')


def handles(args):
    return (args.command in ('capability', 'run')
            or args.command in ('task', 'document')
            and args.action in ('add', 'accept', 'reject', 'list', 'show'))


def public_id(db, table, key):
    ids = db.setdefault('human_ids', {}).setdefault(table, {})
    if key not in ids:
        number = max(map(int, ids.values()), default=0) + 1
        require(number <= 9999, f'Four-digit IDs exhausted for {table}')
        ids[key] = f'{number:04d}'
    return ids[key]


def capability_key(db, patch):
    return uid('capability', [patch['value'], patch['scope'], db['environment_id']])


def assign_ids(db):
    for table in TABLES:
        for key in db[table]:
            public_id(db, table, key)
    ids = db['human_ids'].setdefault('capabilities', {})
    for key, patch in db['patches'].items():
        if patch['kind'] != 'capability' or key in ids:
            continue
        if patch['decision'] == 'approved' and capability_key(db, patch) in ids:
            ids[key] = ids[capability_key(db, patch)]
        else:
            public_id(db, 'capabilities', key)


def resolve(db, target, *tables):
    require(string(target), 'Provide a record ID')
    for table in tables:
        if target in db[table]:
            return target
        if table == 'capabilities' and db['patches'].get(target, {}).get('kind') == 'capability':
            return target
    matches = []
    ids = db.get('human_ids', {})
    for table in tables:
        keys = [key for key, code in ids.get(table, {}).items() if code == target]
        if keys:
            # Prefer the real capability after promotion, otherwise the pending proposal.
            matches.append(next((key for key in keys if key in db[table]), keys[0]))
    require(len(matches) == 1, f'Unknown or ambiguous ID: {target}')
    return matches[0]


def resolve_legacy_args(args):
    fields = LEGACY_ID_ARGS.get(args.command, {})
    numeric = {key: tables for key, tables in fields.items()
               if re.fullmatch(r'[0-9]{4}', getattr(args, key) or '')}
    if numeric:
        db = read(args.dir / 'wheel.json')
        for key, tables in numeric.items():
            source_type = getattr(args, 'source_type', None)
            if args.command == 'extract' and source_type:
                tables = ('documents',) if source_type == 'document' else ('validations',)
            setattr(args, key, resolve(db, getattr(args, key), *tables))


def display(db, value):
    """Render known record references while leaving model logs and storage unchanged."""
    if isinstance(value, str):
        for table in TABLES:
            ids = db.get('human_ids', {}).get(table, {})
            if value in ids:
                return ids[value]
        return value
    if isinstance(value, list):
        return [display(db, item) for item in value]
    if isinstance(value, dict):
        return {display(db, key): display(db, item) for key, item in value.items()}
    return value


def package_id(db, name):
    require(string(name), 'Provide an application name or package')
    if name in db['apps']:
        return name
    def normalized(value):
        return re.sub(r'[\W_]+', '', value.casefold())
    names = {
        'com.google.android.apps.photos': 'Google Photos',
        'com.collabora.libreoffice.snapshot': 'Collabora Office',
    }
    matches = [pkg for pkg, item in db['apps'].items()
               if any(normalized(name) == normalized(alias) for alias in
                      [*item.get('roles', []), item.get('display_name') or '', names.get(pkg, ''),
                       ' '.join(pkg.split('.')[-2:])])]
    require(len(matches) <= 1, f'Ambiguous application name: {name}')
    return matches[0] if matches else name


def task_stage_option(db, option):
    require(isinstance(option, dict) and string(option.get('action')), 'Each stage option needs an action')
    apps = option.get('apps', [option.get('app') or option.get('provider')])
    require(strings(apps) and apps, 'Each stage option needs app or apps')
    packages = [package_id(db, app) for app in apps]
    record = {key: value for key,value in option.items() if key != 'app'}
    record.update(apps=packages, provider=package_id(db, option.get('provider') or packages[-1]))
    return record


def task_fields(db, data):
    require(isinstance(data, dict), 'Expected a task JSON object')
    fields = {}
    for field in ('goal', 'initial_state', 'success_conditions'):
        if field in data:
            require(string(data[field]), f'Expected text: {field}')
            fields[field] = data[field].strip()
    if 'questions' in data:
        require(strings(data['questions']), 'questions must be a list of strings')
        fields['questions'] = data['questions']
    if 'stages' in data:
        require(isinstance(data['stages'], list), 'stages must be a list')
        stages = []
        for stage in data['stages']:
            require(isinstance(stage, dict) and string(stage.get('goal')), 'Each stage needs a goal')
            item = {'goal': stage['goal']}
            for field in ('input', 'output'):
                value = stage.get(field, {})
                require(isinstance(value, dict) or string(value), f'Stage {field} must be text or an object')
                item[field] = {'description': value} if isinstance(value, str) else value
            if 'options' in stage:
                require(isinstance(stage['options'], list), 'Stage options must be a list')
                item['options'] = [task_stage_option(db, option) for option in stage['options']]
            stages.append(item)
        fields['stages'] = stages
    if 'paths' in data:
        require(isinstance(data['paths'], list), 'paths must be a list of routes')
        paths = []
        for path in data['paths']:
            require(isinstance(path, list) and path, 'Each route needs a list of steps')
            steps = []
            for step in path:
                require(isinstance(step, dict) and string(step.get('app')) and string(step.get('action')),
                        'Each route step needs an app and an action')
                package = package_id(db, step['app'])
                steps.append({'apps': [package], 'provider': package, 'action': step['action']})
            sequence = [step['provider'] for step in steps]
            packages = list(dict.fromkeys(sequence))
            paths.append({'entry': steps[0]['action'], 'steps': steps, 'app_sequence': sequence,
                          'providers': packages, 'required_packages': packages})
        fields['paths'] = paths
    return fields


def recorded_source(db, text, task_id=None, attempt=None):
    if task_id:
        return observe(db, task_id, text, 'partial', [], attempt=attempt)
    value = {'task_id': None, 'observation': text, 'result': 'partial', 'mask': [],
             'actor': 'human', 'environment_id': db['environment_id'], 'attempt': attempt}
    key = uid('val', value)
    db['validations'].setdefault(key, {**value, 'created_at': now()})
    return key


def feedback(db, args, table, key, task_id=None):
    texts = [value for value in (args.note, args.reason) if string(value)]
    subject = [table, key, args.action]
    source = recorded_source(db, '\n'.join(texts), task_id, uid('feedback', subject)) if texts else None
    event = {'table': table, 'record': key, 'action': args.action, 'note': args.note,
             'reason': args.reason, 'observation_id': source}
    db.setdefault('human_feedback', {}).setdefault(uid('feedback', event), {**event, 'created_at': now()})
    if source and table == 'capabilities':
        item = db[table].get(key) or db['patches'][key]['value']
        db['validations'][source]['capability_context'] = {
            field: item[field] for field in ('package', 'entry', 'operation') if field in item
        }
    return source


def capability_fields(db, data, value=None):
    require(isinstance(data, dict), 'Expected a capability JSON object')
    fields = dict(value or {})
    if 'operation' in data:
        fields['operation'] = data['operation']
    if 'package' in data:
        fields['package'] = package_id(db, data['package'])
    if 'result' in data:
        require(data['result'] in ('supported', 'unsupported'), 'Expected supported or unsupported')
        fields['status'] = 'verified' if data['result'] == 'supported' else 'refuted'
    if 'entry' in data:
        require(data['entry'] is None or string(data['entry']), 'entry must be text')
        fields['entry'] = data['entry']
    if 'note' in data:
        require(string(data['note']), 'note must be text')
        fields['description'] = data['note']
    fields.setdefault('description', fields.get('operation'))
    if 'input' in data:
        input_data = data['input']
        require(isinstance(input_data, dict), 'input must be an object')
        constraints = dict(fields.get('constraints', {}))
        constraints.pop('named_inputs', None)
        if input_data and 'properties' not in input_data and all(isinstance(item, dict) for item in input_data.values()):
            inputs = {name: boundary(item) for name, item in input_data.items()}
            constraints['named_inputs'] = inputs
            fields['input'] = next(iter(inputs.values())) if len(inputs) == 1 else {}
        else:
            fields['input'] = boundary(input_data)
        fields['constraints'] = constraints
    if 'output' in data:
        fields['output'] = boundary(data['output'])
    fields.setdefault('input', {})
    fields.setdefault('output', {})
    return fields


def document_record(db, args, path):
    require(string(args.app) and string(args.location), 'Provide --app and --source')
    text = path.read_text(encoding='utf-8')
    require(string(text), 'Document is empty')
    key = uid('doc', [args.app, args.version, args.location, text])
    db['documents'].setdefault(key, {'app_id': args.app, 'version': args.version,
                                    'excerpt': text, 'source_location': args.location})
    return key


def extract_sources(folder, sources, model, run_extract):
    cap_ids = {}
    errors = []
    for source, capabilities_only in sources:
        try:
            result = run_extract(Namespace(
                command='extract', dir=folder, source=source, capabilities_only=capabilities_only,
                focus=DEFAULT_FOCUS, count=3, model=model, max_tokens=8000,
                prompt_only=None, response=None,
            ))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append({'source': source, 'error': str(exc)})
            continue
        db = read(folder / 'wheel.json')
        cap_ids[source] = [key for key in result['accepted'] if db['patches'][key]['kind'] == 'capability']
        errors.extend({'source': source, 'error': item['reason']} for item in result['rejected'])
    return cap_ids, errors


def apply_task(db, args):
    if args.action == 'add':
        fields = task_fields(db, read(args.target))
        for field in ('goal', 'initial_state', 'success_conditions'):
            require(field in fields, f'Missing required task field: {field}')
        key = uid('manual', [fields['goal'], fields['initial_state']])
        existing = db['tasks'].get(key)
        require(existing is None or all(existing.get(k) == v for k, v in fields.items()),
                'A different task with that goal and initial state already exists')
        db['tasks'].setdefault(key, {'paths': [], **fields, 'status': 'adopted'})
        return key
    key = resolve(db, args.target, 'tasks')
    task = db['tasks'][key]
    status = 'adopted' if args.action == 'accept' else 'rejected_quality'
    require(task['status'] in ('candidate', status), 'This task already has a different decision')
    if args.edit:
        require(args.action == 'accept' and task['status'] == 'candidate', 'Edit a pending task while accepting it')
        task.update(task_fields(db, read(args.edit)))
    task['status'] = status
    return key


def apply_capability(db, args):
    if args.action == 'add':
        data = read(args.target)
        fields = capability_fields(db, data)
        for field in ('operation', 'package', 'status'):
            require(string(fields.get(field)), f'Missing required capability field: {field if field != "status" else "result"}')
        text = json.dumps(data, ensure_ascii=False)
        source = recorded_source(db, text)
        proposal = {'kind': 'capability', 'quote': text, 'scope': data.get('scope') or data.get('note') or 'Manual observation',
                    'reason': 'Human-confirmed capability', 'value': fields}
        key = propose(db, source, proposal)
    else:
        require(string(args.target), 'Provide a capability candidate ID')
        direct = args.target if args.target in db['patches'] else None
        ids = db.get('human_ids', {}).get('capabilities', {})
        key = direct or next((key for key, code in ids.items()
                              if code == args.target and db['patches'].get(key, {}).get('kind') == 'capability'), None)
        require(key is not None and db['patches'][key]['kind'] == 'capability',
                f'Unknown capability candidate ID: {args.target}')
        if args.action == 'reject':
            require(args.edit is None, '--edit is available when accepting')
            decide(db, key, 'rejected')
            return key
        patch = db['patches'][key]
        if patch.get('replaced_by'):
            require(args.edit is None, 'This capability candidate was already accepted with edits')
            key = patch['replaced_by']
        if args.edit:
            require(patch['decision'] == 'pending', 'Edit a pending capability while accepting it')
            data = read(args.edit)
            fields = capability_fields(db, data, patch['value'])
            edited = propose(db, patch['source'], {
                **patch, 'value': fields, 'scope': data.get('scope') or patch['scope'],
            })
            if edited != key:
                decide(db, key, 'rejected')
                patch['replaced_by'] = edited
                db['human_ids']['capabilities'].setdefault(edited, public_id(db, 'capabilities', key))
                key = edited
    decide(db, key, 'approved')
    fact = capability_key(db, db['patches'][key])
    code = public_id(db, 'capabilities', key)
    db['human_ids']['capabilities'].setdefault(fact, code)
    return fact


def document_summary(db, key):
    report = db.get('human_documents', {}).get(key)
    if report is not None:
        return report
    capabilities = [cap for cap, item in db['capabilities'].items() if key in item['evidence_ids']]
    return {'status': 'parsed' if capabilities else 'new', 'capability_ids': capabilities}


def view(args, db):
    assign_ids(db)
    table = {'task': 'tasks', 'document': 'documents', 'capability': 'capabilities', 'run': 'runs'}[args.command]
    if args.action == 'show':
        key = resolve(db, args.target, table)
        data = db[table].get(key)
        if table == 'runs':
            data = read(args.dir / 'runs' / (key + '.json'))
        elif table == 'capabilities' and data is None:
            data = db['patches'][key]
        require(data is not None, 'Unknown record')
        result = {'id': public_id(db, table, key), **display(db, data)}
        notes = [event for event in db.get('human_feedback', {}).values()
                 if event['table'] == table and event['record'] == key]
        if notes:
            result['feedback'] = display(db, notes)
        if table == 'tasks' and getattr(args, 'routes', False):
            result['route_preview'] = route_preview(data.get('stages', []))
        if table == 'documents':
            result.update(display(db, document_summary(db, key)))
        if table == 'capabilities' and key in db[table] and data.get('constraints', {}).get('named_inputs'):
            result['input'] = data['constraints']['named_inputs']
        return result
    if table == 'capabilities':
        return [
            {'id': public_id(db, table, key), 'status': item['status'], 'operation': item['operation']}
            for key, item in db[table].items()
        ] + [
            {'id': public_id(db, table, key), 'status': 'candidate', 'operation': item['value']['operation']}
            for key, item in db['patches'].items()
            if item['kind'] == 'capability' and item['decision'] == 'pending'
        ]
    if table == 'documents':
        return [{'id': public_id(db, table, key), 'app_id': item['app_id'],
                 'status': document_summary(db, key)['status']}
                for key, item in db[table].items() if 'app_id' in item]
    status = args.status
    return [{'id': public_id(db, table, key), 'goal': item['goal'], 'status': item['status']}
            for key, item in db[table].items() if status == 'all' or item['status'] == status]


def run(args, run_extract):
    cmd, action = args.command, args.action
    if action in ('list', 'show'):
        with transaction(args.dir) as db:
            require('environment_id' in db, 'Run init first')
            return view(args, db)
    if action != 'propose':
        require(string(args.target), 'Provide an ID or a filename')
    if getattr(args, 'edit', None):
        require(action == 'accept', '--edit is available when accepting')
    if action == 'reject':
        require(string(args.reason), 'Provide --reason')
    if action == 'propose':
        require(string(args.note), 'Provide --note')
    sources = []
    with transaction(args.dir) as db:
        require('environment_id' in db, 'Run init first')
        assign_ids(db)
        if cmd == 'task':
            key = apply_task(db, args)
            table = 'tasks'
            note = feedback(db, args, table, key, key)
        elif cmd == 'document':
            require(action == 'add', 'Expected document add, list or show')
            key = document_record(db, args, Path(args.target))
            table = 'documents'
            doc_report = db.get('human_documents', {}).get(key, {})
            if doc_report.get('status') != 'parsed':
                sources.append((key, False))
            note = feedback(db, args, table, key)
        elif action == 'propose':
            task_id = resolve(db, args.task, 'tasks') if args.task else None
            key = feedback(db, args, 'tasks' if task_id else 'validations', task_id, task_id)
            note, table = key, 'validations'
        else:
            key = apply_capability(db, args)
            table = 'capabilities'
            note = feedback(db, args, table, key, resolve(db, args.task, 'tasks') if args.task else None)
        if note:
            sources.append((note, True))
        record_id = public_id(db, table, key)
    extracted, errors = extract_sources(args.dir, sources, args.model, run_extract)
    candidates = list(dict.fromkeys(cap for caps in extracted.values() for cap in caps))
    with transaction(args.dir) as db:
        assign_ids(db)
        if cmd == 'document':
            reports = db.setdefault('human_documents', {})
            prior = reports.get(key, {})
            document_caps = list(dict.fromkeys(prior.get('capability_ids', []) + extracted.get(key, [])))
            status = 'parsed'
            if prior.get('status') != 'parsed' and any(item['source'] == key for item in errors):
                status = 'partial' if document_caps else 'failed'
            reports[key] = doc_report = {'status': status, 'capability_ids': document_caps}
            candidates = list(dict.fromkeys(document_caps + candidates))
        id_field = {'tasks': 'task_id', 'documents': 'document_id',
                    'capabilities': 'capability_id', 'validations': 'observation_id'}[table]
        result = {id_field: record_id,
                  'capability_ids': [public_id(db, 'capabilities', key) for key in candidates]}
        if cmd == 'task':
            result['status'] = db[table][key]['status']
        if cmd == 'document':
            result['status'] = doc_report['status']
        if note:
            result['observation_id'] = public_id(db, 'validations', note)
        if errors:
            result['extraction_errors'] = display(db, errors)
        return result


def present_legacy(args, result):
    cmd = args.command
    if getattr(args, 'prompt_only', None) or cmd not in (
        'generate', 'compose', 'critic', 'extract', 'review', 'task', 'document',
        'observe', 'observe-run', 'fixture', 'enrich-docs', 'coverage',
    ):
        return result
    with transaction(args.dir) as db:
        assign_ids(db)
        if isinstance(result, dict) and string(result.get('run')):
            public_id(db, 'runs', result['run'])
        if cmd in ('generate', 'compose'):
            return display(db, {'run': result['run'], 'candidates': result['accepted']})
        if cmd == 'extract' and isinstance(result, dict):
            result = {**result, 'accepted': [public_id(db, 'patches', key) for key in result['accepted']]}
        if cmd == 'review':
            if isinstance(result, str):
                return public_id(db, 'patches', result)
            if not args.patch:
                result = {public_id(db, 'patches', key): item for key, item in result.items()}
        return display(db, result)



def review_preview(kind, item):
    if kind == 'capability':
        fields = ('package', 'operation', 'description', 'entry', 'input', 'output', 'status')
        preview = {field: item['value'][field] for field in fields if field in item['value']}
        preview.update(scope=item['scope'], quote=item['quote'], reason=item['reason'])
        return preview

    fields = ('goal', 'initial_state', 'success_conditions', 'stages', 'questions', 'raw_model_output')
    preview = {field: item[field] for field in fields if field in item}
    paths = item.get('paths') or []
    if paths:
        preview['paths'] = [
            [{field: step[field] for field in ('apps', 'provider', 'action', 'handoff', 'hypothesis') if field in step}
             for step in path['steps']]
            if path.get('steps') else path
            for path in paths
        ]
    elif item.get('strategies'):
        preview['strategies'] = item['strategies']
    return preview


def review_immediately(args, result, execute):
    """Review returned drafts and report whether the user quit the entire session."""
    if getattr(args, 'no_review', False) or not sys.stdin.isatty() or not sys.stdout.isatty():
        return
    if not isinstance(result, dict):
        return
    if args.command in ('generate', 'compose'):
        kind, ids = 'task', result.get('candidates', [])
    elif (args.command, getattr(args, 'action', None)) in (
        ('capability', 'propose'), ('task', 'accept'), ('task', 'reject')
    ):
        kind, ids = 'capability', result.get('capability_ids', [])
    else:
        return

    if not ids:
        return
    try:
        import_module('readline')  # Registers terminal line editing for input().
    except ImportError:
        pass

    aliases = {'y': 'accept', 'yes': 'accept', 'n': 'reject', 'no': 'reject',
               's': 'skip', 'q': 'quit'}
    try:
        for index, key in enumerate(ids, 1):
            item = execute(Namespace(command=kind, action='show', target=key, dir=args.dir))
            pending = item.get('status') == 'candidate' if kind == 'task' else item.get('decision') == 'pending'
            if not pending:
                print(f'{key} 已处理，跳过。')
                continue
            label = '任务' if kind == 'task' else '能力'
            print(f'\n[{index}/{len(ids)}] {label}候选 {key}')
            print(json.dumps(review_preview(kind, item), ensure_ascii=False, indent=2))
            while True:
                try:
                    line = input('审核 [accept/y [备注] | reject/n [理由] | skip/s | quit/q] > ')
                    line.encode('utf-8')  # Refuse undecodable bytes returned via surrogateescape.
                except UnicodeError:
                    print('这行输入无法按 UTF-8 读取，请重新输入。', file=sys.stderr)
                    continue
                if '\x1b' in line:
                    print('这行输入包含未处理的方向键序列，请重新输入。', file=sys.stderr)
                    continue
                command = line.strip().split(maxsplit=1)
                if not command:
                    continue
                action = aliases.get(command[0].lower(), command[0].lower())
                if action == 'quit':
                    print('已退出审核。未处理的候选仍在待审列表。')
                    return True
                if action == 'skip':
                    break
                if action in ('accept', 'reject'):
                    text = command[1] if len(command) == 2 else None
                    decision = Namespace(command=kind, action=action, target=key, dir=args.dir,
                                         note=text if action == 'accept' else None,
                                         reason=(text or '人工拒绝') if action == 'reject' else None,
                                         edit=None, task=None, model=args.model)
                    try:
                        saved = execute(decision)
                    except (OSError, ValueError, KeyError, TypeError) as exc:
                        print(f'{key} 审核命令报错：{exc}', file=sys.stderr)
                    else:
                        print(json.dumps({'decision': action, **saved}, ensure_ascii=False, indent=2))
                        if kind == 'task' and review_immediately(decision, saved, execute):
                            return True
                    break
                print('请输入 accept、reject、skip 或 quit。')
    except (EOFError, KeyboardInterrupt):
        print('\n已退出审核。未处理的候选仍在待审列表。')
        return True
    return False
