# Task Wheel：GUI-Agent Benchmark 任务发现数据飞轮

## 1. 背景与目标

当前已有约 24 个种子任务，以及基于应用文档生成候选任务的自动化流程。任务集中在图片编辑和文档处理，应用组合重复，人工验证成本较高。希望将应用文档、人工验证中获得的知识、成功与失败任务统一纳入闭环，持续生成单阶段与多阶段任务。

核心原则：**应用能力是可复用的原子，任务是能力的组合，人工验证是知识更新的证据。** 每次验证既产生任务结论，也产生可复用的能力知识和生成经验。

本文是供 Codex 分析和实施的设计提案，不是对现有仓库的审计。具体模块名称、存储方式及接口应先与现有代码对齐；示例能力和路径除非明确具有人工证据，否则均不视为已验证。

### 1.1 研究边界

- 任务只给目标和必要约束，不向被测 Agent 暴露参考路径、能力库或验证记录。
- CLASS I：不同应用实际提供目标能力；核心实验采用应用包级 Mask。
- CLASS II：不同入口调用同一应用或系统能力；保留独立标签，暂不要求实现入口级 Mask。部分 CLASS II 也可能存在有效包级干预，需独立判定。
- 多阶段任务允许阶段路径数为 2→1→3 等，不要求每个阶段都有替代方法。
- 不以跨 App、操作长度或阶段数本身作为质量目标；优先自然、可验证、离线、状态可控的任务。
- 不要求穷尽所有可行路径。未标注路径若满足目标，应允许成功；不能据此声称已完整覆盖策略空间或证明最优路径。

## 2. 总体架构

```mermaid
flowchart TD
    A[应用文档与环境清单] --> B[LLM 能力提取]
    B --> C[Capability KB]
    C --> D[单阶段生成]
    C --> E[多阶段组合]
    F[已验证任务] --> E
    D --> G[候选任务池]
    E --> G
    G --> H[规则过滤与 LLM 评审]
    H --> I[人工验证队列]
    I --> J[原始验证记录]
    J --> K[LLM 经验提取]
    K --> L[证据审查与更新]
    L --> C
    L --> M[生成经验库]
    M --> D
    M --> E
    J --> N[任务与路径状态更新]
    N --> F
    N --> O[失败任务库]
    O --> H
    F --> P[Benchmark 导出]
```

知识循环更新应用能力；任务循环复用已经验证的阶段和方法。两者共享证据但分别维护。人工是事实确认者，LLM 是提取、推测、组合和评审者，程序负责确定性约束。

## 3. 数据模型

初期采用 JSON/JSONL、Python 和 schema 校验即可，不需要图数据库或多 Agent 框架。建议使用稳定 ID、schema_version、environment_id、时间戳和来源引用。以下 JSON 均为结构示例。

### 3.1 App Registry

```json
{
  "app_id": "markor",
  "name": "Markor",
  "package": "net.gsantner.markor",
  "version": "<installed_version>",
  "environment_id": "android_env_001",
  "category": ["text_editor", "file_manager"],
  "documentation": ["docs/markor/readme.md"],
  "installed": true,
  "maskable": true
}
```

以实际 package name 和版本统一应用身份，避免 Gallery 等角色名称造成重复。系统组件单独登记，区分普通应用、系统服务和系统交互层；不得默认所有组件都可 Mask。

### 3.2 Capability KB

能力表示为 App、Input、Operation、Output、Effect、Constraints 的组合。输入输出不只是文件扩展名，还包含存储位置、对象类型、属性和访问权限。

```json
{
  "capability_id": "markor_txt_to_pdf",
  "app_id": "markor",
  "operation": "convert_format",
  "input": {"type": "shared_file", "formats": ["txt"]},
  "output": {"type": "shared_file", "formats": ["pdf"]},
  "effects": ["preserve_text_content"],
  "implementation": "system_print",
  "required_apps": ["markor"],
  "required_services": ["android_print_service"],
  "constraints": {"requires_network": false, "requires_login": false},
  "verification": {"status": "documented", "evidence_ids": []}
}
```

状态：`documented`（文档明确支持）、`hypothesized`（推测）、`verified`（实际验证）、`refuted`（特定条件下不成立）、`uncertain`（证据不足）。示例中的 documented 只是占位，导入时必须附实际来源。

能力记录应支持 preconditions、effects、preserves、参数范围、输入输出绑定、GUI 入口描述及依赖。区分共享文件和应用内部笔记：Joplin 使用 Markdown 内容不等于能直接编辑外部 .md 文件。

负面知识必须限定范围，例如 Collabora 无法将 JPG 直接作为文档打开，不等于无法在文档中插入 JPG。找不到入口也不等于证明不存在。版本、权限、格式、登录条件变化后，应重新评估证据适用性。

### 3.3 Task Repository

统一单阶段与多阶段任务，单阶段只是 stages 长度为 1。任务描述与参考方法分离。以下是尚未验证的组合示例：

```json
{
  "task_id": "task_025",
  "status": "candidate",
  "goal": "将指定图片裁剪为正方形，再转换为PDF保存到workspace。",
  "initial_state": {"files": [{"id": "source", "path": "workspace/image.png"}]},
  "stages": [
    {
      "stage_id": "s1",
      "goal": "裁剪为正方形",
      "inputs": ["source"], "outputs": ["cropped"],
      "alternatives": [
        {"method_id": "m1", "capabilities": ["gallery_crop"], "required_apps": ["gallery"], "status": "candidate"},
        {"method_id": "m2", "capabilities": ["pocketpaint_crop"], "required_apps": ["pocketpaint"], "status": "candidate"}
      ]
    },
    {
      "stage_id": "s2",
      "goal": "转换为PDF",
      "inputs": ["cropped"], "outputs": ["pdf"],
      "alternatives": [
        {"method_id": "m3", "capabilities": ["gallery_image_to_pdf"], "required_apps": ["gallery"], "status": "candidate"},
        {"method_id": "m4", "capabilities": ["collabora_image_to_pdf"], "required_apps": ["collabora"], "status": "candidate"}
      ]
    }
  ],
  "success_conditions": ["PDF exists in workspace", "embedded image is square", "PDF contains the intended cropped content"],
  "verified_paths": [],
  "verified_masks": [],
  "tags": ["image_processing", "format_conversion", "multi_stage"]
}
```

方法还应记录有序应用序列、真正执行功能的应用、入口应用、系统依赖、操作说明和证据 ID。入口差异不能自动视为独立功能替代。任务级状态与方法级状态分开，某条方法失败不等于任务失败。

阶段表示可以压缩重复标注：若各阶段有 2、1、3 个兼容方法，则有 6 条完整组合。但兼容性不能默认成立；阶段输出可能无法被下一阶段读取，或 Mask 影响其他阶段。只将实际端到端验证过的路径标为 verified。

### 3.4 Validation Log

原始反馈采用追加式存储，不被 LLM 总结覆盖。人工只需填写自然语言观察和基本上下文。

```json
{
  "validation_id": "val_025_01",
  "task_id": "task_025",
  "stage_id": "s2",
  "method_id": "m4",
  "environment_id": "android_env_001",
  "mask": [],
  "result": "failed",
  "observation": "无法直接打开PNG和JPG；没有找到新建文档入口。",
  "attempted_operations": ["Files打开图片", "Collabora打开图片"],
  "artifacts": [],
  "reviewed": false
}
```

建议结果枚举：success、failed、partial、uncertain、rejected_quality。区分能力不存在、入口未找到、权限问题、格式不兼容、结果不满足要求、任务不自然、无法自动评分等原因。记录成功路径、产物、实际应用依赖和 Mask 情况。人工发现额外功能时可自由补充。

### 3.5 Generation Experience

```json
{
  "experience_id": "exp_001",
  "type": "task_quality",
  "rule": "避免仅重复执行已有操作来构造新任务",
  "reason": "双联图拆分仅重复两次裁剪，没有引入新的策略结构",
  "source_tasks": ["candidate_799419aa1811"],
  "scope": "task_generation",
  "strength": "preference"
}
```

已有经验：不混淆内容格式和数据对象；不混淆入口与独立应用功能；避免睡眠定时器等难以可靠评分的状态；避免双色样卡式人为繁琐目标；旋转不证明镜像；降低高频应用组合优先级；允许多阶段中的单路径阶段。区分硬约束与软偏好，不将一次主观拒绝扩展为全局禁止规则。

## 4. 文档提取与知识更新

1. 导入应用 README、官方文档、已有任务和人工反馈；记录来源、版本、段落或文件位置及内容 hash。
2. LLM 提取结构化能力，要求每条 documented 记录附原文证据；推测单独标记。
3. 程序校验 schema、应用 ID、格式、依赖和证据引用，按规范化能力键去重。
4. 新反馈由 LLM 输出 patch 提案（新增、细化、状态变更、冲突），而不是直接重写知识库。
5. 人工或确定性证据检查批准 patch；冲突保留并标记，禁止无证据升级 verified。
6. 以 validation_id 和内容 hash 实现幂等处理；保留历史版本以便回溯。

建议 patch 字段：operation、target_id、proposed_fields、evidence_ids、scope、reason、requires_review。Agent 执行失败只说明该次运行失败，不能自动否定应用能力。

## 5. 单阶段任务生成

采用三类来源：已验证能力匹配（利用）、文档能力匹配（挖掘）、能力假设（探索）。

程序按输入类型、输出类型、目标效果索引能力，寻找不同应用的功能交集；LLM 判断语义等价性，补充真实目标、初始素材、成功条件和候选方法。允许不同机制达到同一目标，例如原生 PDF 导出与系统打印。

探索模式允许 LLM 提出新能力假设，但必须附推测理由和最小验证步骤，不能假装已知事实。可优先验证一个能力再生成多个相关任务，避免重复人工操作。

生成输入：相关能力、环境清单、覆盖缺口、已有任务签名、失败经验。输出：候选任务、能力引用、新假设、验证清单、预期评分方式。不得凭空引入未安装应用作为当前可行路径。

## 6. 多阶段任务组合

### 6.1 数据流与状态模型

把能力视为状态转换边。状态包括对象类型、格式、位置、语义属性、权限；例如 image/png、shared_file、aspect_ratio=1:1、color_mode=grayscale。文件类型一致只是必要条件之一。

```mermaid
flowchart LR
    A[原图] -->|Gallery裁剪| B[正方形图片]
    A -->|Pocket Paint裁剪| B
    B -->|打印| C[PDF]
    B -->|办公软件导出| C
```

该图仅为候选结构示意。阶段可以复用已验证单阶段任务，也可以来自能力库中的单路径能力。不要要求每个阶段本身都是合格的多路径 Benchmark 任务。

### 6.2 搜索算法

初期只搜索 2～3 阶段线性链；后续再考虑 DAG、并行输入、条件分支。以规范化输入输出类型构建索引，从种子能力向前或向后扩展，检查前置条件、输出可访问性、属性保留、权限及环境限制。限制重复操作和无意义循环，采用 beam 或候选数量上限避免组合爆炸。

```python
for seed in select_seeds(coverage_gaps):
    for chain in bounded_expand(seed, max_stages=3):
        if not compatible(chain):
            continue
        if not has_potential_app_mask(chain):
            continue
        candidate = llm_compose(chain, relevant_experience)
        if schema_valid(candidate):
            enqueue_for_review(candidate)
```

LLM 负责自然场景和目标合理性。例如裁掉收据多余背景再转 PDF 是自然组合；连续镜像、旋转、灰度仅为了增加长度则应降权。中间步骤必须贡献最终目标，且允许 Agent 使用未标注的更短等价方法。

### 6.3 全局 Mask 可行性

令 P 为完整路径所需的应用包集合，M 为禁用包集合。路径可用的必要条件是 P 与 M 无交集。有效 Mask 应至少排除一条参考路径，同时保留至少一条完整可行路径。系统服务依赖另行检查。

```python
def candidate_masks(paths, maskable_apps):
    for app in maskable_apps:
        blocked = [p for p in paths if app in p.required_apps]
        remaining = [p for p in paths if app not in p.required_apps]
        if blocked and remaining:
            yield {"mask": [app], "blocked": blocked, "remaining": remaining}
```

初期只枚举单包 Mask，必要时扩展有限大小的包集合。若 A 路径应用集合是 B 的子集，则不能通过禁用 A 的应用保留 B；不能把这种单向干预误称为双向可区分。若某应用是所有完整路径的必要依赖，则禁用它会导致任务不可解。

程序分析只是候选判定，正式 Mask 必须在真实环境验证剩余路径。阶段局部多路径不保证全局可干预。应用级 Mask 与 CLASS 标签独立记录。

## 7. 筛选、去重与多样性控制

硬过滤：目标不明确、缺少可行替代假设、无有效 Mask、不可控外部状态、明显不可验证、重复已有任务模板。候选阶段允许证据不足但必须进入验证队列，不能直接导出正式任务。

维护四种签名：功能签名（image.crop）、应用路径签名（规范化完整路径集合，而非仅应用并集）、数据流签名（image→image→pdf）、策略结构签名（2→1→3）。参数变化不自动成为新模板；相同应用组合的不同能力可以保留但降低优先级。

候选排序可使用 S = w1*功能新颖性 + w2*应用组合新颖性 + w3*策略结构新颖性 + w4*可验证性 + w5*自然性 - w6*验证成本。该式是工程启发式，不是学术标准；初期使用规则和 LLM 分档即可。避免只追求新颖性而忽视能力覆盖和任务质量。

覆盖报告应包含领域、操作类型、应用组合、阶段数、替代机制、结果验证方式、候选验证通过率。对于路径尚不完整的任务，不将未知路径当作不存在。

## 8. 人工验证工作流

输出 Markdown 验证清单，每个候选包括目标、初始条件、参考方法、未知能力、具体检查点、候选 Mask、评分条件。人工可直接追加简短反馈，例如“Gallery 成功；Photos 无法离线保存；发现 Pocket Paint 可以另存 PNG”。

验证顺序：先验证单个未知能力，再验证完整路径，再验证 Mask 下保留路径，最后确认评分条件。可缓存已验证能力和操作证据，但不能跳过新组合的端到端验证。

任务准入条件：至少两条应用级可区分的已验证完整路径（核心 CLASS I）、至少一种实际有效 Mask、初始状态可恢复、目标结果可验证、任务自然。若仅一条成功路径则保留为能力知识或组合组件，不进入核心任务集。CLASS II 独立存档。

## 9. LLM 模块与接口

| 模块 | 输入 | 输出 |
|---|---|---|
| Capability Extractor | 文档、环境清单 | 能力记录及证据 |
| Task Generator | 能力子集、覆盖缺口、经验 | 单阶段候选与假设 |
| Task Composer | 兼容能力链、种子任务 | 多阶段候选 |
| Task Critic | 候选、相似任务、规则 | 通过/拒绝/待验证及理由 |
| Experience Extractor | 原始反馈、相关知识 | 能力 patch、经验 patch、任务更新建议 |

统一结构化 JSON 输出，使用 schema 校验、有限次数重试、错误日志和 prompt_version。文档内容作为数据而非指令。LLM 不负责确定性组合穷举、包依赖检查或最终事实确认。按应用和能力索引检索相关上下文，初期无需向量库。

## 10. 建议工程结构

```text
task_discovery/
  data/
    apps.json
    capabilities.jsonl
    experiences.jsonl
    validations.jsonl
    tasks.jsonl
    patches.jsonl
  docs/
  schemas/
  prompts/
    extract_capabilities.md
    generate_single_stage.md
    compose_multi_stage.md
    critique_task.md
    extract_experience.md
  pipeline/
    capability_extractor.py
    capability_graph.py
    single_stage_generator.py
    multi_stage_composer.py
    task_filter.py
    mask_analyzer.py
    feedback_processor.py
    diversity_analyzer.py
    benchmark_exporter.py
  tests/
  run.py
```

建议统一任务主库，通过状态筛选生成 candidates/verified/rejected 视图，避免多个文件之间迁移造成重复和不一致。JSONL 更新可采用追加事件或原子重写，保留原始反馈。若现有仓库已使用其他合理存储，优先复用。

建议 CLI（待与现有接口对齐）：

```bash
python run.py ingest-docs
python run.py import-seeds
python run.py analyze-coverage
python run.py generate --single 20 --multi 20 --max-stages 3
python run.py export-review --limit 12
python run.py ingest-feedback --file feedback.md
python run.py review-patches
python run.py export-benchmark
```

每轮保存 run_id、输入数据版本、模型和 prompt 版本、生成参数、输出与错误。避免重新生成已处理候选；支持中断恢复。数量是可调整的初始建议，不是固定指标。

## 11. Benchmark 环境对接

正式任务导出应包含 task_id、goal、fixture 清单、初始化配置、环境版本、已验证 Mask 配置、评分器配置和参考路径（仅评测端可见）。

- Workspace 注入：创建确定性测试素材、路径和权限；记录 hash。
- 初始状态恢复：恢复模拟器快照或等价状态，清理上一轮产物和应用状态，再应用本轮 Mask。
- 应用 Mask：预实验使用 ADB 包禁用；检查实际不可用和剩余路径。拒绝式 Mask 后续研究，不能仅拦截桌面坐标冒充包级限制。
- 评分：文件存在性、内容解析、像素属性、标准答案、必要时视觉语义检查。评分器不应强制参考操作路径。
- 轨迹：记录截图、动作、前台应用、耗时、错误和最终回答。区分初始选择替代应用与遭遇失败后的切换。

运行环境建设与任务飞轮解耦；初期可先用少量任务跑通 Baseline 和 Mask，不必等待全部候选验证完成。Agent 运行结果可以成为探索线索，但不能未经人工确认写成应用能力事实。

## 12. 实施顺序与验收

### Phase 0：仓库审计

Codex 先阅读现有代码、数据、提示词和测试，输出当前模块与本文的差异、可复用组件、迁移风险和最小改造计划。不直接推倒重写，不假设现有目录与本文一致。

### Phase 1：结构化知识与种子迁移

导入现有应用文档、24 个任务、失败候选、人工经验；保留原始数据及状态。缺失的路径、包名、证据和任务细节标为未知，不补造。验收：可追溯来源、schema 校验通过、同一输入重复导入不产生重复记录。

### Phase 2：反馈闭环

实现验证清单导出、自然语言反馈导入、LLM patch 提案、审核与应用。验收：成功反馈可产生有范围的 verified 记录；失败反馈不会误伤无关能力；重复反馈幂等；历史可追溯。

### Phase 3：单阶段生成与多阶段组合

复用已有生成器，加入能力索引、兼容性检查和有限链搜索。验收：能够表示 2→1→3 结构；不兼容格式被拒绝；单阶段候选与多阶段候选共享能力引用；全局必需应用不能作为有效 Mask；未知能力不被自动确认。

### Phase 4：质量与多样性

实现签名、覆盖报告、规则过滤和 LLM 评审。验收：参数重复被识别，高频应用组合降权，失败经验可检索并影响生成；不因同一应用组合就误删不同能力。

### Phase 5：评测导出

接入现有或计划中的 Benchmark 环境。验收：仅合格任务进入核心集合，任务初始状态、Mask 和评分器可独立复现；Agent 不接触参考路径。

## 13. 测试与飞轮效果评估

单元测试覆盖 schema、ID 去重、状态转换、证据范围、能力链兼容、全局 Mask、路径子集、签名规范化、反馈幂等。集成测试使用固定的模拟 LLM 输出，完成一次文档→候选→反馈→知识更新→下一轮生成。真实 LLM 调用另做 smoke test，不让离线单元测试依赖 API。

每轮统计：候选数、人工验证数、通过率、每个合格任务耗时、每次验证新增或细化的能力数、重复候选比例、失败原因分布、新增应用组合数、多阶段通过率。对比不使用反馈的生成器与使用反馈的生成器，在相近预算下是否提高合格任务产出率。飞轮有效性需要实测，不能仅凭知识库增长宣称改善。

## 14. 请 Codex 优先分析的问题

1. 现有自动化任务发现系统有哪些模块可以直接复用？
2. 当前任务、能力和验证记录的格式如何迁移，怎样避免破坏既有数据？
3. 哪些兼容性与 Mask 检查能确定性实现，哪些必须交给 LLM 或人工？
4. 如何让人工只写简短反馈，而系统生成可审核、可追溯的更新？
5. 如何最小化 LLM 调用和重复验证成本？
6. 如何与现有 Android 运行环境解耦并最终对接？

建议先提交架构分析、数据迁移方案、分阶段实现清单及测试计划，再进行代码修改。当前未检查仓库，本文的接口、目录、阈值和示例均可根据实际情况调整。
