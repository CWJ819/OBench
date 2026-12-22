# 能力工单

当前清单共 8 张工单，沿用原编号。

结果填写能、不能或未确认。失败时填写描述，有额外观察时填写最后一行。

## H07

直接从图库打开 202211111111.png 后，能否读出原图的像素宽度和高度？

- 包名 com.simplemobiletools.gallery.pro
- 相关候选 C05
- 验收 在图库中实际读取宽高，并与参考原图的像素尺寸核对。

### 人工反馈

结果：能
描述：
额外观察：

## H08

不经系统文件管理器交接，能否将 202211111111.png 的像素宽高分别缩至原值的一半，出现半像素时取整？

- 包名 com.simplemobiletools.gallery.pro
- 相关候选 C05
- 验收 从图库内打开原图并进入编辑器，输入计算出的目标宽高并完成缩放；核对实际像素尺寸和完整画面，不能只看到调整分辨率的入口。

### 人工反馈

结果：不能
描述：
额外观察：

## H09

从图库内缩放 202211111111.png 后，能否在 workspace 中保留一份独立的 PNG 成品，同时保留原图？

- 包名 com.simplemobiletools.gallery.pro
- 相关候选 C05
- 验收 实际另存，确认成品是可重新打开的 PNG 而非仅使用 .png 扩展名，且原件仍在原位、内容未变。

### 人工反馈

结果：能
描述：
额外观察：

## H10

能否从文件浏览界面把 workspace/note.txt 原件交给 Collabora Office，而不是由 Collabora 发起打开选择器？

- 包名 com.google.android.documentsui
- 相关候选 C06, C07
- 验收 在 DocumentsUI 中定位并选中 note.txt，实际通过「打开方式」交付；确认 Collabora 收到可读取的文件 URI，而不是正文文本或仅显示应用选项。

### 人工反馈

结果：能
描述：
额外观察：

## H11

Collabora 能否从 DocumentsUI 发起的「打开方式」读取 workspace/note.txt 并按纯文本打开？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C06, C07
- 验收 经该入口打开实际文件，确认读取到了完整正文，并与 fixture/note.txt 核对；不以应用内打开选择器的成功代替。

### 人工反馈

结果：能
描述：
额外观察：

## H12

导出 workspace/note.txt 时，能否将成品文件名指定为 note.pdf？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C06, C07, C08
- 验收 在导出流程中指定名称并实际保存，确认生成的文件名为 note.pdf。

### 人工反馈

结果：能
描述：
额外观察：

## H13

若 workspace/final 已存在，能否直接将 note.pdf 保存到其中，不经 Downloads 中转？

- 包名 com.google.android.documentsui
- 相关候选 C07
- 验收 在 PDF 导出的系统保存选择器中进入已有的 workspace/final 并确认保存，随后核对 PDF 的实际路径。

### 人工反馈

结果：能
描述：
额外观察：

## H14

若 workspace/final 不存在，能否在本次 PDF 导出的保存选择器中直接创建并选中该目录？

- 包名 com.google.android.documentsui
- 相关候选 C07
- 验收 从 final 不存在的状态发起 PDF 导出，在系统保存选择器中实际创建并进入 final，再确认生成的 note.pdf 位于该目录；不以 HTML 导出或打印流程的结果代替。

### 人工反馈

结果：能
描述：
额外观察：
