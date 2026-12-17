"""One-time cleanup; keep APKs, recoverable original snapshot and offline maps."""

from contextlib import contextmanager
import hashlib
import re
import tempfile
from pathlib import Path
from urllib.parse import quote

from .device import BACKUP, BASE, PROTECTED

MAP_DIR = "/sdcard/Android/data/net.osmand/files"
# Shared records survive clearing the front-end applications.
PROVIDERS = {"com.android.providers.contacts", "com.android.providers.calendar", "com.android.providers.telephony"}


def accounts(dev):
    return [int(n) for n in re.findall(r"^\s*Accounts: (\d+)", dev.shell("dumpsys", "account"), re.M)]


def shared_files(dev):
    output = dev.shell("find", "/sdcard/", "-path", "/sdcard/Android", "-prune", "-o", "-type", "f", "-print0")
    return [p for p in output.split("\0") if p and "/.thumbnails/" not in p]


def maps(dev):
    return [p for p in dev.shell("find", MAP_DIR, "-type", "f", "-iname", "*.obf", "-print0").split("\0") if p]


def audit(dev):
    return {"account_counts": accounts(dev), "maps": maps(dev), "shared_files": shared_files(dev),
            "launcher_packages": sorted(dev.launchers()), "snapshots": dev.snapshots()}


@contextmanager
def preserve_maps(dev):
    paths = maps(dev)
    if not paths:
        raise ValueError("No offline maps found")
    with tempfile.TemporaryDirectory() as temp:
        copies = []
        for idx, path in enumerate(paths):
            local = Path(temp) / str(idx)
            dev.call("pull", path, str(local))
            with local.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if dev.shell("sha256sum", path).split()[0] != digest:
                raise RuntimeError(f"Incomplete backup of {path}")
            copies.append((path, local, digest))
        try:
            yield
        finally:
            for path, local, digest in copies:
                dev.shell("mkdir", "-p", str(Path(path).parent))
                dev.call("push", str(local), path)
                if dev.shell("sha256sum", path).split()[0] != digest:
                    raise RuntimeError(f"Map restore failed: {path}")


def clean(dev):
    if dev.has_snapshot(BASE):
        raise ValueError("Clean baseline already exists")
    if accounts(dev) != [0]:
        raise ValueError("Remove device accounts before baseline cleanup")
    if not dev.has_snapshot(BACKUP):
        dev.save(BACKUP)
    targets = dev.launchers() - PROTECTED - {"com.android.stk", "com.google.androidenv.miniwob"}
    targets |= PROVIDERS
    original = dev.shell("pm", "list", "packages", "--user", "0")
    dev.shell("rm", "-f", "/data/local/tmp/aw-cleanup-complete")
    with preserve_maps(dev):
        for pkg in sorted(targets):
            state = dev.shell("dumpsys", "package", pkg)
            grants = re.findall(r"^\s+(android.permission.[\w.]+): granted=true, flags=", state, re.M)
            all_files = dev.shell("cmd", "appops", "get", "--uid", pkg, "MANAGE_EXTERNAL_STORAGE")
            if dev.shell("su", "0", "pm", "clear", "--user", "0", pkg) != "Success":
                raise RuntimeError(f"Failed to clear {pkg}")
            # Restore runtime grants in Android dependency order.
            remaining = dev.shell("dumpsys", "package", pkg)
            retained = set(re.findall(r"^\s+(android.permission.[\w.]+): granted=true, flags=", remaining, re.M))
            for grant in sorted(set(grants) - retained, key=lambda g: ("BACKGROUND" in g, "FINE_LOCATION" in g, g)):
                dev.shell("pm", "grant", "--user", "0", pkg, grant)
            if "MANAGE_EXTERNAL_STORAGE: allow" in all_files:
                dev.shell("cmd", "appops", "set", "--uid", pkg, "MANAGE_EXTERNAL_STORAGE", "allow")
    for path in shared_files(dev):
        dev.shell("rm", "--", path)
        dev.shell("am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                  "-d", "file://" + quote(path))
    if set(original.splitlines()) != set(dev.shell("pm", "list", "packages", "--user", "0").splitlines()):
        raise RuntimeError("Installed packages changed")
    dev.shell("touch", "/data/local/tmp/aw-cleanup-complete")
    dev.home()


def seal(dev):
    if dev.has_snapshot(BASE) or not dev.has_snapshot(BACKUP):
        raise ValueError("Expected recovery snapshot and no existing clean snapshot")
    dev.shell("test", "-f", "/data/local/tmp/aw-cleanup-complete")
    if accounts(dev) != [0] or not maps(dev):
        raise ValueError("Verify accounts and offline maps before sealing")
    ime = dev.shell("settings", "get", "secure", "default_input_method").split("/")[0]
    for pkg in (ime, "com.google.android.settings.intelligence"):
        if dev.shell("pm", "path", pkg):
            if dev.shell("su", "0", "pm", "clear", "--user", "0", pkg) != "Success":
                raise RuntimeError(f"Unable to clear local input/search history: {pkg}")
    dev.shell("am", "broadcast", "-a", "clipper.set", "-e", "text", "")
    dev.shell("settings", "put", "global", "auto_time", "1")
    dev.home()
    recents = dev.shell("dumpsys", "activity", "recents")
    for task in re.findall(r"\* Recent #\d+: Task\{\S+ #(\d+) type=standard", recents):
        dev.shell("am", "stack", "remove", task)
    dev.save(BASE)
