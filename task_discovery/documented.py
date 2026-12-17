"""Capabilities summarized from the collected upstream documentation."""

from .core import read_jsonl


DOCUMENTED = {
    'markor': [('edit_plain_text', '编辑本地纯文本'), ('edit_markdown', '编辑 Markdown'),
               ('preview_markdown', '从 Markdown 文档进入预览'), ('edit_todo_txt', '编辑 todo.txt')],
    'pocket_paint': [('add_image_text', '向画布插入文字'), ('insert_image', '向画布插入图像'),
                     ('edit_layers', '使用图层'), ('fill_color', '填色'), ('pick_color', '取色'),
                     ('rotate_image', '旋转图像'), ('resize_image', '调整图像大小')],
    'collabora': [('edit_document', '编辑文本文档'), ('edit_spreadsheet', '编辑电子表格'),
                  ('edit_presentation', '编辑演示文稿')],
    'osmand': [('search_address', '搜索地址'), ('search_coordinates', '按坐标搜索'),
               ('search_poi', '搜索兴趣点')],
    'chrome': [('print_webpage', '网页 → 分享 → 打印')],
    'gallery': [('browse_media', '浏览图像、视频及 GIF'), ('edit_image', '编辑图像')],
    'files': [('search_files', '搜索文件'), ('rename_file', '重命名文件'),
              ('move_file', '移动文件'), ('copy_file', '复制文件'), ('share_file', '分享文件')],
    'settings': [('dark_mode', '设置 → 显示 → 深色主题'), ('night_light', '设置 → 显示 → 夜间模式')],
    'system_ui': [('dark_mode', '快捷设置 → 深色主题'), ('night_light', '快捷设置 → 夜间模式')],
}


def capabilities_with_documents(root):
    data = root / 'data'
    capabilities = read_jsonl(data / 'capabilities.jsonl')
    evidence = {row['evidence_id']: row for row in read_jsonl(data / 'evidence/records.jsonl')}
    seen = {row['capability_id'] for row in capabilities}
    for source in evidence.values():
        app = source['app_id']
        entries = source.get('capabilities')
        if entries is None:
            entries = DOCUMENTED.get(app, []) if source['evidence_id'] == 'docs_' + app else []
        for target, description in entries:
            capability_id = f'doc_{app}_{target}'
            if capability_id in seen:
                continue
            seen.add(capability_id)
            capabilities.append({
                'capability_id': capability_id,
                'target': target,
                'app_ids': [app],
                'strategy': description,
                'verification_status': 'documented',
                'evidence_ids': [source['evidence_id']],
                'source_location': source['source_location'],
                'scope': source['excerpt'],
                'version': source['version'],
            })
    return capabilities
