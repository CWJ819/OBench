# Knowledge-driven Task & Path Discovery V2.1

> 修订版：取消抽象能力实体及归一化机制；仅在目标生成时临时匿名化实际能力描述。本文完整替代 V2 设计说明。

> 下一版设计说明与工程实施规范。本文依据当前实现的用户报告及后续讨论制定，不代表已经实现或验证的功能。保留现有 match / plan / ingest / adopt 流程，重点改造 expand 与探索调度。

## 1. 背景与问题

研究目标是在给定 Android 应用环境中发现自然、可验证、具有多种应用级实现方法的单阶段任务，并尽可能完整地标注已知可行路径。路径允许应用依赖集合存在包含关系；不要求每条路径能够独立被 mask。环境等价性仍由已标注可行路径集合决定，本文不改变该定义。

当前系统由已验证任务及路径驱动 expand，模型看到种子目标、初态、验收条件、路径操作与应用清单，但不读取能力库。match 负责匹配去重，plan 提取路径所需能力并复用已知结论，人工验证后 ingest 更新知识，adopt 收录任务或路径。任务扩展和补路径已经形成循环；能力知识只在验证端发挥作用，不能主动生成新的探索方向。上述实现状态来自用户提供的报告，未独立审查仓库。

问题不在于循环没有闭合，而在于循环的生成依据增长缓慢：任务联想容易集中在局部语义邻域，能力积累没有充分转化为生成依据，均衡种子次数也不等于探索不同方向。

V2 范围：

- Task → Task：三个独立算子，差异化上下文与提示词。
- Task → Path：保留已有入口，接入调度与具体能力检索。
- Capability → Task、Capability → Path：新增独立生成入口。
- Path → Capability：复用已有 plan / ingest，保留附带观察。
- Scheduler：统一选择探索机制、种子及预算，记录探索历史。
- 暂不独立实现 Path → Task、Application → Capability；暂不设计正式多样性评价指标或复杂自适应调度算法。

## 2. 核心思想：目标发现与实现搜索解耦

### 2.1 为什么 Task → Task 不宜直接看到所有应用—能力绑定？

任务是用户希望达到的状态，而路径是实现该状态的方法。若生成任务时直接提供 App A 能做 X、App B 能做 Y，模型容易将工具能力视为必须利用的素材，反向编造一个恰好使用这些能力的目标。尤其当提示词强调多路径或应用覆盖时，模型可能优先满足工具组合条件，而不是用户需求的自然性。还可能过度偏向已有能力证据丰富的应用，忽略尚未验证的替代方法。这是合理的机制假设，不是已验证的模型行为结论。

隐藏应用名称有助于减弱工具锚定，但不能保证任务自然，也可能丢失格式限制、可行性和多应用支持信息。更重要的是，若同时提供种子的完整应用路径或应用清单，名称隐藏就不彻底。因此建议 Task → Task 的目标生成调用不提供应用名、包名、原始路径、带品牌的文档片段；仅提供种子任务和匿名能力上下文。随后独立调用路径搜索，恢复应用绑定。

### 2.2 唯一能力库与临时匿名上下文

抽象能力仅是解释探索机制的理论概念，不是程序中的数据实体。抽象粒度依赖当前探索目的：TXT 打印为 PDF 可以被理解为文档转换、内容归档或打印机制迁移。预先固定抽象粒度会丢失信息，并引入难以维护的语义归类和映射。因此不建立 AbstractCapability、抽象能力 ID、能力组、归一化词表或映射表。LLM 在当前算子的提示词下自行理解和抽象。

| 上下文形式 | 内容 | 使用场景 |
|---|---|---|
| Anonymized Capability Context | 从真实能力记录临时提取的描述、必要限制和证据状态，不含应用身份 | Task → Task、Capability → Task |
| Grounded Capability Context | 原始具体能力记录及应用、版本、证据、限制、交接双方 | Task → Path、Capability → Path、plan |

匿名化只是上下文构建操作，不产生新知识。保留原描述的语义边界，不把“在已有文档中插入 PNG”改写成“任意图片转 PDF”。描述中若含应用名称、包名或品牌化入口，应去除身份信息但保留必要的功能角色；无法安全去除而不改变语义时，省略该条并记录原因。负面结论必须保留其作用域，不将某个应用失败解释为整个环境不支持。目标生成默认仅提供正面能力及明确标注的未验证线索，具体负面证据留给路径搜索。

第一版默认提供全部可匿名化的已知能力描述，而不是预先按语义类别检索或归一化；允许简单文本去重，但不做语义合并。不同算子通过独立提示词和种子信息决定关注方向。若上下文超过预算，再使用相关描述与非邻域描述混合采样，记录实际输入。该集合不是环境全部可能能力的穷举，也不代表不同应用之间可以自由组合。模型仍可提出未知能力假设。

程序记录本次使用的原始 capability IDs、版本及实际 prompt，以便复现；不建立任何抽象能力到实际能力的持久映射。匿名化不保证完全消除工具锚定，也不能判断多路径可行性，后者交由具体路径搜索。

### 2.3 两阶段生成协议

```mermaid
flowchart LR
  S[任务或能力种子] --> G[目标生成：匿名上下文]
  G --> M[任务匹配与自然性筛选]
  M --> P[路径搜索：具体能力上下文]
  P --> V[现有验证流程]
  V --> K[知识更新]
  K --> S
```

目标生成不要求模型同时编造路径。路径搜索不允许为了适配应用而静默修改任务目标；若需要修改，创建新的任务候选并记录来源。Task → Path 和 Capability → Path 已有明确目标，可以直接进入路径搜索。

## 3. Task → Task：三种独立扩展算子

App-associated Expansion 与 Path Expansion 并非严格相同：前者若从应用组合发现新的用户目标，属于 Path → Task；后者保持任务目标不变，只改变实现方法。但前者与路径驱动探索重叠，而且容易诱发工具导向拼凑。因此 V2 删除其独立算子，不并入 Task → Path 的语义定义；未来若有必要作为 Path → Task 补充。

### 3.1 Function Expansion（功能扩展）

思想：固定任务对象或对象类别，探索用户对该对象的其他合理操作。探索的是功能轴，而不是参数轴。

输入：种子目标、对象类型、初态与约束摘要、全量匿名能力描述（提示词引导关注相关对象）、已有同类任务摘要、该算子历史失败或重复方向。输出：新的操作目标、输入输出及验收条件。

Prompt 核心：保持主要对象类别，改变用户希望实现的功能；优先考虑常见、独立、有意义的需求；不要仅修改角度、文本、文件名或数值；不要指定应用或拼接无关操作。

示例：图片旋转 → 图片裁剪、镜像、标注。仅为候选，不保证多路径。

### 3.2 Object Transfer（对象迁移）

思想：固定抽象操作或目标效果，迁移到其他具有合理语义的对象类别。探索的是数据对象轴，有机会跨越任务领域。

输入：种子任务、抽象操作及其效果、输入输出类型、全量匿名能力描述（提示词引导跨对象联想）、已有迁移记录。不预先限制原对象的能力范围。

Prompt 核心：保持抽象操作的核心语义，寻找不同对象上的真实用户需求；说明迁移后语义为何成立；不要因为格式相似而强行类比；不要将单纯更换文件名视为迁移。

示例：TXT 转 PDF → 图片转 PDF、表格转 PDF。各对象的完整性要求分别定义。

### 3.3 Intent Association（需求关联）

思想：从种子任务背后的合理使用场景出发，寻找同一场景下其他独立目标。允许对象和操作同时变化，因此是三个算子中较开放的一种。

输入：种子任务、可能的用户需求场景（标明为推断）、初态约束、全量匿名能力描述、已有任务摘要。不要提供原路径或强制复用原功能。

Prompt 核心：先识别可能的真实用户需求，再提出同一场景中的独立单阶段目标；不要求使用种子能力；避免将多个无关操作拼成任务；不编造用户身份或特殊背景。

示例：将 TXT 转 PDF 用于资料整理 → 合并两份同结构 CSV、查询照片拍摄时间等可能的归档需求。关联必须能解释，不以同一场景为由无限泛化。

### 3.4 算子对比与输出协议

| 算子 | 保持 | 改变 | 能力上下文 |
|---|---|---|---|
| Function | 对象类别 | 操作功能 | 全量描述，关注同对象 |
| Object | 抽象操作 | 对象类别 | 全量描述，关注跨对象 |
| Intent | 合理需求场景 | 目标、对象、操作均可变 | 全量描述，关注需求场景 |

三个独立 prompt 文件，统一输出结构。生成器输出 task_candidate_id、source_task_id、operator、goal、initial_state、constraints、expected_effect、evaluation_hint、rationale。程序分配 ID；模型不负责确认任务可行或正式收录。

算子不要求互斥的结果空间：同一候选可能由多个算子发现，match 合并候选并保留所有来源。任务目标、关键约束与效果决定重复关系，参数变体不自动成为新模板。

## 4. Capability → Task：知识成为任务种子

### 4.1 底层逻辑

任务驱动生成是从需求寻找可能性；能力驱动生成是从新获得的环境事实寻找潜在需求。其价值在于利用真实探索中产生、但不一定与现有种子目标相关的知识。

仍须避免工具导向拼凑：能力是启发素材，不是要求用户必须使用的工具。能力本身不等于用户任务，例如“能够打开 PNG”通常只是前提，而不是值得独立评测的目标。

### 4.2 输入与生成步骤

1. Scheduler 选择一条实际能力记录，优先考虑新增、未被利用、存在潜在用户价值的知识。
2. 提取种子的匿名原始描述，单独标明为本轮联想起点；提供全量匿名能力描述、必要限制、已有任务摘要与不泄露应用身份的探索历史。
3. 使用独立 capability_to_task prompt 生成自然用户目标，解释该能力如何支持目标；允许不使用全部输入能力。
4. match 检查任务重复；若匹配已有任务，转为已有任务的路径搜索机会，而非创建重复任务。
5. 路径搜索阶段恢复具体能力及应用身份，优先检查来源能力是否能支持完整路径，同时寻找其他方法。
6. 进入现有 plan / 人工验证 / ingest / adopt。

V2.1 只实现单条实际能力作为种子。其他能力描述作为背景，不要求模型组合使用，不建立能力组或枚举能力交集。

Prompt 输入：seed_capability_description、anonymous_capability_descriptions、semantic_constraints、existing_task_summaries、exploration_history。程序另外保存 source_capability_ids，不向目标生成模型暴露应用身份。

输出：与 Task → Task 相同的任务候选结构，source_type=capability，附 capability_role（核心功能/前提/辅助）及需求合理性说明。

对于 observed/documented/hypothesized 能力，可以生成候选但不得标记为已验证；优先级低于有明确证据的能力，除非存在值得验证的具体任务或路径。不要为了生成而预先验证所有观察。

## 5. Capability → Path：新知识反向激活旧任务

### 5.1 底层逻辑

已有系统是先提出路径，再查询能力库。新增机制反转查询方向：从一项能力出发，主动寻找它可能支持的已有目标。这是知识复用从被动验证转向主动发现的关键。

### 5.2 两步匹配与生成

第一步：检索潜在相关任务。输入具体能力的语义、输入输出、效果、前提，匹配任务目标、对象类型、验收要求及已有路径的能力角色。检索不应仅比较任务标题；交接能力可能只解决路径中间步骤。小规模任务库可直接让模型阅读全部简要任务索引；规模扩大后用标签、关键词或向量检索缩小范围。

第二步：针对每个相关任务生成完整候选路径。上下文包含：

- 来源能力的完整记录（应用、版本、证据、限制、状态）；
- 目标任务的完整目标、初态、约束和验收条件；
- 该任务所有已验证路径及已尝试失败的相关路径；
- 相关应用的具体能力、可用应用清单及必要文档证据；
- 已知交接关系、系统组件及缺失前提。

Prompt 核心：保持目标不变，提出能实际利用来源能力的完整替代路径；解释来源能力在路径中的作用；列出其他必要能力和未知前提；允许返回无合理路径；禁止通过添加无关应用制造新路径。

输出：target_task_id、source_capability_ids、ordered_app_sequence、steps、capability_requirements、unknown_requirements、mechanism、expected_effect、novelty_rationale。沿用当前路径候选格式，新增来源字段即可。

例如，Files → Simple Gallery 的 PNG 交接能力可用于检索图片处理任务，但只能证明交接前提，不能证明 Gallery 支持旋转、裁剪或设置壁纸。模型需要提出完整路径并交由 plan 与端到端实测。若路径依赖集合包含已有路径，不因此拒绝；仍须符合真实方法差异及现有路径去重规则。

### 5.3 与 Task → Path 的区别

Task → Path 固定任务，搜索可替代的应用与机制；Capability → Path 固定新能力，搜索可能受益的任务。二者共享最终路径生成与验证模块，但种子、检索方向、prompt 和来源记录不同。

Task → Path 继续保留当前入口，可检索具体能力，并优先处理单路径候选、长期未补路径的任务及有新证据的任务。不要因缺少独立 mask 而排除路径。

## 6. 数据结构与数据流

以下为建议的增量 schema，字段名称应适配仓库现有模型，不要求迁移为全新数据库。

```yaml
CapabilityRecord:
  id: cap_041
  app_packages: [files_package, gallery_package]
  semantic_operation: handoff_local_image
  input_type: image/png
  output_effect: image_opened_in_receiver
  conditions: [receiver_supports_png]
  status: verified
  evidence_ids: [R05_H06]
  environment_version: env_01
  revision: 1

ExplorationOpportunity:
  id: opp_001
  mode: capability_to_path
  source_ids: [cap_041]
  target_task_id: null # optional before retrieval
  operator: null
  source_revision: 1
  status: pending
  attempts: 0
  priority: normal
  created_round: 5

DiscoveryAttempt:
  id: attempt_001
  opportunity_id: opp_001
  prompt_version: v2.1
  context_refs: [cap_041] # 原始能力记录 ID，非抽象 ID
  prompt_snapshot: saved_prompt_path
  model_config: recorded_at_runtime
  candidate_ids: []
  duplicate_count: 0
  outcome: pending
  validation_ticket_ids: []
```

示例 ID 与包名仅为示意。CapabilityRecord 应保留具体作用域及正负证据；未找到功能不等于证实不存在。匿名上下文仅用于生成，不能作为 plan 的已验证结论。应用版本或环境变化后，原证据需重新判断适用性。

候选来源采用多对多 provenance，记录 mode、operator、source IDs、attempt ID。若同一候选被多次发现，合并实体但保留来源。原始模型输出、人工反馈、证据、最终收录决定均可追溯。

```mermaid
flowchart TD
  T[Task Pool] --> S[Scheduler]
  K[Capability Store] --> S
  L[Exploration History] --> S
  K --> AV[匿名能力上下文]
  K --> GV[具体能力上下文]
  S --> TT[Task to Task: 3 operators]
  S --> CT[Capability to Task]
  S --> TP[Task to Path]
  S --> CP[Capability to Path]
  AV --> TT
  AV --> CT
  TT --> M[Task match]
  CT --> M
  M --> PS[Path search]
  TP --> PS
  CP --> PS
  GV --> PS
  PS --> PM[Path match]
  PM --> PL[Plan]
  PL --> H[Human validation]
  H --> I[Ingest]
  I --> K
  I --> A[Adopt]
  A --> T
  I --> L
  A --> L
```

若现有 match 同时处理任务与路径，可以分两次调用或增加轻量目标匹配阶段，不必拆成两个独立服务。

### 6.1 上下文构建的最小实现

```python
def build_context(mode, seed, capabilities):
    if mode in {"task_to_task", "capability_to_task"}:
        # 仅在本次调用中构造文本；不写入能力库。
        descriptions = [anonymize_description(c) for c in capabilities
                        if eligible_for_goal_generation(c)]
        return {
            "seed": anonymize_seed(seed),
            "capability_descriptions": exact_text_dedup(descriptions),
        }
    return build_grounded_context(seed, capabilities)
```

上述为接口示意，辅助函数应适配现有记录格式。无需额外 LLM 调用生成标准化能力；若原始描述已无应用身份，直接提取即可。种子任务、历史和验收描述也应检查是否泄露应用身份。程序内部仍保存原始来源 ID 和 prompt 快照，模型无需输出抽象引用。调度器只操作真实 task ID、capability ID 及探索机会，不调度匿名描述。

## 7. Exploration Scheduler

### 7.1 思想

调度对象不是单纯的任务，而是一次有明确来源与生成方向的探索机会。任务被均衡选择并不能避免重复使用同一算子；能力被保存也不意味着它会被利用。调度器要保证不同机制获得执行机会，并减少无新信息条件下的重复尝试。

V2 不需要正式多样性指标、学习型调度或复杂收益预测。采用确定性规则、固定预算与历史状态即可。调度器只选择探索方向，不替代模型生成或人工判断。

### 7.2 机会产生

| 状态变化 | 新机会 |
|---|---|
| 新任务收录或存在单路径候选 | Task → Task 的三个算子；Task → Path |
| 新路径收录 | 更新所属任务的路径上下文；有实质新证据时允许重新探索 |
| 新能力或能力状态实质更新 | Capability → Task、Capability → Path |
| 额外观察 | 保存为低优先级能力线索，可在具体需求出现时验证 |
| 路径失败 | 保存失败证据；必要时重新搜索替代路径，不自动重复原候选 |

初始机会由现有任务与能力库批量构建，之后每轮根据新增实体及 revision 增量生成。可用普通 JSONL/SQLite 队列，无需消息中间件。机会唯一键建议为 (mode, source_ids, operator, target_id, relevant_revision)，不要仅因轮次变化重复入队。

### 7.3 调度策略

建议初始采用轮转或配额：Task → Task 30%，Task → Path 25%，Capability → Task 25%，Capability → Path 20%。仅为可修改的起始配置，不是最优比例；某模式无待处理机会时将预算分配给其他模式。Task → Task 内部三个算子轮转，避免某算子长期饥饿。

同一模式内部优先：未尝试的来源；新证据支持的来源；有明确第二路径潜力的单路径任务；长期未被处理的机会。连续产生重复或无合理候选的机会进入 cooldown 或 exhausted，只有相关知识实质变化或人工重新开启时恢复。保留少量探索预算给低频来源，避免早期结果造成永久排除。

分别管理 LLM 生成预算与人工验证预算。一次生成可能产生多条路径工单，不能用生成调用次数替代人工成本。先完成 match 与 plan 再选择人工工单；优先复用已知能力、合并相同探测、在成本相近时直接做完整路径验证。允许积压到下一轮，不必强制每轮清空队列。

状态建议：pending / running / waiting_validation / completed / cooldown / exhausted。生成完成不等于验证完成；人工尚未验证的候选不能算作有效成果。记录无候选、重复、失败、未知及成功，不只记录收录结果。

### 7.4 主循环

```python
# conceptual pseudocode; adapt to existing interfaces
bootstrap_opportunities(tasks, capabilities)
while budget_available():
    opp = scheduler.select_pending(mode_quotas, history)
    if opp is None:
        break
    context = build_context(opp.mode, opp.operator, opp.source_ids)
    candidates = expand(opp, context)
    record_attempt(opp, candidates)
    if opp.mode in {'task_to_task', 'capability_to_task'}:
        matched = match_tasks(candidates)
        candidates = search_paths(matched, grounded_context=True)
    candidates = match_paths(candidates)
    tickets = plan(candidates)
    enqueue_validation(tickets)
    # feedback may arrive asynchronously or in a later CLI invocation
    for feedback in available_human_feedback():
        changes = ingest(feedback)
        changes += adopt_approved(feedback)
        update_history(changes)
        enqueue_new_opportunities(changes)
```

实际 CLI 可以继续按批次执行 expand → match → plan → ingest → adopt；scheduler 在 expand 前选择本轮机会，ingest/adopt 后更新队列。不要求重写现有命令。

## 8. Prompt 与模块划分

```text
prompts/discovery/
  task_function_expansion.md
  task_object_transfer.md
  task_intent_association.md
  capability_to_task.md
  capability_task_retrieval.md
  capability_to_path.md
  task_to_path.md
  path_search.md
```

建议模块：CapabilityContextBuilder（临时匿名化、具体记录检索）；ContextBuilder（按模式构造上下文）；DiscoveryDispatcher（选择 prompt 与解析输出）；OpportunityStore / Scheduler（机会状态、预算、选择）；ProvenanceLogger（来源及结果）。这些可以是现有模块中的函数，不要求微服务或独立数据库。

上下文应包含相关历史失败及已有任务摘要，但匿名生成阶段必须去除应用身份；具体路径阶段恢复完整证据。所有 prompt 允许返回空候选，禁止为满足固定数量而硬凑任务。保留原 expand 作为可切换的 baseline，不破坏旧数据。

## 9. 实施顺序与验收

1. 检查现有 schema 与 expand / match / plan / ingest / adopt 接口；保留兼容性，确认能力记录的粒度和证据状态。
2. 实现临时匿名上下文构建、具体能力检索及模式化 ContextBuilder。检查匿名 prompt 中不存在应用名、包名、原路径或带品牌证据。
3. 实现三个 Task → Task 算子与独立路径搜索；保留原 Task → Path。
4. 实现 Capability → Task 与 Capability → Path，保证来源可追踪、重复任务能转入补路径、完整路径仍须验证。
5. 实现简单 scheduler、初始机会构建、增量更新、配额、去重与 cooldown。
6. 用少量现有任务和能力做端到端 smoke test，检查候选能进入旧验证链，新增能力确实产生后续机会，失败不会被误标为 verified，重新运行不会无限重复入队。

建议记录候选数量、重复情况、人工验证耗时、收录任务及路径、各模式尝试次数，作为工程诊断与后续研究的原始数据；本版不定义正式多样性指标，也不预设哪种策略更优。

## 10. 关键边界与待验证假设

- 匿名能力上下文能否减少工具导向拼凑、提高任务自然性，需要与原生成方式对比；它可能降低可行候选比例，因此保留具体路径搜索阶段。
- 三种任务算子是生成方向约束，不是严格互斥的任务分类。
- 能力驱动生成不能将局部能力证据当成完整路径证明；路径完整性仍相对于已发现并验证的路径集合。
- 不新增 Path → Task 和 Application → Capability 独立入口，已有路径反馈与文档证据复用继续保留。由于暂不主动探索低覆盖应用，V2 仍可能存在知识边界和局部探索偏差，不能保证全局覆盖或持续无限增长。
- 调度配额、上下文大小、检索规则、重试次数均为可配置设计决策，待运行后调整。

总结：V2.1 将需求发现与实现搜索解耦，让任务和能力都能成为生成种子，并将探索机会而非单一任务作为调度单位。其目标是把已有知识的增长转化为新的探索方向，同时保留现有人工验证与证据管理机制。
