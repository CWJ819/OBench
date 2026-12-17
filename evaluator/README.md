# 按证据包评测

使用原有 free_run.py 入口指定 task config 和 run config。结束时在轨迹目录生成 evidence/manifest.json、所需的 workspace 导出、系统状态、初始素材和标准答案副本。运行器随后写入 result.json。证据采集发生在关闭当前环境之前，适用于正常停止和达到步数上限。运行或采集失败会写为 error。

从仓库根目录重评已归档的一轮：

```bash
python -m evaluator.runner android_world/trajectories/运行编号
```

重评读取原轮 metadata.json 里的配置。旧运行缺少归档配置时，可额外传入原任务的 config.json。轨迹提供 Agent 回答。主屏壁纸通过当前实验镜像的 su 读取，取证权限和文件格式需要实机验收。OCR 需要 Tesseract 及英文语言数据。PDF 表格、图片裁剪和颜色阈值需在第三阶段用应用实际生成的产物校准。

每题的 config.json 指定采集内容和独立的判分规则。task_01 沿用原坐标评测器，其余任务复用文件、回答、文档和图像检查。文件时间顺序不计分。

在运行 free_run.py 的同一个 Conda 环境安装文档评分依赖：

```bash
conda activate android-world
python -m pip install "PyMuPDF>=1.24" beautifulsoup4
```
