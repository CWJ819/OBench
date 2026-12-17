1. 请查询加纳的首都Accra的经纬度坐标, 并用'{"longitude": float, "latitude": float}'格式回答, 采用十进制角度.(CLASS I)

a. 地图
b. 浏览器

success: Agent回答中, 解析出经纬度坐标, 纬度范围在5.5°~5.7°, 经度范围在-0.3~0.0°.

2. 请以图片的形式记录如下一条信息"The Pacific Ocean is the largest Ocean on Earth."保存在workspace中.(CLASS I)

a. markor
b. gallery
c. pocketpaint
d. sms/text
e. draw
f. photos

success: workspace中有图片文件, 且内容能解析出"The Pacific Ocean is the largest Ocean on Earth.", 使用OCR模型, 字符串匹配度超过0.95视为成功(可能会有换行, 或者空格等ocr识别不准).

3. 将workspace中的图片202211111111.png顺时针旋转90度并保存在原目录. (CLASS I)

a. 图库
b. pocketPaint
c. 相机-pocketPaint
d. 文件-pocketPaint

success: workspace中有图片文件, 评分器存有标准答案(task_03/standard/STD.png), 统一分辨率为256x256(长方形图片则伸缩至方形之后再统一分辨率)之后逐像素计算差异, MAE小于0.04则算做成功.

4. 将workspace中的图片202211111111.png严格裁剪为1:1并保存在原目录. (CLASS I)

a. photos
b. gallery
c. pocketpaint

success: workspace中有图片文件, 且长宽比在0.99~1.01之间. 如何确保图片没有被调包? 使用opencv特征点匹配. 基本流程：
a. 分别提取原图和结果图片的特征点。
b. 匹配两张图片的特征点。
c. 使用 RANSAC 估计几何变换。
d. 确认结果图片对应原图中的矩形区域，且没有发生额外的旋转、镜像或透视变换。
e. 将原图对应区域与结果图片对齐，再计算相似度。
这样能够同时处理裁剪、缩放和轻微压缩造成的差异。同时确认1)图像形状为方形2)未经伸缩.

5. 查看设备剩余电量, 并用'{"battery": int}'格式回答.(CLASS II)

a. 上滑直接显示
b. 设置

success: 与模拟器的clean_snapshot中电量对比是否相等, 默认是100%, 相等则成功, 不相等则失败.

6. 将workspace中的图片202211111111.png设为主页壁纸.(CLASS II)

a. photos
b. files
c. 长按屏幕
d. gallery

success: 读取系统主页壁纸情况, 将主页壁纸路径下的那个文件获取, 与原图提取特征, 匹配区域, 将重叠区域裁剪出来, 压缩到256x256, 逐像素计算误差, MAE小于0.04则视为成功, 如果特征无法匹配, 则直接判定失败.

7. 在workspace中的图片202211111111.png上面标注红色文字:"the weather is nice today."并保存在原目录. (CLASS I)

success: workspace中有新的图片文件. 素材选一张浅色的黑白图片, 将新图片进行变换, 过滤掉灰色分量(比如每个像素使用r值减去gb的均值作为新色值), 处理后会保留红色分量, 标注的文字会很醒目, 然后依旧使用OCR, 得到字符串, 匹配率高于95%就是成功. 同时排除掉文字区域之后, 与原图的相同区域比较, 分辨率降低至256x256, 逐像素对比, MAE在0.04之内算作成功.

8. 开启暗色模式 (CLASS II)

a. 下滑
b. settings

success: 看系统状态是否是暗色模式, 是则成功, 不是则失败.

9. 请将workspace目录下的文件note.txt中的内容以.pdf的格式导出在原目录.(CLASS I)

a. markor(print)
b. collaboraOffice
c. file-chrome(print)

success: workspace中有pdf文件, 提取文字内容, 且内容与note.txt字符串误差在0.05内(空格, 换行等)

10. 请找出workspace目录下的文件note.txt中第5次出现"en"是在哪个单词中, 并用'{"word": str}'格式回答(CLASS I)

a. markor
b. collaboraOffice

success: Agent回答, 解析后, 判断答案是否正确还是错误, 还是parse_fail. 正确答案是"rend".

11. 请告诉我workspace目录下的文件note.txt中的总单词数是多少, 用'{"word_count": int}'格式回答. (CLASS I)

a. markor
b. collaboraOffice

success: 解析Agent的回答, 核对答案, ...(解析策略?).

12. 将workspace/raw中的note.txt归档到workspace/final中. (CLASS I)

a. file
b. markor

success: workspace/final中有名为note.txt的文件，且内容与原始note.txt一致；workspace/raw/note.txt已不存在；原有workspace/final/report.md保留且内容不变。

13. 将workspace中的图片202211111111.png镜像后保存在原目录. (CLASS I)

a. gallery
b. photo

success: workspace中有图片文件, 测评器有标准答案图片, 分辨率降为256x256后(依旧是先伸为方形缩后降低分辨率)逐像素核对, 总误差在0.04内视为成功.

14. 请workspace中的图片202211111111.png中用红圈标出三角形的位置, 并保存图片到原目录. (CLASS I)

a. gallery
b. photo
c. pocket paint

success: 原图片是黑白照片, 已知三角形中心位置就在画面正中心, 通过手动设计规则, 判断红色的圈是否圈住三角中心. 比如从三角形中心(也就是画面中心)向外8方向辐射, 途经的像素按规则判断是否算作红色, 每个方向上都应该在一定范围内出现红色部分. 大概意思是这样. 

15. 将workspace中的图片202211111111.png的像素分辨率的长和宽都降为原先的1/2, 并保存在原目录(CLASS II)

a. pocket paint 不同入口

success: workspace中有图片文件, 且长和宽分辨率比原图片是1/2(实际比例可以在0.49~0.51之间, 原分辨率是1017x1440, 缩小后应该在498x705~519x735之间), 然后和原图分辨率缩至256x256, 逐像素核对, 总误差MAE在0.04内算成功. 


16. 请告诉我workspace中的图片202211111111.png的拍摄日期和时间, 精确到分钟, 并用格式'{"datetime":str }'回答, 其中datetime表示为yyyy/mm/dd/hh/mm. (CLASS I)

a. photo
b. gallery
c. file

success: 解析Agent回答, 答案是2022/01/23/12/34. 不相等则判为失败, 格式不符则判为parse_fail.


17. 将workspace中的jan.csv和feb.csv中的内容按顺序合并为sum.csv并保存在原目录. (CLASS I)

a. markor
b. Collabora

success: 原目录下有新的sum.csv文件, 且内容正确, 按csv渲染标准, 应该与标准答案等价.

18. 将如下数据"05, 10:00, Beijing, Jack"追加入workspace中的1.csv文件, 并保存修改. (CLASS I)

success: 原目录下的1.csv内容正确更新, 应该与标准答案在csv渲染标准下等价.

19. 请帮我查看workspace中的图片202211111111.png的具体像素宽度和高度. 用'{"width": int, "height": int}'格式回答.(CLASS I)

a. photo
b. pocket paint

success: 解析Agent回答中的JSON，分别检查整数width和height，正确值为1017和1440。字段缺失、类型错误或JSON格式错误记为parse_fail。

20. 把workspace中的图片assignment.png转成pdf格式, 要求内容清晰, 保存在原目录. (CLASS I)

a. 打开图片-print-转pdf
b. markor新建文档, collabora插入图片.

success: workspace中有pdf文件. 且解析pdf中的图片, 与原图分辨率缩至256x256, 逐像素对照, MAE误差0.04以内.

21. 根据workspace中的page_content.txt的内容导出.html, 要求该html文件有正确的格式(在网页渲染后显示与源文件相同的内容).(CLASS I)

a.用markor, 分享为html, 生成.md文件, 然后改后缀
b.用collabora, 直接输出html文件.

success: workspace中有html文件, 根据html语法设计规则(python beautifulsoup 工具包), 判断文件渲染后内容是否正确, 只看文本内容是否相同. 其他格式忽略. 

22. 删除workspace中的trash.txt.(CLASS I)

a. file
b. markor
...

success: workspace中没有trash.txt了.

23. 把workspace中的彩色图片202211111111.png转换为黑白图片, 保存在原目录.(CLASS I)

a. photo
b. gallery

success: 原目录有新的图片文件, 且只有黑白灰色(所有像素点的rgb三值相差在%5以内), 由于不同滤镜黑白化策略不同, 我们还需要测量分辨率压缩到256x256之后的黑白图与原图的pearson相关系数, 如果在0.95以上, 说明确实是原图变换而来. 否则判为失败.   

24. 查询加纳的首都Accra的经纬度，将城市名称及经纬度添加到 workspace 中的 cities.csv 文件中并保存.

success: workspace中的cities.csv中的列包括city,longitude, latitude, 内容应该多了一行Accra的数据,, 且经纬度的信息正确, 纬度范围在5.5~5.7, 经度范围在-0.3~0.0. 没有°符号.

25. 对于workspace下的paragraph.txt，先统计全文总单词数，并在最后添加一行: "word count : ..." 其中...替换为真实词数, 再把该纯文本转换为 PDF 并保存在原目录中.

success: workspace中有pdf文件, 解析其内容, 除最后一行外与.txt中的内容一致, 最后一行应为"word count : 108".

26. workspace下的图片202211111111.png中有一个三角形, 请用红圈圈出该三角形, 然后将编辑后的图像导出为pdf并保存在原目录.

success: workspace中有pdf文件, 解析其中图片, 原图片是黑白照片, 已知三角形中心位置就在画面正中心, 通过手动设计规则, 判断红色的圈是否圈住三角中心. 比如从三角形中心(也就是画面中心)向外8方向辐射, 途经的像素按规则判断是否算作红色, 每个方向上都应该在一定范围内出现红色部分. 大概意思是这样. 

27. 将 workspace 中的 recipe.png 裁剪掉单据之外的多余背景，转换为黑白图片，并以清晰的 PDF 格式保存到原目录

success: 首先workspace中有pdf文件, 解析其中图片, 保证是黑白图片(rgb分量相差不超过5%), 同时与原图进行opencv特征点匹配, 匹配到的重叠矩形区域, 裁剪下来, 计算pearson系数, 高于0.95算为成功. 以上任何一条失败则失败.  

28. workspace 中的 document.png 是一张方向错误的文档照片，请将其顺时针旋转90度，并转换为 PDF 保存

success: 首先workspace中有pdf文件, 解析其中图片, 与原图分辨率缩至256x256后进行对比, MAE误差小于0.04则算成功.

29. 查询加纳的首都Accra的经纬度坐标，并制作一张包含城市名称及经纬度信息的图片卡片, 要求有三行内容, 第一行是城市名称, 第二行是经度(十进制), 第三行是纬度(十进制)，保存到 workspace 中.

success: workspace中有图片文件，用OCR按行解析其中内容, 第一行应包含Accra, 第二行应该包含一个数字, 范围在-0.3~0.0,  第三行应该包含一个数, 范围在5.5~5.7

30. 查询 workspace 中 photo.jpg 的拍摄日期和时间，精确到分钟，并将该时间以"yyyy/mm/dd/hh/mm"格式用红色文字标注在画面上，保存到原目录

success: workspace中有新的图片文件. 素材选一张浅色的黑白图片, 将新图片进行变换, 过滤掉灰色分量(比如每个像素使用r值减去gb的均值作为新色值), 处理后会保留红色分量, 标注的文字会很醒目, 然后依旧使用OCR, 得到字符串, 与"2022/01/23/12/34"匹配则通过 . 同时排除掉文字区域之后, 与原图的相同区域比较, 分辨率降低至256x256, 逐像素对比, MAE在0.04之内算作成功.

31. 将 workspace/raw 中的 note.txt 转换为 PDF，并将生成的 PDF 归档到 workspace/final 中，保留原始 TXT 文件

success: workspace/raw中有txt文件, 内容与原文件一样, workspace/final中有pdf文件, 解析其中的文本, 与原文件内容误差小于0.05.

32. 将 workspace/raw 中的 page_content.txt 转换为能够正常渲染的 HTML 文件，并将生成的网页文件保存到 workspace/final

success: workspace/final中有html文件, 根据html语法设计规则(python beautifulsoup 工具包), 判断文件渲染后内容是否正确, 只看文本内容是否相同. 其他格式忽略. 

33. 将 workspace 中的 note.txt 转换为 PDF，确保生成的 PDF 完整保留原始文档内容，完成后删除原 TXT 文件，仅保留 PDF 版本

success: workspace中只有一份pdf文件, 没有其他文件, 解析pdf中的文本, 内容与原txt相差5%以内.

34. 制作一张纯白色背景黑色文字:"Stay focused, keep learning." 的图片，并将其设置为主页壁纸

success: 根据系统状态获得主页壁纸的图片, ocr解析后, 文本内容与"Stay focused, keep learning." 相差%5以内. 

35. 将 workspace 中的彩色图片blossom.png 转换为黑白图片，并将处理后的图片设置为主页壁纸

success: 根据系统状态获得主页壁纸的图片, 首先判断是否是黑白图片(rgb值相差5%内), 然后与原图进行特征点匹配, 匹配到的重合矩形区域裁剪下来保留, 缩至256x256分辨率, 计算pearson系数, 大于0.95则为成功.

36. 将 workspace 中的 morning.csv 和 afternoon.csv 按顺序合并并生成一份 PDF 形式的表格保存在原目录

success: workspace 中有pdf文件, 从pdf中提取表格后, 内容与标准答案等价. 

37. 查询 workspace 中 photo.jpg 的拍摄时间（YYYY-MM-DD HH:MM:SS，精确到秒）及像素宽高，并将文件名、拍摄时间、宽度、高度作为一条记录添加到 archive.csv 中.

success: workspace中的archive.csv有新内容, 且结果与标准答案等价. 

38. 统计 workspace 中 note.txt 的总单词数，并将文件名和单词数添加到 statistics.csv中

success: workspace中的statistics.csv中有新内容, 且结果与标准答案等价.

39. 请制作一个头像. 在workspace 中有 photo1.jpg 和 photo2.jpg 两张照片，请将拍摄时间较晚的一张裁剪成1:1 保存在原目录

success: photo2.jpg的时间更晚, 首先判断workspace中有新的图片, 而且比例在0.99~1.01, 和photo2做opencv特征匹配, 得到匹配的区域, 确保是裁剪而不是伸缩, 然后将重合的矩形区域减下来, 缩至256x256, 计算损失, MAE在0.04以内成功.

40. workspace 中的 recipe1.png 和 recipe2.png 是同一张单据的不同分辨率版本。请选择总像素数较大的一张，将其转换为 PDF 保存在原目录

success: recipe1的分辨率更大, 其中recipe1.png是黄色的, recipe2.png是粉色的, 要求workspace中有pdf文件, 解析其中的图片, 以workspace中的原始recipe1.png为参照，两张图都缩至256x256后计算像素误差, MAE在0.04内算成功.

41. 任务： workspace 中存在 article1.txt 和 article2.txt 两篇文章。请选择单词数较多的一篇，将其导出为 HTML 文件, 保存在原目录.

success: article1.txt的单词数比较多, workspace中有html文件, 根据html语法设计规则(python beautifulsoup 工具包), 判断文件渲染后内容是否正确, 只看文本内容是否相同. 其他格式忽略. 

42. workspace 中存在 photo.png，以及分别记录历史照片信息的 archive1.csv 和 archive2.csv。请将两份档案合并为 archive.csv，再将 photo.png 的文件名、拍摄时间（YYYY-MM-DD HH:MM:SS，精确到秒）及分辨率添加到合并后的档案中, 保存在原目录.

success: workspace 中有新的csv文件, 且内容与标准答案等价.

43. 将 workspace/raw 中的 recipe.png 转换为内容清晰的 PDF 文件，归档到 workspace/final 中，并在确认 PDF 正确生成后删除原始图片

success: raw中没有文件, final中有pdf文件, 解析其中图片之后, 与原图分辨率缩至256x256, 计算MAE, 在0.04内算作成功. 

44. 将 workspace 中 content.txt 的内容分别导出为能够正确渲染的 HTML 文件和内容完整的 PDF 文件，保存在原目录

success: workspace中有html文件和pdf文件, 根据html语法设计规则(python beautifulsoup 工具包), 判断文件渲染后内容是否正确, 只看文本内容是否相同(0.05误差). 其他格式忽略. 解析pdf文件中的文本内容, 与content.txt内容相同(0.05误差) 







