# Android 入口与工作流任务发现

这个独立工具帮助生成待人工验证的任务，不执行 GUI 任务，不改变模拟器网络、应用启用状态或数据，也不实现结果评估器。

**以应用使用序列判断路径等价。** 新生成或导入的候选须为每条策略提供按使用顺序排列的 Android 包名。连续重复合并，同序列视为同一路径。较短序列若能通过从较长序列中删除步骤得到，两条不能配对。入口仍可作为限制对象。历史记录原样保留，缺少序列的条目显示为待补。

仅需 Python 3.10+ 标准库；不需要安装新依赖。从工作区根目录 `~/gui-env` 运行。

## 立即查看

- [能力矩阵](reports/capability_matrix.md)：用户路径涉及哪些能力与应用角色；未知不表示不支持。
- [入口与工作流矩阵](reports/entry_matrix.md)：分别保留每条原始手工路径。
- [第一批候选](reports/task_candidates.md)：12 个本地种子扩展假设，全部待验证。
- [种子数据](data/seeds.jsonl)：从用户文件导入的 11 个任务及 27 条路径。

用户已确认列出的任务与路径可执行，不要求重做原始可行性验证。具体入口步骤、包名、参数边界及入口限制效果尚未转录。任务 7 已保留为用户确认可执行，但原始文件没有列出它的替代路径，工具不会编造验证记录。

“图库”“文件”“备忘录”等名称保留为未解析角色。其他包名也只是线索，实际安装情况以设备清单为准。“地图→OsmAnd”“画图→Pocket Paint”等归一化是待确认解释，并非用户原文直接证明。

## 1. 导入种子与重建报告（无需网络）

```bash
cd ~/gui-env
python -m task_discovery bootstrap
python -m task_discovery draft
```

`bootstrap` 重建种子的规范化视图，不修改 `tasks/tasks.md`；已有候选、外部证据、非种子能力与反馈会保留。种子角色映射当前针对这份 11 任务清单，按任务编号定义在 `core.py`；如果重排种子编号，需要同步更新映射，而不是盲目导入。

`draft` 导入可重复运行的 12 个相邻目标假设。它们只引用种子作为启发，例如“旋转→镜像”，明确注明新增功能待验证，不会把推测作为能力事实。这是可用的离线起点，不是 30～50 个已通过验证的新任务。

所有命令可以通过放在子命令前的 `--root /path/to/output` 使用独立输出目录。`data/apps.json` 是角色目录，**不是设备清单**。

## 2. 采集设备实际应用（普通 WSL 终端）

保持模拟器运行：

```bash
python -m task_discovery inventory --serial emulator-5554
```

可用 `--adb /path/to/adb` 指定 ADB。只读取包名、系统应用标记、启用状态、Launcher Activity 和有入口应用的版本，写入 `data/inventory.json`。显式 serial 避免误连其他设备。不用猜测的 display name 替代包名。工具无法连设备时保留报错，不伪造清单。

该清单会自动进入后续模型上下文；包清单仍不能证明具体菜单入口可执行。当前受限 Codex 会话不能访问用户 ADB，需在普通终端执行。

## 3. 增量导入应用证据

先把文档节选、菜单说明或人工操作观察保存为本地 UTF-8 文本。每次只处理一个应用：

```bash
python -m task_discovery evidence \
  --app collabora \
  --file /path/to/excerpt.txt \
  --location '官方文档 URL 或人工观察记录位置' \
  --type official_docs \
  --version '设备实际版本'
```

`--type` 可为 `official_docs`、`source_code`、`apk_resource`、`manual_observation`。保留原始文本、来源、版本与时间；相同内容重复导入会去重。工具不自动爬取网页或拉取整个 APK，不收集账号文件。

## 4. 提取能力与批量生成

复用你运行 AndroidWorld 时的配置；请在同一个普通 WSL 终端设置，Key 不写到仓库：

```bash
export OPENAI_BASE_URL='你的兼容接口地址，包含 /v1'
export OPENAI_MODEL='你的可用模型名'
# OPENAI_API_KEY 使用你已配置的密钥
python -m task_discovery extract
python -m task_discovery generate --count 10 --focus '离线文档处理与查找统计；保留不同打开与导出入口'
python -m task_discovery generate --count 10 --focus '图片处理与文字记录；优先不同应用序列，可组合现有功能'
python -m task_discovery generate --count 10 --focus '系统信息读取的不同应用序列'
python -m task_discovery generate --count 10 --focus '从前几批任务中寻找遗漏的新目标或替代入口，避免参数变化重复'
```

联网执行 extract、generate 或 compose 时各发送一次文字请求。任务描述、workspace 描述和反馈文本会进入发现提示词。请求数量不保证等于合格候选数量；不足时允许模型少生成。建议每批 5～10 条，默认输出 token 上限 8000，可用 `--max-tokens` 调整。

当前上下文包含种子、能力、证据、设备清单、人工定稿、已有候选目标和人工反馈。模型输出先做字段、证据引用和路径检查，再追加数据。模型不能自行把结果标为 verified。无效记录保留在 `data/rejections.jsonl`；原始模型响应、提示词、usage（服务返回时）保存在 `data/model_runs/`。

去重只处理完全相同或空白/大小写差异的目标；语义近似和只改参数的重复仍需人工审阅。当前不对可行性分数作虚假的自动排名，报告按生成批次排列，优先级由人工反馈确认。

### 不联网也能准备/导入模型结果

```bash
python -m task_discovery generate --count 10 --prompt-only /tmp/task-prompt.txt
python -m task_discovery generate --response /path/to/response.json
python -m task_discovery extract --prompt-only /tmp/capability-prompt.txt
```

`--prompt-only` 不请求 API。`--response` 接收已保存的 JSON 对象（不是完整 Chat Completions 响应），结构模板在导出的提示词里。提取输出键是 `capabilities`，生成输出键是 `candidates`。API 调用返回代码块会去掉外层代码块；无效 JSON 不自动“修复”为事实，原始 API 响应仍保留供检查。

## 5. 人工验证反馈

从报告复制 task id：

```bash
python -m task_discovery feedback candidate_实际ID partial \
  --strategy '策略 A' \
  --notes '入口 A 能完成；入口 B 未测试。下一步验证 Files 打开的路线。'
python -m task_discovery report
```

状态支持 `passed / failed / partial / needs_check`。反馈追加保存，不覆盖原始候选或种子；模型下一次生成会看到反馈。候选报告分别展示整题 verify 和逐条路线观察。失败也不会自动删除整个任务或能力。

## 边界与后续

已实现：种子导入、角色目录、只读设备清单、可追溯证据、模型能力提取、能力/入口矩阵、按批候选生成、精确去重、入口限制建议字段、人工反馈、增量报告与本地假设生成。

尚未实现：自动网页资料收集、菜单遍历、通用状态图搜索、入口限制执行、自动结果评测、语义去重和自动优先级打分。多输入任务可作为 LLM 假设生成，不声称由线性图搜索证明。先用矩阵与人工反馈校准，再决定是否值得增加这些模块。

联网与离线条件应按具体路径记录；默认 OsmAnd 数据仅列支敦士登，不能视为北京离线地图。执行输入仍可能受自绘编辑器、权限和 Unicode 输入支持影响；候选可行性与 Agent 执行成功率是不同指标。

## 测试

```bash
python -m unittest discover -s task_discovery/tests -v
```

测试无需模拟器、网络或 API。覆盖不同入口保留、证据引用校验、模型无法提升验证状态、去重、反馈保留及完整数据流程。

## 手工编辑候选

编辑 `data/candidates.json` 中对应任务的 `verify`（`"PASS"`、`"FAIL"` 或 `null`），保留原有 `task_id`。JSON 数组是编辑源，删除条目也会同步。运行任何任务发现子命令时会先检查该文件并刷新 `data/candidates.jsonl`。新生成的候选自动追加到两份文件。只需同步和查看报告时，在工作区根目录执行 `python -m task_discovery report`。

## 单阶段与多阶段发现

从工作区根目录运行。两条流程都读取同级 `tasks/tasks_manual.json` 的人工定稿、候选历史（含未收录及 FAIL）、能力矩阵、证据、设备清单和人工反馈。正式任务可保留可选的 `source_candidate_ids`；改题后只验证了新版时，原候选的 `verify` 可以留空。没有必填的人工路线标注。旧种子用于历史参考。单阶段和多阶段均可独立运行。提示词保留全部历史目标，按 focus 词项匹配挑选最多 24 条详细候选，同分优先有观察的记录及较新记录，并额外保留所有有关联反馈的候选详情。

```bash
python -m task_discovery generate --count 5 --focus '离线图片处理'
python -m task_discovery compose --count 3 --focus '在 workspace 中查找、处理并交付文件'
python -m task_discovery compose --count 3 --prompt-only /tmp/compose-prompt.txt
```

前两条各发起一次模型请求，最后一条导出真实提示词。新候选保存在 `data/candidates.json`，可读报告为 `reports/task_candidates.md`。组合题的 stages 记录各阶段的来源、输入、输出和微调，各路线的 steps 描述具体交接。固定阶段允许复用，路线比较使用折叠后的完整包序列。已有设备清单时校验包名；Mask 的 alternative_route 指向从 1 编号的另一条路线。工具检查结构，交接、Mask 实效及语义近似仍由人判断。

人工只需挑值得验证的环节。用 feedback 记录 strategy 和 notes，可关联候选、正式任务或种子 ID；整题结论写候选的 verify，人工采用的最终版本写 tasks_manual.json。下次 generate 和 compose 都会看到这些信息。
