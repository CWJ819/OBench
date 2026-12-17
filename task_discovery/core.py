"""Pure-data operations; no device mutations or model requests."""
import hashlib
import json
import re
from pathlib import Path


def read_jsonl(path):
    if not Path(path).exists():
        return []
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
    temp.replace(path)


def stable_id(prefix, value):
    return prefix + '_' + hashlib.sha256(value.encode()).hexdigest()[:12]


def import_seeds(source):
    text = Path(source).read_text(encoding='utf-8')
    blocks = re.split(r'(?m)^(\d+)\.\s*', text)
    result = []
    for i in range(1, len(blocks), 2):
        number, block = blocks[i:i+2]
        lines = block.strip().splitlines()
        goal = lines[0].strip()
        routes = []
        for line in lines[1:]:
            match = re.match(r'^([a-z])\.\s*(.+)', line.strip())
            if match:
                routes.append({
                    'strategy_id': f'seed_{int(number):03d}_{match[1]}',
                    'description': match[2], 'steps': [],
                    'verification': 'user_verified',
                    'verification_source': 'User confirmed all manually listed routes are executable; exact UI entries not yet transcribed.',
                    'entry_restrictions': [],
                })
        result.append({
            'task_id': f'seed_{int(number):03d}', 'goal': goal,
            'status': 'user_verified', 'strategies': routes,
            'source': str(source), 'original_block': block.strip(),
            'notes': [] if routes else ['Task confirmed by user; explicit alternative strategies not supplied.'],
        })
    return result


# Curated normalization of user labels; never an assertion about current installs.
APPS = [
    ('chrome', 'Chrome', 'com.android.chrome'),
    ('osmand', 'OsmAnd', 'net.osmand'),
    ('markor', 'Markor', 'net.gsantner.markor'),
    ('collabora', 'Collabora Office', 'com.collabora.libreoffice'),
    ('pocket_paint', 'Pocket Paint', 'org.catrobat.paintroid'),
    ('gallery', 'Gallery (exact app unresolved)', None),
    ('notes', 'Notes (exact app unresolved)', None),
    ('files', 'Files (exact app unresolved)', None),
    ('camera', 'Camera (exact app unresolved)', None),
    ('messages', 'Messages (exact app unresolved)', None),
    ('settings', 'Settings', 'com.android.settings'),
    ('system_ui', 'System UI', 'com.android.systemui'),
]

# task id, target, strategy label, roles, input/output. Roles are interpretations;
# the original strategy text is retained separately as the primary evidence.
MAPPINGS = [
    (1, 'lookup_coordinates', 'a', ['osmand'], 'place', 'coordinates'),
    (1, 'lookup_coordinates', 'b', ['chrome'], 'place', 'coordinates'),
    (2, 'text_to_image', 'a', ['notes'], 'text', 'image'),
    (2, 'text_to_image', 'b', ['gallery'], 'text', 'image'),
    (2, 'text_to_image', 'c', ['pocket_paint'], 'text', 'image'),
    (2, 'text_to_image', 'd', ['messages'], 'text', 'image'),
    (3, 'rotate_image', 'a', ['camera', 'gallery'], 'image', 'image'),
    (3, 'rotate_image', 'b', ['pocket_paint'], 'image', 'image'),
    (3, 'rotate_image', 'c', ['camera', 'pocket_paint'], 'image', 'image'),
    (3, 'rotate_image', 'd', ['files', 'pocket_paint'], 'image', 'image'),
    (4, 'crop_image', 'a', ['camera', 'gallery'], 'image', 'image'),
    (4, 'crop_image', 'b', ['camera', 'notes'], 'image', 'image'),
    (4, 'crop_image', 'c', ['camera', 'files', 'gallery'], 'image', 'image'),
    (5, 'read_battery', 'a', ['system_ui'], 'device', 'answer'),
    (5, 'read_battery', 'b', ['settings'], 'device', 'answer'),
    (6, 'set_wallpaper', 'a', ['camera', 'gallery'], 'image', 'wallpaper'),
    (6, 'set_wallpaper', 'b', ['camera', 'files'], 'image', 'wallpaper'),
    (6, 'set_wallpaper', 'c', ['system_ui'], 'image', 'wallpaper'),
    (8, 'dark_mode', 'a', ['system_ui'], 'device', 'device'),
    (8, 'dark_mode', 'b', ['settings'], 'device', 'device'),
    (9, 'txt_to_pdf', 'a', ['markor'], 'txt', 'pdf'),
    (9, 'txt_to_pdf', 'b', ['collabora'], 'txt', 'pdf'),
    (9, 'txt_to_pdf', 'c', ['files', 'chrome'], 'txt', 'pdf'),
    (10, 'find_occurrence', 'a', ['markor'], 'txt', 'answer'),
    (10, 'find_occurrence', 'b', ['collabora'], 'txt', 'answer'),
    (11, 'word_count', 'a', ['markor'], 'txt', 'answer'),
    (11, 'word_count', 'b', ['collabora'], 'txt', 'answer'),
]


def seed_capabilities(seeds):
    indexed = {s['task_id']: s for s in seeds}
    rows = []
    for number, target, label, roles, input_type, output_type in MAPPINGS:
        task_id = f'seed_{number:03d}'
        task = indexed.get(task_id)
        if not task:
            continue
        route = next((s for s in task['strategies'] if s['strategy_id'].endswith('_' + label)), None)
        if not route:
            continue
        rows.append({
            'capability_id': route['strategy_id'], 'target': target,
            'app_ids': roles, 'app_mapping_status': 'interpreted_needs_confirmation',
            'input': {'type': input_type}, 'output': {'type': output_type},
            'strategy': route['description'], 'entry_points': [],
            'entry_detail_status': 'needs_transcription',
            'preconditions': [], 'constraints': [task['goal']],
            'offline_status': 'unknown', 'verification_status': 'user_verified_route',
            'evidence_ids': [task_id], 'scope': 'Only the user-described route and task; no generalization to all formats or parameters.',
        })
    return rows


def validate_application_paths(strategies):
    """Require distinct application sequences without redundant detours."""
    sequences = []
    for route in strategies:
        apps = route.get('app_sequence')
        if not isinstance(apps, list) or not apps or any(
            not isinstance(app, str) or not re.fullmatch(r'[A-Za-z0-9_]+(?:[.][A-Za-z0-9_]+)+', app)
            for app in apps
        ):
            raise ValueError('Each strategy needs app_sequence with Android package names')
        sequence = tuple(app for index, app in enumerate(apps)
                         if index == 0 or app != apps[index - 1])
        for previous in sequences:
            if sequence == previous:
                raise ValueError('Strategies use the same application sequence')
            shorter, longer = sorted((sequence, previous), key=len)
            remaining = iter(longer)
            if len(shorter) < len(longer) and all(app in remaining for app in shorter):
                raise ValueError('One application sequence strictly contains another')
        route['app_sequence'] = list(sequence)
        sequences.append(sequence)


def validate_candidate(row, known_evidence, *, require_app_sequences=False):
    required = {'goal': str, 'initial_state': str, 'strategies': list, 'questions': list, 'evidence_ids': list}
    for key, kind in required.items():
        if not isinstance(row.get(key), kind) or (kind is str and not row[key].strip()):
            raise ValueError(f'Missing/invalid {key}')
    if len(row['strategies']) < 2:
        raise ValueError('At least two candidate strategies required')
    if not all(isinstance(q, str) and q.strip() for q in row['questions']):
        raise ValueError('Questions must be nonempty strings')
    if not all(isinstance(e, str) for e in row['evidence_ids']):
        raise ValueError('Evidence references must be strings')
    descriptions = []
    for route in row['strategies']:
        if not isinstance(route, dict) or not isinstance(route.get('description'), str) or not route['description'].strip():
            raise ValueError('Strategy must have description')
        descriptions.append(route['description'].strip())
        restrictions = route.get('entry_restrictions', [])
        if not isinstance(restrictions, list):
            raise ValueError('entry_restrictions must be a list')
        for restriction in restrictions:
            if not isinstance(restriction, dict) or not all(
                isinstance(restriction.get(k), str) and restriction[k].strip()
                for k in ('entry', 'restriction', 'alternative')
            ):
                raise ValueError('Restrictions require entry, restriction and alternative')
    if require_app_sequences or any('app_sequence' in route for route in row['strategies']):
        validate_application_paths(row['strategies'])
    if len(set(descriptions)) < 2:
        raise ValueError('Strategies must differ')
    if not row['evidence_ids'] or not set(row['evidence_ids']).issubset(known_evidence):
        raise ValueError('Unknown or missing evidence references')
    # The model cannot promote its own proposal to verified.
    row['status'] = 'candidate'
    row['verify'] = None
    for route in row['strategies']:
        route['verification'] = 'candidate'
        route.setdefault('entry_restrictions', [])
    row['task_id'] = stable_id('candidate', row['goal'].strip())
    return row


def merge_candidates(old, new):
    merged = {r['task_id']: r for r in old}
    seen = {re.sub(r'\s+', '', r['goal']).casefold() for r in old}
    for row in new:
        normalized = re.sub(r'\s+', '', row['goal']).casefold()
        if normalized not in seen:
            merged[row['task_id']] = row
            seen.add(normalized)
    return list(merged.values())


def md(value):
    return str(value).replace('|', '\\|').replace('\n', '<br>')


def render_reports(root, seeds, caps, candidates, feedback):
    reports = root / 'reports'
    reports.mkdir(parents=True, exist_ok=True)
    extra = sorted({a for c in caps for a in c['app_ids']} - {a[0] for a in APPS})
    app_catalog = APPS + [(a, a + ' (model role, unresolved)', None) for a in extra]
    apps = [a[0] for a in app_catalog]
    labels = {'candidate': '候选', 'user_verified_route': '用户路径', 'documented': '文档支持'}
    lines = ['# 能力矩阵', '', '用户路径表示手工种子涉及的应用角色。文档支持表示上游资料列出的功能，安装版本和实际入口待核对。', '',
             '| 目标 | ' + ' | '.join(md(a[1]) for a in app_catalog) + ' |', '|---|' + '---|' * len(app_catalog)]
    for target in sorted({c['target'] for c in caps}):
        group = [c for c in caps if c['target'] == target]
        cells = [', '.join(c['capability_id'] + f" [{labels.get(c['verification_status'], '未核对')}]" for c in group if app in c['app_ids']) or '未知' for app in apps]
        lines.append('| ' + target + ' | ' + ' | '.join(cells) + ' |')
    lines.extend(['', '## 未补齐的种子', '', *[f"- {s['task_id']}: {s['goal']}（用户确认可执行，但未给出具体替代路径）" for s in seeds if not s['strategies']]])
    lines.extend(['', '## 文档能力与依据', '', '| 应用 | 能力 | 适用范围与限制 | 来源 |',
                  '|---|---|---|---|'])
    for c in caps:
        if c['verification_status'] == 'documented':
            details = c['version'] + '。' + c['scope']
            link = f"[{c['evidence_ids'][0]}]({c['source_location']})"
            lines.append('| ' + ' | '.join(map(md, [', '.join(c['app_ids']), c['strategy'], details, link])) + ' |')
    (reports / 'capability_matrix.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    lines = ['# 入口与工作流矩阵', '', '不同入口保留为不同策略，即使共享功能提供者；尚未验证入口限制的实际效果。', '', '| 路径 ID | 目标 | 原始路径或文档功能 | 解释后的角色顺序 | 入口限制 |', '|---|---|---|---|---|']
    for c in caps:
        lines.append('| ' + ' | '.join(map(md, [c['capability_id'], c['target'], c['strategy'], ' → '.join(c['app_ids']), '待补充具体入口与限制方式'])) + ' |')
    (reports / 'entry_matrix.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    observations = {}
    for item in feedback:
        observations.setdefault(item['task_id'], []).append(item)
    lines = ['# 待人工验证候选', '']
    for row in candidates:
        lines += [f"## {row['task_id']}：{row['goal']}", '',
                  '原题验证：' + (row.get('verify') or '未判定'), '',
                  '初始条件：' + row['initial_state'], '']
        for i, stage in enumerate(row.get('stages', []), 1):
            refs = stage.get('source_ids') or [stage.get('source_task_id', '未知')]
            lines.append(f"阶段 {i}（{', '.join(refs)}）：{stage['input']} → {stage['output']}。{stage['adjustment']}")
        for i, strategy in enumerate(row['strategies'], 1):
            sequence = ' → '.join(strategy.get('app_sequence', [])) or '应用序列待补'
            lines += ['', f"路线 {i}（{sequence}）：{strategy['description']}"]
            for j, step in enumerate(strategy.get('steps', []), 1):
                if isinstance(step, dict) and 'handoff' in step:
                    lines.append(f"- 第 {j} 步：{step['operation']} → {step['handoff']}")
            for mask in strategy.get('entry_restrictions', []):
                if isinstance(mask, dict):
                    lines.append(f"- 入口 {mask.get('entry', '')}：{mask.get('restriction', '')}。绕行：{mask.get('alternative', '')}")
        lines += ['', '依据：' + ', '.join(row['evidence_ids']), '', '优先核查：']
        lines.extend('- ' + q for q in row['questions'])
        for obs in observations.get(row['task_id'], []):
            lines.append(f"- 观察（{obs['strategy']}，{obs['status']}）：{obs['notes']}")
        lines.append('')
    (reports / 'task_candidates.md').write_text('\n'.join(lines), encoding='utf-8')
