# OSWorld 在 WSL2 中部署与 GUI Agent 通用适配：聊天全过程整理

> 记录范围：本次对话从提出 WSL2 部署 OSWorld 的需求，到成功启动虚拟桌面、完成截图与右键交互，再到讨论通用 GUI Agent 接口的全过程。
>
> 整理方式：按对话发生顺序保留用户问题、终端命令与输出、助手给出的操作建议及架构设计。较长的重复解释经过排版整合；这是一份**完整过程整理稿**，并非逐字导出的聊天原始记录。

## 1. 初始需求：在 WSL2 中搭建可接入 Agent 的 OSWorld

**用户：** 我想在我的wsl里面搭建一个osworld的环境, 要能够接入智能体, 怎么搭建最合适

**助手：** 推荐 WSL2 + Docker + QEMU/KVM + OSWorld + 自定义 Agent。OSWorld 在 WSL2 中运行 Python 框架，Docker 内启动 QEMU/KVM Ubuntu Desktop 虚拟机，Agent 通过环境接口接收任务、获取截图、执行鼠标键盘动作、获取反馈并评估任务。

```text
Windows
└── WSL2 (Ubuntu)
    ├── OSWorld (Python)
    │   ├── Benchmark: 任务、初始配置、评估器
    │   ├── DesktopEnv: reset / step / observation
    │   └── Agent: 截图 → 模型 → GUI 操作 → 反馈
    └── Docker
        └── QEMU / KVM
            └── Ubuntu Desktop VM
```

官方 README 提供 VMware/VirtualBox、Docker、Modal、Daytona、AWS 等 Provider。对于 WSL2 优先尝试 Docker，但首先确认 KVM 可用。

第一轮检查命令：

```powershell
wsl --version
wsl -l -v
```

```bash
uname -a
cat /etc/os-release
egrep -c '(vmx|svm)' /proc/cpuinfo
ls -l /dev/kvm
docker --version
docker info
```

如果缺少 `/dev/kvm`，可以检查 Windows 用户目录 `.wslconfig` 的 `nestedVirtualization=true` 配置，并用 `wsl --shutdown` 重启 WSL；若依然不支持，备选 Windows VMware。

## 2. 用户提供 WSL2 与 Docker 检查结果

**用户：** 先做第一步吧

PowerShell：

```text
PS C:\windows\system32> wsl --version
WSL 版本： 2.4.10.0
内核版本： 5.15.167.4-1
WSLg 版本： 1.0.65
MSRDC 版本： 1.2.5716
Direct3D 版本： 1.611.1-81528511
DXCore 版本： 10.0.26100.1-240331-1435.ge-release
Windows 版本： 10.0.26200.9711

PS C:\windows\system32> wsl -l -v
  NAME            STATE           VERSION
* Ubuntu-22.04    Running         2
```

WSL Ubuntu：

```text
Linux Zephyr 5.15.167.4-microsoft-standard-WSL2 #1 SMP Tue Nov 5 00:21:55 UTC 2024 x86_64 x86_64 x86_64 GNU/Linux
PRETTY_NAME="Ubuntu 22.04.5 LTS"
VERSION_ID="22.04"
VERSION_CODENAME=jammy

egrep -c '(vmx|svm)' /proc/cpuinfo
44

ls -l /dev/kvm
crw-rw---- 1 root kvm 10, 232 Oct 31 08:09 /dev/kvm

docker --version
Docker version 29.0.1, build eedd969
```

`docker info` 的关键输出：

```text
Server Version: 29.0.1
Storage Driver: overlayfs
Cgroup Driver: cgroupfs
Cgroup Version: 1
Kernel Version: 5.15.167.4-microsoft-standard-WSL2
Operating System: Ubuntu 22.04.5 LTS
Architecture: x86_64
CPUs: 22
Total Memory: 15.37GiB
Docker Root Dir: /var/lib/docker
HTTP Proxy: http://127.0.0.1:7890
HTTPS Proxy: http://127.0.0.1:7890
```

**助手：** WSL2、Docker、CPU 虚拟化标志和 `/dev/kvm` 均符合预期。内存约 15.37 GiB，建议先单环境运行、Agent 使用远程模型 API。仍需验证 Docker 容器是否能访问 KVM 以及 QEMU 是否能启动。

下一步：

```bash
docker run --rm \
    --device /dev/kvm:/dev/kvm \
    ubuntu:22.04 \
    bash -c 'ls -l /dev/kvm && test -r /dev/kvm && test -w /dev/kvm && echo "KVM device accessible"'

sudo apt update
sudo apt install -y cpu-checker
sudo kvm-ok
```

## 3. Docker 内 KVM 验证成功

**用户：** 执行结果：

```text
crw-rw---- 1 root 109 10, 232 Nov  4 06:02 /dev/kvm
KVM device accessible
```

安装 `cpu-checker` 时 `apt update` 报错：

```text
Err:6 http://packages.ros.org/ros/ubuntu jammy Release
  404 Not Found
E: The repository 'http://packages.ros.org/ros/ubuntu jammy Release' does not have a Release file.
```

但 `cpu-checker` 和 `msr-tools` 成功安装：

```text
INFO: /dev/kvm exists
KVM acceleration can be used
```

**助手：** Docker 容器访问 KVM 成功，`kvm-ok` 通过。ROS 软件源 404 与 OSWorld 无直接关系，暂不阻碍安装。建议创建 Conda 环境、克隆 OSWorld 并安装依赖：

```bash
conda create -n osworld python=3.10 -y
conda activate osworld
mkdir -p ~/projects
cd ~/projects
git clone https://github.com/xlang-ai/OSWorld.git
cd OSWorld
python -m pip install -r requirements.txt
python -c "from desktop_env.desktop_env import DesktopEnv; print('OSWorld import OK')"
```

建议将仓库放在 WSL Linux 文件系统（如 `~/gui-env/OSWorld`），而不是 `/mnt/c/`。

## 4. OSWorld Python 环境安装成功

**用户：**

```text
(osworld) zephyr@Zephyr:~/gui-env/OSWorld$
python -c "from desktop_env.desktop_env import DesktopEnv; print('OSWorld import OK')"
/home/zephyr/miniconda3/envs/osworld/lib/python3.10/site-packages/google/api_core/_python_version_support.py:223: FutureWarning: You are using a non-supported Python version (3.10.22).
warning: The `fitz` API is deprecated and will be removed in future. Use `import pymupdf` instead.
OSWorld import OK
```

**助手：** 核心模块导入成功。Google API Python 3.10 支持警告和 `fitz` 弃用警告不阻碍当前部署。下一步运行官方快速测试：

```bash
python quickstart.py \
    --provider_name docker \
    --headless true
```

## 5. 首次下载 11GB 镜像

**用户：** 要下载11个G的, 这个是啥

**助手：** 这是 OSWorld 提供的 Ubuntu Desktop 虚拟机磁盘镜像，通常使用 qcow2。不是 AI 模型，也不只是 Benchmark 任务数据。镜像包含 Ubuntu 桌面、浏览器、LibreOffice 等应用、环境控制服务及预配置。完整官方评估通常需要该镜像或兼容的预配置环境。下载约 11GB，实际运行与解压可能占更多磁盘空间；建议预留约 25–30GB 或更多空间。可以自行搭建精简桌面，但会增加兼容与配置成本，因此建议继续下载。

## 6. OSWorld 虚拟机启动与右键测试成功

**用户：**

```text
python quickstart.py \
    --provider_name docker \
    --headless true

Progress: 27% | 3.07G/11.4G [14:53<29:42, 5.04MiB/s]
Progress: 40% | 4.63G/11.4G [22:20<22:52, 5.32MiB/s]
Download error: ('Connection broken: IncompleteRead(4969156230 bytes read, 7304740233 more expected)', IncompleteRead(4969156230 bytes read, 7304740233 more expected))
Retrying...
Progress: 40% | 4.63G/11.4G [22:39<33:19, 3.65MiB/s]
Progress: 11.4GiB [33:47, 3.60MiB/s]
Starting OSWorld environment...
Environment reset complete!
Executing action: pyautogui.rightClick()
Action executed successfully!
Environment closed.
```

**用户：** 然后呢

**助手：** 虚拟机启动、任务 reset、右键动作和正常关闭均已成功。下一步验证截图与连续交互。请查看 `quickstart.py`：

```bash
sed -n '1,220p' quickstart.py
```

## 7. 用户展示官方 quickstart.py

**用户：**

```python
from desktop_env.desktop_env import DesktopEnv
import argparse

example = {
    "id": "94d95f96-9699-4208-98ba-3c3119edf9c2",
    "instruction": "I want to install Spotify on my current system. Could you please help me?",
    "config": [
        {
            "type": "execute",
            "parameters": {
                "command": [
                    "python",
                    "-c",
                    "import pyautogui; import time; pyautogui.click(960, 540); time.sleep(0.5);"
                ]
            }
        }
    ],
    "evaluator": {
        "func": "check_include_exclude",
        "result": {
            "type": "vm_command_line",
            "command": "which spotify"
        },
        "expected": {
            "type": "rule",
            "rules": {
                "include": ["spotify"],
                "exclude": ["not found"]
            }
        }
    }
}

parser = argparse.ArgumentParser()
parser.add_argument("--provider_name", type=str, default="vmware")
parser.add_argument("--path_to_vm", type=str, default=None)
parser.add_argument("--os_type", type=str, default="Ubuntu")
parser.add_argument("--action_space", type=str, default="pyautogui")
parser.add_argument("--headless", type=bool, default=False)
args = parser.parse_args()

env = DesktopEnv(
    provider_name=args.provider_name,
    path_to_vm=args.path_to_vm,
    os_type=args.os_type,
    action_space=args.action_space,
    headless=args.headless
)

print("Starting OSWorld environment...")
obs = env.reset(task_config=example)
print("Environment reset complete!")

print("Executing action: pyautogui.rightClick()")
obs, reward, done, info = env.step("pyautogui.rightClick()")
print("Action executed successfully!")

env.close()
print("Environment closed.")
```

**助手：** 基于该代码编写 `test_agent_env.py`，保存 `before.png`、执行右键、保存 `after.png`。初版测试脚本如下（注意：这一版后来发现存在错误）：

```python
from desktop_env.desktop_env import DesktopEnv
from pathlib import Path
import time

# example 直接沿用上方 quickstart.py 的任务字典
output_dir = Path("test_output")
output_dir.mkdir(exist_ok=True)

env = DesktopEnv(
    provider_name="docker",
    os_type="Ubuntu",
    action_space="pyautogui",
    headless=True
)

try:
    print("Starting OSWorld environment...")
    obs = env.reset(task_config=example)
    print("Environment ready!")
    print("Observation keys:", list(obs.keys()))
    (output_dir / "before.png").write_bytes(obs["screenshot"])
    print("Saved before.png")

    print("Executing mouse right-click...")
    obs, reward, done, info = env.step("pyautogui.rightClick()")
    time.sleep(2)

    # 错误：当前 DesktopEnv 没有此方法
    obs = env.get_observation()
    (output_dir / "after.png").write_bytes(obs["screenshot"])
    print("Saved after.png")
    print("Reward:", reward)
    print("Done:", done)
finally:
    env.close()
    print("Environment closed.")
```

运行命令：

```bash
python test_agent_env.py
explorer.exe "$(wslpath -w "$(pwd)/test_output")"
```

## 8. 截图测试报错与修复

**用户：**

```text
$ python test_agent_env.py
Starting OSWorld environment...
Environment ready!
Observation keys: ['screenshot', 'accessibility_tree', 'terminal', 'instruction']
Saved before.png
Executing mouse right-click...
Environment closed.
Traceback (most recent call last):
  File "/home/zephyr/gui-env/OSWorld/test_agent_env.py", line 69, in <module>
    obs = env.get_observation()
AttributeError: 'DesktopEnv' object has no attribute 'get_observation'
```

**助手：** 指出此前建议错误：当前 `DesktopEnv` 没有 `get_observation()`；实际上 `env.step()` 已经返回动作后的 `obs`。将错误部分替换为：

```python
print("Executing mouse right-click...")
obs, reward, done, info = env.step("pyautogui.rightClick()")
(output_dir / "after.png").write_bytes(obs["screenshot"])
print("Saved after.png")
```

重新执行：

```bash
python test_agent_env.py
```

## 9. 用户确认桌面与右键菜单正常

**用户：** 成功了, 可以看到桌面, 鼠标进行一个右键, 出现了菜单

**助手：** 说明 OSWorld 的虚拟桌面、截图、动作执行、动作后观察链路均已跑通。

```text
Task instruction
      ↓
GUI Agent (VLM/LLM + planner)
      ↓
GUI Action
      ↓
OSWorld DesktopEnv
      ↓
Screenshot / feedback
      └────────→ GUI Agent
```

建议后续分两步：先接入简单 VLM Agent 的截图—动作循环，再接入 OSWorld Benchmark 的任务重置、评估和结果记录。助手询问计划接入 OpenAI 兼容 API、现有 GUI Agent（如 UI-TARS、Agent S2）还是自行实现 Agent。

## 10. 用户提出通配大部分 GUI Agent 的需求

**用户：** 我需要哪些接口才能通配市面上大部分的GUI- Agent呢

**助手：** 应建立通用 GUI Agent 适配层（Agent Adapter Layer），而不是把所有 Agent 强行改成同一种执行循环。总体结构：

```text
OSWorld Benchmark
      │
      ▼
Environment Adapter
      │ 统一 Task / Observation / Action
      ▼
Agent Runner
      ├── 状态管理
      ├── 轨迹记录
      ├── 超时与错误处理
      └── 评估调用
      │
      ▼
Agent Adapter
      ├── UI-TARS Adapter
      ├── Agent S2 Adapter
      ├── Computer-use Adapter
      └── 自定义 Agent Adapter
```

### 10.1 八类接口

| 接口 | 功能 | 优先级 |
|---|---|---|
| Task Interface | 任务目标与约束 | 必须 |
| Observation Interface | 截图、尺寸、可访问性树等 | 必须 |
| Action Interface | 鼠标、键盘、等待、完成信号 | 必须 |
| Lifecycle Interface | Agent 初始化、重置、关闭 | 必须 |
| Execution Interface | 逐步执行与自主执行 | 必须 |
| Evaluation Interface | 任务结果评估，环境侧独立 | 必须 |
| Tool Interface | Shell、浏览器、文件等可选能力 | 可选 |
| Trace Interface | 记录观察、动作、推理与策略变化 | 建议 |

### 10.2 Task Interface

```python
from dataclasses import dataclass

@dataclass
class Task:
    task_id: str
    instruction: str
    constraints: dict
    metadata: dict
```

OSWorld 的 `config` 和 `evaluator` 属于环境/评测侧，不应无条件暴露给 Agent。

### 10.3 Observation Interface

```python
@dataclass
class Observation:
    screenshot: bytes
    width: int
    height: int
    accessibility_tree: str | None = None
    terminal: str | None = None
```

截图是最基础的通用观测；无障碍树与终端信息可选，且应按实验权限控制。必须处理原始屏幕尺寸、截图缩放与模型坐标之间的映射。

### 10.4 Action Interface

```python
@dataclass
class Action:
    type: str
    params: dict

@dataclass
class ActionBatch:
    actions: list[Action]
```

动作集合：

| 动作 | 参数 |
|---|---|
| `click` | x, y, button |
| `double_click` | x, y |
| `move` | x, y |
| `drag` | start, end, duration |
| `scroll` | x, y, dx, dy |
| `type_text` | text |
| `key_press` | key |
| `hotkey` | keys |
| `wait` | seconds |
| `done` | result |
| `fail` | reason |

例子：

```json
{"type":"click","params":{"x":500,"y":300,"button":"left"}}
```

允许动作批次和原生动作扩展，但不要默认开放任意 Python 代码执行；需要权限边界与执行限制。

### 10.5 Lifecycle Interface

```python
class BaseAgent:
    def reset(self, task: Task):
        ...
    def close(self):
        ...
```

Agent 的 `reset()` 清空内部状态；Environment 的 `reset()` 恢复虚拟机和任务环境，两者不能混淆。

### 10.6 Execution Interface：两种运行模式

**模式 A：Runner 驱动**

```python
agent.reset(task)
while not finished:
    action = agent.act(observation)
    observation = environment.step(action)
```

适用于逐步动作生成的 GUI 模型和 ReAct Agent。

**模式 B：Agent 自驱动**

```python
agent.run(task, environment)
```

适用于自带循环、规划、工具系统的 Agent。对 UI-TARS Desktop 之类系统，可考虑适配其 Operator（截图与执行接口），而不是重写其核心 Agent。

### 10.7 Evaluation Interface

```python
class Environment:
    def reset(self, task):
        ...
    def step(self, action):
        ...
    def evaluate(self):
        ...
    def close(self):
        ...
```

必须区分 `done`（Agent 宣布结束）与 `success`（Benchmark 评估成功）。评估器不应向 Agent 泄露答案。

### 10.8 Tool Interface 与 Trace Interface

```python
class Tool:
    name: str
    def execute(self, arguments):
        ...

@dataclass
class TraceEvent:
    timestamp: float
    event_type: str
    payload: dict
```

推荐 Trace 事件：`observation`、`model_call`、`action`、`tool_call`、`strategy_selected`、`strategy_switched`、`error`、`finish`。策略事件对不支持的第三方 Agent 应保持可选。

### 10.9 最终建议架构

```text
OSWorld
  │
  ▼
OSWorldEnvironmentAdapter
  │
  ▼
AgentRunner
  ├── Episode 管理
  ├── 动作执行
  ├── 超时/中断
  ├── 轨迹记录
  └── 评估调用
  │
  ▼
AgentAdapter
  ├── StepAgentAdapter
  │    ├── UI-TARS Model
  │    └── 自定义 VLM Agent
  ├── AutonomousAgentAdapter
  │    ├── UI-TARS Desktop
  │    └── 自带执行循环的 Agent
  └── ToolCallingAgentAdapter
       ├── Computer-use API Agent
       └── 工具增强型 Agent
```

建议将系统定位为独立于 OSWorld 的 **GUI Agent Evaluation Harness**。OSWorld 是第一个环境后端，未来可接入其他 Benchmark。先实现数据结构、OSWorld Adapter、两种执行模式和简单 VLM Agent，再接入第二类不同架构的 Agent 来验证通用性。

## 11. 截至本次对话的实际进度

| 项目 | 状态 |
|---|---|
| WSL2 Ubuntu 22.04 | 已验证 |
| CPU 虚拟化与 `/dev/kvm` | 已验证 |
| Docker 容器访问 KVM | 已验证 |
| `kvm-ok` | 已通过 |
| OSWorld Python 依赖 | 已安装 |
| 官方约 11.4GiB 镜像 | 已下载 |
| Docker Provider 启动 Ubuntu Desktop | 已成功 |
| `DesktopEnv.reset()` | 已成功 |
| `DesktopEnv.step()` 执行右键 | 已成功 |
| 截图前后对比、右键菜单可见 | 用户确认成功 |
| 通用 Agent Adapter 设计 | 已讨论，尚未实现 |
| VLM/LLM Agent 接入 | 尚未进行 |
| OSWorld Benchmark 自动评估 | 尚未进行 |

## 12. 关键踩坑记录

1. **WSL2 中的 KVM 不可仅靠 CPU 标志判断**：实际检查了 `/dev/kvm`、容器设备访问和 `kvm-ok`。
2. **ROS 软件源 404**：`apt update` 出错，但 `cpu-checker` 安装成功，未阻碍部署。
3. **镜像下载中断**：11.4GiB 下载途中发生 `IncompleteRead`，程序自动重试并最终成功。
4. **Python 3.10 / fitz 警告**：属于依赖兼容提醒，不是本次运行失败原因。
5. **错误使用 `env.get_observation()`**：当前版本不存在此方法，应直接读取 `env.step()` 返回的 `obs`。
6. **`step()` 返回值**：`obs, reward, done, info = env.step(action)`；`obs['screenshot']` 即操作后的截图。
7. **研究评估隔离**：Agent 不应读取 Benchmark 评估答案；工具权限应统一，避免比较不公平。

## 13. 参考入口

- OSWorld 官方仓库：https://github.com/xlang-ai/OSWorld
- 官方 README 中相关部分：Installation、Docker、Quick Start、Experiments、Evaluation。

---

**文档说明：** 这份 Markdown 保存了当前聊天的技术决策、执行命令、关键终端输出、错误修复、接口方案和进度，方便后续继续实施。它不包含系统隐藏指令，也不是平台逐字聊天导出。
