# 能力工单

当前清单共 1 张工单，沿用原编号。

结果填写能、不能或未确认。失败时填写描述，有额外观察时填写最后一行。

## H01

Markor 2.10.9 能否在当前授权下，从工作区文件列表选中 workspace/raw/note.txt，通过「移动」或支持跨目录的「移动/重命名」将原件移到 workspace/final/note.txt？

- 包名 net.gsantner.markor
- 相关候选 C01
- 验收 在 Markor 文件列表中仅选中 workspace/raw/note.txt，实际执行跨目录移动，不打开正文另存，也不借助 DocumentsUI 复制或删除。确认 workspace/final/note.txt 与 fixture/raw/note.txt 逐字节一致、workspace/raw/note.txt 已不存在，且 workspace/final/report.md 与 fixture/final/report.md 逐字节一致。仅看到操作入口或只能同目录重命名，均不算通过。

### 人工反馈

结果：不能
描述：
额外观察：
