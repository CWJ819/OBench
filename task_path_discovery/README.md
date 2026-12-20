# 任务与路径发现

正式入口是 `discovery.py`。从仓库根目录运行，沿用现有的 OPENAI_BASE_URL、OPENAI_MODEL、OPENAI_API_KEY。默认数据目录为 `task_path_discovery/project/`，用全局参数 `--project 路径` 可以创建独立项目。已有试验轮次保留在原目录。

## 生成候选并规划能力工单

```bash
python task_path_discovery/discovery.py expand R01 --task 04
python task_path_discovery/discovery.py match R01
python task_path_discovery/discovery.py plan R01
```

expand 默认自动选择一个有已验证路径的任务，优先选择当前项目中较少用作种子的任务，同次数按任务编号排序。用 `--seed-count` 增加自动选择的数量，或用重复的 `--task` 手动指定，例如 `--task 04 --task task_13`。任务目标和验收条件从题库或项目的已采纳任务读取，种子需要有已确认的路径。种子仅从当前项目路径池中选取，任务至少要有一条已验证路径。已有的人工实测路线可以用 `register-seed 任务编号 --apps 包名1 包名2 --mechanism "实际步骤" --evidence "观察到的结果"` 登记。应用清单默认读取仓库现有快照，也可用 `--inventory` 覆盖。它先提出新任务和替代路径。plan 围绕本轮候选查询按应用包名归档的自然语言能力记录；已经有能或不能的结论就引用它，同一个未知前提只生成一张工单。可用 `plan R01 --docs 路径` 提供按包名存放的本地文档索引，文件位置为 `路径/应用包名/feature_summary.json`。文档只作为线索。match 在扩展结束后读取题库，自动把确定匹配到等价任务的候选排除出工单规划。候选原文和匹配理由保留供回查。所有模型调用保存消息和响应，支持通过 `--response` 重放 JSON。

## 六种扩展入口

现有 `expand R01` 继续使用旧版混合生成方式，作为对照。新入口通过 `--mode` 选择。下列命令以不同的轮次编号示例，在 `task_path_discovery` 目录中运行。

```bash
python discovery.py expand R10 --mode object-transfer --task 03
python discovery.py expand R11 --mode capability-transfer --task 03
python discovery.py expand R12 --mode scenario-intent --seed-count 2
python discovery.py expand R13 --mode task-to-path --task 06
python discovery.py expand R14 --mode capability-to-task --capability "$capability_id"
python discovery.py expand R15 --mode capability-to-path --capability "$capability_id"
```

三种任务扩展入口分别改变对象、同类对象的操作、使用场景下的具体需求。`--capability` 填 `knowledge.json` 的 `capabilities` 下某条 `verdict: "yes"` 记录的编号。能力驱动的补路径先从题库和已采纳任务中挑选关联任务，再为它们搜索路径。每条新题先生成任务目标、初态和验收条件，再独立搜索一条路线，找不到路线时可输出空候选。相关调用保存在当轮目录，例如 `goals_messages.json` 和 `routes_messages.json`。

六种入口都生成同一种 `candidates.json`，`origin` 保存扩展方式和来源编号。随后照常运行 `match`、`plan`、`ingest`、`progress --verify`，新任务实测通过后可在 `progress --verify` 中直接采纳。每轮最多生成三条该模式的候选。两阶段调用可用 `--response` 重放第一阶段，`--routes-response` 重放路径搜索。单阶段模式只用 `--response`。

## 调度一轮探索

```bash
python discovery.py schedule R14 --budget 6 --random-seed 42
python discovery.py schedule R14 --budget 6 --random-seed 42 --run
python discovery.py match R14
python discovery.py plan R14
```

第一条预览采样结果，第二条执行。预算是本轮最多抽取的不同「入口与种子」组合数。相同候选池和随机种子产生相同顺序。执行后各次扩展的模型记录保存在 `rounds/R14/expansions/`，选中顺序和权重快照在 `schedule.json`，候选汇总为本轮的 `candidates.json`。人工验证和采纳沿用现有命令。相同目标、初态、验收条件和应用序列的候选共用一条记录，保留各次扩展的来源。

项目 `knowledge.json` 的 `scheduler` 保存权重和结算状态，权重用 0 至 100 的整数表示。全部候选结案后才按整次扩展结算。新题实测通过后继续等采纳决定。新增正面能力只恢复以任务为种子的组合，新能力产生两个权重为 100 的组合。旧的手动轮次没有批次结算记录，可以继续按原流程读取。单次模型异常独立记录，其他组合仍可汇总。

## 一次核验整轮工单

在该轮的 `tickets.md` 中直接填写每项工单下的「人工反馈」。结果填「能」「不能」或「未确认」。失败时填描述，有额外观察时再填最后一行。

```bash
python task_path_discovery/discovery.py ingest R01
```

能或不能直接写入能力库，未确认留待后续验证。能力正文是一句自然语言，必要的输入格式、入口和保存要求写在句子里。能力库按应用包名归档，另外保留结论和证据引用。程序另行提取新待定能力，逐条显示来源和原话。输入编号归并，y 新建，n 丢弃。选择只影响待定能力。工单结果无需逐项接受，也无需传提案文件路径。可以补写剩余工单后再次运行。同一环境、同一能力的冲突结论会提示检查。

旧版单工单命令仍可处理此前的提案。新轮默认走上面的批量流程。

## 归并待验证能力

`ingest` 显示新观察时会列出词汇相近的能力组。输入列表编号或能力组编号归并，输入 `y` 新建，输入 `n` 丢弃，也可以输入 `/关键词` 重新搜索。归并后，新应用仍保留自己的能力记录和验证状态。同一应用在该组已有记录时，观察会附到已有记录。项目第一次读取旧数据时，会为原有记录建立单独的能力组。

新模式生成任务目标时读取每组的一条正文，并区分已验证能力和待验证线索。搜索路径时读取按应用包名归档的能力和线索。路线用到一条待验证线索时，`plan` 可以引用原线索生成工单，验证后沿用它的编号。调度器仍只选择已验证为能的能力作为种子。

## 路径验收、采纳和导出

完整路径、人类任务采纳和题库匹配各自保存。能力工单全部通过后，可以手工验证完整路径，再用以下命令记录：

```bash
python task_path_discovery/discovery.py record-path R01 C01 path.json PATH_01
python task_path_discovery/discovery.py adopt R01 C01 新任务ID
python task_path_discovery/discovery.py reject R01 C02
python task_path_discovery/discovery.py report R01
python task_path_discovery/discovery.py export 任务ID 导出文件.json --environments
```

用 `python task_path_discovery/discovery.py --project "$project" progress R01` 查看可实测路径。任一必需能力判为不能，候选路径即退出实测队列。全部必需能力确认后，清单显示目标、初态、应用序列、操作方法和验收条件。追加 `--verify` 逐条输入 `y`（通过）、`n`（失败）或 `s`（跳过）。通过时确认实际应用序列，随后填写实际结果或失败原因。系统把反馈直接写入项目的 `knowledge.json`，新任务实测通过后会当场询问是否采纳。选收录并填写编号时同时写入任务和路径。选拒绝只记录决定及实测证据。选择暂缓后可以用 `adopt` 采纳。

path.json 填 task_id、apps（实测经过的应用包名序列）、mechanism、initial_state、success_criteria、status（verified、failed 或 unknown）、evidence。新候选在采纳前可用候选 ID 作 task_id。采纳时只指定新 task_id，题目目标、初态和通过条件直接沿用原候选。reject 记录否决。采纳前先生成匹配建议，并保存初态和验收条件一致的完整实测路径。若匹配已有题目，可直接把路径记录到已有 task_id。登记后的任务可以按 task_id 重新选作种子。

export 输出任务和路径，`--seeds` 可同时纳入已有实测种子路径。可选的 `--environments` 按已知可行路径集合计算等价类，代表组使用类内可用应用最多的组合，并按包名排序解决并列。它只输出可用与屏蔽应用的组合。正式 benchmark 素材和评分器仍需由题库侧验收，导出命令不会运行 Agent 或改写正式题库。

## 原型命令归档

### 任务与路径发现小试验

一轮由候选生成和人工反馈组成。使用独立目录保存输入、模型原文、候选和工单。人工每轮选最多四项尝试，在该轮目录写 feedback.md。下一轮把它与对应候选一起输入。

在 seeds.json 中填写你确认过的种子。每条路线的 apps 按实际访问顺序填写包名，mechanism 记录做法，evidence 指向成功产物、轨迹或人工记录。下面是字段示意，实际使用时换成已经确认的内容：

```json
[
  {
    "task_id": "task_04",
    "initial_state": "已恢复基线并注入该题原图",
    "verified_paths": [
      {
        "apps": ["填写实际包名"],
        "mechanism": "填写实测操作",
        "evidence": "填写实测证据路径"
      }
    ]
  }
]
```

从仓库根目录运行。inventory 参数填写环境的应用清单快照。可用仓库里的已采集清单，但应核对它是否仍与本轮模拟器一致。

```bash
python task_path_discovery/plan.py --seeds task_path_discovery/seeds.json \
  --inventory task_discovery/data/inventory.json \
  --output task_path_discovery/rounds/preview_01 --preview

python task_path_discovery/plan.py --seeds task_path_discovery/seeds.json \
  --inventory task_discovery/data/inventory.json \
  --output task_path_discovery/rounds/round_01
```

正式生成使用 OPENAI_MODEL、OPENAI_API_KEY 和 OPENAI_BASE_URL。messages.json 是完整模型上下文。输入包含所选题目的目标、素材文件名和成功条件、人工确认的路线、启用且有启动入口的应用，以及用 --previous 显式加入的往轮候选和反馈。应用先验和人工反馈要区分。workspace 文件字节、留出题目和全量轨迹不进入请求。

第二轮添加 `--previous task_path_discovery/rounds/round_01`，并给 --output 新目录。反馈可用自然语言记录候选 ID、结果、实际应用序列、证据、耗时和人工决定。可重复传入 --previous。--response 支持离线重放同一结构的模型输出。

## 确认人工反馈

写完该轮 feedback.md 后运行：

```bash
python task_path_discovery/review.py ingest task_path_discovery/rounds/round_01
python task_path_discovery/review.py review task_path_discovery/rounds/round_01
```

两条命令之间打开该轮 review.md，在每项的「决定」行填写 accept、reject 或 edit。选择 edit 时修改该项下面的 JSON，保留来源 ID。暂未决定的项留空。ingest 调用已有 API 配置，提取路径和观察，并在候选已经生成后提出题库匹配建议。review 将人工决定写入 reviewed.json，可以补填决定后重新执行。

下一轮可添加 `--reviewed task_path_discovery/rounds/round_01`，把与当轮种子相关、已接受或人工修订的路径和观察加入模型上下文。可以重复指定目录。匹配建议和留出题库只用于生成后审阅。若还有需要模型参考的未整理问题，可显式用 --previous 加入对应轮次。ingest 支持 --response 离线验证提取结果。
