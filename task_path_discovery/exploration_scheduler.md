# 反馈驱动的随机探索调度器

## 1. 设计目标与基本思想

本模块负责为 Task & Path Discovery 系统选择每轮执行的探索机会。探索空间未知，且随任务、路径和能力知识的积累不断变化。历史高收益不代表未来仍有高收益：已有成果可能意味着局部空间逐渐耗竭，而新能力又可能打开新的探索空间。

因此，不预测入口级收益，不将人工验证视为权重惩罚项，不在同一通道内分别选择入口和种子。直接管理每个 Seed × Operator 组合的探索权重，通过反馈消耗权重，通过新增能力恢复权重，通过随机采样选择探索方向。任务产出和路径产出另设两个一级预算，不能让较容易通过的路径机会占掉任务机会。

人工验证是知识获取的投入。能力不足导致候选不可行，并不意味着候选本身缺乏价值；只有明确重复或人工拒绝才作为负面反馈。

## 2. 调度单位与候选池

探索机会定义为 `Opportunity = (seed_id, operator)`，组合唯一。六个入口如下：

| Operator | 合法种子 | 目标 |
|---|---|---|
| function_expansion | 有已验证路径的 Task | 新任务 |
| object_transfer | 有已验证路径的 Task | 新任务 |
| intent_association | 有已验证路径的 Task | 新任务 |
| task_to_path | 有已验证路径的 Task | 新路径 |
| capability_to_task | 已验证为“能”的 Capability | 新任务 |
| capability_to_path | 已验证为“能”的 Capability | 新路径 |

每个合法组合独立维护权重，初始值为 1，范围为 [0, 1]。新任务或正面能力满足种子条件时，创建对应的新组合；已有组合不得因重建候选池而重置权重。

不引入入口级权重、入口配额、种子收益预测或额外语义相关性判断。每个机会仍按自己的权重参与所在输出通道的抽样。任务通道与路径通道是唯一的两个独立抽样池：

- 任务产出：`object-transfer`、`capability-transfer`、`scenario-intent`、`capability-to-task`；
- 路径产出：`task-to-path`、`capability-to-path`。

两通道各自设预算，分别按本通道剩余合法机会的权重无放回采样。任务或路径之一没有机会时只影响自己的预算，另一个通道仍正常抽样。通道内部组合数量较多的入口自然获得更多采样机会，第一版接受这一分布。

## 3. 权重调整

### 3.1 探索反馈

一次 Expansion 是反馈结算单位，而非单个候选。仅使用现有流程可观测事件，不额外分析 Reject 原因。

| 候选最终结果 | 反馈 |
|---|---|
| Adopt：新任务或新路径正式收录 | 整次 Expansion 权重恢复为 1 |
| Match：与已有任务或路径重复 | 扣分 0.5 |
| 人工 Reject | 扣分 0.5 |
| 能力验证不通过 | 扣分 0 |
| 整条路径实测不通过 | 扣分 0 |
| 系统异常、未获得有效结论 | 不参与结算 |
| 等待审核或验证 | 暂缓整次结算 |

任务早筛在路径生成前判为 `duplicate` 或 `near_variant` 的目标，与“与已有任务重复”使用相同的 0.5 扣分；它不产生候选，也不占用路径生成和 plan 的预算。若同一次扩展还有其他候选并最终被采纳，仍按下面的最小扣分规则恢复为 1。

多候选采用最小扣分规则：只要存在一个 Adopt，则权重恢复为 1；否则取所有有效终态候选中的最小扣分 d，更新为 `max(0, w - d)`。同一候选只计一个最终结果，不累计中间事件。没有有效终态候选（例如全部异常或空返回）时，权重不变。

| 初始权重 | 候选结果 | 更新后 |
|---:|---|---:|
| 1.0 | 全部重复或人工拒绝 | 0.5 |
| 0.5 | 全部重复或人工拒绝 | 0.0 |
| 0.5 | 重复、能力不足 | 0.5 |
| 0.5 | 人工拒绝、路径实测失败 | 0.5 |
| 0.2 | 重复、Adopt | 1.0 |

最小扣分体现的是一次探索能否发现至少一个未被明确否定的新方向，而不是候选平均质量。

### 3.2 新能力带来的全局恢复

每新增一条去重后的、已验证为“能”的能力，所有已有探索机会统一增加 **0.05**，上限为 1。

若一次提交新增 N 条符合条件的能力，则 `w = min(1, w + 0.05 * N)`。

- 权重为 0 的机会也参与恢复，因此不是永久删除。
- 重复能力、未验证能力、负面能力结论不触发恢复。
- 新能力自身产生的两个探索机会初始化为 1。
- 不判断能力与种子的相关性，不调用 LLM，不引入局部奖励或额外恢复上限。
- 同一能力新增事件只处理一次，避免重复 ingest 导致重复恢复。

例如，权重 0 的机会在新增 3 条能力后恢复至 0.15；新增 10 条后恢复至 0.5；新增 20 条后恢复至 1（假设期间没有其他反馈）。

## 4. 随机调度

每轮为任务产出设置预算 `B_task`，为路径产出设置预算 `B_path`，分别是两个通道最多选择的 B 个不同组合，而不是预测模型调用量或工单量。

每个通道的候选池只包含自己输出类型下合法、权重大于 0、没有未结案 Expansion 的组合。每次按当前剩余组合的权重归一化采样：

`P(o_i) = w_i / sum(w_j for j in remaining)`

选中后从本轮剩余池移除，继续采样，直到达到预算或没有可选组合。允许同一入口使用多个不同种子，也允许同一种子使用多个入口。选中的组合可以并行执行，具体并发限制由执行层控制。

每轮记录随机种子、两通道预算、候选池及权重快照、采样顺序和各机会所属通道。固定候选排序、预算与随机种子可复现同一轮选择。

## 5. 数据结构与流程

建议最小持久化记录：

```json
{
  "seed_id": "task_09",
  "operator": "object_transfer",
  "weight": 0.55,
  "pending_expansion_id": null
}
```

探索历史保存 expansion_id、组合、候选最终结果、结算前后权重；能力新增事件保存唯一标识及新增能力 ID。复用现有 Task、Path、Capability、Match、Plan、Ingest、Adopt 流程，不新增抽象能力实体。

```mermaid
flowchart TD
    A[Task 与 Capability 库] --> B[同步合法组合]
    B --> C[加权无放回采样]
    C --> D[执行 Expansion]
    D --> E[Match / Plan / 验证 / Adopt]
    E --> F[结案后更新对应组合权重]
    E --> G[新增已验证正面能力]
    G --> H[全局恢复权重]
    F --> B
    H --> B
```

实现约定：同一批反馈与能力新增事件同时提交时，先结算探索反馈，再执行全局恢复，最后同步新组合。跨批次按持久化事件顺序处理。待审核组合仍可获得知识恢复，但不参与采样。每次 Expansion 仅结算一次，避免重复扣分。

## 6. 核心伪代码

```python
from random import Random

PENALTY = 0.5
RECOVERY = 0.05


def settle(weight, results):
    # 调用前确保所有候选已经结案，且本次尚未结算。
    if 'adopt' in results:
        return 1.0
    deductions = {
        'duplicate': PENALTY,
        'reject': PENALTY,
        'capability_failed': 0.0,
        'path_failed': 0.0,
    }
    values = [deductions[r] for r in results if r in deductions]
    return max(0.0, weight - min(values)) if values else weight


def recover(opportunities, new_positive_count):
    # new_positive_count 仅包含本次首次确认的去重正面能力。
    for o in opportunities:
        o.weight = min(1.0, o.weight + RECOVERY * new_positive_count)


def sample(opportunities, budgets, random_seed):
    rng = Random(random_seed)
    selected = []
    for channel in ('task', 'path'):
        pool = sorted(
            (o for o in opportunities
             if o.channel == channel and o.eligible and o.weight > 0
             and not o.pending_expansion_id),
            key=lambda o: (o.seed_id, o.operator),
        )
        for _ in range(budgets[channel]):
            if not pool:
                break
            idx = rng.choices(range(len(pool)),
                              weights=[o.weight for o in pool], k=1)[0]
            selected.append(pool.pop(idx))
    return selected
```

`eligible` 由当前种子条件计算，不必持久化。实际实现可用整数百分位（0–100）存储权重，避免浮点误差导致理论零权重仍被采样。

## 7. 配置与验收

仅两个权重超参数：失败扣分 0.5，单条正面能力恢复量 0.05。另有每轮预算和随机种子等运行配置。

验收应覆盖：新组合初始化；连续两次纯负反馈降至零；混合候选取最小扣分；采纳恢复；能力不足不扣分；待审核排除；新增能力使零权重恢复；重复能力事件不重复恢复；两通道分别抽样且预算互不占用；无放回采样；固定随机种子和预算复现；重启后权重与未结案状态保留。

## 8. 已知局限与暂缓事项

最小扣分可能使持续产生不可行候选的组合长期不降权，暂依靠能力知识反馈减少重复尝试。全局恢复可能激活与新能力无关的组合，接受这一冗余以保持开放探索并避免额外 LLM 压力。空返回不扣分也可能造成重复空探索，应记录频率供后续诊断。

0.5 与 0.05 是初始启发式参数，尚未通过实际实验验证。第一版不引入收益预测、人工工单成本、能力相关性评分、多样性指标或复杂饱和判断。后续根据真实探索日志再决定是否修改。
