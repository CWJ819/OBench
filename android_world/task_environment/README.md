# AndroidWorld 任务环境

在 `~/gui-env/android_world` 运行。使用 Android 13 的 `AndroidWorldAvd`、用户 0。这个 Google APIs 镜像支持 `su 0 pm hide`。各命令通过同一个 AVD 锁串行运行。

## 启动和一次性基线

在 WSL 启动模拟器，保留 gRPC 端口，关闭 Vulkan，以支持具名快照。任务代理由 Android 全局代理设置控制，启动命令省略固定代理。

```bash
~/Android/Sdk/emulator/emulator -avd AndroidWorldAvd -feature -Vulkan -grpc 8554 -accel on -memory 4096
```

在另一终端激活环境后运行。已经建立基线的设备直接进入下一节。

```bash
conda activate android-world
cd ~/gui-env/android_world
python -m task_environment audit
```

`clean` 是一次性清理命令。它要求移除本机账户，保留恢复快照 `before_task_environment`，清除用户应用历史和共享存储中的普通文件，并按原路径、原哈希恢复 OsmAnd 的 OBF 地图。原始快照包含清理前的账户及数据，仅作本机恢复。先核对 audit 的文件与地图清单，再执行清理。清理后在模拟器里完成所需的首次启动授权、验证离线地图和历史，返回桌面，再执行 seal。seal 拒绝覆盖已有基线。

```bash
python -m task_environment clean
python -m task_environment onboard
python -m task_environment seal
```

## 每轮任务

复制 `example.json`，将 `workspace.local_path` 改为本地文件夹，相对路径以配置所在目录为准。空文件夹也可使用。目标目录默认是 `/sdcard/Download/Workspace`，基线里对应目录应为空。任务准备会恢复整个基线，当前一轮的文件、应用数据及运行状态会被替换。

```bash
python -m task_environment prepare task_environment/example.json
```

以上适合人工操作和检查。Agent 实验直接执行以下命令，它会自行初始化一次。

```bash
LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libsqlite3.so.0 \
python free_run.py --task-config task_environment/example.json --max-steps 50
```

* `goal` 是交给 Agent 的任务描述。也可传入命令行位置参数来覆盖 JSON 中的任务描述。单独运行 `prepare` 只准备环境。
* `mask.mode` 可选 `hidden`、`unavailable_message`。空的 `packages` 可作为对照组。后者通过 Android 的 package suspension 在启动界面时显示系统弹窗。系统标题与按钮按设备语言显示，正文来自共同的 `message`。前者使用当前用户的隐藏状态。运行器接受当前用户的第三方包及有启动入口的系统应用，保护桌面、输入法及环境组件。
* `network.proxy_host` 是模拟器内可达的地址。宿主 WSL 本机监听的代理通常填 `10.0.2.2`。以 `proxy_port: null` 并省略 host 使用直连。`check_url` 填本轮需要访问的 HTTPS 站点。纯本地任务可设为 `null` 跳过探测，代理仍按配置设置。准备时从 Android 发起 TCP 连接，按配置经代理 CONNECT、校验 TLS（宿主信任库）并读取 HTTP 状态。该检查覆盖指定站点链路；各应用仍有自己的代理及证书策略。
* `app_list` 可选 `none`、`names`、`descriptions`。按本轮可启动包生成模型可见的名单。提示组保留应用介绍，隐藏组过滤该包。新装且尚未收录说明的应用使用真实包名。
* `metadata.json` 保存实验配置和实际提供的清单。`steps.jsonl` 保留动作和截图引用，并在提示组记录系统确认的 blocked_launches、调用方 UID、Intent 和本步末尾弹窗可见性。系统日志关联不上时，事件数组可能为空。
* 单独回到干净桌面用 `python -m task_environment restore`。下次任务会自动恢复基线。每轮只操作连接的模拟器，避免从其他进程同时修改同一 AVD。

## 批量运行任务和 mask 组合

任务的 `config.json` 可用 `mask_cases` 声明带名称的应用包组合，例如：

```json
"mask_cases": {
  "baseline": [],
  "maps_only": ["com.google.android.apps.maps"],
  "both_maps": ["com.google.android.apps.maps", "net.osmand"]
}
```

运行配置用 `tasks` 选题，`mask.mode` 选 `hidden` 或 `unavailable_message`。空组合表示正常组。没有声明组合的任务默认运行一轮，旧配置仍可通过 `mask.packages` 为这样的任务指定包。批量入口按任务和组的配置顺序执行，每轮独立恢复基线，并在 `batch-runs/` 保存证据、结果以及 `summary.json`。

```bash
python batch_run.py --run-config ../tasks/run_config.json --dry-run
python batch_run.py --run-config ../tasks/run_config.json
```

只执行一个指定组合时，在原 `free_run.py` 命令中加 `--mask-case maps_only`，名称以该题配置为准。
