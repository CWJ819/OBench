"""Run from workspace: python -m task_discovery --help."""
import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.error
import urllib.request

from .core import (APPS, import_seeds, merge_candidates, read_jsonl,
                   render_reports, seed_capabilities, stable_id,
                   validate_candidate, write_jsonl)

from .workflow import DISCOVERY, SINGLE, MULTI, candidate_history, manual_tasks, validate_design
from .documented import capabilities_with_documents

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sync_candidates(root, additions=()):
    data = root / 'data'
    data.mkdir(parents=True, exist_ok=True)
    editable = data / 'candidates.json'
    cache = data / 'candidates.jsonl'
    # Serialize CLI writers, including the read/merge after a long model call.
    directory = os.open(data, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        if editable.exists():
            try:
                rows = json.loads(editable.read_text(encoding='utf-8'))
            except json.JSONDecodeError as error:
                raise ValueError(f'{editable}: {error}') from error
        else:
            rows = read_jsonl(cache)
        if not isinstance(rows, list):
            raise ValueError(f'{editable}: 顶层必须是 JSON 数组')
        seen = set()
        for index, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                raise ValueError(f'{editable}: 第 {index} 条必须是对象')
            for field in ('task_id', 'goal'):
                if not isinstance(row.get(field), str) or not row[field].strip():
                    raise ValueError(f'{editable}: 第 {index} 条缺少有效的 {field}')
            if row['task_id'] in seen:
                raise ValueError(f"{editable}: 重复 task_id {row['task_id']}")
            seen.add(row['task_id'])
            if row.get('verify') not in (None, 'PASS', 'FAIL'):
                raise ValueError(f'{editable}: 第 {index} 条 verify 应为 null、PASS 或 FAIL')
        merged = merge_candidates(rows, (r for r in additions if r['task_id'] not in seen))
        if not editable.exists() or rows != merged:
            temp = editable.with_suffix('.json.tmp')
            temp.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            temp.replace(editable)
        expected = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in merged)
        if not cache.exists() or cache.read_text(encoding='utf-8') != expected:
            write_jsonl(cache, merged)
        return merged
    finally:
        os.close(directory)


def report(root):
    data = root / 'data'
    render_reports(root, read_jsonl(data / 'seeds.jsonl'),
                   capabilities_with_documents(root),
                   read_jsonl(data / 'candidates.jsonl'),
                   read_jsonl(data / 'feedback.jsonl'))


def bootstrap(args):
    root = args.root
    seeds = import_seeds(args.source)
    # Source stays untouched. Normalized seeds are reproducible; evidence and
    # candidate/feedback files are maintained separately and never overwritten.
    write_jsonl(root / 'data/seeds.jsonl', seeds)
    caps = seed_capabilities(seeds)
    existing = read_jsonl(root / 'data/capabilities.jsonl')
    custom = [c for c in existing if not c['capability_id'].startswith('seed_')]
    write_jsonl(root / 'data/capabilities.jsonl', caps + custom)
    app_path = root / 'data/apps.json'
    if not app_path.exists():
        app_path.write_text(json.dumps({'source': 'seed_role_catalog_not_device_inventory',
            'apps': [{'app_id': a, 'display_name': b, 'package_hint': c, 'installed': 'unknown'} for a, b, c in APPS]}, ensure_ascii=False, indent=2), encoding='utf-8')
    report(root)
    print(f'Imported {len(seeds)} seeds, {len(caps)} routes. Reports: {root / "reports"}')


def draft(args):
    from .drafts import local_drafts
    rows = local_drafts(read_jsonl(args.root / 'data/seeds.jsonl'))
    sync_candidates(args.root, rows)
    report(args.root)
    print(f'{len(rows)} local hypotheses processed; none marked verified.')


def inventory(args):
    def adb(*command):
        r = subprocess.run([args.adb, '-s', args.serial, *command], capture_output=True, text=True, timeout=45)
        if r.returncode:
            raise RuntimeError(r.stderr.strip() or r.stdout.strip())
        return r.stdout
    state = adb('get-state').strip()
    if state != 'device':
        raise RuntimeError('Selected emulator is not ready: ' + state)
    packages = set(re.findall(r'^package:(\S+)', adb('shell', 'pm', 'list', 'packages'), re.M))
    system = set(re.findall(r'^package:(\S+)', adb('shell', 'pm', 'list', 'packages', '-s'), re.M))
    disabled = set(re.findall(r'^package:(\S+)', adb('shell', 'pm', 'list', 'packages', '-d'), re.M))
    launcher = adb('shell', 'cmd', 'package', 'query-activities', '--brief', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.LAUNCHER')
    launchers = {}
    for package, activity in re.findall(r'^\s*([\w.]+)/([\w.$]+)\s*$', launcher, re.M):
        launchers.setdefault(package, []).append(activity)
    rows = []
    for package in sorted(packages):
        row = {'package_name': package, 'system_app': package in system,
               'enabled': package not in disabled, 'launcher_activities': launchers.get(package, []),
               'display_name': None, 'version': None, 'offline_status': 'unknown'}
        if package in launchers:
            dump = adb('shell', 'dumpsys', 'package', package)
            version = re.search(r'versionName=(\S+)', dump)
            row['version'] = version[1] if version else None
        rows.append(row)
    data = {'serial': args.serial, 'collected_at': now(), 'source': 'adb_read_only', 'apps': rows}
    target = args.root / 'data/inventory.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{len(rows)} packages, {len(launchers)} launchable packages. Saved {target}')


def evidence(args):
    content = args.file.read_text(encoding='utf-8')
    row = {'evidence_id': stable_id('evidence', args.app + args.location + content),
           'app_id': args.app, 'source_type': args.type, 'source_location': args.location,
           'version': args.version, 'excerpt': content, 'collected_at': now()}
    path = args.root / 'data/evidence/records.jsonl'
    rows = read_jsonl(path)
    if row['evidence_id'] not in {r['evidence_id'] for r in rows}:
        write_jsonl(path, rows + [row])
    print(row['evidence_id'])


def context(root):
    return {name: read_jsonl(root / 'data' / filename) for name, filename in [
        ('seeds', 'seeds.jsonl'),
        ('evidence', 'evidence/records.jsonl'), ('feedback', 'feedback.jsonl')]} | {
        'capabilities': capabilities_with_documents(root),
        'apps': json.loads((root / 'data/apps.json').read_text()),
        'inventory': json.loads((root / 'data/inventory.json').read_text()) if (root / 'data/inventory.json').exists() else {'status': 'unavailable; do not assume installation'},
        'existing_candidate_goals': [r['goal'] for r in read_jsonl(root / 'data/candidates.jsonl')]}


def generation_context(args):
    data = context(args.root)
    if args.mode == 'extract':
        return data
    data.pop('existing_candidate_goals')
    data['manual_tasks'] = manual_tasks(args.root)
    data['candidate_history'] = candidate_history(read_jsonl(args.root / 'data/candidates.jsonl'),
                                                  getattr(args, 'focus', ''), data['feedback'])
    # Keep evidence IDs linkable while avoiding repeated documentation excerpts.
    for cap in data['capabilities']:
        if cap.get('verification_status') == 'documented':
            for field in ('scope', 'source_location', 'version'):
                cap.pop(field, None)
    for seed in data['seeds']:
        seed.pop('original_block', None)
        seed.pop('source', None)
        seed['strategies'] = [r['description'] for r in seed['strategies']]
    for row in data['feedback']:
        row['observation_id'] = stable_id('obs', json.dumps(row, sort_keys=True))
    # Keep all package names (including system UI); omit unrelated device metadata.
    if 'apps' in data['inventory']:
        data['inventory'] = {'apps': [
            {k: app[k] for k in ('package_name', 'enabled', 'version') if k in app}
            for app in data['inventory']['apps']]}
    return data


RULES = '''你是 Android GUI 任务发现助手。只生成待人工验证的候选，不执行任务。
用户已确认 seeds 中原始列出的路径可执行，但应用角色映射和新参数不自动得到验证。
不新增应用；未取得设备清单时不得声称应用确实已安装。优先离线、无账号任务。
默认 OsmAnd 地图仅覆盖列支敦士登，不得声称可离线搜索北京。
新能力和入口可以推测，但每个推测都在 questions 中注明。没有依据不声称支持。
避免只改文件名/字符串/旋转角度产生重复模板；同一目标可补充新策略，而不冒充新目标。
最终目标不能指定应用/路线；初始条件和质量约束应明确。图片、文本、设置、信息读取均可。
不要求实现评估器，但需描述可观察的产物或终态。不要编造设备实测或 Mask 实测结果。
入口限制写成具体触发点/限制方式；其他路径应说明如何绕过，而不是只换应用名字。
所有引用 evidence_ids 必须来自提供的 seed task_id、capability_id 或 evidence_id。
只返回 JSON，不要 Markdown。'''


def prompt(args):
    data = generation_context(args)
    if args.mode == 'extract':
        schema = {'capabilities': [{'capability_id': 'unique_id', 'target': 'normalized_target',
            'app_ids': ['app_role'], 'input': {'type': 'txt'}, 'output': {'type': 'pdf'},
            'strategy': '具体入口和操作描述', 'entry_points': [], 'preconditions': [], 'constraints': [],
            'offline_status': 'unknown', 'evidence_ids': ['provided_id']}]}
        instruction = (
            '逐应用扫描每份证据，提取其中明确支持的独立能力，并保留各入口及前置条件。'
            '无论其他应用是否有相同功能，都应收录。路径配对和应用序列约束只用于任务生成。'
            '参考已有能力以避免重复，不复制已有 capability_id。'
        )
    else:
        schema = {'candidates': [{'goal': '自然语言目标', 'initial_state': '初始文件/状态和条件',
            'strategies': [{'description': '入口和完整工作流', 'app_sequence': ['com.example.app'], 'entry_restrictions': [{'entry': '具体入口', 'restriction': '模拟何种不可用', 'alternative': '另一策略如何绕过'}]},
                           {'description': '不同应用使用序列的工作流', 'app_sequence': ['com.example.other'], 'entry_restrictions': []}],
            'questions': ['人工要核查的推测及限制'], 'evidence_ids': ['provided_id']}]}
        instruction = f'本批请求 {args.count} 个去重候选，方向：{args.focus}。不足时如实减少，不为凑数编造。'
    rules = RULES
    if args.mode != 'extract':
        rules = DISCOVERY
        candidate = schema['candidates'][0]
        routes = candidate['strategies']
        routes[0]['entry_restrictions'][0]['alternative_route'] = 2
        if args.mode == 'compose':
            rules += '\n' + MULTI
            candidate['stages'] = [
                {'source_ids': ['来源 ID'], 'input': '实际输入', 'output': '实际输出',
                 'adjustment': '沿用的操作与改变的条件'} for _ in range(2)]
            for route in routes:
                route['steps'] = [{'app_sequence': route['app_sequence'], 'operation': '本步操作',
                                   'handoff': '交给下步的材料或最终交付物'} for _ in range(2)]
        else:
            rules += '\n' + SINGLE
    return rules + '\n' + instruction + '\n输出结构：' + json.dumps(schema, ensure_ascii=False) + '\n输入：' + json.dumps(data, ensure_ascii=False)


def known_ids(data):
    return ({r['task_id'] for r in data.get('seeds', [])} | {r['capability_id'] for r in data['capabilities']} |
            {r['evidence_id'] for r in data['evidence']} |
            {r['task_id'] for key in ('manual_tasks', 'candidate_history') for r in data.get(key, [])} |
            {r['observation_id'] for r in data.get('feedback', []) if 'observation_id' in r})


def accept_result(args, content):
    data = generation_context(args)
    known = known_ids(data)
    key = 'capabilities' if args.mode == 'extract' else 'candidates'
    if not isinstance(content, dict) or not isinstance(content.get(key), list):
        raise ValueError(f'Expected object containing list: {key}')
    accepted, rejected = [], []
    existing_goals = {''.join(r['goal'].split()).casefold() for field in ('manual_tasks', 'candidate_history', 'seeds')
                      for r in data.get(field, [])}
    for row in content[key]:
        if not isinstance(row, dict):
            rejected.append({'record': row, 'error': 'Expected object'})
            continue
        try:
            if args.mode != 'extract':
                if args.mode != 'compose':
                    row.pop('stages', None)
                row = validate_candidate(row, known, require_app_sequences=True)
                validate_design(row, data, args.mode == 'compose')
                if ''.join(row['goal'].split()).casefold() in existing_goals:
                    raise ValueError('重复目标（正式任务、历史候选或本批候选）')
                existing_goals.add(''.join(row['goal'].split()).casefold())
            else:
                for field, kind in [('capability_id', str), ('target', str), ('app_ids', list), ('input', dict), ('output', dict), ('strategy', str), ('evidence_ids', list)]:
                    if not isinstance(row.get(field), kind) or not row[field]:
                        raise ValueError('Invalid capability field: ' + field)
                if not set(row['evidence_ids']).issubset(known):
                    raise ValueError('Unknown evidence reference')
                if not all(isinstance(a, str) and a for a in row['app_ids']):
                    raise ValueError('Invalid app role')
                if not all(isinstance(row[f].get('type'), str) for f in ('input', 'output')):
                    raise ValueError('Input/output require type')
                row['verification_status'] = 'candidate'
            accepted.append(row)
        except (ValueError, TypeError, KeyError) as error:
            rejected.append({'record': row, 'error': str(error)})
    if args.mode != 'extract':
        sync_candidates(args.root, accepted)
    else:
        path = args.root / 'data/capabilities.jsonl'
        existing = read_jsonl(path)
        ids = {r['capability_id'] for r in existing}
        write_jsonl(path, existing + [r for r in accepted if r['capability_id'] not in ids])
    if rejected:
        target = args.root / 'data/rejections.jsonl'
        write_jsonl(target, read_jsonl(target) + rejected)
    report(args.root)
    print(f'Accepted {len(accepted)}, rejected {len(rejected)}. Reports updated.')


def model(args):
    text = prompt(args)
    if args.prompt_only:
        args.prompt_only.write_text(text, encoding='utf-8')
        print('Prompt saved; no API request made.')
        return
    if args.response:
        accept_result(args, json.loads(args.response.read_text(encoding='utf-8')))
        return
    key = os.environ.get('OPENAI_API_KEY')
    name = args.model or os.environ.get('OPENAI_MODEL')
    if not key or not name:
        raise ValueError('Set OPENAI_API_KEY and OPENAI_MODEL, or use --prompt-only/--response')
    url = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1').rstrip('/') + '/chat/completions'
    payload = {'model': name, 'messages': [{'role': 'user', 'content': text}], 'max_tokens': args.max_tokens}
    request = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            raw = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors='replace')[:2000].replace(key, '[REDACTED]')
        raise RuntimeError(f'API HTTP {error.code}: {detail}') from None
    folder = args.root / 'data/model_runs'
    folder.mkdir(parents=True, exist_ok=True)
    run_id = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    # Do not save headers, API keys or the full environment.
    (folder / f'{run_id}.json').write_text(json.dumps({'model': name, 'mode': args.mode,
        'prompt': text, 'response': raw, 'created_at': now()}, ensure_ascii=False, indent=2).replace(key, '[REDACTED]'), encoding='utf-8')
    output = raw['choices'][0]['message']['content'].strip()
    if output.startswith('```'):
        output = re.sub(r'^```(?:json)?\s*|\s*```$', '', output)
    accept_result(args, json.loads(output))


def feedback(args):
    known = {r['task_id'] for r in read_jsonl(args.root / 'data/candidates.jsonl') + read_jsonl(args.root / 'data/seeds.jsonl')}
    known.update(r['task_id'] for r in manual_tasks(args.root))
    if args.task_id not in known:
        raise ValueError('Unknown task id')
    path = args.root / 'data/feedback.jsonl'
    write_jsonl(path, read_jsonl(path) + [{'task_id': args.task_id, 'status': args.status,
        'notes': args.notes, 'strategy': args.strategy, 'created_at': now()}])
    report(args.root)
    print('Feedback appended. Original seeds and candidates preserved.')


def main():
    parser = argparse.ArgumentParser(description='Android task discovery: read-only inventory, entry-aware matrices and candidate generation')
    parser.add_argument('--root', type=Path, default=ROOT, help='Data/report destination (default: this package)')
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('bootstrap', help='Import user seeds and build matrices; no device/model access')
    p.add_argument('--source', type=Path, default=WORKSPACE / 'tasks/tasks.md')
    p.set_defaults(func=bootstrap)
    p = commands.add_parser('draft', help='Generate conservative local seed-expansion hypotheses, without API')
    p.set_defaults(func=draft)
    p = commands.add_parser('inventory', help='Collect device package metadata (read only)')
    p.add_argument('--adb', default=os.path.expanduser('~/Android/Sdk/platform-tools/adb'))
    p.add_argument('--serial', required=True)
    p.set_defaults(func=inventory)
    p = commands.add_parser('evidence', help='Import a local text excerpt or manual observation')
    p.add_argument('--app', required=True)
    p.add_argument('--file', type=Path, required=True)
    p.add_argument('--location', required=True)
    p.add_argument('--type', choices=['official_docs', 'source_code', 'apk_resource', 'manual_observation'], required=True)
    p.add_argument('--version', default='unknown')
    p.set_defaults(func=evidence)
    for mode in ['extract', 'generate', 'compose']:
        p = commands.add_parser(mode, help='Model operation; use --prompt-only for no network')
        p.add_argument('--model')
        p.add_argument('--max-tokens', type=int, default=8000)
        p.add_argument('--count', type=int, default=10)
        p.add_argument('--focus', default='现有应用的离线文件/图片处理、系统入口和信息读取；优先新目标')
        group = p.add_mutually_exclusive_group()
        group.add_argument('--prompt-only', type=Path)
        group.add_argument('--response', type=Path, help='Import saved model JSON instead of making a request')
        p.set_defaults(func=model, mode=mode)
    p = commands.add_parser('report', help='Rebuild reports from existing data')
    p.set_defaults(func=lambda a: report(a.root))
    p = commands.add_parser('feedback', help='Append a manual validation observation')
    p.add_argument('task_id')
    p.add_argument('status', choices=['passed', 'failed', 'partial', 'needs_check'])
    p.add_argument('--notes', required=True)
    p.add_argument('--strategy', default='task_level')
    p.set_defaults(func=feedback)
    args = parser.parse_args()
    try:
        sync_candidates(args.root)
        args.func(args)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f'Error: {error}\n')


if __name__ == '__main__':
    main()
