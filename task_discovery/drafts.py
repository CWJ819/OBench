"""Conservative local hypotheses; deliberately not verified capabilities."""
from .core import validate_candidate

# Adjacent goals, rather than merely renaming a file in existing seed templates.
DRAFTS = [
 ('seed_003', '将给定照片左右镜像，并保存一份新图片，保留原图。', '已提供一张非对称测试照片。', '图库中打开照片并寻找镜像编辑入口', '从 Files 打开照片到 Pocket Paint，寻找翻转并另存入口', '旋转能力不证明镜像能力；核查两款编辑器是否提供水平翻转。'),
 ('seed_004', '将给定照片缩小为指定像素尺寸，保存副本且不裁去内容。', '提供图片及目标宽高，宽高比与原图一致。', '从图库进入编辑或尺寸调整入口', '直接打开 Pocket Paint 导入图片，寻找图像尺寸入口', '裁剪不等于缩放，尺寸调整能力需要另行验证。'),
 ('seed_007', '在给定图片上画一个红色圆圈突出指定物体，并保存副本。', '提供包含唯一目标物体的图片与标注位置说明。', '从图库编辑入口寻找画笔或标记工具', '从 Files 打开图片到 Pocket Paint，使用绘制工具标记', '两款应用是否都有标记工具；给定位置能否准确表达。'),
 ('seed_007', '在同一张图片上添加两段位于不同位置的文字并保存为一张图片。', '固定图片、两段短英文及两个目标区域。', '从图片编辑入口添加两次文字', '打开 Pocket Paint 导入图片并分别添加文字', '原种子未给出具体路径；两次文字编辑是否可保留，另一路线是否独立成立。'),
 ('seed_009', '创建一份包含标题和三个段落的文档，并保存为可打开的 PDF。', '提供标题、三个英文段落及输出目录；不预先提供 TXT 文件。', '在 Markor 创建文本，再从打印入口生成 PDF', '在 Collabora 创建文档，再从导出或打印入口生成 PDF', '已知导出不自动证明创建和排版能力；核对文本和输出文件。'),
 ('seed_010', '将给定文本文件中的所有指定词替换为另一个词，并另存副本。', '提供仅包含简单英文的 TXT，目标词多次出现。', '在 Markor 中寻找查找替换并另存', '从 Files 在 Collabora 打开，寻找替换并另存', '查找不等于替换；全部替换、词边界及 TXT 另存均需验证。'),
 ('seed_010', '提取给定文本文件中含指定关键词的完整段落，保存为新文本文件。', '固定 TXT，关键词只出现在一个段落。', '在 Markor 查找、选择段落，再创建新文件粘贴', '在 Collabora 查找并复制段落，创建新文档后保存为 TXT', '选择范围、剪贴板和 TXT 输出支持需验证，勿只依赖文字预览。'),
 ('seed_009', '将给定的两段文字合并为一个 PDF，顺序与要求一致。', '提供两个短 TXT 文件和空输出目录。', '在 Markor 创建合并文本，再打印 PDF', '在 Collabora 创建合并文档，再导出 PDF', '多个输入的组合候选由模板提出，不声称来自线性图搜索；核查复制与顺序。'),
 ('seed_006', '仅替换主屏幕壁纸，保持锁屏壁纸不变。', '主屏幕和锁屏使用可辨识的不同图片，另提供目标图片。', '从图库打开目标图片，进入设为壁纸入口', '从桌面长按入口选择目标图片', '原种子设置两个位置成功，不证明能单独设置且保留另一个位置。'),
 ('seed_008', '将设备屏幕亮度调到较低水平，并保持自动亮度关闭。', '固定当前亮度，记录初始自动亮度状态。', '从快捷设置面板的亮度入口操作', '从 Settings 的显示设置入口操作', '暗色模式路径不能证明亮度及自动亮度入口；限制仅针对某个入口。'),
 ('seed_005', '查看设备已用与剩余存储空间并报告。', '固定文件集，允许显示近似数值。', '从 Settings 的存储页面读取', '从 Files 的存储概览入口读取', '现有电量任务仅提供系统信息任务启发；Files 是否有概览与计量口径需验证。'),
 ('seed_002', '将一段文字与一张已有照片组合成一张可分享图片。', '提供短英文和照片，要求照片主体完整、文字可读。', '将照片导入 Pocket Paint 后添加文字并导出', '在备忘录中组合照片与文字，使用截图或导出图片', '备忘录的实际包名、插图与输出方式待确认；截图是否符合产物质量要求。'),
]


def local_drafts(seeds):
    known = {s['task_id'] for s in seeds}
    rows = []
    for evidence, goal, initial, first, second, question in DRAFTS:
        if evidence not in known:
            continue
        rows.append(validate_candidate({'goal': goal, 'initial_state': initial,
            'strategies': [{'description': first}, {'description': second}],
            'questions': [question, '指定具体入口限制，并人工确认另一条工作流仍然可执行。'],
            'evidence_ids': [evidence], 'origin': 'local_seed_expansion',
            'novelty_status': 'adjacent_goal_hypothesis', 'priority': 'needs_manual_triage'}, known))
    return rows
