"""Capture and replay only the evidence declared by a task."""

import hashlib
import json
from pathlib import Path
import re
import subprocess


def system_value(device, name):
    if name == "battery":
        output = device.shell("dumpsys", "battery")
        level = re.search(r"^\s*level:\s*(\d+)\s*$", output, re.M)
        scale = re.search(r"^\s*scale:\s*(\d+)\s*$", output, re.M)
        if level and scale and int(scale[1]) > 0:
            return int(level[1]) * 100 // int(scale[1])
    elif name == "dark_mode":
        output = device.shell("am", "get-config")
        if match := re.search(r"(?:^|-)(night|notnight)(?:-|\s|$)", output):
            return match[1] == "night"
    raise ValueError(f"Cannot read {name}")


def capture(folder, device, config, initial):
    evidence = folder / "evidence"
    evidence.mkdir()
    spec = config.get("evidence", {})
    manifest = {"initial": initial, "system": {}, "files": {}, "errors": {}}
    for name in spec.get("system", []):
        try:
            if name == "wallpaper":
                process = subprocess.run(
                    [*device.adb, "shell", "-T", "su 0 cat /data/system/users/0/wallpaper"],
                    capture_output=True, timeout=30,
                )
                if process.returncode:
                    detail = process.stderr.decode("utf-8", errors="replace").strip()
                    raise OSError(f"Cannot export user 0 home wallpaper: {detail}")
                data = process.stdout
                from evaluator.common.images import image_size
                image_size(data)
                (evidence / "wallpaper").write_bytes(data)
                manifest["system"][name] = "wallpaper"
            else:
                manifest["system"][name] = system_value(device, name)
        except Exception as exc:
            manifest["errors"][name] = str(exc)
    if spec.get("workspace"):
        try:
            remote = config["workspace"]["device_path"]
            files = evidence / "workspace"
            device.call("pull", remote, str(files), timeout=300)
            manifest["files"] = hashes(files)
            if not files.is_dir():
                raise OSError("Workspace export is missing")
        except Exception as exc:
            manifest["errors"]["workspace"] = str(exc)

    task_dir = Path(config["workspace"]["local_path"]).parent
    for name, source in (("fixture", Path(config["workspace"]["local_path"])),
                         ("standard", task_dir / "standard")):
        if source.is_dir():
            import shutil
            shutil.copytree(source, evidence / name)
            manifest[name + "_sha256"] = hashes(evidence / name)
    (evidence / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))


def hashes(directory):
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            with path.open("rb") as stream:
                result[path.relative_to(directory).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result
