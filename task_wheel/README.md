# Task Wheel

在 `~/gui-env` 运行 `python -m task_wheel`。业务主库是 `task_wheel/data/wheel.json`，单次写入带锁并原子替换。每个环境使用独立目录，可通过子命令之前的 `--dir /path/to/wheel` 选择。模型读取结构化记录。图表和 Markdown 都是派生物。

## 人工交互

项目在任务、能力、文档、观察等各自的命名空间中分配四位编号。编号用字符串保存，例如 `0042`。任务和能力候选在新入口中被采纳时沿用原编号。既有记录的内部 ID、证据引用和运行日志继续保留。

| 动作 | 命令 |
|---|---|
| 用实测记录提取能力候选 | `python -m task_wheel capability propose --note "从分享菜单打印，成功生成 PDF"` |
| 接受能力候选 | `python -m task_wheel capability accept CAP_ID` |
| 拒绝能力候选 | `python -m task_wheel capability reject CAP_ID --reason "文档只覆盖预览入口"` |
| 手动录入已确认的能力或限制 | `python -m task_wheel capability add capability.json` |
| 发现任务候选 | `python -m task_wheel generate --count 1` 或 `python -m task_wheel compose --count 1` |
| 采纳任务候选 | `python -m task_wheel task accept TASK_ID --note "两条路线均已走通"` |
| 拒绝任务候选 | `python -m task_wheel task reject TASK_ID --reason "与已有任务重复"` |
| 手动收录任务 | `python -m task_wheel task add task.json` |
| 添加并解析文档 | `python -m task_wheel document add excerpt.txt --app APP --source SOURCE` |

用 `task list` 查看已采纳的任务。待审用 `task list --status candidate`，已拒绝用 `task list --status rejected_quality`，完整历史用 `task list --status all`。能力和文档用 `capability list` 或 `document list` 查四位编号，再用相应的 `show ID` 看详情。可用 `run show RUN_ID` 查看生成日志。接受时需要修正内容，可以加 `--edit edits.json`，只写要修改的字段。

这些决策命令直接保存人工结果。人类入口的 `--reason`、`--note` 还会通过现有提取流程生成 0 到多条能力候选，以 `capability_ids` 返回。提取失败时，已有决定和原文仍保留，命令会返回 `extraction_errors`。文档完整解析后，重复添加同一文档会复用已有结果。生成继续使用原有检索、提示词和模型调用。模型返回的任务统一登记为待审候选，命令以 `candidates` 返回任务 ID。

### 生成后在终端逐条审核

在交互式终端运行 `generate`、`compose` 或 `capability propose` 时，命令会先保存候选，再逐条展示内容。输入 `accept` 或 `y` 接受，输入 `reject` 或 `n` 拒绝。可在同一行附上备注或理由，例如 `reject 与已有任务重复`。直接输入 `reject` 会保存理由「人工拒绝」。输入 `skip` 可留到以后再看，输入 `quit` 可结束本轮审核。

从任务的接受备注或拒绝理由提取到能力候选时，终端会立刻展示这些能力，并逐条审核。直接运行 `task accept` 或 `task reject`、以及在生成后的审核中处理任务，都支持这一步。退出审核后，已保存的任务决定仍然生效。

想直接返回 JSON 时，加 `--no-review`。非交互调用会直接返回 JSON。你仍然可以在另一个终端用 `task accept`、`task reject`、`capability accept` 或 `capability reject` 处理待审候选。

### 多阶段任务的选项

`compose` 按顺序生成 `stages`。每一阶段描述共同的输入和产物，`options` 列出可执行的应用和做法。固定阶段可以只有一个选项。每个选项的 `apps` 按实际访问顺序排列，`provider` 标记其核心功能应用。选项可用自己的 `input` 或 `output` 说明特有的交接条件。

`task show ID` 可以直接看阶段和选项，`task show ID --routes` 另显示至多 20 个组合及各自的应用序列。预览标记已知交接冲突和相邻阶段共用同一功能应用的情况。组合需要人工验证。已有全程路线仍显示在 `paths` 下。

### 手写 JSON

任务必填 `goal`、`initial_state`、`success_conditions`。如需记录阶段，可以添加 `stages`，每项必填 `goal`，也可填 `input`、`output` 和 `options`。手填选项至少写 `app` 和 `action`，使用多个应用时可以填写 `apps` 和 `provider`。每条 `paths` 是按使用顺序排列的一组应用步骤。待验证问题写入可选的 `questions`。

```json
{
  "goal": "将图片打印为 PDF",
  "initial_state": "workspace 中有 receipt.png",
  "success_conditions": "得到一份可打开的 PDF，内容与原图一致",
  "paths": [
    [{"app": "Pocket Paint", "action": "通过分享菜单打印并保存为 PDF"}]
  ]
}
```

能力必填 `package`、`operation`、`result`。结论是 `supported` 或 `unsupported`。可以提供入口、输入输出和观察说明。多个输入可以分别命名，原始输入会完整保存。

```json
{
  "package": "com.collabora.libreoffice.snapshot",
  "operation": "insert_image_and_export_pdf",
  "result": "supported",
  "entry": "文档内插入图片后导出",
  "input": {
    "document": {"type": "document"},
    "image": {"type": "image", "formats": ["png"]}
  },
  "output": {"type": "document", "formats": ["pdf"]}
}
```

## 第一次发现

```bash
python -m task_wheel init
python -m task_wheel generate --count 3 --focus '离线图片处理与导出'
python -m task_wheel compose --count 2 --focus '读取、处理并交付 workspace 文件'
python -m task_wheel queue /tmp/wheel-review.md
```

初始化导入仓库的库存快照、文档、历史候选及人工任务，重复执行不会重复导入。12 个历史本地草案也在候选池中。现有定稿标为 adopted，未记录的路线、包级干预与评分证据需要独立补充。人工修改后的新版本可用 `python -m task_wheel task final.json` 收录。final.json 必填 `goal`、`initial_state`（可写“无需预置材料”），可选 `source_candidate_ids` 和 `success_conditions`。

generate/compose 各调用一次配置的 OPENAI_BASE_URL、OPENAI_MODEL、OPENAI_API_KEY。根据 focus、操作覆盖和历史任务选择能力，单阶段参考相同操作的提供者，多阶段有界扩展 2–3 步链并标出未知交接；同时保留已有目标用于去重。稳定证据不足时模型可以返回空批次。提示词要求至少能组成两条完整路线，至少一个阶段由不同应用提供同一效果。多阶段输出把这些做法写在各阶段的 `options` 中。允许共享系统服务、固定阶段、包含关系和注明理由的能力假设。提示词要求逐步核对入口、格式及已有反例。人工探索在正常环境进行。

查看真实输入或离线重放：

```bash
python -m task_wheel compose --prompt-only /tmp/compose.txt
python -m task_wheel compose --response /path/to/model-result.json
python -m task_wheel critic --count 5
python -m task_wheel coverage
```

模型调用按 run ID 保存提示词版本、参数、输出、usage（若服务提供）、接受与拒绝原因。预览不调用 API。恢复时可从 runs 文件取出 response 字段，通过相同模式的 --response 重放。生成阶段保留重复、证据不足或路线不完整的提议。critic 的判断用于队列排序，采纳或拒绝由人工决定。API 错误或无法解析出任务列表时，命令会报运行错误。

## 自己在设备上探索

把执行过程写成文本，说明起始材料、用了什么入口、得到什么结果。有意义时注明失败条件。可独立发现新路线，无需先匹配模型建议。

```bash
python -m task_wheel observe manual_020 ./observation.txt --result partial
python -m task_wheel extract val_实际ID
python -m task_wheel review
python -m task_wheel review patch_实际ID approved
```

observe 保存原文并返回 ID。success/failed/partial/uncertain 表示这次尝试；rejected_quality 属于人工选题意见。混合成功与失败可记 partial，分别提出局部 patch。正式完整路线的确认需要 success 的人类记录。默认相同观察重复导入会合并，同样的过程如果是独立实验，用 --attempt 指定新的实验编号。Agent 记录指定 --actor agent。每条 patch 保存来源、逐字摘引、适用范围、解释和拟写入内容；确认前请核对包名、是否完整跑通及结论的范围。批准路径或 Mask 后，可在对应的 patch 和 validation 中查到独立发现的路线。reject 使用 `review patch_实际ID rejected`。

可用 `document path/to/excerpt.txt --app markor --location URL或源码位置 --version 版本` 导入新文档，再对返回的 doc ID 执行 extract。已有文档也可直接使用，例如 `extract docs_markor`。成功提取的相同源、模型及提示版本会复用记录。人工审核通过的能力/经验进入下一轮上下文。相反结论在不同入口或格式下分别保留。包名未知或“未找到入口”应保留为不确定。scope 相同且输入、输出、操作与入口均一致时，可审核明确的修订并保留旧记录。

## 真机验证、快照与评测导出

执行器位于 `task_wheel.benchmark`。使用专门的 AndroidWorld AVD、已经初始化的干净快照及 AndroidWorld 的 Python 环境。快照应能恢复到可交互桌面，初始共享目录 `/sdcard/Download/workspace/` 为空。所有材料文件路径相对于该目录。snapshot/avd 是实际名称。fixture 示例：

```json
{
  "avd": "AndroidWorldAvd",
  "snapshot": "wheel_clean",
  "files": [{"path": "input.txt", "sha256": "填实际文件的64位SHA256"}],
  "scorer": {"type": "text_equals", "path": "result.txt", "expected": "目标文件的完整内容"}
}
```

评分器支持 file_sha256、text_equals、answer_equals、file_absent、image_size。选用的断言必须覆盖实际目标，例如仅验证尺寸不足以验证收据内容。暂未获得合适评分器的任务可一直保留在发现库中。初始状态已满足评分条件时，执行器会拒绝本次运行。

```bash
python -m task_wheel fixture TASK_ID fixture.json
python -m task_wheel allow-mask PACKAGE
python -m task_wheel rehearse TASK_ID /tmp/rehearsal --mask PACKAGE
python -m task_wheel.benchmark /tmp/rehearsal --materials ./materials --serial emulator-5554 --restore-snapshot wheel_clean --human
python -m task_wheel.benchmark /tmp/rehearsal --materials ./materials --serial emulator-5554 --restore-snapshot wheel_clean --human --mask PACKAGE
python -m task_wheel observe-run benchmark-runs/RUN_ID/result.json
```

每次 benchmark 命令都会加载指定快照并在结束后再次恢复，当前模拟器的临时状态会丢失。执行前核对 AVD 和材料 hash，恢复后检查已知应用版本和 workspace，注入材料后复核设备端 hash。allow-mask 仅允许已启用、可启动的非系统包；演练清单只允许指定包。真实屏蔽实验要记录原路径如何受阻、哪条完整路径仍能达成目标。两个基线路径各自记录一次。对 observe-run 返回的验证 ID 执行 extract 和 review。人类结果及 Agent 结果分开保存。重做 fixture 或修改任务初态后，旧记录不会通过当前准入检查。

```bash
python -m task_wheel export TASK_ID ./exports/TASK_ID
python -m task_wheel.benchmark ./exports/TASK_ID --materials ./materials --serial emulator-5554 --restore-snapshot wheel_clean
```

Mask 实验导出面向已收录的任务，要求同一题目版本、环境和 fixture 下获批的两条独立基线路径及至少一个实测有效的包级干预。public.json 仅含 ID 和目标；private.json 保存评测配置和参考路径。运行时只将目标交给 free_run.py。得分取决于最终结果，接受未标注路线。Agent 模式在运行目录写入步骤轨迹和评分结果。人工可以用原始轨迹辨别“先选替代应用”与“遭遇失败后切换”；程序没有把前台包变化直接当作策略切换结论。

## 测试

```bash
python -B -m unittest discover -s task_wheel/tests -v
```

测试使用临时库和固定模型输出，不访问真实设备或收费 API。

生成候选中的 steps 包含 provider、entry、operation，以及 source_ids 或 hypothesis。一段 observation 可以同时记录多个方法；
extract 为每个实际尝试的方法提出 method_attempt，分别保存方法、成功或失败、观察结果或卡住的位置。
完整包序列可选。已收录任务的正常环境记录用 `export TASK_ID DIRECTORY --normal` 导出到 task.json，无需 fixture 或 Mask。
