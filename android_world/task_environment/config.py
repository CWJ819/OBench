"""Read and validate a task description before touching the AVD."""

import json
import re
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit


def fields(value, names, label):
    if not isinstance(value, dict) or set(value) - set(names):
        raise ValueError(f"Invalid {label} fields (allowed: {', '.join(names)})")
    return value


def load_run(path):
    run = fields(json.loads(Path(path).read_text()), ("tasks", "mask", "network", "app_list"), "run")
    tasks = run["tasks"]
    if (not isinstance(tasks, list) or not tasks
            or not all(isinstance(task, str) and re.fullmatch(r"task_[0-9]+", task) for task in tasks)
            or len(tasks) != len(set(tasks))):
        raise ValueError("run.tasks must list distinct task IDs")
    return run


def load(path, run_path=None, mask_case=None):
    path = Path(path).resolve(strict=True)
    raw = json.loads(path.read_text())
    if run_path is None:
        cfg = fields(raw, ("workspace", "mask", "network", "app_list", "goal"), "task")
    else:
        task = fields(raw, ("task_id", "class", "goal", "workspace", "reference_routes",
                            "success", "evidence", "mask_cases"), "task")
        run = load_run(run_path)
        if task["task_id"] not in run["tasks"]:
            raise ValueError("Task ID must be selected in run config")
        cases = task.get("mask_cases")
        mask = dict(run["mask"])
        if "mask_cases" in task:
            if not isinstance(cases, dict) or not cases:
                raise ValueError("mask_cases must be a nonempty object")
            if not all(re.fullmatch(r"[A-Za-z0-9_-]+", name) for name in cases):
                raise ValueError("Invalid mask case name")
            if mask.get("packages"):
                raise ValueError("Choose task mask_cases or run mask.packages")
            if mask_case is None and len(cases) == 1:
                mask_case = next(iter(cases))
            if mask_case not in cases:
                raise ValueError(f"Select a mask case from {', '.join(cases)}")
            mask["packages"] = cases[mask_case]
        elif mask_case is not None:
            raise ValueError("This task does not declare mask_cases")
        else:
            mask.setdefault("packages", [])
        cfg = {**task, **{key: value for key, value in run.items() if key != "tasks"},
               "mask": mask, "mask_case": mask_case}
    if "goal" in cfg and (not isinstance(cfg["goal"], str) or not cfg["goal"].strip()):
        raise ValueError("goal must be a non-empty string")
    ws = fields(cfg["workspace"], ("local_path", "device_path"), "workspace")
    if not isinstance(ws["local_path"], str) or not ws["local_path"].strip():
        raise ValueError("workspace.local_path needs a directory")
    src = (path.parent / ws["local_path"]).resolve(strict=True)
    if not src.is_dir() or any(p.is_symlink() or not (p.is_dir() or p.is_file()) for p in src.rglob("*")):
        raise ValueError("Workspace must be a directory of ordinary files and directories")
    ws["local_path"] = str(src)
    dst = PurePosixPath(ws.setdefault("device_path", "/sdcard/Download/Workspace"))
    if PurePosixPath("/sdcard") not in dst.parents or len(dst.parts) < 4 or dst.parts[2] == "Android" or ".." in dst.parts:
        raise ValueError("Use a dedicated subdirectory of shared storage")
    ws["device_path"] = str(dst)

    mask = fields(cfg["mask"], ("mode", "packages", "message"), "mask")
    if mask["mode"] not in ("hidden", "unavailable_message"):
        raise ValueError("Invalid mask.mode")
    pkgs = mask["packages"]
    if not isinstance(pkgs, list) or not all(isinstance(p, str) and re.fullmatch(r'[A-Za-z][\w]*(?:\.[A-Za-z0-9_]+)+', p) for p in pkgs) or len(set(pkgs)) != len(pkgs):
        raise ValueError("mask.packages must contain distinct package names")
    msg = mask.setdefault("message", "应用暂时不可用")
    if not isinstance(msg, str) or not msg.strip() or "\0" in msg:
        raise ValueError("Invalid mask.message")

    net = fields(cfg["network"], ("proxy_host", "proxy_port", "check_url"), "network")
    port = net.get("proxy_port")
    if port is not None:
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid proxy port")
        # 10.0.2.2 is the emulator's alias for the WSL host loopback.
        host = net.setdefault("proxy_host", "10.0.2.2")
        if not isinstance(host, str) or not re.fullmatch(r'[a-zA-Z0-9.-]+', host):
            raise ValueError("Invalid proxy host")
    elif net.get("proxy_host") is not None:
        raise ValueError("proxy_host needs proxy_port")
    if net["check_url"] is not None:
        url = urlsplit(net["check_url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment:
            raise ValueError("network.check_url must be null or an HTTPS URL without credentials or fragment")
    if cfg.setdefault("app_list", "none") not in ("none", "names", "descriptions"):
        raise ValueError("Invalid app_list")
    return cfg
