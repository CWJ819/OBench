"""ADB operations for one AndroidWorldAvd. All Android shell arguments are quoted."""

import contextlib
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shlex
import subprocess
import time
import uuid
from urllib.parse import quote

from . import catalog, network

BASE = "androidworld_clean"
BACKUP = "before_task_environment"
PROTECTED = {
    "com.android.settings", "com.android.systemui", "com.example.androidworld",
    "com.google.androidenv.accessibilityforwarder", "ca.zgrs.clipper",
}


class Device:
    def __init__(self, adb, console_port):
        self.serial = f"emulator-{console_port}"
        self.adb = [str(Path(adb).expanduser()), "-s", self.serial]

    @contextlib.contextmanager
    def lease(self):
        path = Path("/tmp") / f"androidworld-{os.getuid()}-{self.serial}.lock"
        with path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Another task owns this AVD") from exc
            if self.call("emu", "avd", "name").splitlines()[0] != "AndroidWorldAvd":
                raise RuntimeError("Expected AndroidWorldAvd")
            if self.shell("am", "get-current-user") != "0":
                raise RuntimeError("Expected Android user 0")
            yield

    def call(self, *args, timeout=90):
        p = subprocess.run([*self.adb, *args], capture_output=True, text=True, timeout=timeout)
        output = p.stdout.strip()
        if p.returncode or any(line.startswith("KO:") for line in output.splitlines()):
            raise RuntimeError(f"ADB {args[0]} failed: {p.stderr.strip()} {output}")
        return output

    def shell(self, *args):
        return self.call("shell", shlex.join(args))

    def snapshots(self):
        return self.call("emu", "avd", "snapshot", "list")

    def has_snapshot(self, name):
        return re.search(rf"^\S+\s+{re.escape(name)}\s", self.snapshots(), re.M) is not None

    def save(self, name):
        if self.has_snapshot(name):
            raise ValueError(f"Snapshot already exists: {name}")
        self.home()
        self.shell("sync")
        self.call("emu", "avd", "snapshot", "save", name, timeout=180)
        if not self.has_snapshot(name):
            raise RuntimeError("Snapshot save was not confirmed")

    def restore(self, name=BASE):
        if not self.has_snapshot(name):
            raise ValueError(f"Missing snapshot: {name}")
        marker = "/data/local/tmp/aw-restore-" + uuid.uuid4().hex
        self.shell("touch", marker)
        self.call("emu", "avd", "snapshot", "load", name, timeout=180)
        end = time.monotonic() + 90
        while time.monotonic() < end:
            try:
                if self.shell("getprop", "sys.boot_completed") == "1":
                    if self.call("shell", f"if [ ! -e {marker} ]; then echo restored; fi") == "restored":
                        return
            except RuntimeError:
                pass
            time.sleep(1)
        raise RuntimeError("Snapshot restoration could not be verified")

    def home(self):
        self.shell("input", "keyevent", "KEYCODE_WAKEUP")
        self.shell("wm", "dismiss-keyguard")
        self.shell("input", "keyevent", "KEYCODE_HOME")
        home = self.shell("cmd", "package", "resolve-activity", "--brief", "-a", "android.intent.action.MAIN",
                          "-c", "android.intent.category.HOME").splitlines()[-1].split("/")[0]
        for _ in range(20):
            if self.foreground().startswith(home + "/"):
                return
            time.sleep(.25)
        raise RuntimeError("Home screen was not reached")

    def foreground(self):
        match = re.search(r"topResumedActivity=.*? u0 ([^ }]+)", self.shell("dumpsys", "activity", "activities"))
        return match.group(1) if match else ""

    def log_cursor(self):
        return self.shell("date", "+%s.%3N")

    def blocked_launches(self, cursor, packages):
        # A START line alone also occurs for successful launches. Pair it with
        # the system's actual dialog display before attributing an interception.
        logs = self.call("logcat", "-d", "-T", cursor, "-v", "epoch", "-s", "ActivityTaskManager:I")
        pending = None
        events = []
        for line in logs.splitlines():
            if "START u0 {" in line:
                match = re.search(r"cmp=([\w.]+)/[^ }]+", line)
                pending = None
                if match and match[1] in packages:
                    intent = re.search(r"act=([^ }]+)", line)
                    uid = re.search(r"from uid (\d+)", line)
                    pending = {"package": match[1], "intent": intent[1] if intent else None,
                               "caller_uid": int(uid[1]) if uid else None}
            elif pending and "Displayed android/com.android.internal.app.SuspendedAppActivity" in line:
                events.append(pending)
                pending = None
        return events

    def launchers(self):
        out = self.shell("cmd", "package", "query-activities", "--components", "--user", "0",
                         "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER")
        return {line.split("/")[0] for line in out.splitlines() if "/" in line}

    def mask(self, mask):
        pkgs = set(mask["packages"])
        initial = self.launchers()
        third_party = self.shell("pm", "list", "packages", "-3", "--user", "0")
        allowed = (initial | {p.removeprefix("package:") for p in third_party.splitlines()}) - PROTECTED
        for args in [("settings", "get", "secure", "default_input_method"),
                     ("cmd", "package", "resolve-activity", "--brief", "-a", "android.intent.action.MAIN",
                      "-c", "android.intent.category.HOME")]:
            component = self.shell(*args).splitlines()[-1]
            allowed.discard(component.split("/")[0])
        if not pkgs <= allowed:
            raise ValueError(f"Missing or protected launcher packages: {sorted(pkgs - allowed)}")
        hidden = mask["mode"] == "hidden"
        for pkg in sorted(pkgs):
            if hidden:
                result = self.shell("su", "0", "pm", "hide", "--user", "0", pkg)
                expected = "new hidden state: true"
            else:
                result = self.shell("pm", "suspend", "--user", "0", "--dialogMessage", mask["message"], pkg)
                expected = "new suspended state: true"
            if expected not in result:
                raise RuntimeError(f"Mask not applied to {pkg}: {result}")
        visible = self.launchers()
        if (hidden and pkgs & visible) or (not hidden and (pkgs & initial) - visible):
            raise RuntimeError("Launcher visibility does not match mask")
        return visible

    def inject(self, workspace):
        src = Path(workspace["local_path"])
        dst = workspace["device_path"]
        self.shell("mkdir", "-p", dst)
        if self.shell("ls", "-A", dst):
            raise ValueError(f"Baseline workspace must be empty: {dst}")
        self.call("push", str(src) + "/.", dst + "/", timeout=600)
        manifest = {}
        for p in sorted(src.rglob("*")):
            if p.is_file():
                remote = dst + "/" + p.relative_to(src).as_posix()
                with p.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if self.shell("sha256sum", remote).split()[0] != digest:
                    raise RuntimeError(f"Incomplete workspace file: {remote}")
                manifest[p.relative_to(src).as_posix()] = digest
                self.shell("am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                           "-d", "file://" + quote(remote))

        return manifest

    def prepare(self, cfg):
        self.restore()
        try:
            manifest = self.inject(cfg["workspace"])
            visible = self.mask(cfg["mask"])
            net = cfg["network"]
            proxy = f"{net['proxy_host']}:{net['proxy_port']}" if net.get("proxy_port") else ":0"
            self.shell("settings", "put", "global", "http_proxy", proxy)
            if self.shell("settings", "get", "global", "http_proxy") != proxy:
                raise RuntimeError("Android global proxy did not match configuration")
            status = None if net["check_url"] is None else network.verify(self.adb, net)
            self.home()
            return {"workspace_sha256": manifest, "network_status": status, "app_list": catalog.render(visible, cfg["app_list"])}
        except BaseException:
            self.restore()
            raise
