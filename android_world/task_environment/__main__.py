"""Manage one clean AVD snapshot and initialize individual experiments."""

import argparse
import json
from pathlib import Path

from . import baseline, config, onboarding
from .device import BASE, Device


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default=str(Path.home() / "Android/Sdk/platform-tools/adb"))
    parser.add_argument("--console-port", type=int, default=5554)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("audit", "clean", "onboard", "seal", "restore"):
        sub.add_parser(command)
    sub.add_parser("prepare").add_argument("config")
    args = parser.parse_args()
    dev = Device(args.adb, args.console_port)
    with dev.lease():
        if args.command == "audit":
            result = baseline.audit(dev)
        elif args.command == "clean":
            baseline.clean(dev)
            result = baseline.audit(dev)
        elif args.command == "onboard":
            dev.shell("test", "-f", "/data/local/tmp/aw-cleanup-complete")
            onboarding.setup(dev)
            result = "Known first-run screens processed"
        elif args.command == "seal":
            baseline.seal(dev)
            result = dev.snapshots()
        elif args.command == "restore":
            dev.restore()
            result = BASE
        else:
            result = dev.prepare(config.load(args.config))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
