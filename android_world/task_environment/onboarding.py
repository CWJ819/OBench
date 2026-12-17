"""Dismiss known first-run screens on the English API 33 experimental image."""

import re
import time
from xml.etree import ElementTree

# Ordered known first-run controls. Already initialized screens are skipped.
SCREENS = {
    "com.android.chrome": ("Use without an account", "Accept & continue", "No thanks", "No thanks", "Got it"),
    "net.osmand": ("Skip", "Skip download", "Start using OsmAnd", "Start"),
    "org.videolan.vlc": ("Skip", "Grant permission", "OK"),
    "net.gsantner.markor": ("Next", "Next", "Next", "Next", "Done", "OK"),
    "com.google.android.contacts": ("Skip", "Don't allow"),
    "com.arduia.expense": ("Next", "Continue"),
    "com.android.camera2": ("Next",),
}


def nodes(dev):
    for _ in range(4):
        data = dev.call("exec-out", "uiautomator", "dump", "/dev/tty")
        start = data.find("<?xml")
        end = data.find("</hierarchy>")
        if start >= 0 and end >= 0:
            return list(ElementTree.fromstring(data[start:end + len("</hierarchy>")]).iter("node"))
        time.sleep(1)
    raise RuntimeError("Could not inspect first-run screen: " + data[:120])


def click(dev, tree, label):
    for node in tree:
        if label.casefold() in (node.get("text", "").casefold(), node.get("content-desc", "").casefold()):
            if node.get("enabled") == "true":
                x, y, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
                dev.shell("input", "tap", str((x + right) // 2), str((y + bottom) // 2))
                return True
    return False


def setup(dev):
    for pkg, buttons in SCREENS.items():
        if pkg not in dev.launchers():
            continue
        dev.shell("monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1")
        time.sleep(2)
        tree = nodes(dev)
        for button in buttons:
            if click(dev, tree, button):
                time.sleep(.7)
                tree = nodes(dev)
        dev.shell("am", "force-stop", pkg)
    dev.home()
