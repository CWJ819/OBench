"""Fill missing handoff fields on existing document-backed capability records."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import uuid

from .evidence import boundary
from .model import RULES, request
from .store import dump, now, require, string, transaction


FIELDS = ('input', 'output')
PROMPT = """为每个列出的文档能力提取该操作自己的输入和输出。每个 ID 恰好返回一次。
所有值必须由该能力所附的文档摘录支持。输入是操作实际消费的东西，输出是操作直接交付的产物或达成的状态。可规范化操作明示的对象类型，例如「旋转图片」支持 image → image，但不证明保存文件、共享目录、PNG/JPEG 或应用间可访问。
优先使用具体、稳定的英文类型，例如 image、video、audio、text、spreadsheet、document、playlist、webpage、map_result、track。文件格式放在 formats，使用小写，不带点，例如轨迹导出 GPX 的适当输出是 {"type":"track","formats":["gpx"]}。
同一种内容处于应用画布、预览、当前媒体播放队列或已保存文件时是不同状态。文档确定是界面内的编辑或显示结果时加 "access":"in_app"，不得推断跨应用可读。调整画布大小输出编辑后的画布图像；取色输出颜色值；播放列表生成只有明确支持导出时才写共享文件。网页打印的输入是 webpage。没有写明保存格式时保留类型并省略 formats。
本次若附 previous，它只是上一轮提议，逐项重新核查或纠正，不当作证据。即使两个方向均为空，也必须为该 ID 返回 source_id、input:{} 和 output:{}。
某个应用能打开某格式，不能因此推断另一个操作也能处理它。不要扩大设备版本、入口、读写权限或格式范围。一个字段不明就省略该字段，一个方向完全不明就填空对象。纯设置或浏览操作可没有可传递文件。
每个非空方向分别引用连续原文作为 input_quote 或 output_quote，并标出文档 ID。逐项核对该引用是否实质支持同一个方向的全部字段。
只返回 JSON，例如 {"capabilities":{"某能力ID":{"source_id":"文档ID","input":{"type":"image"},"input_quote":"旋转图片","output":{"type":"image"},"output_quote":"旋转图片"}}}。示例仅表示结构。"""


def pending(db, recheck=False):
    documents = db['documents']
    return {
        key: {'operation': cap['operation'], 'description': cap['description'],
              'sources': {source: documents[source]['excerpt'] for source in cap['evidence_ids']},
              **({'previous': {field: cap[field] for field in FIELDS},
                  'previous_run': cap['boundary_evidence']['run_id']} if cap.get('boundary_evidence') else {})}
        for key, cap in db['capabilities'].items()
        if cap['status'] == 'documented' and not cap.get('superseded_by')
        and (recheck or not cap.get('boundary_evidence')) and cap['evidence_ids']
        and all(source in documents for source in cap['evidence_ids'])
        and (cap.get('boundary_evidence') or any(not cap.get(field) for field in FIELDS))
    }


def apply(db, records, answer, run_id):
    require(isinstance(answer, dict) and isinstance(answer.get('capabilities'), dict),
            'Expected a capabilities object')
    results = {'updated': [], 'unknown': [], 'skipped': [], 'errors': {}}
    for key, record in records.items():
        try:
            row = answer['capabilities'][key]
            require(isinstance(row, dict), 'Expected a capability object')
            source = row.get('source_id')
            require(source in record['sources'], 'Unknown document source')
            values = {field: boundary(row[field]) for field in FIELDS}
            quotes = {}
            for field, value in values.items():
                if value:
                    quote = row.get(field + '_quote')
                    require(string(quote) and quote in record['sources'][source],
                            f'{field} needs a verbatim citation')
                    quotes[field] = quote
            cap = db['capabilities'].get(key, {})
            prior = cap.get('boundary_evidence', {})
            if (cap.get('status') != 'documented' or cap.get('superseded_by')
                    or prior.get('run_id') != record.get('previous_run')
                    or source not in cap['evidence_ids']
                    or any(cap.get(field) != value for field, value in record.get('previous', {}).items())
                    or db['documents'][source]['excerpt'] != record['sources'][source]):
                results['skipped'].append(key)
                continue
            extracted = {field: value for field, value in values.items()
                         if not cap.get(field) or field in prior.get('quotes', {})}
            cap.update(extracted)
            evidence = {field: quotes[field] for field, value in extracted.items() if value}
            cap['boundary_evidence'] = {'source_id': source, 'run_id': run_id, 'quotes': evidence}
            results['updated' if evidence else 'unknown'].append(key)
        except (ValueError, KeyError, TypeError) as exc:
            results['errors'][key] = str(exc)
    return results


def enrich(args):
    path = args.dir / 'wheel.json'
    records = pending(json.loads(path.read_text(encoding='utf-8')), args.recheck)
    if not records:
        return {'reviewed': 0, 'message': 'No pending documented boundaries'}
    items = list(records.items())
    batches = [dict(items[i:i+9]) for i in range(0, len(items), 9)]
    run_id = 'run_' + uuid.uuid4().hex
    log = args.dir / 'runs' / (run_id + '.json')
    audit = {'mode': 'enrich-docs', 'model': args.model, 'created_at': now(), 'batches': []}
    dump(log, audit)
    counts = dict.fromkeys(('updated', 'unknown', 'skipped', 'errors'), 0)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            pool.submit(request, RULES + '\n' + PROMPT + '\n资料：\n'
                        + json.dumps(batch, ensure_ascii=False), args.model, 6500): batch
            for batch in batches
        }
        for future in as_completed(futures):
            batch = futures[future]
            entry = {'input': batch}
            try:
                answer, usage = future.result()
                entry.update(response=answer, usage=usage)
                with transaction(args.dir) as db:
                    result = apply(db, batch, answer, run_id)
                entry.update(result)
                for key in counts:
                    counts[key] += len(result[key])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                entry['error'] = str(exc)
                counts['errors'] += len(batch)
            audit['batches'].append(entry)
            dump(log, audit)
    return {'run': run_id, 'reviewed': counts['updated'] + counts['unknown'], **counts}
