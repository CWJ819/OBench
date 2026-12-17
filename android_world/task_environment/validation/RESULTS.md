# 本机验证结果

2026-12-04，AndroidWorldAvd，Android 13。

- 已保存 before_task_environment 恢复快照和 androidworld_clean 基线。
- 用户 0 本机账户数为 0。安装包保留，三份 OBF 地图经 SHA-256 核对恢复。
- VLC 桌面和直接启动显示统一正文。
- 从 Files 打开真实 MP4，选择 VLC、Just once 后显示“应用暂时不可用”。系统日志确认 VIEW Intent 被拦截。
- 第二轮隐藏 VLC 后，名单与视频处理器列表均排除它。
- 第二轮旧 workspace、共享测试视频、OsmAnd 私有测试标记、系统设置修改均消失。
- Android 发起的代理 CONNECT/TLS 请求返回 Google generate_204 HTTP 204。
- 4 项自动化回归测试通过。

待验证项

- Chrome 实际加载 example.com 未通过，尚需定位首启界面或浏览器网络问题。
- 地图文件已恢复，但离线 geo Intent 停在搜索，尚未确认可绘制详细地图。
- free_run.py 的 task-config 已接入，尚未完成模型驱动端到端验收。

测试结束已恢复 androidworld_clean 桌面。基线目前应视为候选基线。
