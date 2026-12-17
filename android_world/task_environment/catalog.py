"""Display names and short descriptions for launcher packages on AndroidWorldAvd."""

APPS = {
    "org.videolan.vlc": ("VLC", "播放本地视频和音频，管理播放列表。"),
    "net.osmand": ("OsmAnd", "浏览离线地图，搜索地点和坐标。"),
    "com.collabora.libreoffice.snapshot": ("Collabora Office", "打开和编辑文档、电子表格和演示文稿。"),
    "org.catrobat.paintroid": ("Pocket Paint", "绘画和编辑图像，支持画笔和图层。"),
    "net.gsantner.markor": ("Markor", "编辑本地文本、Markdown 和待办事项。"),
    "net.cozic.joplin": ("Joplin", "创建、整理和搜索笔记。"),
    "org.tasks": ("Tasks.org", "创建任务和提醒。"),
    "com.arduia.expense": ("Pro Expense", "记录收支。"),
    "com.flauschcode.broccoli": ("Broccoli", "整理食谱。"),
    "com.simplemobiletools.gallery.pro": ("Gallery", "浏览、管理照片和视频。"),
    "com.simplemobiletools.draw.pro": ("Draw", "绘画并保存图像。"),
    "com.simplemobiletools.calendar.pro": ("Simple Calendar", "查看日历和管理事件。"),
    "com.simplemobiletools.smsmessenger": ("Simple SMS Messenger", "收发短信。"),
    "com.dimowner.audiorecorder": ("Audio Recorder", "录音并播放录音文件。"),
    "code.name.monkey.retromusic": ("Retro Music", "浏览本地音乐和编辑播放队列。"),
    "de.dennisguse.opentracks": ("OpenTracks", "记录运动轨迹。"),
    "com.google.android.documentsui": ("Files", "浏览、复制、移动和打开文件。"),
    "com.android.chrome": ("Chrome", "访问网页和搜索。"),
    "com.android.camera2": ("Camera", "拍照和录像。"),
    "com.android.settings": ("Settings", "查看和修改系统设置。"),
    "com.google.android.apps.docs": ("Drive", "浏览和管理云端文件。"),
    "com.google.android.apps.maps": ("Google Maps", "查看地图和搜索地点。"),
    "com.google.android.apps.messaging": ("Messages", "收发和管理短信。"),
    "com.google.android.apps.photos": ("Photos", "查看和整理照片与视频。"),
    "com.google.android.apps.youtube.music": ("YouTube Music", "浏览和播放音乐。"),
    "com.google.android.calendar": ("Google Calendar", "管理日历和事件。"),
    "com.google.android.contacts": ("Contacts", "管理联系人。"),
    "com.google.android.deskclock": ("Clock", "设置闹钟、计时器和秒表。"),
    "com.google.android.dialer": ("Phone", "拨号和查看通话记录。"),
    "com.google.android.gm": ("Gmail", "收发电子邮件。"),
    "com.google.android.youtube": ("YouTube", "查找和播放视频。"),
    "com.google.android.googlequicksearchbox": ("Google", "搜索网页和设备内容。"),
    "com.android.stk": ("SIM Toolkit", "访问 SIM 卡服务。"),
    "ca.zgrs.clipper": ("Clipper", "提供剪贴板访问。"),
    "com.example.androidworld": ("AndroidWorld", "实验环境辅助应用。"),
    "com.google.androidenv.miniwob": ("MiniWoB", "打开内置网页交互任务。"),
}


def render(packages, mode):
    if mode == "none":
        return ""
    lines = []
    for pkg in sorted(packages):
        name, detail = APPS.get(pkg, (pkg, ""))
        line = f"- {name} ({pkg})" if name != pkg else f"- {pkg}"
        if mode == "descriptions" and detail:
            line += " " + detail
        lines.append(line)
    return "本机应用清单\n" + "\n".join(lines)
