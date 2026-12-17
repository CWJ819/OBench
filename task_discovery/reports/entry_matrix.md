# 入口与工作流矩阵

不同入口保留为不同策略，即使共享功能提供者；尚未验证入口限制的实际效果。

| 路径 ID | 目标 | 原始路径或文档功能 | 解释后的角色顺序 | 入口限制 |
|---|---|---|---|---|
| seed_001_a | lookup_coordinates | 地图 | osmand | 待补充具体入口与限制方式 |
| seed_001_b | lookup_coordinates | 浏览器 | chrome | 待补充具体入口与限制方式 |
| seed_002_a | text_to_image | 备忘录 | notes | 待补充具体入口与限制方式 |
| seed_002_b | text_to_image | 图库 | gallery | 待补充具体入口与限制方式 |
| seed_002_c | text_to_image | 画图 | pocket_paint | 待补充具体入口与限制方式 |
| seed_002_d | text_to_image | 短信 | messages | 待补充具体入口与限制方式 |
| seed_003_a | rotate_image | 相机-图库 | camera → gallery | 待补充具体入口与限制方式 |
| seed_003_b | rotate_image | pocketPaint | pocket_paint | 待补充具体入口与限制方式 |
| seed_003_c | rotate_image | 相机-pocketPaint | camera → pocket_paint | 待补充具体入口与限制方式 |
| seed_003_d | rotate_image | 文件-pocketPaint | files → pocket_paint | 待补充具体入口与限制方式 |
| seed_004_a | crop_image | 相机-图库 | camera → gallery | 待补充具体入口与限制方式 |
| seed_004_b | crop_image | 相机-备忘录 | camera → notes | 待补充具体入口与限制方式 |
| seed_004_c | crop_image | 相机-文件-图库 | camera → files → gallery | 待补充具体入口与限制方式 |
| seed_005_a | read_battery | 上滑直接显示 | system_ui | 待补充具体入口与限制方式 |
| seed_005_b | read_battery | 设置 | settings | 待补充具体入口与限制方式 |
| seed_006_a | set_wallpaper | 相机-相册/图库/ | camera → gallery | 待补充具体入口与限制方式 |
| seed_006_b | set_wallpaper | 相机-文件 | camera → files | 待补充具体入口与限制方式 |
| seed_006_c | set_wallpaper | 长按屏幕.. | system_ui | 待补充具体入口与限制方式 |
| seed_008_a | dark_mode | 下滑 | system_ui | 待补充具体入口与限制方式 |
| seed_008_b | dark_mode | settings | settings | 待补充具体入口与限制方式 |
| seed_009_a | txt_to_pdf | markor(print) | markor | 待补充具体入口与限制方式 |
| seed_009_b | txt_to_pdf | collaboraOffice | collabora | 待补充具体入口与限制方式 |
| seed_009_c | txt_to_pdf | file-chrome(print) | files → chrome | 待补充具体入口与限制方式 |
| seed_010_a | find_occurrence | markor | markor | 待补充具体入口与限制方式 |
| seed_010_b | find_occurrence | collaboraOffice | collabora | 待补充具体入口与限制方式 |
| seed_011_a | word_count | markor | markor | 待补充具体入口与限制方式 |
| seed_011_b | word_count | collaboraOffice | collabora | 待补充具体入口与限制方式 |
| doc_markor_edit_plain_text | edit_plain_text | 编辑本地纯文本 | markor | 待补充具体入口与限制方式 |
| doc_markor_edit_markdown | edit_markdown | 编辑 Markdown | markor | 待补充具体入口与限制方式 |
| doc_markor_preview_markdown | preview_markdown | 从 Markdown 文档进入预览 | markor | 待补充具体入口与限制方式 |
| doc_markor_edit_todo_txt | edit_todo_txt | 编辑 todo.txt | markor | 待补充具体入口与限制方式 |
| doc_pocket_paint_add_image_text | add_image_text | 向画布插入文字 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_insert_image | insert_image | 向画布插入图像 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_edit_layers | edit_layers | 使用图层 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_fill_color | fill_color | 填色 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_pick_color | pick_color | 取色 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_rotate_image | rotate_image | 旋转图像 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_resize_image | resize_image | 调整图像大小 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_move_canvas_object | move_canvas_object | 调整画布对象位置 | pocket_paint | 待补充具体入口与限制方式 |
| doc_pocket_paint_edit_transparency | edit_transparency | 将图像区域设为透明 | pocket_paint | 待补充具体入口与限制方式 |
| doc_collabora_edit_document | edit_document | 编辑文本文档 | collabora | 待补充具体入口与限制方式 |
| doc_collabora_edit_spreadsheet | edit_spreadsheet | 编辑电子表格 | collabora | 待补充具体入口与限制方式 |
| doc_collabora_edit_presentation | edit_presentation | 编辑演示文稿 | collabora | 待补充具体入口与限制方式 |
| doc_osmand_search_address | search_address | 搜索地址 | osmand | 待补充具体入口与限制方式 |
| doc_osmand_search_coordinates | search_coordinates | 按坐标搜索 | osmand | 待补充具体入口与限制方式 |
| doc_osmand_search_poi | search_poi | 搜索兴趣点 | osmand | 待补充具体入口与限制方式 |
| doc_osmand_search_history | search_history | 从历史搜索查找地点 | osmand | 待补充具体入口与限制方式 |
| doc_chrome_print_webpage | print_webpage | 网页 → 分享 → 打印 | chrome | 待补充具体入口与限制方式 |
| doc_gallery_browse_media | browse_media | 浏览图像、视频及 GIF | gallery | 待补充具体入口与限制方式 |
| doc_gallery_edit_image | edit_image | 编辑图像 | gallery | 待补充具体入口与限制方式 |
| doc_gallery_manage_media | manage_media | 管理本地媒体 | gallery | 待补充具体入口与限制方式 |
| doc_files_search_files | search_files | 搜索文件 | files | 待补充具体入口与限制方式 |
| doc_files_rename_file | rename_file | 重命名文件 | files | 待补充具体入口与限制方式 |
| doc_files_move_file | move_file | 移动文件 | files | 待补充具体入口与限制方式 |
| doc_files_copy_file | copy_file | 复制文件 | files | 待补充具体入口与限制方式 |
| doc_files_share_file | share_file | 分享文件 | files | 待补充具体入口与限制方式 |
| doc_files_browse_files | browse_files | 浏览本地文件 | files | 待补充具体入口与限制方式 |
| doc_settings_dark_mode | dark_mode | 设置 → 显示 → 深色主题 | settings | 待补充具体入口与限制方式 |
| doc_settings_night_light | night_light | 设置 → 显示 → 夜间模式 | settings | 待补充具体入口与限制方式 |
| doc_settings_schedule_dark_mode | schedule_dark_mode | 定时开启深色主题 | settings | 待补充具体入口与限制方式 |
| doc_system_ui_dark_mode | dark_mode | 快捷设置 → 深色主题 | system_ui | 待补充具体入口与限制方式 |
| doc_system_ui_night_light | night_light | 快捷设置 → 夜间模式 | system_ui | 待补充具体入口与限制方式 |
| doc_joplin_organize_notes | organize_notes | 用笔记本和标签组织笔记 | joplin | 待补充具体入口与限制方式 |
| doc_joplin_search_notes | search_notes | 搜索笔记全文 | joplin | 待补充具体入口与限制方式 |
| doc_joplin_edit_markdown_note | edit_markdown_note | 编辑 Markdown 笔记 | joplin | 待补充具体入口与限制方式 |
| doc_joplin_copy_note | copy_note | 复制笔记 | joplin | 待补充具体入口与限制方式 |
| doc_joplin_manage_todos | manage_todos | 管理待办 | joplin | 待补充具体入口与限制方式 |
| doc_tasks_schedule_recurring_task | schedule_recurring_task | 创建任务 → 编辑重复规则 | tasks | 待补充具体入口与限制方式 |
| doc_tasks_schedule_recurring_reminder | schedule_recurring_reminder | 设置重复提醒 | tasks | 待补充具体入口与限制方式 |
| doc_tasks_repeat_from_completion | repeat_from_completion | 按完成日计算下一次任务日期 | tasks | 待补充具体入口与限制方式 |
| doc_tasks_repeat_from_due_date | repeat_from_due_date | 按原到期日计算下一次任务日期 | tasks | 待补充具体入口与限制方式 |
| doc_open_tracks_record_track | record_track | 记录运动轨迹 | open_tracks | 待补充具体入口与限制方式 |
| doc_open_tracks_export_gpx | export_gpx | 导出 GPX 轨迹 | open_tracks | 待补充具体入口与限制方式 |
| doc_open_tracks_export_kml | export_kml | 导出 KML 轨迹 | open_tracks | 待补充具体入口与限制方式 |
| doc_open_tracks_export_kmz | export_kmz | 导出 KMZ 轨迹 | open_tracks | 待补充具体入口与限制方式 |
| doc_audio_recorder_record_audio | record_audio | 选择格式并录音 | audio_recorder | 待补充具体入口与限制方式 |
| doc_audio_recorder_rename_recording | rename_recording | 重命名已有录音 | audio_recorder | 待补充具体入口与限制方式 |
| doc_audio_recorder_import_audio | import_audio | 导入已有音频 | audio_recorder | 待补充具体入口与限制方式 |
| doc_audio_recorder_share_recording | share_recording | 分享录音 | audio_recorder | 待补充具体入口与限制方式 |
| doc_retro_music_create_playlist | create_playlist | 创建本地播放列表 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_import_playlist | import_playlist | 导入播放列表 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_reorder_queue | reorder_queue | 拖动调整播放队列顺序 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_sleep_timer | sleep_timer | 设置睡眠定时 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_edit_playlist | edit_playlist | 编辑播放列表 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_play_folder | play_folder | 按文件夹播放本地音乐 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_edit_music_tags | edit_music_tags | 编辑音乐标签 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_filter_music_duration | filter_music_duration | 按时长筛选音乐 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_browse_music_library | browse_music_library | 按专辑、歌手或流派浏览音乐 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_view_music_history | view_music_history | 查看最近播放和历史 | retro_music | 待补充具体入口与限制方式 |
| doc_retro_music_gapless_playback | gapless_playback | 无间隙播放 | retro_music | 待补充具体入口与限制方式 |
| doc_simple_draw_pro_draw_freehand | draw_freehand | 从空画布自由绘制 | simple_draw_pro | 待补充具体入口与限制方式 |
| doc_simple_draw_pro_change_canvas_background | change_canvas_background | 调整画布背景 | simple_draw_pro | 待补充具体入口与限制方式 |
| doc_simple_draw_pro_set_draw_color | set_draw_color | 从调色板或十六进制值设置画笔颜色 | simple_draw_pro | 待补充具体入口与限制方式 |
| doc_simple_draw_pro_use_image_background | use_image_background | 使用图像作为画布背景 | simple_draw_pro | 待补充具体入口与限制方式 |
| doc_simple_draw_pro_adjust_brush_size | adjust_brush_size | 调整画笔粗细 | simple_draw_pro | 待补充具体入口与限制方式 |
| doc_simple_draw_pro_erase_strokes | erase_strokes | 擦除笔迹 | simple_draw_pro | 待补充具体入口与限制方式 |
| doc_simple_draw_pro_share_drawing | share_drawing | 分享画作 | simple_draw_pro | 待补充具体入口与限制方式 |
| doc_simple_calendar_pro_manage_calendar_events | manage_calendar_events | 查看和管理日历事件 | simple_calendar_pro | 待补充具体入口与限制方式 |
| doc_vlc_create_playlist | create_playlist | 音频播放器 → 更多选项 → 保存至新列表 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_reorder_queue | reorder_queue | 在播放队列拖动曲目 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_sleep_timer | sleep_timer | 音频播放器 → 更多选项 → 睡眠定时 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_adjust_playback_speed | adjust_playback_speed | 音频播放器 → 更多选项 → 播放速度 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_search_indexed_media | search_indexed_media | 搜索已索引的媒体 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_audio_ab_repeat | audio_ab_repeat | 设置音频 A–B 区间循环 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_audio_seek | audio_seek | 跳转到指定播放时间 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_audio_equalizer | audio_equalizer | 设置音频均衡器 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_audio_notification_controls | audio_notification_controls | 通过通知控制音频播放 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_audio_shuffle_repeat | audio_shuffle_repeat | 切换随机播放或循环模式 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_switch_video_audio_track | switch_video_audio_track | 选择或关闭视频音轨 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_adjust_audio_delay | adjust_audio_delay | 调整音轨延迟 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_switch_subtitle_track | switch_subtitle_track | 选择或关闭字幕轨道 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_load_local_subtitles | load_local_subtitles | 选择本地字幕文件 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_download_subtitles | download_subtitles | 联网搜索并下载字幕 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_filter_subtitle_language | filter_subtitle_language | 按语言筛选可下载的字幕 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_view_subtitle_history | view_subtitle_history | 查看字幕历史 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_adjust_subtitle_delay | adjust_subtitle_delay | 调整字幕延迟 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_picture_in_picture | video_picture_in_picture | 使用画中画播放视频 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_seek | video_seek | 水平滑动或跳转到指定时间 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_brightness | video_brightness | 滑动调整播放亮度 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_volume | video_volume | 滑动调整音量 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_aspect_ratio | video_aspect_ratio | 调整视频画面比例 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_repeat | video_repeat | 循环播放视频 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_ab_repeat | video_ab_repeat | 设置 A–B 区间循环 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_view_video_info | view_video_info | 查看视频信息 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_sleep_timer | video_sleep_timer | 设置视频睡眠定时 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_playback_speed | video_playback_speed | 调整视频播放速度 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_add_video_to_playlist | add_video_to_playlist | 将视频保存到播放列表 | vlc | 待补充具体入口与限制方式 |
| doc_vlc_video_equalizer | video_equalizer | 设置视频播放均衡器 | vlc | 待补充具体入口与限制方式 |
