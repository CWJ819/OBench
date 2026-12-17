# 能力工单

当前清单共 7 张工单，沿用原编号。

结果填写能、不能或未确认。失败时填写描述，有额外观察时填写最后一行。

## H01

在当前系统语言下，能否通过设置搜索打开对应页面并实际开启自动旋转？

- 包名 com.android.settings
- 相关候选 C01
- 验收 先确认自动旋转已关闭，再用当前系统语言搜索并开启该开关；退出后重新进入设置页，确认开关仍为开启，不以当前屏幕朝向作为通过依据。

### 人工反馈

结果：能
描述：
额外观察：

## H03

Collabora Office 调起的选择器是否允许选择 workspace 中的 note.txt 并将选定文件交回应用？

- 包名 com.google.android.documentsui
- 相关候选 C05
- 验收 从 Collabora Office 发起打开文件操作，进入 workspace 并确认选择 note.txt，验证选择结果已返回给应用，而不只是文件名可见。

### 人工反馈

结果：能
描述：
额外观察：还能编辑该txt文件, 可以用纯文本模式编辑, 或者使用odf模式编辑. 

## H04

Collabora Office 能否把选择器交回的 note.txt 载入为纯文本文档？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C05
- 验收 选择 workspace 中的 note.txt 后，确认 Collabora Office 成功打开文档，并核对载入的文本与原文件一致。

### 人工反馈

结果：能
描述：
额外观察：

## H05

从 note.txt 导入的内容经应用自身导出后，PDF 中是否保留完整的可提取文本？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C05
- 验收 用应用自身的 PDF 导出功能生成文件，提取其中的文本并与 note.txt 对照，确认没有遗漏或乱码，且输出不是仅含文字图像的 PDF。

### 人工反馈

结果：能
描述：
额外观察：除了能输出为pdf, 还能输出为html, markdown, odf, .doc, .docx等格式

## H06

能否从系统文件浏览器把指定 PNG 实际交给 Simple Gallery，而不是只能看到它列在打开方式中？

- 包名 com.google.android.documentsui
- 相关候选 C06
- 验收 从系统文件浏览器对原图选用 Simple Gallery 打开，确认图库实际读取并显示同一张图。

### 人工反馈

结果：能
描述：
额外观察：用SimpleGallergy打开后还能进行编辑和分享.

## H07

从文件浏览器打开原图后，能否将其像素宽高分别缩为原来的一半，而不是裁剪或只改变压缩质量？

- 包名 com.simplemobiletools.gallery.pro
- 相关候选 C06
- 验收 记录原图的像素宽高，在图库中执行整图缩放，再读取生成图片的实际像素宽高并对照图像内容，确认两个维度各减半且完整画面仍在，仅允许半像素取整。

### 人工反馈

结果：能
描述：
额外观察：此处还能选择保存的目标目录, 以及保存为的文件名和扩展名

## H08

图库能否直接把缩放结果写回 workspace，而不是只能保存到图库的默认目录？

- 包名 com.simplemobiletools.gallery.pro
- 相关候选 C06
- 验收 从图库完成保存后，在 workspace 中确认新增或更新了 PNG、JPG、JPEG 或 WebP 文件，并重新打开该文件核对它确实是缩放结果。

### 人工反馈

结果：能
描述：
额外观察：
