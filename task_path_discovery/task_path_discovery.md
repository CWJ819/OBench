# GUI Agent Benchmark：种子驱动的任务与路径联合发现方法

> 研究设计与工程实施方案。本文区分历史实践、拟实施方法和待验证假设，不将设计方案表述为已完成实验。

## 1. 研究背景

本研究关注 GUI Agent 在给定任务目标和应用环境时，能否识别不同实现方法、选择适当方法，并在应用可用性变化时调整策略。任务描述只提供目标、初始条件和必要约束，不指定应用或操作流程。研究不以跨应用或长流程本身为目标。

早期通过人工构思用户需求、尝试不同应用并验证结果，积累了约 11 个初始任务模板。随后曾尝试基于应用文档、能力提取与功能矩阵的半自动发现方法（`task_discovery_guide.md`），并提出数据飞轮方案（`task_wheel.md`）。但最终任务并非完整执行这两份设计所得：实际主要通过已有任务联想、尝试、扩展及人工验证积累了 24 个单阶段任务，再借助 LLM 组合和人工筛选整理出 22 个多阶段任务，形成阶段性 46 个任务的集合。这些数量不代表所有路径和评分器均已完成正式验证。

应用能力枚举方案存在文档与实际版本不一致、格式支持推断错误、候选重复、人工验证成本高等问题。种子驱动探索能够利用已积累的操作经验，但也容易集中在图片和文档领域。为使构建过程可追溯、可复现、可扩展，本文提出种子驱动的任务与路径联合发现流程，在实际运行后验证其能否产生同质量任务并扩充现有集合。

## 2. 任务建模与新的实验前提

### 2.1 任务定义

设初始应用环境为 $\mathcal E=\{a_1,\ldots,a_N\}$，任务定义为 $t=(I,G,C,V)$：

| 符号 | 含义 |
|---|---|
| I | 初始文件、系统状态及其他前置条件 |
| G | 用户希望实现的目标 |
| C | 输出格式、内容保留、质量等必要约束 |
| V | 基于执行结果的评价函数 |

单阶段任务具有一个主要原子功能目标，不限制应用数量或 GUI 操作步数。评分器不要求执行参考路径。

### 2.2 路径定义

已知可行路径集合为 $\mathcal P(t)=\{p_1,\ldots,p_k\}$。路径 $p_i=(a_{i_1},\ldots,a_{i_l})$ 记录实际应用访问序列，$A(p_i)$ 表示其应用依赖集合。实际记录还应包含操作机制、必要前置条件及验证证据；连续访问同一应用可合并，公共系统服务单独记录。

应用序列与依赖集合分别用于描述工作流和判断环境可行性。不同路径允许存在依赖集合包含关系，也允许依赖集合相同但应用顺序不同。后者无法通过包级 Mask 区分，仍可作为工作流记录。不能通过插入无意义应用访问制造新路径；不同入口最终调用相同功能提供者的情况单独标注（CLASS II），不同应用实际提供目标能力的情况标为 CLASS I。

### 2.3 环境构建

定义 $U_t=\bigcup_{p\in\mathcal P(t)}A(p)$，$n=|U_t|$。候选环境为 $\mathcal H_t=2^{U_t}$，即 2^n 种应用可用性子集，而非应用顺序排列。其他应用及公共基础设施保持固定。对于环境 H：

$$\mathcal F_t(H)=\{p\in\mathcal P(t):A(p)\subseteq H\}.$$

环境等价关系为：

$$H_i\sim_t H_j\iff\mathcal F_t(H_i)=\mathcal F_t(H_j).$$

最终对商集 $\mathcal H_t/\sim_t$ 中各等价类选取代表环境测试。这是基于已标注路径的可行性等价，不保证 Agent 行为等价；公式假设禁用应用不会间接破坏其他依赖，需实际检查。

示例：p1=(A)，p2=(A,B)，p3=(C)。

| 可用应用 | 可行路径 | 等价类 |
|---|---|---|
| ∅ | ∅ | E0 |
| A | p1 | E1 |
| B | ∅ | E0 |
| C | p3 | E2 |
| A,B | p1,p2 | E3 |
| A,C | p1,p3 | E4 |
| B,C | p3 | E2 |
| A,B,C | p1,p2,p3 | E5 |

8 种环境得到 6 个等价类。虽然无法保留 p2 而单独切断 p1，该任务仍可纳入。路径包含关系本身可以作为分析变量。

### 2.4 准入条件

- 自然性：合理用户需求，无人为冗余操作。
- 明确性：目标及必要约束清晰。
- 可行性：在指定环境实际完成。
- 方法多样性：至少两种实质不同的已验证方法。
- 目标等价性：不同方法满足同一验收标准。
- 可测评性：结果可可靠自动判断。
- 可复现性：初始状态和素材可恢复。

不要求每条路径存在独立 Mask 策略，不排除路径包含关系。依赖集合完全相同的工作流及 CLASS II 应独立标注；若任务没有任何可区分的非空可行路径集合变化，则不能提供应用替代选择的对照证据，但可保留作其他分析。单路径任务可作为探索种子，暂不进入多方法核心集合。

## 3. 单阶段任务与路径联合发现

核心思想：Task Expansion 发现新任务；Path Expansion 为已有任务发现新方法。两者相互促进。新任务引导应用能力探索，新路径又提供新的任务联想依据。应用知识按需积累，而不是预先枚举全部能力。

```mermaid
flowchart TD
 A[初始种子任务及路径] --> B[任务与路径覆盖分析]
 B --> C[选择探索对象]
 C --> D[任务扩展]
 C --> E[路径扩展]
 D --> F[新任务候选]
 E --> G[新路径候选]
 F --> H[预筛选]
 G --> H
 H --> I[人工探索与验证]
 I --> J[更新任务库]
 I --> K[更新路径库]
 I --> L[更新应用知识与失败记录]
 J --> B
 K --> B
 L --> B
```

维护四类数据：Task Pool（目标、约束、评分规则及状态）；Path Pool（候选与已验证路径）；App Knowledge（功能、格式、限制及证据）；Exploration Log（候选来源、尝试、失败原因和时间）。探索经验可作为日志中的独立记录。任务库允许单路径任务存在，后续通过路径扩展升级。

## 4. 扩展算子

任务扩展使用辅助描述 $(O,F,C)$，分别为操作对象、目标功能、约束，不替代第 2 节的正式任务定义。

| 类型 | 算子 | 机制 | 示例 |
|---|---|---|---|
| 任务 | Function Expansion | 保持对象，改变功能 | 图片旋转→镜像、裁剪、缩放；CSV 合并→排序；单词统计→字符串搜索 |
| 任务 | Object Transfer | 保持抽象功能，改变对象 | TXT 转 PDF→图片或 CSV 转 PDF；图片尺寸→视频尺寸；图片拍摄时间→文件创建时间；CSV 合并→文本合并 |
| 任务 | App-associated Expansion | 围绕已知应用组合探索其他共同能力 | Markor/Collabora 文本处理→查找、统计、修改、CSV 编辑、导出 |
| 任务 | Intent Association | 保持用户场景，改变目标 | 照片管理→分辨率查询；文档电子化→方向修正；数据整理→追加记录；设备个性化→锁屏壁纸 |
| 路径 | App Substitution | 替换功能提供者 | Gallery 灰度化→Photos 或其他候选应用 |
| 路径 | Mechanism Transfer | 改变实现机制 | TXT 转 PDF：文档导出、文本打印、网页渲染后打印 |
| 路径 | App Composition | 探索多应用组合或单应用替代 | 图片直接导出 PDF、系统打印、文档插图后导出 |

任务扩展分别对应 $(O,F,C)\to(O,F',C')$ 或 $(O',F,C')$ 等变换；路径扩展保持目标不变，$\mathcal P(t)\to\mathcal P(t)\cup\{p'\}$。算子是 LLM 的探索方向和来源标签，不要求实现复杂确定性算法。表中例子是候选机制，不代表所有应用支持已获验证。

约束扩展主要放在任务精化与实例扩增阶段。只有引入新能力要求或改变方法适用性时才优先视为新模板；旋转角度、文件名等简单变化属于实例扩增。

## 5. 每轮迭代协议

### 5.1 选择探索对象

从人工验证的初始种子开始，建议 6 个（可从图片旋转、文本统计、文档转换、CSV 合并、文件管理、元数据查询、地理查询等不同类别选取）。每轮统计领域、操作类型、应用、应用组合、路径数量、算子使用次数和历史成功率。优先探索覆盖不足领域、路径较少任务、较少探索应用及未使用算子，同时保留围绕成功任务的局部探索。初期使用固定轮询和覆盖缺口引导，无需复杂权重。记录选择规则与实际选择结果。

### 5.2 LLM 生成候选

输入：选定种子及路径、扩展算子、实际安装应用清单、相关应用知识、已有任务与路径、历史失败记录、覆盖缺口。按相关性选取上下文，不向模型提供留作重新发现实验的参考任务。

新任务候选示例：

```json
{"type":"task_expansion","candidate_id":"C042","parent_task":"T003","operator":"function_expansion","goal":"将图片水平镜像并保存","object_type":"image","operation":"horizontal_flip","candidate_paths":[["Gallery"],["Photos"]],"evaluation":"image_transform_comparison","status":"pending"}
```

新路径候选示例：

```json
{"type":"path_expansion","candidate_id":"C043","target_task":"T009","operator":"mechanism_transfer","candidate_path":["Markor"],"mechanism":"Print text as PDF","status":"unverified"}
```

模型须说明生成依据，不能直接标记已验证。保留原始响应、模型配置、Prompt 版本及运行 ID，使用 schema 校验。

### 5.3 预筛选

检查重复任务/路径、需求自然性、应用是否安装、已知限制、潜在可测评性和单阶段性。程序负责确定性检查，LLM 辅助语义去重和自然性判断，人工确认。未知能力不能当作不支持；不因依赖集合包含而拒绝，不在此阶段要求独立 Mask。

### 5.4 人工验证

1. 准备固定素材、初始状态及验收标准。
2. 从相同初始状态分别执行候选路径，记录实际应用序列、功能提供者、操作机制和结果。
3. 判断是否满足同一目标和约束，记录失败原因、前置条件及新发现的功能或路径。
4. 检查评分规则的可行性，保留输出文件、截图或轨迹证据。
5. 按统一探索预算执行（建议每候选 5–10 分钟，实际配置需记录）；超时未确定标记 unknown，而非证明不可行。

部分路径失败不意味着整个任务失败，可继续探索其他方法。正式环境干预验证在后续模块完成。

### 5.5 更新状态

| 状态 | 含义 |
|---|---|
| Pending | 尚未验证 |
| Single-path | 一条已验证路径，可继续扩展 |
| Multi-path | 多条已验证路径，待完整准入 |
| Accepted | 满足正式任务准入条件 |
| Rejected | 不符合准入条件，保留理由 |

路径另设 unverified / verified / failed / unknown 状态。CLASS I/II 为方法结构标签而非验证状态。任务可由 Single-path 升级为 Multi-path；修订目标或素材后应重新检查已有路径。

### 5.6 反馈更新

- 任务反馈：新任务进入任务池，成为后续种子。
- 应用知识：记录具体功能、输入格式、环境版本、结果和证据。例如 Collabora 在指定环境直接打开 PNG 失败，不等于完全不支持图片处理。
- 探索经验：不把入口当功能提供者，不从应用类别推断格式支持，减少重复领域扩展，优先可测评任务，区分模板与参数实例。

失败记录同样参与下一轮生成。任务与路径双闭环通过人工验证和应用知识相互连接。

```mermaid
flowchart LR
 T[Task Pool] --> TE[Task Expansion] --> TC[新任务候选] --> V[Human Validation] --> T
 P[Path Pool] --> PE[Path Expansion] --> PC[新路径候选] --> V --> P
 T --> PE
 P --> TE
 V --> K[App Knowledge]
 K --> TE
 K --> PE
```

## 5A. 应用文档、探索规划与人机反馈协议

本节细化第 5 节的人工验证闭环，是拟实施的工程规范，而非已完成实验。系统负责提出假设、规划探索、生成工单和整理反馈；人类负责真实环境操作与事实确认。

### 5A.1 应用文档的按需利用

知识来源分为应用文档（README、官方说明、应用介绍）、实际操作经验和 LLM 先验。三者分别保留来源，不将文档描述或模型推测当作实测事实。固定应用包名、版本、文档来源及获取日期，保存原文和轻量功能索引。无需预先构建完整能力矩阵或向量数据库。

```text
docs/<app_id>/
  README.md
  feature_summary.json
```

功能索引示例（仅为 schema 示例，非实际文档核查结果）：

```json
{"app":"Pocket Paint","features":[{"function":"image_rotation","description":"Rotate an image","source":"README.md","status":"documented"}]}
```

文档检索有两个方向：

- 任务扩展：由种子路径定位相关应用，检索其其他功能，寻找潜在共同能力。例如图片旋转涉及 Gallery 和 Pocket Paint，可探索裁剪、镜像、缩放。
- 路径扩展：由任务目标提取所需能力及替代机制，在已安装应用的文档中检索。例如 TXT 转 PDF 可检索导出、打印、渲染等机制，而非仅检索 PDF 转换器。

先读取功能索引，必要时回查原文及格式、版本、权限限制。生成候选时保存文档证据位置及相关经验记录 ID；没有文档证据也允许提出假设，但必须明确其依据为模型推测。文档缺失不等于功能不存在。

### 5A.2 探索假设（Exploration Hypothesis）

候选任务与人工验证之间引入探索假设层。Planner 将候选路径中尚未确认的事实分解为可操作的假设，并与已有知识匹配，避免重复验证。

例如图片转 PDF 的潜在机制包括图库打印、文档插图后导出、浏览器打印。可产生以下假设（均为示意）：

| ID | 待验证事实 |
|---|---|
| H001 | Gallery 能否将本地 PNG 打印为 PDF |
| H002 | Collabora 能否创建空白文档 |
| H003 | Collabora 能否在文档中插入 PNG |
| H004 | Collabora 能否将含图片的文档导出 PDF |
| H005 | Chrome 能否打开本地 PNG 并打印 |

假设记录包括 hypothesis_id、关联任务/路径、应用及版本、输入格式、预期能力、前置条件、证据来源、状态。多个候选共享同一未知事实时合并探索请求。原子能力均成立不代表完整路径成立，仍需端到端验证。

### 5A.3 三类真实环境探索

| 类型 | 目的 | 示例 |
|---|---|---|
| Capability Probe | 验证具体能力及适用条件 | Pocket Paint 能否水平镜像 PNG 并保存 |
| Path Validation | 验证完整路径是否满足任务目标 | Markor 将 TXT 转 PDF 并保留完整文本 |
| Open-ended Exploration | 在限定范围发现未记录能力 | 查看 Markor 文本工具、导出菜单 |

能力探测用于复用知识，路径验证用于任务准入，开放式探索用于突破文档和模型先验的限制。开放式探索应限定应用、菜单、文件类型及时间预算，而非遍历整个应用。人类可以记录任何额外发现，不必仅回答工单问题。

### 5A.4 探索规划与优先级

Planner 根据候选、已知知识、失败记录识别未知事实，生成探索假设，排序并输出工单。可按任务收益、路径收益、知识复用收益、覆盖收益和预计人工成本排序：

$$Priority(h)=\frac{w_tG_t(h)+w_pG_p(h)+w_kG_k(h)+w_cG_c(h)}{\widehat{Cost}(h)+\epsilon}.$$

初期不必实现数值模型，使用以下启发式：P0 补齐候选任务第二条路径；P1 解决多个候选共享的未知能力；P2 扩展新应用或领域；P3 补充已有多路径任务的路径；P4 一般开放探索。为 P2–P4 预留预算，避免长期饥饿。若某项原子探测与完整路径验证成本相近，优先完整路径验证，并从中提取能力知识。优先级与预算是待验证的设计参数。

### 5A.5 探索工单（Exploration Ticket）

系统每轮输出结构化工单及对应 Markdown 人工清单。工单字段：ticket_id、type、hypothesis_ids、task/path IDs、motivation、target_apps、initial_state、objective、suggested_steps、success_criteria、time_budget、feedback_template。建议步骤仅供参考，不强制人类采用特定 GUI 操作；若发现其他路径，记录实际路径并单独判断原候选是否得到验证。

#### 工单示例 EXP-001：能力探测

- 依据：图片旋转种子涉及 Pocket Paint，水平镜像能力未知。
- 初始状态：workspace 中存在 test.png，应用处于初始状态。
- 目标：打开 PNG，寻找 Flip/Mirror 等工具，完成水平镜像并保存。
- 成功条件：输出为原图水平镜像、内容完整、可保存本地文件。
- 时间预算：5 分钟（建议值）。

#### 工单示例 EXP-002：完整路径验证

- 关联任务：TXT 转 PDF；候选路径 Markor → 系统打印服务。
- 初始状态：workspace 中存在多段英文 note.txt。
- 目标：打开文本，尝试打印、导出或分享，生成 PDF 并保存。
- 成功条件：PDF 可正常打开，完整包含原文本，位于指定目录。
- 时间预算：5 分钟。

#### 工单示例 EXP-003：开放式探索

- 依据：希望扩展 Markor 文本处理相关任务。
- 初始素材：TXT、Markdown、CSV 文件。
- 范围：文本编辑、文本工具、导出与分享菜单。
- 目标：发现尚未记录的功能、支持格式、操作入口及限制；不要求验证所有参数。
- 时间预算：5 分钟。

统一人工反馈模板（可直接填写自然语言）：

```markdown
### EXP-001
- 结果：Success / Failed / Unknown
- 实际应用序列及功能提供者：
- 实际操作方式与观察：
- 是否满足全部成功条件：
- 输出文件、截图或其他证据：
- 失败原因或未确认事项：
- 额外发现（注明是否实际尝试）：
- 耗时：
```

开放探索可重点填写发现的功能、输入格式、菜单入口、实际尝试情况和限制。未找到功能、超时、无法确定均不得直接推断为功能不存在。

### 5A.6 自然语言反馈与结构化知识更新

人类无需维护复杂 JSON。保留原始反馈，由 Feedback Extractor 结合工单、历史知识和证据提取结构化更新建议，程序校验 schema、引用和状态变更，必要时由人类确认冲突或含糊事实。

示意反馈：Pocket Paint 打开 PNG 后在工具菜单找到水平翻转，成功保存 PNG；另看到调整尺寸功能可分别设置宽高，未测试保持宽高比；耗时 3 分钟。

```json
{"ticket_id":"EXP-001","result":"success","elapsed_seconds":180,"observations":[{"app":"Pocket Paint","function":"horizontal_flip","input_format":"png","output_format":"png","status":"verified"},{"app":"Pocket Paint","function":"image_resize","parameters":["width","height"],"status":"observed"},{"app":"Pocket Paint","function":"preserve_aspect_ratio","status":"unknown"}]}
```

上述 verified 仍须满足工单验收标准，若反馈未确认输出正确则保留待确认状态。每条知识记录应绑定原始反馈 ID、工单 ID、环境版本、适用条件和证据。

| 知识状态 | 含义 |
|---|---|
| Hypothesized | 模型提出的假设 |
| Documented | 文档存在相关描述 |
| Observed | GUI 中观察到入口，未完成验证 |
| Verified | 实际操作且确认指定结果 |
| Refuted | 明确条件下有证据证实假设不成立 |
| Unknown | 证据不足或探索超时 |

保留多来源证据及历史状态，不以新推测覆盖实测记录。失败仅限已测试条件，例如直接打开 PNG 失败不等于无法插入 PNG。一次反馈可更新 Task Pool、Path Pool、App Knowledge、Exploration Log；额外发现可生成新假设和候选。任务准入仍要求完整路径和评分规则验证。

### 5A.7 一轮模拟示例

以下为假设性运行示例，并非真实应用测试结果。以图片旋转及 Gallery、Pocket Paint 路径为种子，生成镜像、缩放、裁剪候选；工单分别探测两应用镜像、缩放能力，并开放探索 Photos 编辑菜单。假设两应用镜像成功、Pocket Paint 缩放成功、Gallery 未找到缩放、Photos 观察到裁剪/镜像/灰度入口。

更新后：镜像具有两条候选已验证路径（若完整验收通过则 Multi-path）；缩放为 Single-path；裁剪 Pending；灰度化成为新候选。Gallery 缩放标记 Unknown，Photos 三项功能标记 Observed。下一轮寻找缩放替代路径、验证 Photos 镜像完整路径、生成灰度化任务并探索其他方法。新知识直接改变探索目标，而非仅存档。

### 5A.8 完整架构与模块接口

```mermaid
flowchart TD
 A[种子及任务路径库] --> B[Exploration Selector]
 B --> C[Task and Path Generator]
 D[应用文档] --> C
 E[经验知识] --> C
 C --> F[候选及预筛选]
 F --> G[Exploration Planner]
 D --> G
 E --> G
 G --> H[探索假设与工单]
 H --> I[Human Explorer]
 I --> J[自然语言反馈与证据]
 J --> K[Feedback Extractor]
 K --> L[Knowledge Manager]
 L --> A
 L --> E
 L --> M[探索日志]
 M --> B
```

| 模块 | 输入 | 输出 |
|---|---|---|
| Documentation Retriever | 应用、目标能力 | 文档证据 |
| Exploration Selector | 任务路径库、覆盖、历史 | 探索方向 |
| Task/Path Generator | 种子、算子、文档、知识 | 候选 |
| Exploration Planner | 候选、未知事实、预算 | 假设、工单 |
| Human Explorer | 工单、真实应用环境 | 观察、结果、证据 |
| Feedback Extractor | 原始反馈、工单、知识 | 结构化更新建议 |
| Knowledge Manager | 更新建议及证据 | 新状态及日志 |

与上一版相比，文档按需检索、假设分解、工单化操作和证据化反馈构成明确的人机协作接口。知识是按需获取的，不是全面枚举的前置条件。其降低人工成本的实际收益仍需实验验证。

## 6. 算法与工程实现

```python
tasks = initial_seed_tasks
paths = initial_verified_paths
knowledge, exploration_log = [], []
docs = load_documentation_index()
while not budget_exhausted():
    coverage = analyze_coverage(tasks, paths)
    targets = select_exploration_targets(tasks, paths, coverage, exploration_log)
    candidates = llm_generate(targets, app_list, docs, knowledge, exploration_log)
    candidates = filter_candidates(candidates, tasks, paths, knowledge)
    hypotheses = identify_unknowns(candidates, knowledge, docs)
    tickets = plan_exploration(hypotheses, remaining_budget())
    raw_feedback = human_execute(tickets)
    feedback = extract_and_validate_feedback(raw_feedback, tickets)
    tasks = update_tasks(tasks, feedback)
    paths = update_paths(paths, feedback)
    knowledge = update_knowledge(knowledge, feedback)
    exploration_log.extend(feedback.records)
benchmark = select_qualified_tasks(tasks, paths)
for task in benchmark:
    task.environments = build_equivalent_environments(paths[task.id])
```

建议使用 JSONL、Python 和 Markdown 人工验证清单，不必开发专门标注平台或完整能力图谱。

```text
task_discovery/
  docs/
  data/
    apps.json
    seeds.jsonl
    tasks.jsonl
    paths.jsonl
    candidates.jsonl
    hypotheses.jsonl
    tickets.jsonl
    exploration_log.jsonl
    validations.jsonl
    app_knowledge.jsonl
    experiences.jsonl
  prompts/
    generate_tasks.md
    generate_paths.md
    filter_candidates.md
    plan_exploration.md
    extract_feedback.md
  pipeline/
    coverage.py
    selector.py
    generator.py
    filter.py
    documentation.py
    planner.py
    feedback.py
    environment_builder.py
  rounds/
    round_001/
      candidates.json
      exploration_tickets.md
      human_feedback.md
      knowledge_updates.json
      report.md
  run.py
```

建议 CLI（待实现）：

```bash
python run.py plan --budget 10
python run.py ingest-feedback --file rounds/round_001/human_feedback.md
```

第一条命令生成工单，人类在模拟器操作并填写反馈文件，第二条命令提取更新建议、校验并生成报告；再次 plan 开始下一轮。ADB 可辅助保存截图、输出文件、应用版本和前台应用记录。候选数量与工单数量并不一一对应，实验需分别统计，并以统一人工时间预算比较方法。

每轮保存输入数据版本、模型、Prompt、生成参数、候选及拒绝原因、人工验证耗时和证据。固定应用版本、初始状态、种子和停止规则；支持中断恢复。停止条件可为候选验证预算、人工时间预算或固定轮数。生成过程的可复现性指协议及结果可追溯，不保证随机 LLM 每次产生完全相同的任务。

## 7. 任务发现方法的验证

主要研究对象仍是 GUI Agent，不必开展过大的任务生成消融实验。首先验证流程能否以可控成本持续产生符合准入条件的任务。

| 配置 | 建议初值 |
|---|---|
| 初始种子 | 6 个 |
| 每轮新任务候选 | 6 个 |
| 每轮新路径候选 | 4 个 |
| 迭代轮数 | 5 |
| 总候选验证预算 | 50 |
| 应用环境、LLM、验证协议 | 固定 |

从已有任务选种子，其余作为历史参考集，不直接提供给生成器。比较重新发现的任务和真正新增任务。若开展对照，使用相同种子、模型、环境及人工时间预算，让基线自由联想，不使用显式算子与反馈；可进一步比较去除反馈、覆盖引导或算子的版本。以上配置均为待验证建议。

| 指标 | 定义 |
|---|---|
| Task Acceptance Rate | 准入的新任务数 / 已验证新任务候选数 |
| Path Verification Rate | 新增已验证路径数 / 已尝试新路径候选数 |
| Discovery Efficiency | 新增有效任务数 / 人工验证时间 |
| Path Discovery Efficiency | 新增有效路径数 / 人工验证时间 |
| Rediscovery Rate | 重新发现的非种子历史模板数 / 非种子历史模板总数 |
| Novel Task Count | 不与种子及历史参考集重复的新增有效模板数 |
| Coverage Growth | 领域、操作、应用及应用组合覆盖增长 |

重新发现率按语义模板等价而非字符串匹配。分别报告生成数、预筛选数、验证数、接受数、未知数及拒绝原因，避免只报告筛选后的通过率。重新发现率不证明质量或完整覆盖；新任务质量应依据统一准入标准验证。若要证明优于自由联想，需要对照实验。种子驱动存在局部探索偏差，不能声称无偏采样真实用户需求。

## 8. 后续实验环境构建与统计注意事项

### 8.1 路径完整性

路径扩展的意义不仅是增加方法数量，也在于提高环境划分准确性。漏标路径可能将实际可行环境误标为无解。应设置统一探索预算，使用“已知可行路径集合”而非声称穷尽真实路径。Agent 发现新路径时回填并版本化路径标注，重新检查环境划分和受影响实验。

### 8.2 等价类代表

建议选每个等价类中可用应用数量最多的环境，并列时按固定包名排序决定。不能直接取等价类所有环境的并集：例如某不可行路径依赖 A、B，两个等价环境分别包含 A 和 B，并集可能使该路径可行。因此最大基数代表未必唯一。

```python
from itertools import combinations

def build_equivalent_environments(paths):
    # paths: {path_id: set(package_names)}
    apps = sorted(set().union(*paths.values())) if paths else []
    groups = {}
    for size in range(len(apps) + 1):
        for combo in combinations(apps, size):
            available = set(combo)
            feasible = frozenset(pid for pid, deps in paths.items()
                                 if deps <= available)
            groups.setdefault(feasible, []).append(combo)
    return [dict(feasible_paths=sorted(f),
                 representative=min(hs, key=lambda h: (-len(h), h)),
                 class_size=len(hs), members=hs)
            for f, hs in groups.items()]
```

该参考实现仅计算标注依赖下的等价类，未执行实际 Mask。环境代表的选择可能影响 Agent 的探索与干扰行为；可在部分等价类内抽样验证这种影响。等价类均匀加权与原始环境均匀加权不同，后者若仅使用代表结果需要额外的类内行为等价假设。2^n 枚举成本随涉及应用数量指数增长。

### 8.3 无已知可行路径环境

单独分析任务不可行识别、无效尝试及合理终止，不与有可行路径环境混合计算成功率。若 Agent 成功，检查漏标路径或评分错误。

### 8.4 原始实验记录

至少保存 task_id、environment_id、available_apps、masked_apps、feasible_paths、executed_path、success、trajectory、steps、time、token_cost，以及路径标注版本、等价类大小、模型配置和重复试验编号。统计分析的可识别性取决于实际采集的数据及实验设计；不能保证事后任意指标均可推断。建议保留随机重复试验及明确任务级、环境级汇总权重。

## 9. 与完整 Benchmark 构建流程衔接

```mermaid
flowchart TD
 A[初始种子] --> B[任务与路径迭代发现]
 B --> C[单阶段任务库]
 C --> D[多阶段任务组合]
 D --> E[人工端到端验证]
 C --> F[任务精化与评分器设计]
 E --> F
 F --> G[正式任务及路径标注]
 G --> H[环境等价类划分]
 H --> I[Agent实验]
 I --> J[统计分析]
```

多阶段任务基于单阶段能力进行顺序加工、信息传递、信息汇聚、对象选择、产物分支及状态转换。可用 DAG 表示数据和执行依赖，但不向 Agent 强制规定流程。允许各阶段方法数量为 2→1→3，不要求每个阶段存在替代方法。必须验证完整工作流，而非仅验证各个组件。

任务精化与评分器协同设计：灰度原图加红色文字便于分离标注并 OCR；PDF 表格按结构化单元格比较；图片裁剪可用特征匹配验证来源；系统状态通过设备接口读取。评分器应使用不同应用的正确输出和错误样本校准，避免限制未指定的布局或路径。任务精化改变能力要求时重新验证路径。参数扩增、约束扩增、结构扩增、初始环境扩增应记录父任务和模板 ID，分别统计模板与实例数量。

## 10. 实施优先级与研究边界

1. 固定应用清单、种子、数据 schema 和人工验证协议。
2. 实现任务/路径候选生成、预筛选及结构化反馈，先运行小规模迭代。
3. 记录重新发现率、新任务质量、人工时间及覆盖变化；按结果调整算子和探索策略。
4. 将通过验证的任务接入多阶段组合、素材初始化和自动评分模块。
5. 冻结路径标注版本，构建等价环境，验证 Mask 及公共依赖，再运行 Agent 实验。

本方法的两个并列目标是发现更多任务，以及更充分地发现每个任务的路径。与此前能力矩阵及 Task Wheel 设计相比，探索单位由预先枚举的应用能力转为已有任务及其路径，知识按需积累。七种算子、覆盖引导、探索预算、代表环境规则均为当前设计决策，尚未得到实验验证；实际实施应保留修改记录。本文不声称历史 46 个任务由本算法生成，也不声称所有已知路径已穷尽。
