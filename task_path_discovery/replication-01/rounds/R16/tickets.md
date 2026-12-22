# 能力工单

当前清单共 11 张工单，沿用原编号。

结果填写能、不能或未确认。失败时填写描述，有额外观察时填写最后一行。

## H01

Collabora 能否打开设备上实际提供的提醒文档，并编辑其中的文字排版？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C01
- 验收 用原件实测，确认整句提醒正确载入且可选中文字调整字号，不能只停留在文件列表或只读预览。

### 人工反馈

结果：不能
描述：Collabora不能调整字号
额外观察：collabora可以调整文字的颜色, 高光颜色, 添加下划线, 改为斜体, 加粗体.

## H02

当前设备能否只更换主屏幕壁纸，不影响锁屏？

- 包名 com.simplemobiletools.gallery.pro
- 相关候选 C01
- 验收 先记录锁屏壁纸，在系统预览中选择仅应用到主屏幕；应用后分别查看主屏幕和锁屏，确认前者已更换、后者未变。

### 人工反馈

结果：能
描述：
额外观察：

## H03

Chrome 离线工具调起的选择器能否把工作目录中的 demo.mp4 交给该网页？

- 包名 com.google.android.documentsui
- 相关候选 C04
- 验收 从工具的文件选择入口进入工作目录，选择 demo.mp4，确认返回页面后脚本实际读到该文件的字节，而不只是显示文件名。

### 人工反馈

结果：不能
描述：无法使用任何chrome离线工具
额外观察：

## H04

离线工具能否处理完整的 demo.mp4，并且只改写正确视频轨的显示矩阵？

- 包名 com.android.chrome
- 相关候选 C04
- 验收 在断网状态下处理原件，解析处理前后的容器，核对只有目标视频轨的显示矩阵改变、边界平移正确、未引入额外缩放，且音视频采样和时间戳均与原件一致。

### 人工反馈

结果：不能
描述：无法使用任何chrome离线工具
额外观察：

## H05

Chrome 能否把完整的输出下载为 demo-upright.mp4？

- 包名 com.android.chrome
- 相关候选 C04
- 验收 断网下载实际大小的输出，在系统下载目录找到 demo-upright.mp4，核对文件名和字节数，并确认落盘文件与待下载的输出一致。

### 人工反馈

结果：不能
描述：无法使用任何chrome离线工具
额外观察：

## H06

DocumentsUI 能否把 demo-upright.mp4 从下载目录移入工作目录？

- 包名 com.google.android.documentsui
- 相关候选 C04
- 验收 对下载的成品实际执行移动，确认工作目录中有同名完整文件、下载目录不再有该成品，且工作目录中的 demo.mp4 原件未改动。

### 人工反馈

结果：能
描述：
额外观察：

## H07

VLC 能否仅凭输出文件的显示矩阵正确播放画面，并保持原有讲解同步？

- 包名 org.videolan.vlc
- 相关候选 C04
- 验收 固定设备方向、关闭手动旋转，从工作目录打开成品并完整播放；与原件对照，确认全程净顺时针旋转 90°、无裁切或拉伸、时长和片段完整，且讲解与动作同步。

### 人工反馈

结果：未确认
描述：
额外观察：

## H08

本任务初态下，选择器能否直接交回 raw 中的 page_content.txt 原件？

- 包名 com.google.android.documentsui
- 相关候选 C05
- 验收 不创建工作副本，从 Collabora 的「打开」进入 workspace/raw，选择 page_content.txt，确认交给 Collabora 的是 raw 中的原件，而不是根目录副本。

### 人工反馈

结果：能
描述：
额外观察：

## H09

如果 final 不存在，能否在同一次导出的保存选择器中创建并选用它？

- 包名 com.google.android.documentsui
- 相关候选 C05, C06
- 验收 在没有 final 的测试工作目录中发起 HTML 导出，在保存选择器内创建 final 并保存，确认新目录及其中的 page_content.html 均实际存在。

### 人工反馈

结果：能
描述：
额外观察：

## H10

Markor 能否读取原件，并把 .txt 文件本身交给 Collabora Office？

- 包名 net.gsantner.markor
- 相关候选 C06
- 验收 在 Markor 中打开 workspace/page_content.txt 并核对内容，不作编辑；实际执行一次文件交接，确认 Collabora 可被选中且收到可读取的文件 URI，而不是一段分享文本。

### 人工反馈

结果：不能
描述：markor中不能选用其他工具打开当前文件
额外观察：markor可以将txt文件分享为pdf, html, html as plain text, 图片, 截屏等格式.

## H11

Collabora 能否按纯文本打开由 Markor 交来的文件 URI？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C06
- 验收 用 Markor 实际交接 workspace/page_content.txt，确认 Collabora 成功读取 URI，显示完整原文，并能将其作为当前文档使用；不能用 Collabora 自己调起选择器的结果代替。

### 人工反馈

结果：不能
描述：markor无法选用其他工具打开当前文件.
额外观察：
