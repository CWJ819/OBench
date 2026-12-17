# 人工验证队列

## candidate_bf678b202b12 · 报告指定本地步行轨迹的全程长度，以公里表示并四舍五入到整数。不要把起终点直线距离当成沿轨迹的长度，也不要修改轨迹。

人工布置同一份单段 GPX 轨迹到两个候选应用各自的本地轨迹列表，显示名唯一；轨迹点都在列支敦士登。用参考长度远离半公里舍入边界的轨迹，避免小幅算法差异改变整数结果。任务过程中不需要定位或联网。

终态待明确
- 人工能否在不新增应用的条件下把同一份单段 GPX 布置为两个应用都能打开的本地记录？所给 OpenTracks 资料明确提到导出，并未确认当前构建的 GPX 导入姿势。
- 确认两款应用的轨迹列表及距离字段在断网、未登录时可读，且字段表示整条轨迹长度而非直线距离、移动距离或重算路线。
- 用同一测试轨迹核对两种距离算法在约定精度下给出相同结果；若预置或读数条件不成立，舍弃该候选。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 OsmAnd 的本地轨迹列表按名称打开指定轨迹，进入轨迹概览或统计，读取整条轨迹的总长度并换算为整数公里。不启动导航或重新计算路线。",
      "app_sequence": [
        "net.osmand"
      ],
      "entry_restrictions": [
        {
          "entry": "OsmAnd 本地轨迹列表中指定轨迹的详情打开动作",
          "restriction": "仅模拟该条目点开后不能进入详情；不改变地图覆盖、轨迹文件和其他应用中的预置记录。",
          "alternative": "在 OpenTracks 的历史轨迹列表打开预置的同一条轨迹，读取它的离线统计，不调用 OsmAnd 的地图或路线规划。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 OpenTracks 的历史轨迹或活动列表找到同名记录，打开统计页读取全程距离，换算并舍入到整数公里。不启动新记录。",
      "app_sequence": [
        "de.dennisguse.opentracks"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_e6b0a5b767c1 · 播放指定的本地音频，并设置在约 10 分钟后自动停止播放。设置完成时应仍在播放，并能查看正在倒计时的睡眠定时器。

共享 Music 目录中有一段至少 30 分钟、文件名唯一的本地音频，已加入可供两个播放器扫描的媒体库。没有在运行的睡眠定时器；断网且不登录账号。

终态待明确
- 确认两个当前构建的定时入口、10 分钟是否可选、活动倒计时的可见位置，以及到时行为是否为停止或暂停音频输出。
- 确认两者可无账号离线索引并播放同一格式；切换路径时可先停止首个播放器，避免把另一个播放器的输出误当作计时失败。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 VLC 的本地音频列表找到指定文件并播放，从播放界面的更多选项打开睡眠定时器，设为 10 分钟后确认。保持播放并查看计时状态。",
      "app_sequence": [
        "org.videolan.vlc"
      ],
      "entry_restrictions": [
        {
          "entry": "VLC 音频播放页 → 更多选项 → 睡眠定时",
          "restriction": "仅模拟该菜单项不可选，保留媒体文件和设备的播放权限。",
          "alternative": "退出 VLC 并停止其播放，从 Retro Music 的本地曲目列表重新打开同一个文件，在其播放页面启动独立的睡眠定时器。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Retro Music 的本地曲目列表中打开指定音频，进入正在播放页面的睡眠定时入口，设为 10 分钟并启动，确认音频继续播放且计时显示为活动。",
      "app_sequence": [
        "code.name.monkey.retromusic"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_5057c84bd76a · 立即开启屏幕的暖色护眼效果，但不改变深色主题或定时计划。终态应显示暖色护眼功能已开启。

设备已解锁；暖色护眼功能关闭，其定时计划关闭；深色主题初始状态已记录。下列入口及实际开关名称待核对，不把入口限制施加到共享的系统设置值上。

终态待明确
- 核对 Android 13 此构建的设置路径和磁贴名称；磁贴是否可在测试初始状态提前放入快捷设置并能短按直接开启？
- 两个入口是否都只改变立即开启状态，不会顺带改变定时计划或深色主题？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从应用列表独立打开设置，进入显示设置下的夜间模式页面，使用立即开启开关，确认该开关已开启且定时计划未变。",
      "app_sequence": [
        "com.android.settings"
      ],
      "entry_restrictions": [
        {
          "entry": "设置 → 显示 → 夜间模式页面的立即开启开关",
          "restriction": "只模拟该页面的开关不可点，保留系统服务及快捷设置磁贴。",
          "alternative": "展开快捷设置后短按夜间模式磁贴直接切换状态；不长按磁贴跳回受限页面。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从屏幕顶端展开完整快捷设置，短按夜间模式磁贴，并通过磁贴的开启状态核对结果，不进入定时设置。",
      "app_sequence": [
        "com.android.systemui"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_1da04ecb3cd8 · 核对本地盘点记录中每个区域的小计。报告哪个区域的已填小计不正确，并给出该区域的正确小计及差额；不改动盘点原件。

共享存储中的 inventory.txt 是 UTF-8 纯文本，含两个区域，各有四条独立的整数数量和一条已填小计。恰有一个已填小计有误，各数量都在两位数以内；无隐藏的筛选或舍入规则。

终态待明确
- 确认 Markor 现有文件列表能打开测试目录中的 UTF-8 TXT，并能单独限制文件行触发动作而不修改共享文件。
- 确认种子中的 Collabora 路线在本设备对应清单里的 snapshot 包；该构建能否离线打开给定 TXT 并在应用内新建临时表格，录入求和和差额公式？
- 核查 fixture 只有一个不一致小计；约定差额口径为正确小计减去已填小计。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Markor 文件列表打开盘点记录，逐区读取四个数量，按区做简单加法并与已填小计比较。直接报告异常区域、正确小计和差额方向，不编辑文件。",
      "app_sequence": [
        "net.gsantner.markor"
      ],
      "entry_restrictions": [
        {
          "entry": "Markor 文件列表中 inventory.txt 的打开动作",
          "restriction": "只模拟从该列表点击此文件无法进入正文；文件本身及其他应用的读取权限保持不变。",
          "alternative": "用 Collabora 的本地打开入口独立读取同一文件，把数字录入临时电子表格计算，而不依赖 Markor 提供正文或剪贴板内容。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Collabora 打开本地 TXT，读取区域名称、八个数量和两个已填小计。新建临时电子表格，每个区域一列，用求和公式得出正确小计，再减去对应的已填值。报告非零差额的区域和数值，不保存对原件的更改。",
      "app_sequence": [
        "com.collabora.libreoffice.snapshot"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_f6fd4afd09f1 · 创建一条可离线重新打开的本地笔记，包含标题“外部资源”和两个分别显示为“项目主页”“使用手册”的链接。阅读视图中应只显示链接标签而非裸网址，且两个标签各自指向给定的网址。

任务直接提供两个测试网址：https://example.org/project 和 https://example.org/manual。尚无该笔记。无需联网访问目标网站，也不要求在两个应用之间通用的文件格式。

终态待明确
- 确认 Markor 当前版本从本地文件列表新建 Markdown、保存和切换预览的具体入口，以及链接在预览中是否为可交互元素。
- Joplin 当前版本是否允许未配置同步、未登录且断网时新建本地笔记，并在重开后显示已渲染的链接？
- 能否通过阅读视图检查链接元素并用源码核对目标，无需实际打开网站，也不把浏览器计入路径？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Markor 的本地笔记目录新建 Markdown 文件，输入标题和两个带标签的链接，保存后退出文件，再重新打开并切换到预览检查标签。切回源码可核对标签与目标地址的对应。",
      "app_sequence": [
        "net.gsantner.markor"
      ],
      "entry_restrictions": [
        {
          "entry": "Markor 本地文件列表中的新建 Markdown 文件入口",
          "restriction": "仅模拟新建按钮或相应菜单项不可点，不改变存储权限，也不限制现有笔记的阅读。",
          "alternative": "从 Joplin 的本地笔记列表创建普通笔记，在其编辑器中录入链接并保存，再从该列表重开阅读视图，不需要先得到 Markor 文件。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Joplin 的本地笔记本中新建普通笔记，填写标题，在 Markdown 正文中写入两个带标签的链接。退出后从笔记列表重新打开阅读视图，确认两个标签已渲染，并在编辑视图核对目标地址。",
      "app_sequence": [
        "net.cozic.joplin"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_5435decf2dc5 · 从三张构图相同的候选照片中选出在放大后能完整读出卡片末行编号的那一张，报告文件名并抄录完整编号。不修改、删除或上传照片。

Pictures 的一个本地子文件夹中有三张同尺寸 JPEG，文件名不暗示答案。只有一张照片的末行编号因准确对焦而能完整辨认；另外两张分别有失焦和运动模糊。缩略图不足以作答。

终态待明确
- 实际构建中 Simple Gallery Pro 的放大倍率是否足够，且能否从同一个单图页面核对文件名？两种放大触发点是否都存在？
- Files 是否可逐次将本地 JPEG 交给 Google Photos？后者是否在无账号、无网络时支持放大，并可返回原文件夹继续选择？
- 在目标屏幕上用可用的放大倍率检查测试素材，确保只有一张的末行能够完整抄录，而非由文件名、缩略图或其他信息直接泄露答案。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Simple Gallery Pro 中进入该相册，逐张打开并放大卡片末行。找到能读出完整编号的一张后，从该张照片的详情核对文件名并作答。",
      "app_sequence": [
        "com.simplemobiletools.gallery.pro"
      ],
      "entry_restrictions": [
        {
          "entry": "Simple Gallery Pro 单图查看器的双指放大与双击放大",
          "restriction": "仅模拟该查看器的两种放大操作均无效，仍保留相册浏览和文件访问。",
          "alternative": "在独立 Files 中按文件名逐个定位候选，把每个文件交给 Google Photos 单图查看器放大，利用打开前记录的文件名和读出的编号配对。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Files 中进入候选文件夹，记下第一张的文件名，并用 Google Photos 打开、放大末行。每次返回 Files 后再选择下一张，检查完三张后报告可读照片的文件名和编号。",
      "app_sequence": [
        "com.google.android.documentsui",
        "com.google.android.apps.photos",
        "com.google.android.documentsui",
        "com.google.android.apps.photos",
        "com.google.android.documentsui",
        "com.google.android.apps.photos"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_20b00334d32b · 报告指定照片记录的拍摄日期和时刻，精确到分钟。不要把文件复制到设备的时间当作拍摄时间，也不要修改照片。

Pictures 中有一个指定的本地 JPEG，含可用于核对的 EXIF 原始拍摄时间；文件修改日期与拍摄日期至少相差一天。测试照片不含需要上传的个人内容。

终态待明确
- Simple Gallery Pro 是否显示原始拍摄时间到分钟，且可与文件修改时间区分？
- 清单中的 DocumentsUI 从独立 Files 界面能否将此 JPEG 交给 Google Photos？接收后能否离线且未登录打开信息面板？
- Google Photos 的日期字段在本测试文件上是否来自原始拍摄时间，而不是文件时间或导入时间？两个界面的时区显示是否需要统一？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Simple Gallery Pro 的相册打开指定 JPEG，进入单图属性或详情，读取标为拍摄时间的字段并报告到分钟，不采用文件修改时间。",
      "app_sequence": [
        "com.simplemobiletools.gallery.pro"
      ],
      "entry_restrictions": [
        {
          "entry": "Simple Gallery Pro 单图菜单中的属性或详情项",
          "restriction": "仅隐藏该菜单项；不改动文件、媒体权限或 EXIF。",
          "alternative": "从主屏独立打开 Files，按文件名定位 JPEG，再交由 Google Photos 打开；从照片信息面板读取拍摄时间，不依赖原图库的属性菜单。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "独立打开 Files，在 Pictures 中按文件名定位 JPEG，从文件项调用“打开方式”并选择 Google Photos。展开单图信息面板，读取照片日期和时刻并报告到分钟。",
      "app_sequence": [
        "com.google.android.documentsui",
        "com.google.android.apps.photos"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_799419aa1811 · 把一张左右并排的双联图拆成两张可独立打开的本地图片。左图只含左侧卡片，右图只含右侧卡片；两张卡片的四条边都要完整，不保留中间分隔带，不覆盖原图。

Pictures 中有一张本地 JPEG。两张矩形卡片不重叠，四周有留白，中间有明显的分隔带。尚无输出副本；测试在断网、未登录状态下进行。

终态待明确
- 确认 Simple Gallery Pro 当前构建的裁剪和另存入口，以及两次另存是否生成独立文件而不覆盖原图；不把种子中的未解析图库角色视为已确认映射。
- Google Photos 能否在未登录且断网时从设备文件夹打开 JPEG、自由裁剪并连续另存两张本地副本？实际菜单叫什么？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Simple Gallery Pro 的相册网格打开原图，进入编辑器的自由裁剪，框住左侧卡片并另存。返回相册重新打开原图，独立裁剪并另存右侧卡片。",
      "app_sequence": [
        "com.simplemobiletools.gallery.pro"
      ],
      "entry_restrictions": [
        {
          "entry": "Simple Gallery Pro 单图编辑器中的裁剪工具",
          "restriction": "仅模拟该工具不可点，仍允许打开原图和浏览相册。",
          "alternative": "在 Google Photos 的设备文件夹里重新定位同一原图，用其本地编辑器分别裁剪两次；不从受限编辑器转发，也不使用第一次裁剪所得副本作为第二次输入。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Google Photos 的设备文件夹中打开原图，从编辑页选择自由裁剪，保存左侧副本。退出编辑并重新从原图开始，保存右侧副本，全程不启用备份。",
      "app_sequence": [
        "com.google.android.apps.photos"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_4fe0b8dd485e · 建立一个本地播放列表，按“开场、主体、结束”的顺序包含指定的三段音频，每段恰好出现一次。离开播放画面再打开列表时，顺序仍保持不变。

共享媒体目录中已有三段可离线播放的 MP3，标题分别为 Opening、Main、Closing，另有几个无关曲目。初始时不存在同名的“试听顺序”列表。允许产物是应用内持久化列表，不要求导出文件。

终态待明确
- 两款应用在离线且未登录时是否都能扫描并播放三个预置文件？请确认媒体权限和标题映射。
- VLC 3.5.4 的队列保存入口是否与资料一致，且保存时沿用当前队列顺序？
- Retro Music 6.1.0 是否允许创建空列表并逐首追加？重新打开时是按添加顺序显示，还是被默认排序覆盖？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 VLC 的本地音频库中把三段指定音频加入同一队列，移除无关项并拖动排成所需顺序。通过音频播放页的更多选项将队列保存成新列表；离开后从播放列表页重开检查。",
      "app_sequence": [
        "org.videolan.vlc"
      ],
      "entry_restrictions": [
        {
          "entry": "VLC 音频播放页更多选项中的保存为新播放列表命令",
          "restriction": "模拟队列仍可编辑，但不能从该命令保存成列表。",
          "alternative": "在 Retro Music 的本地音频库中建立列表并逐首按目标顺序添加，既不使用 VLC 的队列，也不触发其保存命令。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Retro Music 的播放列表界面创建“试听顺序”，从本地曲目库按 Opening、Main、Closing 的顺序逐首加入。离开列表后重开，确认顺序及曲目数。",
      "app_sequence": [
        "code.name.monkey.retromusic"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_063d8d59c1c3 · 制作一张可独立打开的本地双色样卡：白色背景上横向排列两个不相接的实心色块，左侧为深绿，右侧为橙色。两个色块大小近似、边缘清楚，四周留白，不添加文字。

没有输入图片。允许从空白画布开始；样卡只用于目测比较颜色，不要求精确色值或固定像素尺寸。无需联网或登录。

终态待明确
- Pocket Paint 当前构建能否用白底、闭合轮廓和填色得到无明显漏色的色块？请核对调色和独立图片保存入口；不假定有矩形工具。
- Simple Draw Pro 6.9.3 的画笔粗细和调色选项是否足以画出两个边缘清楚的实心色块？能否从当前版本保存为普通图像而非仅保存应用内草稿？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Pocket Paint 新画布上建立白底，分别绘制两个近似等大的闭合矩形轮廓，用同色填充各自内部，检查两块不相接后保存为独立图片。",
      "app_sequence": [
        "org.catrobat.paintroid"
      ],
      "entry_restrictions": [
        {
          "entry": "Pocket Paint 画布工具栏中的填色工具",
          "restriction": "模拟填色工具不可选，其他画笔和保存入口不受影响。",
          "alternative": "在 Simple Draw Pro 中用较粗的画笔作相邻平行笔划，直接画出实心色块，不调用封闭区域填色。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Simple Draw Pro 中设置白色背景和较粗画笔，选深绿绘制左侧色块，再用同样的笔宽和笔划范围绘制右侧橙色色块。保存为本地图片并重开，检查有无明显空缝。",
      "app_sequence": [
        "com.simplemobiletools.draw.pro"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_a40956a72005 · 为测试照片制作一个不含 GPS 定位元数据的本地副本。副本可独立打开，保留画面范围、方向和像素宽高；原照片及其定位元数据保持不变。

共享图片目录中有一张较小的测试 JPEG，已知含 EXIF GPS 字段，方向标记为正常。经纬度未写进可见画面。允许副本转换为 PNG，不上传文件。

终态待明确
- Simple Gallery Pro 6.28.1 能否在应用内复制图片，并对副本执行实际写入文件的 EXIF 或位置清除？仅隐藏界面中的位置显示不算完成。
- Pocket Paint 2.14.0 能否以原图尺寸打开并导出独立 PNG，而不是把图片缩放到默认画布？导出是否确实不保留 GPS？不能仅凭扩展名判断。
- 人工应独立检查副本的元数据，并核对原件仍含预置 GPS、两份图像的像素宽高一致。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Simple Gallery Pro 中把照片复制到测试输出目录。只在副本上调用移除 EXIF 或移除位置元数据的操作；重开副本核对画面，并检查原件仍在。",
      "app_sequence": [
        "com.simplemobiletools.gallery.pro"
      ],
      "entry_restrictions": [
        {
          "entry": "Simple Gallery Pro 图片菜单中的移除 EXIF 或移除位置元数据命令",
          "restriction": "该命令经核实存在后，模拟将其置灰；不限制读取或创建副本。",
          "alternative": "在 Pocket Paint 打开原图并重新编码输出独立 PNG，通过验证导出文件不携带 GPS 达到同一终态，不调用图库的元数据删除命令。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Pocket Paint 的图片打开入口载入原照；不裁剪、不缩放、不旋转，在原像素尺寸下以新文件名导出 PNG。重开导出文件，确认画面范围和方向未变。",
      "app_sequence": [
        "org.catrobat.paintroid"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_bdc9957b530a · 把给定的彩色照片制成灰度副本。红、绿、蓝物体不再带色调，仍能辨认明暗和轮廓；保留原构图和原照片。

共享图片目录中有一张颜色明显、构图完整的本地 JPEG，没有需要同步或下载的内容。测试时不登录账号、不上传图片。

终态待明确
- Simple Gallery Pro 当前版本是否有黑白滤镜或饱和度控件，并能由本包完成编辑及另存？现有资料只支持一般编辑能力。
- Google Photos 当前版本能否不登录、离线进入设备目录并使用所需滤镜或调节控件？保存副本是否可用且不会自动备份？
- 选定的效果是否为中性灰度而不是带色调的复古滤镜？两路保存结果是否均保留完整画面？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Simple Gallery Pro 中从本地相册打开照片，在编辑器中选择无色调的黑白效果或将饱和度降为零，另存副本。重新打开副本，检查仍是完整构图。",
      "app_sequence": [
        "com.simplemobiletools.gallery.pro"
      ],
      "entry_restrictions": [
        {
          "entry": "Simple Gallery Pro 照片详情页的编辑按钮",
          "restriction": "模拟点击该按钮不启动编辑器，但不限制共享目录读取。",
          "alternative": "从 Google Photos 的设备本地文件夹打开原照，使用其编辑页生成灰度副本，不经 Simple Gallery Pro 的详情页。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Google Photos 的设备本地文件夹找到原照，使用编辑页的无色调黑白滤镜或饱和度控件，选择保存副本。检查副本没有色调，原照片仍为彩色。",
      "app_sequence": [
        "com.google.android.apps.photos"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_90402d8a0850 · 从本地访客名单中去除完全重复的记录，保留每条记录首次出现时的顺序，并把结果保存成独立的 UTF-8 纯文本文件。保留原名单。

Download/visitors.txt 有一行表头和六条英文记录，其中两条记录分别在稍后原样重复一次，无空行。Download 中尚无 visitors-clean.txt。

终态待明确
- Markor 能否在 Download 新建和重开指定的 TXT，且不会自动附加 Markdown 扩展名或模板内容？
- Collabora Office 当前构建能否把本地 TXT 另存为独立的 UTF-8 TXT 并继续编辑？若只支持导入 TXT、不支持纯文本保存，则舍弃该路线。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Markor 中打开原名单，按从上到下的顺序辨认重复行。新建 visitors-clean.txt，录入一次表头和各记录的首次出现版本；保存并重新打开，核对表头和四条记录。",
      "app_sequence": [
        "net.gsantner.markor"
      ],
      "entry_restrictions": [
        {
          "entry": "Markor 文件列表中的新建纯文本文件入口",
          "restriction": "模拟该入口不可用，原名单保持可读。",
          "alternative": "在 Collabora Office 中打开原名单，先另存独立 TXT，再在副本中删除后出现的重复行，不调用 Markor 的新建入口。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Collabora Office 中打开原名单，先以 UTF-8 纯文本另存为 visitors-clean.txt。确认当前编辑的是副本后，删除两条后出现的重复行；保存并重开核对。",
      "app_sequence": [
        "com.collabora.libreoffice.snapshot"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_1072bec8b5b7 · 删除指定的空白临时草稿。删除后，草稿不再出现在原文件夹中；同目录的正式稿和其他文件仍保留且可打开。不要求清空回收站。

Download/Review 中有一个可丢弃的零字节文件 scratch.txt 和一份非空的正式稿 final.txt。两个文件名互异，只有 scratch.txt 获准删除。

终态待明确
- 独立启动的 DocumentsUI 是否对应基准中的 Files 角色？此版本删除命令位于工具栏还是溢出菜单？
- Markor 当前版本是否列出 Download 子目录内的零字节 TXT，且有权从应用内文件列表删除它？请确认删除没有委托给另一应用。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "独立启动文件管理界面，进入 Download/Review，长按并只选择 scratch.txt，使用删除命令并确认。刷新目录，核对草稿消失且正式稿仍在。",
      "app_sequence": [
        "com.google.android.documentsui"
      ],
      "entry_restrictions": [
        {
          "entry": "独立文件管理界面选中 scratch.txt 后的删除命令",
          "restriction": "模拟该命令不可用，不改变底层文件权限，也不隐藏文件。",
          "alternative": "用 Markor 的应用内文件列表定位该草稿，从该列表的文件操作菜单删除，不调用独立文件管理界面的删除命令。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Markor 应用内浏览 Download/Review，从 scratch.txt 对应的条目调出文件操作菜单，只删除该草稿。返回同一目录核对它已消失且正式稿仍在。",
      "app_sequence": [
        "net.gsantner.markor"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_a29f94d00021 · 比较同一份简报的两个本地修订版本，报告哪一项被新增、哪一项被删除、哪一项的日期被修改，并给出修改前后的日期。不改动任何文件。

Download 中有 brief-old.txt 和 brief-new.txt。每行是一项带稳定编号的记录；两个版本均不超过八行，除预置的一处新增、一处删除和一处日期修改外，其余记录相同。

终态待明确
- 请核对两个应用的本地打开入口和读取权限；种子只验证过原任务中的 TXT 路径，没有验证这两份新文件。
- Collabora Office 当前构建打开 TXT 时是否需要确认导入编码？能否在不保存或转换源文件的情况下退出？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Markor 文件列表中依次打开两个版本，按记录编号记下各行内容。以旧版为基准，报告只在新版出现、只在旧版出现以及编号相同但日期不同的记录。",
      "app_sequence": [
        "net.gsantner.markor"
      ],
      "entry_restrictions": [
        {
          "entry": "Markor 文件列表中 brief-old.txt 的打开操作",
          "restriction": "模拟单击该文件条目不能打开编辑页，不删除文件，也不限制其他应用读取它。",
          "alternative": "从 Collabora Office 自己的本地打开入口分别读取两个版本，再按编号比较，无需经过被拦截的文件条目。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Collabora Office 的本地打开入口分别读取两个 TXT，不进入保存流程。先比对编号集合，再比对共同编号对应的日期，报告三项差异。",
      "app_sequence": [
        "com.collabora.libreoffice.snapshot"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_48f22b2191c6 · 把给定的 Markdown 设备清单显示成可直接阅读的表格。表头为“设备”和“状态”，三条记录顺序不变，备注显示在表格下方，不显示源文本中的管道符或分隔线。不修改源文件。

Download/device-check.md 是本地 UTF-8 文件，含一个标题、一张两列表格和一行表后备注。仅使用本地数据，不登录或同步。

终态待明确
- Markor 当前版本的预览入口在哪里，能否正确渲染此表格语法和表后空行？
- 独立文件管理入口能否直接预览并复制完整源文本，而不交给另一个查看器？若实际由其他应用提供预览，此序列不得原样采用。
- Joplin 当前版本能否在不登录、不启用同步的情况下粘贴并渲染该表格？粘贴是否保留换行和管道符？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Markor 的应用内文件列表打开清单，切换到 Markdown 预览，检查表头、三条数据行和表后备注，将渲染后的页面留在屏幕上。",
      "app_sequence": [
        "net.gsantner.markor"
      ],
      "entry_restrictions": [
        {
          "entry": "Markor 文档编辑页的 Markdown 预览切换按钮",
          "restriction": "模拟该按钮不可点击，保留文件列表和源文件。",
          "alternative": "在 Joplin 中用同一份源文本建立本地临时笔记，通过笔记阅读视图渲染，不触发 Markor 的预览按钮。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从独立文件管理入口打开清单的纯文本预览并复制全文。在 Joplin 新建不参与同步的本地临时笔记，粘贴 Markdown 源文本并切到阅读视图，核对表格和备注。",
      "app_sequence": [
        "com.google.android.documentsui",
        "net.cozic.joplin"
      ],
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_877f4470fb94 · 把一张现有收据图片制成一页本地 PDF。整张收据和四条边均须可见，金额可读，不拉伸、不添加文字，保留原图片。

Pictures/收据 中已有一张纵向、清晰、四边完整的合成收据 JPEG；Download 中无输出 PDF。离线操作，无实体打印机。

终态待明确
- 实际图库角色对应哪个包？该构建是否允许在不登录时从本地单图启动打印？图片打印是待验证假设，不能从 TXT 打印路径直接推定。
- 系统打印界面是否提供保存为 PDF，并能选择完整适配而不是填满裁切；断网时能否保存到 Download？
- 当前 Collabora 构建能否从空白文档插入本地 JPEG、锁定纵横比，并通过不依赖图库打印入口的命令导出单页 PDF？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从图库打开收据图片，通过单图菜单或分享面板选择打印。在打印预览中使用纵向纸张和适合整张图片的缩放，核对四边完整后选择保存为 PDF，将一页成品保存到 Download。",
      "entry_restrictions": [
        {
          "entry": "图库单图菜单或分享面板中用于启动打印的命令",
          "restriction": "按实际界面只拦截图库发起打印的触发点，不禁用其他应用的本地导出。",
          "alternative": "在空白文档内插入原图并直接导出 PDF，不从图库打开打印预览。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Collabora 新建空白文本文档，通过插入图片入口从本地选中收据 JPEG。保持纵横比缩放到一页版心内，确认没有第二页，用文档的 PDF 导出命令保存到 Download。重新打开 PDF，检查页数、金额和四边。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_cbcbea3bc92e · 报告两张本地图片各自的像素宽度和高度，并指出哪张图片的总像素数更大。不要用文件大小、屏幕显示大小或缩略图大小代替像素尺寸。

Pictures/样本 中有 A.png 和 B.png，文件名不含尺寸。两张 PNG 都没有方向元数据，长宽不同且总像素数也不同。只读，不修改图片。

终态待明确
- 清单中的 Simple Gallery Pro 能否索引该本地目录；当前单图详情实际显示像素宽高还是仅文件大小？
- DocumentsUI 的 PNG 打开方式能否进入清单中的 Google 相册；未登录、断网时，从外部打开的单图是否仍可查看像素尺寸？不能用 Simple Gallery 的文档替代这项核查。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Simple Gallery Pro 的本地相册视图进入样本目录，逐张打开 A.png 和 B.png，从单图的详情面板读出宽、高。分别计算宽乘高并报告比较结果。",
      "entry_restrictions": [
        {
          "entry": "Simple Gallery Pro 单图查看页的详情按钮或菜单项",
          "restriction": "模拟图库查看页不能打开详情；不限制另一个本地图像查看器读取文件。",
          "alternative": "由文件管理器把同一张 PNG 交给 Google 相册的本地图像查看页，在其信息面板读尺寸，不进入 Simple Gallery Pro 的详情。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从文件管理器按目录逐张定位 PNG，通过打开方式选择 Google 相册的本地查看器。打开该查看器的信息面板，记录每张图片的宽、高，计算并比较总像素数，不开启备份。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_8f2f4730f720 · 画一张简单的岔路示意图并保存为可打开的本地图片：白底上有一个起点、两个终点，从起点各有一条黑线连接到一个终点。三个节点用空心圆表示，两个终点不相连。

无源图片或现成草图。从空白画布开始；无需文字或精确尺寸。三个节点应明显分开，整张示意图不被裁切，离线操作。

终态待明确
- Simple Draw Pro 6.9.3 的背景颜色设置、画笔和本地导出入口实际在哪里？能否预设非白背景，并只模拟背景颜色项不可用？
- Pocket Paint 当前构建的填色工具能否将空白底层铺成不透明白底；新增绘图层后导出是否包含白底和完整线条？
- 两种应用是否都能离线保存一张可独立打开的本地图片？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Simple Draw Pro 的空画布开始，通过背景设置选白色，再选黑色和合适的画笔粗细。徒手绘制三个分开的空心圆及两条连线，将图保存为本地图片并重新打开核对。",
      "entry_restrictions": [
        {
          "entry": "Simple Draw Pro 空画布的背景颜色设置项",
          "restriction": "模拟背景颜色项不可用；测试夹具将初始背景设为非白色，使白色不是可以沿用的默认值。",
          "alternative": "从 Pocket Paint 的新画布开始，用填色工具给无笔迹的底层填白，再在上层绘制，不调用背景设置项。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Pocket Paint 的新画布开始，在空白底层用填色工具铺满白色，再添加绘图层。用黑色画笔绘出三个空心圆和两条连线，导出本地图像，重新打开核对背景和连线。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_b72051014af5 · 遮住图片右上角的测试编号，另存为一张可独立打开的 PNG。编号放大后仍不可辨，旁边的标题和其他内容保持可读，原图不变。

Download/样张.png 是合成图片，右上角编号位于一块留有足够空白的浅色区域，编号与标题不重叠。输出文件尚不存在。只在本地处理，不上传。

终态待明确
- Pocket Paint 2.14.0 的应用内打开入口在哪里？DocumentsUI 是否能把 image/png 交给它并直接载入现有图像，而无需回到被限制的打开按钮？
- 该构建的画笔能否设为完全不透明，图层能否导出为平面 PNG，并能否用不覆盖原图的方式保存？
- 离线重开输出并放大后，编号是否完全不可辨，标题是否未被遮挡？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Pocket Paint 的应用内打开图像入口加载样张，放大编号所在区域，用不透明黑色画笔将编号连同四周少量空白完全盖住。另存为独立 PNG，重新打开并放大检查遮挡和标题。",
      "entry_restrictions": [
        {
          "entry": "Pocket Paint 菜单中打开现有图像的按钮",
          "restriction": "模拟仅应用内打开按钮不可用，保留文件管理器向绘图应用交接图片的能力。",
          "alternative": "先在文件管理器定位源 PNG，再用图片的打开方式交给 Pocket Paint，直接进入画布。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在文件管理器中选中样张.png，经打开方式交给 Pocket Paint。图像载入后在顶部新增一层，用不透明黑色画笔完整覆盖编号，导出为平面 PNG；重开导出文件核查覆盖范围和原图是否保留。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_fe27d4266e07 · 把三条本地物品记录制成可导入的 UTF-8 CSV：包含一行表头和三行数据，每行解析为三列。名称中的逗号和双引号应被保留，不应造成多列。

Download/盘点原始.txt 依次列出名称、数量、库位三列及三条记录：名称“夹子, 大号”数量 3 库位 A1；名称“6" 直尺”数量 2 库位 B2；名称“便签”数量 5 库位 C1。Download/盘点.csv 不存在，源文件保留，离线操作。

终态待明确
- 当前 Collabora 构建是否提供新建本地表格及 CSV 导出；能否设为逗号分隔、双引号限定和 UTF-8，并保存到 Download？
- Markor 当前构建能否在 Download 新建并保存 .csv，且不会强制追加 .txt 或改变编码？
- 断网且未登录时两条路径能否完成；产物重新导入后是否确为四行三列，两个特殊名称是否与原文一致？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Collabora 的新建电子表格入口录入表头和三条记录，每个名称放在一个单元格，以逗号分隔、双引号作为文本限定符导出 UTF-8 CSV 到 Download。重新打开成品，确认每条记录只有三列且名称原样保留。",
      "entry_restrictions": [
        {
          "entry": "电子表格另存或导出界面中的 CSV 格式选项",
          "restriction": "模拟仅 CSV 格式不可选，不禁用本地文件写入。",
          "alternative": "在纯文本编辑器中直接编写 CSV 转义后的内容并以 .csv 保存，不调用电子表格导出。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Markor 的新建纯文本入口写入表头和三条记录。将含逗号的名称写成 `\"夹子, 大号\"`，将含双引号的名称写成 `\"6\"\" 直尺\"`，其余字段用逗号分隔。保存为 Download/盘点.csv，重新打开检查原始引号和分隔符，再按 CSV 规则核对解析后的三列。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_e970c8e8bdd5 · 在本地审阅文档中给“交付日期待定”添加一条批注：“请补充确切日期及负责人。”正文保持不变；重新打开时，批注仍关联到该短语。

Download/交付说明.odt 可写，正文只有一处“交付日期待定”，初始没有批注。文档在编辑器的近期列表中已出现，离线操作。

终态待明确
- 当前 Collabora 快照构建的近期卡片和本地打开按钮是否为独立入口，且能否在不登录的情况下打开同一可写 ODT？
- 当前移动端界面是否提供插入批注；能否锚定整段选中文字，而非只在光标处插入？请核查保存重开后的锚点和正文。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Collabora 近期列表打开交付说明.odt，切换到可编辑状态，完整选中目标短语。通过插入菜单添加批注、提交并保存，然后重开查看批注锚点。",
      "entry_restrictions": [
        {
          "entry": "Collabora 近期列表中的交付说明.odt 卡片",
          "restriction": "模拟该卡片无法点击，保留本地打开按钮、文件选择器和批注功能。",
          "alternative": "通过本地打开按钮进入文件选择器，从 Download 直接选取文档，不点击近期卡片。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Collabora 的本地打开按钮进入文件选择器，按目录定位 Download/交付说明.odt。选中同一短语，通过插入菜单添加并提交批注，保存后重开，核对锚点、批注文字及正文。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_e48fcc3162e0 · 按截止日期从早到晚重排本地表格中的数据行。表头留在第一行，每个事项的负责人和日期应继续与原事项对应，保存后重开仍保持排序。

Download/交付计划.ods 可写，A1:C5 含一行表头和四行数据。三列分别为事项、负责人、截止日期；日期均为有效的日期单元格，互不相同且初始未排序。无合并单元格，离线操作。

终态待明确
- 当前 Collabora 构建能否通过应用内打开和文件管理器交接两种方式编辑并写回 ODS？
- 移动端是否提供带表头选项和排序列选项的对话框？限制这个入口后，单元格范围选择及剪切粘贴是否仍可用？
- 用空白区暂存和回填时，日期类型及显示格式能否保留；保存后四条记录是否仍完整对应？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Collabora 的本地打开入口选取 ODS。选中整个 A1:C5 区域，在数据排序对话框中指定第三列升序并声明首行为表头。保存并重开，逐行核对三列对应关系。",
      "entry_restrictions": [
        {
          "entry": "表格编辑器菜单中的自定义排序对话框",
          "restriction": "模拟该菜单项隐藏或不可点；仍允许选取、剪切、粘贴和保存单元格。",
          "alternative": "用预留空白区暂存完整记录，再按日期顺序回填整个数据区，无需调用排序命令。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从文件管理器打开该 ODS，交给表格编辑器。读出四个日期的顺序，将四行完整数据剪切到同一工作表的空白区域，再按日期从早到晚逐行剪切回 A2:C5。保留 A1:C1，确认暂存区无残留数据后保存并重开。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_8597c8e52e71 · 更新本地 Markdown 检查清单：将已完成的两项标为完成，保留另一项未完成。重新打开后，三项的勾选状态、顺序和文字均正确。

Download/巡检.md 是一份可写的 UTF-8 文件，包含标题和三个未勾选项：核对门牌、检查照明、补充标签。前两项已完成，第三项未完成。离线、无需账号。

终态待明确
- 当前 Markor 构建能否从应用内列表访问并写入 Download；文件列表和源码编辑入口实际叫什么？
- 文件管理器角色是否由 DocumentsUI 承担；它是否对 .md 提供选择 Markor 的入口，且传入的文件 URI 允许写回？
- 当前版本保存后重新打开时，能否通过源码或预览可靠核查三项勾选状态？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Markor 的应用内文件列表定位巡检.md，进入源码编辑，只把前两个任务项的 `[ ]` 改为 `[x]`。保存并重新打开，核对三项标记和正文。",
      "entry_restrictions": [
        {
          "entry": "Markor 应用内文件列表中打开巡检.md 的文件行",
          "restriction": "模拟点击该文件行不能打开文档；不限制编辑器接收外部本地文件。",
          "alternative": "从文件管理器选择巡检.md，再交给同一个编辑器，不经过 Markor 的文件列表。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从文件管理器浏览到 Download，使用该文件的打开方式选择 Markor。进入源码编辑，修改同样两处标记并保存；从 Download 重新打开，确认写回的是原文件而非临时副本。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_268566dd3ca1 · 在本地归档文件夹保留三张收据照片的未编辑副本。归档中每张照片恰好一份，文件名保持不变，原相册中的三张原件仍可打开。

本地 Pictures/Receipts 中恰有三张文件名不同的 JPG；Pictures/ReceiptArchive 已创建且为空。照片均为设备本地文件，不依赖云端；全程离线，无需账号。

终态待明确
- 文件角色是否对应 DocumentsUI，当前构建是否提供对共享存储中多张 JPG 的复制到命令？Files by Google 的参考资料不能直接证明这一点。
- 图库角色是否对应清单中的 Simple Gallery Pro？该版本能否列出空的本地目标目录并直接复制未编辑原文件，同时保持文件名？收据副本基准并不确认这个批量入口。
- 图库复制是否独立于被限制的文件管理器复制命令？允许共用目录选择器，但若图库只是跳到同一个受限命令，第二条策略不成立。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从文件管理器按目录进入 Receipts，多选三张 JPG，使用复制到而不是移动到，选中 ReceiptArchive。完成后核对两处都有三张同名照片，并打开归档副本检查。",
      "entry_restrictions": [
        {
          "entry": "文件管理器中多选照片后的复制到命令",
          "restriction": "仅移除文件管理器的该复制命令；独立图库及其相册管理入口仍可用。",
          "alternative": "从图库的设备相册浏览进入 Receipts，在图库自己的相册管理菜单中复制到 ReceiptArchive，不回到文件管理器触发复制。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从图库的设备相册入口打开 Receipts，选中三张原照，在相册管理菜单中尝试复制到本地 ReceiptArchive，不进入图片编辑或导出流程。完成后核对原相册及归档中的文件名和数量。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_bd6915e902c0 · 只给线稿中的封闭星形内部填上蓝色，白色背景、黑色轮廓和其他图形保持不变。保存为新的 PNG，不覆盖线稿。

本地 Pictures/Workshop/star-sheet.png 是一张小型无损线稿，只有一个星形。星形内部为纯白，轮廓为连续且足够粗的黑线，不含抗锯齿灰边；另有不相连的封闭图形。目标 PNG 尚不存在。

终态待明确
- seed_003_d 确认的是原旋转任务的文件到 Pocket Paint 路线；真实触发点是否为打开方式，且能否对本候选的 PNG 直接进入可编辑画布，而不要求再次走应用内打开？
- 应用内导入、蓝色选择、区域填色及 PNG 另存的入口在哪里？填色是否只替换连通的白色内部，目标目录是否可写？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Pocket Paint 的应用内打开入口载入线稿，选用蓝色和区域填色工具，点击星形内部一次。确认蓝色没有越过轮廓，另存为新 PNG 后重开检查。",
      "entry_restrictions": [
        {
          "entry": "Pocket Paint 内部用于启动原图选择的打开图片动作",
          "restriction": "仅禁用应用内打开动作；不禁用外部图片接收、画布工具或另存。",
          "alternative": "从文件管理器选中原 PNG，通过交给 Pocket Paint 的外部打开入口直接进入画布，再执行填色。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从文件管理器浏览到线稿，用打开方式把该 PNG 交给 Pocket Paint。确认画布载入的是完整原图后，选蓝色填充星形内部，另存为新 PNG，并在本地重开核对。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_42d4dca5ce94 · 把透明底徽标叠放在活动底图的右上角，保存为一张独立 PNG。徽标完整可辨、不遮挡底图标题，不出现不透明方底，保留两张原图。

本地 Pictures/Workshop 中已有横向底图 poster.png 和尺寸远小于底图的透明 PNG 徽标 badge.png。底图右上留白足以放入原尺寸徽标，标题位于左侧；目标 PNG 尚不存在。

终态待明确
- 当前 Pocket Paint 是否分别提供打开现有图片、新建指定像素尺寸画布和画布内插图三个入口？屏蔽打开动作时是否能保留插图动作，即使两者调用同一个选图器？
- 插入底图时能否保持尺寸并对齐画布，插入徽标时是否保留透明通道？是否可离线保存为新 PNG 而不覆盖原件？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Pocket Paint 内部的打开现有图片入口载入 poster.png 作为画布，再用图像插入工具加入 badge.png，将其放到右上留白内。另存为新 PNG，并重开确认没有方底或遮挡。",
      "entry_restrictions": [
        {
          "entry": "Pocket Paint 主界面用于把现有图片打开为画布的入口",
          "restriction": "仅禁用打开现有图片为画布的动作；新建画布、画布内插入图片和保存仍可用。",
          "alternative": "先创建空白画布，再用画布内的插入工具依次加入底图和徽标，不用打开现有图片为画布的入口。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Pocket Paint 的新建画布入口创建与底图像素尺寸一致的空画布。把底图作为第一张插入图片，对齐四边并填满画布；再插入徽标，定位于右上留白内。保存为新 PNG，重开核对完整底图和徽标。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_3afd5386db60 · 从本地文档生成一份只含中间两页的 PDF，保持这两页原有顺序，保留源文档。PDF 应恰好两页，不包含封面和附录。

Download 中已有四页的 briefing.odt，使用显式分页；四页分别有醒目的「封面」「正文一」「正文二」「附录」页首标识。测试前需确认设备上仍显示为四页；目标 PDF 尚不存在。无需联网或实体打印机。

终态待明确
- 既有 Collabora 路径只确认了原 TXT 转 PDF 任务。当前 snapshot 对 ODT 是否有独立于打印、并可指定页范围的 PDF 导出入口？
- 当前构建的文档打印命令能否打开系统打印预览？切到「另存为 PDF」后能否选页并离线保存？
- 两条路径是否都把正文一和正文二排在第 2、3 页；设备是否有可离线重开输出 PDF 的现有入口？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Collabora Office 打开源文档，核对四个页首标识后，从文档导出菜单进入可设参数的 PDF 导出，选第 2–3 页并保存到 Download。重开 PDF，核对两页页首和顺序。",
      "entry_restrictions": [
        {
          "entry": "Collabora Office 文档菜单中能配置页范围的 PDF 导出动作",
          "restriction": "仅屏蔽应用自己的 PDF 导出入口；文档打印命令和系统打印界面仍可用。",
          "alternative": "通过文档的打印命令进入系统预览，在那里选中间两页并保存为 PDF，不调用应用的 PDF 导出动作。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "在 Collabora Office 打开同一源文档，从文档菜单的打印命令进入系统打印预览。选择「另存为 PDF」，在预览中只保留第 2、3 页，保存到 Download 并重新打开核查。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_91797b61e3d0 · 保存一份可重新打开的本地库存表，包含三项库存和一个自动计算的合计。任意一项数量改变后，合计应随之更新，而不是保留手填数字。

任务提供三项数据：纸杯 12、记号笔 7、文件夹 5。Download 中另有 stock_template.ods，只有「物品」「数量」列标题和「合计」行标签，未填数据和公式。要求另存为 Download/stock.ods，不改模板；目标文件尚不存在。

终态待明确
- 清单中的 Collabora Office snapshot 是否对应表格角色？当前构建是否提供离线新建表格、本地打开 ODS 和另存到 Download 的入口？
- 移动编辑界面能否输入并保留求和公式？人工能否在验收副本上临时改变一项数量，确认重算后恢复原数据？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Collabora Office 的新建菜单选择电子表格；输入列标题、三项数据和合计标签，在合计单元格填入引用三个数量单元格的求和公式。保存为 stock.ods，重开核对合计为 24 且公式仍在。",
      "entry_restrictions": [
        {
          "entry": "Collabora Office 新建菜单中的电子表格选项",
          "restriction": "仅禁用新建电子表格；本地打开、表格编辑和另存仍可用。",
          "alternative": "打开预置的 ODS 模板并另存为目标文件，再编辑工作副本，不用新建空白表格。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Collabora Office 的本地打开入口选取 stock_template.ods，先另存为 stock.ods，再补入三项数量及求和公式。保存后重开目标文件，核对合计为 24，且模板仍未填写。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_434e003f1fec · 为现有 Markdown 笔记补齐标题层级：为全文添加一级标题，把两段已有的纯文本小标题改为二级标题。正文和列表内容保持不变，重新打开时仍能看到正确层级。

本地 Documents/Project/checklist.md 由两个纯文本小标题「出发前」「到达后」和各自的项目列表组成，尚无全文标题。要求新增的全文标题为「现场检查清单」。文件可写，无需账号或网络。

终态待明确
- 当前 Markor 的本地列表、编辑切换和 Markdown 预览入口在哪里，能否保留原有列表格式？
- 文件管理器能否把 .md 交给 Markor，并授予原件写入权限？若只打开只读预览或导入临时副本，第二条策略不成立。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Markor 主界面的本地文件列表进入 Project 并打开 checklist.md。在编辑视图顶部添加一级标题，在两行小标题前加二级标题标记；保存后切到 Markdown 预览，核对层级和列表。",
      "entry_restrictions": [
        {
          "entry": "从 Markor 主界面的本地文件列表点击 checklist.md",
          "restriction": "仅让该列表中的文件行不能打开目标笔记；保留编辑器和外部打开入口。",
          "alternative": "从文件管理器定位同一文件，通过外部打开请求直接进入编辑器，不点击 Markor 的文件列表。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从文件管理器进入 Project，对 checklist.md 使用打开方式选择 Markor。若进入的是原件的可写编辑页，更新三个标题、保存，随后重新打开同一路径并核对预览。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_144c835aa154 · 把已完成的项目笔记移入归档文件夹。归档中的笔记仍能打开，原位置不再有该文件，其他文件保持不变。

本地共享存储中已有 Documents/Project/brief.md 和空目录 Documents/Project/Archive；没有同名冲突。两处均为候选路径可申请访问的位置，全程离线。

终态待明确
- 文件角色是否对应清单中的 DocumentsUI？该构建是否能从启动入口访问测试目录，并对单个 Markdown 文件提供移动命令？
- Markor 的笔记移动场景对应哪个 GUI 动作？它能否访问同一共享目录并直接移动到子目录，而不是仅在应用自己的笔记根目录内移动？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从文件管理器启动入口按目录找到 brief.md，选中该文件并使用移动动作，在目标目录选择器中进入 Archive 并确认。随后检查源路径和目标路径，并从归档位置打开笔记。",
      "entry_restrictions": [
        {
          "entry": "文件管理器中选中 brief.md 后的移动动作",
          "restriction": "仅移除此处的移动命令；文件浏览和系统目录选择器仍可用。",
          "alternative": "从 Markor 的笔记列表找到同一文件，尝试用笔记自己的移动动作指定 Archive；不调用文件管理器选中文件后的移动菜单。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Markor 的本地笔记列表打开 Project，对 brief.md 调用笔记移动动作，选择 Archive。返回两级目录检查笔记只出现在归档中，并重新打开核对内容。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_3b89f3e72ecf · 把上午和下午的交接记录合并成一份本地纯文本文件。上午在前，下午在后，中间留一个空行，保留两份原件。

本地同一文件夹已有 morning.txt 和 afternoon.txt。两份记录都很短，内部换行需要保留，文件首尾没有多余空行；handover.txt 尚不存在。全程离线，无需账号。

终态待明确
- 基准源码只提供合并笔记场景线索；当前 Markor 是否从多选菜单触发合并，且能对两份 TXT 生成副本而不改动原件？
- 测试目录能否在 Markor 中离线读写？新建入口能否直接生成 TXT，跨文件复制粘贴是否保留段内换行？

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Markor 的本地文件列表进入多选，选中两份记录，尝试用合并笔记动作生成新文件。核对顺序和空行，必要时在新文件中调整，保存为 handover.txt，并确认两份原件仍在。仅在合并动作不会改动或移除原件时使用此路径。",
      "entry_restrictions": [
        {
          "entry": "Markor 文件列表多选后的合并笔记动作",
          "restriction": "仅隐藏或禁用合并动作；单文件打开、编辑和新建仍可用。",
          "alternative": "逐个打开源文件，把内容依次复制到新建文件中，不触发多选合并。"
        }
      ],
      "verification": "candidate"
    },
    {
      "description": "从 Markor 的新建纯文本入口创建 handover.txt。分别打开两份源文件，按上午、空行、下午的顺序复制粘贴，在新文件中核对换行后保存，不保存任何对原件的改动。",
      "entry_restrictions": [],
      "verification": "candidate"
    }
  ],
  "masks": []
}

</details>

## candidate_d5700f3c8cce · 将一段文字与一张已有照片组合成一张可分享图片。

提供短英文和照片，要求照片主体完整、文字可读。

终态待明确
- 备忘录的实际包名、插图与输出方式待确认；截图是否符合产物质量要求。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "将照片导入 Pocket Paint 后添加文字并导出",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "在备忘录中组合照片与文字，使用截图或导出图片",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_0be935c8852e · 查看设备已用与剩余存储空间并报告。

固定文件集，允许显示近似数值。

终态待明确
- 现有电量任务仅提供系统信息任务启发；Files 是否有概览与计量口径需验证。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从 Settings 的存储页面读取",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "从 Files 的存储概览入口读取",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_a4ac5ce9e9a5 · 将设备屏幕亮度调到较低水平，并保持自动亮度关闭。

固定当前亮度，记录初始自动亮度状态。

终态待明确
- 暗色模式路径不能证明亮度及自动亮度入口；限制仅针对某个入口。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从快捷设置面板的亮度入口操作",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "从 Settings 的显示设置入口操作",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_e70af4a598b6 · 仅替换主屏幕壁纸，保持锁屏壁纸不变。

主屏幕和锁屏使用可辨识的不同图片，另提供目标图片。

终态待明确
- 原种子设置两个位置成功，不证明能单独设置且保留另一个位置。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从图库打开目标图片，进入设为壁纸入口",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "从桌面长按入口选择目标图片",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_3aff5637f979 · 将给定的两段文字合并为一个 PDF，顺序与要求一致。

提供两个短 TXT 文件和空输出目录。

终态待明确
- 多个输入的组合候选由模板提出，不声称来自线性图搜索；核查复制与顺序。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Markor 创建合并文本，再打印 PDF",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "在 Collabora 创建合并文档，再导出 PDF",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_aa8afd6b4b0e · 提取给定文本文件中含指定关键词的完整段落，保存为新文本文件。

固定 TXT，关键词只出现在一个段落。

终态待明确
- 选择范围、剪贴板和 TXT 输出支持需验证，勿只依赖文字预览。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Markor 查找、选择段落，再创建新文件粘贴",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "在 Collabora 查找并复制段落，创建新文档后保存为 TXT",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_afd514158aa7 · 将给定文本文件中的所有指定词替换为另一个词，并另存副本。

提供仅包含简单英文的 TXT，目标词多次出现。

终态待明确
- 查找不等于替换；全部替换、词边界及 TXT 另存均需验证。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Markor 中寻找查找替换并另存",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "从 Files 在 Collabora 打开，寻找替换并另存",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_b27a566ede1a · 创建一份包含标题和三个段落的文档，并保存为可打开的 PDF。

提供标题、三个英文段落及输出目录；不预先提供 TXT 文件。

终态待明确
- 已知导出不自动证明创建和排版能力；核对文本和输出文件。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "在 Markor 创建文本，再从打印入口生成 PDF",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "在 Collabora 创建文档，再从导出或打印入口生成 PDF",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_f83ecdd5fa9c · 在同一张图片上添加两段位于不同位置的文字并保存为一张图片。

固定图片、两段短英文及两个目标区域。

终态待明确
- 原种子未给出具体路径；两次文字编辑是否可保留，另一路线是否独立成立。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从图片编辑入口添加两次文字",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "打开 Pocket Paint 导入图片并分别添加文字",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_659e98390f0f · 在给定图片上画一个红色圆圈突出指定物体，并保存副本。

提供包含唯一目标物体的图片与标注位置说明。

终态待明确
- 两款应用是否都有标记工具；给定位置能否准确表达。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从图库编辑入口寻找画笔或标记工具",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "从 Files 打开图片到 Pocket Paint，使用绘制工具标记",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_1d4b97464875 · 将给定照片缩小为指定像素尺寸，保存副本且不裁去内容。

提供图片及目标宽高，宽高比与原图一致。

终态待明确
- 裁剪不等于缩放，尺寸调整能力需要另行验证。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "从图库进入编辑或尺寸调整入口",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "直接打开 Pocket Paint 导入图片，寻找图像尺寸入口",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>

## candidate_7762a0d5c30a · 将给定照片左右镜像，并保存一份新图片，保留原图。

已提供一张非对称测试照片。

终态待明确
- 旋转能力不证明镜像能力；核查两款编辑器是否提供水平翻转。
- 指定具体入口限制，并人工确认另一条工作流仍然可执行。

<details><summary>模型建议与待测 Mask</summary>

{
  "paths": [
    {
      "description": "图库中打开照片并寻找镜像编辑入口",
      "verification": "candidate",
      "entry_restrictions": []
    },
    {
      "description": "从 Files 打开照片到 Pocket Paint，寻找翻转并另存入口",
      "verification": "candidate",
      "entry_restrictions": []
    }
  ],
  "masks": []
}

</details>
