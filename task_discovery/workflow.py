"""Prompt contracts and structural checks for human-reviewed task discovery."""
import json
import re


def manual_tasks(root):
    path = root.parent / 'tasks/tasks_manual.json'
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(rows, list):
        raise ValueError(f'{path}: 顶层应为数组')
    ids = set()
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str)
                and row[k].strip() for k in ('task_id', 'goal')):
            raise ValueError(f'{path}: 每条正式任务需要 task_id 和 goal')
        if row['task_id'] in ids:
            raise ValueError(f"{path}: 重复 ID {row['task_id']}")
        ids.add(row['task_id'])
    return rows


def candidate_history(rows, focus, feedback):
    """Keep every goal for novelty; include route details for relevant examples."""
    terms = set(re.findall(r'[a-z0-9_]+', focus.lower()))
    for phrase in re.findall(r'[一-鿿]+', focus):
        terms.update(phrase[i:i+2] for i in range(max(1, len(phrase)-1)))
    observed = {r['task_id'] for r in feedback}
    def relevance(index):
        row = rows[index]
        text = json.dumps(row, ensure_ascii=False).lower()
        return (sum(term in text for term in terms), row['task_id'] in observed, index)
    detailed = set(sorted(range(len(rows)), key=relevance, reverse=True)[:24])
    result = []
    for i, row in enumerate(rows):
        if i in detailed or row['task_id'] in observed:
            result.append(row)
        else:
            result.append({key: row[key] for key in ('task_id', 'goal', 'verify',
                          'evidence_ids', 'questions') if key in row})
    return result


DISCOVERY = """你为 Android GUI 工作流切换实验设计可供人类验证的题目。阅读以下材料后再选题。
manual_tasks 是研究者最终采用的版本，以其中的 goal 和 workspace 为准。可选 routes 是线索；
不要替研究者补写路线标注。source_candidate_ids 只说明灵感来源，人工修改后的结论不可回传给原题。
candidate_history 同时用于避免重复和寻找可复用操作。verify=null 表示未知，未收录不代表失败；
FAIL 只否定原条件下的整题，可复用的局部操作要单独给依据。feedback 中的 strategy、notes 和
status 共同限定实测结论；只测通一路、某种格式、某个入口都不能推广到整题。旧 seeds 只作历史参考。
优先参考当前设备清单和同条件实测；文档、能力矩阵只支持其注明版本与范围。不能从应用已安装推断
离线资源、账户、权限、格式或菜单一定可用。资料冲突时写明要核查什么。
用户目标写成自然指令，交代最终可观察结果，避免指定应用和暗示路线。initial_state 写明
/sdcard/Download/workspace/ 下需要准备的材料；需额外应用状态、联网或权限则单列在该描述中。
默认优先离线；OsmAnd 默认离线地图仅覆盖列支敦士登。不要依赖题目已泄露的答案跳过操作。
按完整应用使用序列判别路线。同一应用中的菜单不同仍算同一路；相邻重复包名折叠后，
任意两条保留路线不能相等或形成严格子序列。不可插入无意义中转或公共系统选择器制造差异。
每题至少给一对可被入口 Mask 区分的完整路线：在受阻路线的 entry_restrictions 中写具体入口、
屏蔽方式、仍可完成的另一条路线编号 alternative_route（从 1 开始）以及绕行原因 alternative。
共享能力或共同阶段可以保留。Mask 是实验设想。questions 优先写一个最省时、最能推翻假设的实测。
先对照正式任务和历史目标，换素材名、角度、字符串不足以构成新题。允许少出或零条。
evidence_ids 只引用输入中的真实任务、能力、证据或观察 ID。输出指定 JSON，禁止声称已实测。"""

SINGLE = """设计单阶段任务：从不同应用的相近能力入手，找到同一份初始材料和同一交付要求。
逐条设想实际入口、关键操作和结果；检查两条路线在其中一个入口受限后仍有可用的替代。
优先补充人工任务和历次候选尚未覆盖的目标。"""

MULTI = """设计至少两个相互依赖的阶段。阶段可以来自 manual_tasks、任意验证状态的历史候选、
文档或能力矩阵，也可以直接从一项有依据的操作开始。不要要求先存在合格单阶段题。
对每阶段列出 source_ids、具体 input、output、adjustment。说明沿用的部分，以及文件格式、
材料、入口或交付要求发生的变化。改变条件后需重新验证。后一阶段必须消费前一步产生的
文件、内容或状态；若可以跳过前一步完成原题，重新设计。所有路线从同一初态到同一终态。
只要求整题多路。2×1×2、1×1×2 都可以；共用一个应用的固定阶段很正常。不要按乘法枚举路线。
每条路线用有序 steps 逐阶段写明实际使用的包名、操作与交接物（最后一步写交付物）。
逐条检查真实格式和交接入口是否兼容，例如“能导出 PNG”不能证明下一应用能从分享入口接收 PNG。
全程 app_sequence 必须等于该路线各步包名拼接并折叠相邻重复后的序列。至少提出一个仅影响
部分路线的具体入口 Mask，并优先把可疑交接列入 questions。"""


def validate_design(row, data, compose):
    routes = row['strategies']
    if not row['questions']:
        raise ValueError('请给出优先人工核查的问题')
    masks = [(i, r) for i, route in enumerate(routes, 1) for r in route['entry_restrictions']]
    if not masks:
        raise ValueError('至少提出一个可区分路线的入口 Mask')
    for i, mask in masks:
        alt = mask.get('alternative_route')
        if type(alt) is not int or alt == i or not 1 <= alt <= len(routes):
            raise ValueError('alternative_route 应指向另一条完整路线（从 1 开始）')
    inventory = data['inventory']
    if 'apps' in inventory:
        packages = {app['package_name'] for app in inventory['apps'] if app.get('enabled', True)}
        for route in routes:
            missing = set(route['app_sequence']) - packages
            if missing:
                raise ValueError(f'设备清单中无可用包名 {sorted(missing)}')
    if not compose:
        return
    stages = row.get('stages')
    if not isinstance(stages, list) or len(stages) < 2:
        raise ValueError('组合题至少需要两个阶段')
    for stage in stages:
        if not isinstance(stage, dict) or not all(isinstance(stage.get(k), str)
                and stage[k].strip() for k in ('input', 'output', 'adjustment')):
            raise ValueError('每阶段需要 input、output、adjustment')
        refs = stage.get('source_ids')
        if not isinstance(refs, list) or not refs or not all(r in row['evidence_ids'] for r in refs):
            raise ValueError('每阶段需要在题目 evidence_ids 中列出的 source_ids')
    for route in routes:
        steps = route.get('steps')
        if not isinstance(steps, list) or len(steps) != len(stages):
            raise ValueError('每条路线应依次覆盖所有阶段')
        sequence = []
        for step in steps:
            if not isinstance(step, dict) or not all(isinstance(step.get(k), str)
                    and step[k].strip() for k in ('operation', 'handoff')):
                raise ValueError('每步需要 operation 和 handoff')
            apps = step.get('app_sequence')
            if not isinstance(apps, list) or not apps:
                raise ValueError('每步需要实际 app_sequence')
            for app in apps:
                if not sequence or sequence[-1] != app:
                    sequence.append(app)
        if sequence != route['app_sequence']:
            raise ValueError('阶段路线与完整 app_sequence 不符')
