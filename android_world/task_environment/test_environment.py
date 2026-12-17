import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import config
from .device import Device


class TaskEnvironmentTest(unittest.TestCase):
    def test_workspace_cannot_escape_through_link_or_parent(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            ws = root / "files"
            ws.mkdir()
            task = root / "task.json"
            cfg = json.loads(Path(__file__).with_name("example.json").read_text())
            cfg["workspace"] = {"local_path": "files"}
            task.write_text(json.dumps(cfg))
            self.assertEqual(config.load(task)["workspace"]["local_path"], str(ws))
            (ws / "link").symlink_to(task)
            with self.assertRaises(ValueError):
                config.load(task)
            (ws / "link").unlink()
            cfg["workspace"]["device_path"] = "/sdcard/Download/../Android/data"
            task.write_text(json.dumps(cfg))
            with self.assertRaises(ValueError):
                config.load(task)

    def test_snapshot_console_can_report_failure_on_exit_zero(self):
        dev = Device("adb", 5554)
        with patch("subprocess.run") as run:
            run.return_value.stdout = "KO: Snapshot save is skipped"
            run.return_value.stderr = ""
            run.return_value.returncode = 0
            with self.assertRaisesRegex(RuntimeError, "KO"):
                dev.call("emu", "avd", "snapshot", "save", "example")

    def test_failed_mask_restores_whole_avd(self):
        dev = Device("adb", 5554)
        with patch.object(dev, "restore") as restore, patch.object(dev, "inject"), patch.object(
            dev, "mask", side_effect=RuntimeError("mask failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "mask failed"):
                dev.prepare({"workspace": {}, "mask": {}})
            self.assertEqual(restore.call_count, 2)

    def test_interception_requires_system_confirmation(self):
        pkg = "org.videolan.vlc"
        dev = Device("adb", 5554)
        start = f"ActivityTaskManager: START u0 {{act=android.intent.action.VIEW cmp={pkg}/.StartActivity}} from uid 10085"
        displayed = "ActivityTaskManager: Displayed android/com.android.internal.app.SuspendedAppActivity: +300ms"
        with patch.object(dev, "call", return_value=start):
            self.assertFalse(dev.blocked_launches("0", [pkg]))
        with patch.object(dev, "call", return_value=start + "\n" + displayed):
            self.assertEqual(dev.blocked_launches("0", [pkg])[0]["caller_uid"], 10085)
