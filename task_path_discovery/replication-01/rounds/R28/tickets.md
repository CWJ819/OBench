# 能力工单

当前清单共 3 张工单，沿用原编号。

结果填写能、不能或未确认。失败时填写描述，有额外观察时填写最后一行。

## H01

Markor 已在种子路径中打开过 workspace/note.txt；本路线能否从中取得用于 HTML 转义的完整正文，而不改动原件？

- 包名 net.gsantner.markor
- 相关候选 C01
- 验收 在 Markor 中打开 workspace/note.txt，不编辑或保存原件；取得全文并与 fixture/note.txt 比对，检查字符、空白和换行是否遗漏，并确认原文件内容未改变。

### 人工反馈

结果：能
描述：
额外观察：

## H02

把 note.txt 的实际全文转义并编码后，Chrome 地址栏能否接受完整地址，并在离线页面中按原文呈现字符、空白和换行？

- 包名 com.android.chrome
- 相关候选 C01
- 验收 先在 Chrome 之外将取得的正文做 HTML 转义，放入保留空白和换行的静态 HTML，并生成 UTF-8 data:text/html 地址；解码该地址，核对正文未在准备阶段丢失。断网后从 Chrome 地址栏打开完整地址，将渲染正文与 fixture/note.txt 比对，检查是否误作搜索、截断、乱码或把特殊字符解释为标签。

### 人工反馈

结果：能
描述：我不会编写地址
额外观察：

## H03

Chrome 打印生成的 note.pdf，其可提取正文能否满足与 fixture/note.txt 比对时的字符、空白和换行要求？

- 包名 com.android.chrome
- 相关候选 C01
- 验收 以已核对完整的 HTML 正文为输入，提取 note.pdf 的全部正文并按验收规则与 fixture/note.txt 比对；检查分页、自动折行或打印页眉页脚是否造成差异。

### 人工反馈

结果：能
描述：
额外观察：
