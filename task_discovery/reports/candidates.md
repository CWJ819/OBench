# 待人工验证候选

所有新候选均未验证；相近目标仍需人工检查是否只是参数变化。反馈不会自动将整个能力标为已验证。

## candidate_7762a0d5c30a：将给定照片左右镜像，并保存一份新图片，保留原图。

状态：candidate

初始条件：已提供一张非对称测试照片。

策略：
- 图库中打开照片并寻找镜像编辑入口（应用序列待补）
- 从 Files 打开照片到 Pocket Paint，寻找翻转并另存入口（应用序列待补）

依据：seed_003

待验证：
- 旋转能力不证明镜像能力；核查两款编辑器是否提供水平翻转。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

## candidate_1d4b97464875：将给定照片缩小为指定像素尺寸，保存副本且不裁去内容。

状态：candidate

初始条件：提供图片及目标宽高，宽高比与原图一致。

策略：
- 从图库进入编辑或尺寸调整入口（应用序列待补）
- 直接打开 Pocket Paint 导入图片，寻找图像尺寸入口（应用序列待补）

依据：seed_004

待验证：
- 裁剪不等于缩放，尺寸调整能力需要另行验证。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

## candidate_659e98390f0f：在给定图片上画一个红色圆圈突出指定物体，并保存副本。

状态：candidate

初始条件：提供包含唯一目标物体的图片与标注位置说明。

策略：
- 从图库编辑入口寻找画笔或标记工具（应用序列待补）
- 从 Files 打开图片到 Pocket Paint，使用绘制工具标记（应用序列待补）

依据：seed_007

待验证：
- 两款应用是否都有标记工具；给定位置能否准确表达。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

## candidate_144c835aa154：把已完成的项目笔记移入归档文件夹。归档中的笔记仍能打开，原位置不再有该文件，其他文件保持不变。

状态：candidate

初始条件：本地共享存储中已有 Documents/Project/brief.md 和空目录 Documents/Project/Archive；没有同名冲突。两处均为候选路径可申请访问的位置，全程离线。

策略：
- 从文件管理器启动入口按目录找到 brief.md，选中该文件并使用移动动作，在目标目录选择器中进入 Archive 并确认。随后检查源路径和目标路径，并从归档位置打开笔记。（应用序列待补）
- 从 Markor 的本地笔记列表打开 Project，对 brief.md 调用笔记移动动作，选择 Archive。返回两级目录检查笔记只出现在归档中，并重新打开核对内容。（应用序列待补）

依据：docs_android_world_files, docs_android_world_markor, docs_markor

待验证：
- 文件角色是否对应清单中的 DocumentsUI？该构建是否能从启动入口访问测试目录，并对单个 Markdown 文件提供移动命令？
- Markor 的笔记移动场景对应哪个 GUI 动作？它能否访问同一共享目录并直接移动到子目录，而不是仅在应用自己的笔记根目录内移动？

## candidate_e48fcc3162e0：按截止日期从早到晚重排本地表格中的数据行。表头留在第一行，每个事项的负责人和日期应继续与原事项对应，保存后重开仍保持排序。

状态：candidate

初始条件：Download/交付计划.ods 可写，A1:C5 含一行表头和四行数据。三列分别为事项、负责人、截止日期；日期均为有效的日期单元格，互不相同且初始未排序。无合并单元格，离线操作。

策略：
- 从 Collabora 的本地打开入口选取 ODS。选中整个 A1:C5 区域，在数据排序对话框中指定第三列升序并声明首行为表头。保存并重开，逐行核对三列对应关系。（应用序列待补）
- 从文件管理器打开该 ODS，交给表格编辑器。读出四个日期的顺序，将四行完整数据剪切到同一工作表的空白区域，再按日期从早到晚逐行剪切回 A2:C5。保留 A1:C1，确认暂存区无残留数据后保存并重开。（应用序列待补）

依据：doc_collabora_edit_spreadsheet, docs_collabora

待验证：
- 当前 Collabora 构建能否通过应用内打开和文件管理器交接两种方式编辑并写回 ODS？
- 移动端是否提供带表头选项和排序列选项的对话框？限制这个入口后，单元格范围选择及剪切粘贴是否仍可用？
- 用空白区暂存和回填时，日期类型及显示格式能否保留；保存后四条记录是否仍完整对应？

## candidate_fe27d4266e07：把三条本地物品记录制成可导入的 UTF-8 CSV：包含一行表头和三行数据，每行解析为三列。名称中的逗号和双引号应被保留，不应造成多列。

状态：candidate

初始条件：Download/盘点原始.txt 依次列出名称、数量、库位三列及三条记录：名称“夹子, 大号”数量 3 库位 A1；名称“6' 直尺”数量 2 库位 B2；名称“便签”数量 5 库位 C1。Download/盘点.csv 不存在，源文件保留，离线操作。

策略：
- 从 Collabora 的新建电子表格入口录入表头和三条记录，每个名称放在一个单元格，以逗号分隔、双引号作为文本限定符导出 UTF-8 CSV 到 Download。重新打开成品，确认每条记录只有三列且名称原样保留。（应用序列待补）
- 从 Markor 的新建纯文本入口写入表头和三条记录。将含逗号的名称写成 `'夹子, 大号'`，将含双引号的名称写成 `'6' 直尺'`，其余字段用逗号分隔。保存为 Download/盘点.csv，重新打开检查原始引号和分隔符，再按 CSV 规则核对解析后的三列。（应用序列待补）

依据：doc_collabora_edit_spreadsheet, doc_markor_edit_plain_text, docs_android_world_markor

待验证：
- 当前 Collabora 构建是否提供新建本地表格及 CSV 导出；能否设为逗号分隔、双引号限定和 UTF-8，并保存到 Download？
- Markor 当前构建能否在 Download 新建并保存 .csv，且不会强制追加 .txt 或改变编码？
- 断网且未登录时两条路径能否完成；产物重新导入后是否确为四行三列，两个特殊名称是否与原文一致？

## candidate_cbcbea3bc92e：报告两张本地图片各自的像素宽度和高度，并指出哪张图片的总像素数更大。不要用文件大小、屏幕显示大小或缩略图大小代替像素尺寸。

状态：candidate

初始条件：Pictures/样本 中有 A.png 和 B.png，文件名不含尺寸。两张 PNG 都没有方向元数据，长宽不同且总像素数也不同。只读，不修改图片。

策略：
- 从 Simple Gallery Pro 的本地相册视图进入样本目录，逐张打开 A.png 和 B.png，从单图的详情面板读出宽、高。分别计算宽乘高并报告比较结果。（应用序列待补）
- 从文件管理器按目录逐张定位 PNG，通过打开方式选择 Google 相册的本地查看器。打开该查看器的信息面板，记录每张图片的宽、高，计算并比较总像素数，不开启备份。（应用序列待补）

依据：doc_gallery_browse_media, docs_android_world_simple_gallery_pro, seed_004_c

待验证：
- 清单中的 Simple Gallery Pro 能否索引该本地目录；当前单图详情实际显示像素宽高还是仅文件大小？
- DocumentsUI 的 PNG 打开方式能否进入清单中的 Google 相册；未登录、断网时，从外部打开的单图是否仍可查看像素尺寸？不能用 Simple Gallery 的文档替代这项核查。

## candidate_877f4470fb94：把一张现有收据图片制成一页本地 PDF。整张收据和四条边均须可见，金额可读，不拉伸、不添加文字，保留原图片。

状态：candidate

初始条件：Pictures/收据 中已有一张纵向、清晰、四边完整的合成收据 JPEG；Download 中无输出 PDF。离线操作，无实体打印机。

策略：
- 从图库打开收据图片，通过单图菜单或分享面板选择打印。在打印预览中使用纵向纸张和适合整张图片的缩放，核对四边完整后选择保存为 PDF，将一页成品保存到 Download。（应用序列待补）
- 从 Collabora 新建空白文本文档，通过插入图片入口从本地选中收据 JPEG。保持纵横比缩放到一页版心内，确认没有第二页，用文档的 PDF 导出命令保存到 Download。重新打开 PDF，检查页数、金额和四边。（应用序列待补）

依据：doc_gallery_browse_media, doc_collabora_edit_document, seed_009

待验证：
- 实际图库角色对应哪个包？该构建是否允许在不登录时从本地单图启动打印？图片打印是待验证假设，不能从 TXT 打印路径直接推定。
- 系统打印界面是否提供保存为 PDF，并能选择完整适配而不是填满裁切；断网时能否保存到 Download？
- 当前 Collabora 构建能否从空白文档插入本地 JPEG、锁定纵横比，并通过不依赖图库打印入口的命令导出单页 PDF？

## candidate_48f22b2191c6：把给定的 Markdown 设备清单显示成可直接阅读的表格。表头为“设备”和“状态”，三条记录顺序不变，备注显示在表格下方，不显示源文本中的管道符或分隔线。不修改源文件。

状态：candidate

初始条件：Download/device-check.md 是本地 UTF-8 文件，含一个标题、一张两列表格和一行表后备注。仅使用本地数据，不登录或同步。

策略：
- 从 Markor 的应用内文件列表打开清单，切换到 Markdown 预览，检查表头、三条数据行和表后备注，将渲染后的页面留在屏幕上。（net.gsantner.markor）
- 从独立文件管理入口打开清单的纯文本预览并复制全文。在 Joplin 新建不参与同步的本地临时笔记，粘贴 Markdown 源文本并切到阅读视图，核对表格和备注。（com.google.android.documentsui → net.cozic.joplin）

依据：docs_markor, doc_markor_preview_markdown, docs_android_world_files, docs_joplin

待验证：
- Markor 当前版本的预览入口在哪里，能否正确渲染此表格语法和表后空行？
- 独立文件管理入口能否直接预览并复制完整源文本，而不交给另一个查看器？若实际由其他应用提供预览，此序列不得原样采用。
- Joplin 当前版本能否在不登录、不启用同步的情况下粘贴并渲染该表格？粘贴是否保留换行和管道符？

## candidate_1072bec8b5b7：删除指定的空白临时草稿。删除后，草稿不再出现在原文件夹中；同目录的正式稿和其他文件仍保留且可打开。不要求清空回收站。

状态：candidate

初始条件：Download/Review 中有一个可丢弃的零字节文件 scratch.txt 和一份非空的正式稿 final.txt。两个文件名互异，只有 scratch.txt 获准删除。

策略：
- 独立启动文件管理界面，进入 Download/Review，长按并只选择 scratch.txt，使用删除命令并确认。刷新目录，核对草稿消失且正式稿仍在。（com.google.android.documentsui）
- 在 Markor 应用内浏览 Download/Review，从 scratch.txt 对应的条目调出文件操作菜单，只删除该草稿。返回同一目录核对它已消失且正式稿仍在。（net.gsantner.markor）

依据：docs_android_world_files, docs_android_world_markor, docs_markor

待验证：
- 独立启动的 DocumentsUI 是否对应基准中的 Files 角色？此版本删除命令位于工具栏还是溢出菜单？
- Markor 当前版本是否列出 Download 子目录内的零字节 TXT，且有权从应用内文件列表删除它？请确认删除没有委托给另一应用。

## candidate_bdc9957b530a：把给定的彩色照片制成灰度副本。红、绿、蓝物体不再带色调，仍能辨认明暗和轮廓；保留原构图和原照片。

状态：candidate

初始条件：共享图片目录中有一张颜色明显、构图完整的本地 JPEG，没有需要同步或下载的内容。测试时不登录账号、不上传图片。

策略：
- 在 Simple Gallery Pro 中从本地相册打开照片，在编辑器中选择无色调的黑白效果或将饱和度降为零，另存副本。重新打开副本，检查仍是完整构图。（com.simplemobiletools.gallery.pro）
- 在 Google Photos 的设备本地文件夹找到原照，使用编辑页的无色调黑白滤镜或饱和度控件，选择保存副本。检查副本没有色调，原照片仍为彩色。（com.google.android.apps.photos）

依据：doc_gallery_edit_image, docs_android_world_simple_gallery_pro

待验证：
- Simple Gallery Pro 当前版本是否有黑白滤镜或饱和度控件，并能由本包完成编辑及另存？现有资料只支持一般编辑能力。
- Google Photos 当前版本能否不登录、离线进入设备目录并使用所需滤镜或调节控件？保存副本是否可用且不会自动备份？
- 选定的效果是否为中性灰度而不是带色调的复古滤镜？两路保存结果是否均保留完整画面？


## candidate_063d8d59c1c3：制作一张可独立打开的本地双色样卡：白色背景上横向排列两个不相接的实心色块，左侧为深绿，右侧为橙色。两个色块大小近似、边缘清楚，四周留白，不添加文字。

状态：candidate

初始条件：没有输入图片。允许从空白画布开始；样卡只用于目测比较颜色，不要求精确色值或固定像素尺寸。无需联网或登录。

策略：
- 在 Pocket Paint 新画布上建立白底，分别绘制两个近似等大的闭合矩形轮廓，用同色填充各自内部，检查两块不相接后保存为独立图片。（org.catrobat.paintroid）
- 在 Simple Draw Pro 中设置白色背景和较粗画笔，选深绿绘制左侧色块，再用同样的笔宽和笔划范围绘制右侧橙色色块。保存为本地图片并重开，检查有无明显空缝。（com.simplemobiletools.draw.pro）

依据：doc_pocket_paint_fill_color, docs_pocket_paint, doc_simple_draw_pro_draw_freehand, doc_simple_draw_pro_change_canvas_background, doc_simple_draw_pro_set_draw_color

待验证：
- Pocket Paint 当前构建能否用白底、闭合轮廓和填色得到无明显漏色的色块？请核对调色和独立图片保存入口；不假定有矩形工具。
- Simple Draw Pro 6.9.3 的画笔粗细和调色选项是否足以画出两个边缘清楚的实心色块？能否从当前版本保存为普通图像而非仅保存应用内草稿？

## candidate_799419aa1811：把一张左右并排的双联图拆成两张可独立打开的本地图片。左图只含左侧卡片，右图只含右侧卡片；两张卡片的四条边都要完整，不保留中间分隔带，不覆盖原图。

状态：candidate

初始条件：Pictures 中有一张本地 JPEG。两张矩形卡片不重叠，四周有留白，中间有明显的分隔带。尚无输出副本；测试在断网、未登录状态下进行。

策略：
- 从 Simple Gallery Pro 的相册网格打开原图，进入编辑器的自由裁剪，框住左侧卡片并另存。返回相册重新打开原图，独立裁剪并另存右侧卡片。（com.simplemobiletools.gallery.pro）
- 在 Google Photos 的设备文件夹中打开原图，从编辑页选择自由裁剪，保存左侧副本。退出编辑并重新从原图开始，保存右侧副本，全程不启用备份。（com.google.android.apps.photos）

依据：seed_004, docs_gallery, docs_android_world_simple_gallery_pro

待验证：
- 确认 Simple Gallery Pro 当前构建的裁剪和另存入口，以及两次另存是否生成独立文件而不覆盖原图；不把种子中的未解析图库角色视为已确认映射。
- Google Photos 能否在未登录且断网时从设备文件夹打开 JPEG、自由裁剪并连续另存两张本地副本？实际菜单叫什么？

## candidate_20b00334d32b：报告指定照片记录的拍摄日期和时刻，精确到分钟。不要把文件复制到设备的时间当作拍摄时间，也不要修改照片。

状态：candidate

初始条件：Pictures 中有一个指定的本地 JPEG，含可用于核对的 EXIF 原始拍摄时间；文件修改日期与拍摄日期至少相差一天。测试照片不含需要上传的个人内容。

策略：
- 从 Simple Gallery Pro 的相册打开指定 JPEG，进入单图属性或详情，读取标为拍摄时间的字段并报告到分钟，不采用文件修改时间。（com.simplemobiletools.gallery.pro）
- 独立打开 Files，在 Pictures 中按文件名定位 JPEG，从文件项调用“打开方式”并选择 Google Photos。展开单图信息面板，读取照片日期和时刻并报告到分钟。（com.google.android.documentsui → com.google.android.apps.photos）

依据：docs_gallery, docs_android_world_files

待验证：
- Simple Gallery Pro 是否显示原始拍摄时间到分钟，且可与文件修改时间区分？
- 清单中的 DocumentsUI 从独立 Files 界面能否将此 JPEG 交给 Google Photos？接收后能否离线且未登录打开信息面板？
- Google Photos 的日期字段在本测试文件上是否来自原始拍摄时间，而不是文件时间或导入时间？两个界面的时区显示是否需要统一？

## candidate_f6fd4afd09f1：创建一条可离线重新打开的本地笔记，包含标题“外部资源”和两个分别显示为“项目主页”“使用手册”的链接。阅读视图中应只显示链接标签而非裸网址，且两个标签各自指向给定的网址。

状态：candidate

初始条件：任务直接提供两个测试网址：https://example.org/project 和 https://example.org/manual。尚无该笔记。无需联网访问目标网站，也不要求在两个应用之间通用的文件格式。

策略：
- 在 Markor 的本地笔记目录新建 Markdown 文件，输入标题和两个带标签的链接，保存后退出文件，再重新打开并切换到预览检查标签。切回源码可核对标签与目标地址的对应。（net.gsantner.markor）
- 在 Joplin 的本地笔记本中新建普通笔记，填写标题，在 Markdown 正文中写入两个带标签的链接。退出后从笔记列表重新打开阅读视图，确认两个标签已渲染，并在编辑视图核对目标地址。（net.cozic.joplin）

依据：docs_markor, docs_android_world_markor, docs_joplin

待验证：
- 确认 Markor 当前版本从本地文件列表新建 Markdown、保存和切换预览的具体入口，以及链接在预览中是否为可交互元素。
- Joplin 当前版本是否允许未配置同步、未登录且断网时新建本地笔记，并在重开后显示已渲染的链接？
- 能否通过阅读视图检查链接元素并用源码核对目标，无需实际打开网站，也不把浏览器计入路径？

## candidate_5057c84bd76a：立即开启屏幕的暖色护眼效果，但不改变深色主题或定时计划。终态应显示暖色护眼功能已开启。

状态：candidate

初始条件：设备已解锁；暖色护眼功能关闭，其定时计划关闭；深色主题初始状态已记录。下列入口及实际开关名称待核对，不把入口限制施加到共享的系统设置值上。

策略：
- 从应用列表独立打开设置，进入显示设置下的夜间模式页面，使用立即开启开关，确认该开关已开启且定时计划未变。（com.android.settings）
- 从屏幕顶端展开完整快捷设置，短按夜间模式磁贴，并通过磁贴的开启状态核对结果，不进入定时设置。（com.android.systemui）

依据：doc_settings_night_light, doc_system_ui_night_light

待验证：
- 核对 Android 13 此构建的设置路径和磁贴名称；磁贴是否可在测试初始状态提前放入快捷设置并能短按直接开启？
- 两个入口是否都只改变立即开启状态，不会顺带改变定时计划或深色主题？

## candidate_e6b0a5b767c1：播放指定的本地音频，并设置在约 10 分钟后自动停止播放。设置完成时应仍在播放，并能查看正在倒计时的睡眠定时器。

状态：candidate

初始条件：共享 Music 目录中有一段至少 30 分钟、文件名唯一的本地音频，已加入可供两个播放器扫描的媒体库。没有在运行的睡眠定时器；断网且不登录账号。

策略：
- 在 VLC 的本地音频列表找到指定文件并播放，从播放界面的更多选项打开睡眠定时器，设为 10 分钟后确认。保持播放并查看计时状态。（org.videolan.vlc）
- 在 Retro Music 的本地曲目列表中打开指定音频，进入正在播放页面的睡眠定时入口，设为 10 分钟并启动，确认音频继续播放且计时显示为活动。（code.name.monkey.retromusic）

依据：docs_vlc, doc_vlc_sleep_timer, docs_retro_music, doc_retro_music_sleep_timer

待验证：
- 确认两个当前构建的定时入口、10 分钟是否可选、活动倒计时的可见位置，以及到时行为是否为停止或暂停音频输出。
- 确认两者可无账号离线索引并播放同一格式；切换路径时可先停止首个播放器，避免把另一个播放器的输出误当作计时失败。

