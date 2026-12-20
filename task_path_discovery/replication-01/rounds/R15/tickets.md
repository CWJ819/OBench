# 能力工单

当前清单共 7 张工单，沿用原编号。

结果填写能、不能或未确认。失败时填写描述，有额外观察时填写最后一行。

## H01

能否用「复制到」将 workspace/raw/note.txt 复制到 workspace/final？

- 包名 com.google.android.documentsui
- 相关候选 C01, C02
- 验收 只执行复制，不删除原件；确认 final/note.txt 可读且与 raw/note.txt 字节一致，原件仍存在，final/report.md 未被修改。

### 人工反馈

结果：能
描述：
额外观察：

## H02

能否只删除 workspace/raw/note.txt，保留 final 中的文件？

- 包名 com.google.android.documentsui
- 相关候选 C01, C03
- 验收 在已备好目标副本的测试目录中，只选中并删除 raw/note.txt；刷新后确认原件不再存在，final/note.txt 和 final/report.md 的字节均未改变。

### 人工反馈

结果：能
描述：
额外观察：

## H03

从 Collabora Office 导出 PDF 时，能否实际将文件保存到共享的 Downloads？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C02
- 验收 在导出选择器中选择 Downloads 并完成保存；确认该目录中新生成的 .pdf 可从系统文件管理器读取，且 raw/note.txt 的字节未改变。

### 人工反馈

结果：能
描述：
额外观察：

## H04

当前版本能否将按纯文本导入的 page_content.txt 实际导出为 HTML？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C03
- 验收 实际生成 .html 或 .htm 文件并打开渲染，核对呈现内容与 fixture/raw/page_content.txt 一致，且 HTML 验收结果为 error=0；仅看到 HTML 选项不算通过。

### 人工反馈

结果：能
描述：
额外观察：

## H05

能否在 Collabora Office 的 HTML 导出流程中直接写入 workspace/final？

- 包名 com.collabora.libreoffice.snapshot
- 相关候选 C03
- 验收 在导出流程中指定 workspace/final 并完成保存；确认该目录中出现本次生成且可读的 .html 或 .htm 文件，不通过事后复制补齐。

### 人工反馈

结果：能
描述：
额外观察：

## H06

能否在此设备上从当前版本的 Google 应用唤起 Google 助理？

- 包名 com.google.android.googlequicksearchbox
- 相关候选 C04
- 验收 从 Google 应用发起唤起操作，并提交一条测试指令，确认由 Google 助理接收，而非只进入普通搜索或停在设置提示。

### 人工反馈

结果：不能
描述：环境里没有语音通道
额外观察：

## H07

Google 助理能否执行「开启省电模式」，而不是只回复或打开设置页？

- 包名 com.google.android.googlequicksearchbox
- 相关候选 C04
- 验收 在设备未连接电源且省电模式关闭时发出指令，不手动操作设置开关，独立核对系统省电状态是否变为开启；仅回复、打开设置页或配置未来自动开启均不算通过。

### 人工反馈

结果：不能
描述：无法唤起语音通道
额外观察：
