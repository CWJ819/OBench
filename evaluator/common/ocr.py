"""Optional local OCR via the Tesseract command line."""

import subprocess


def recognize(png_bytes, *, language="eng", page_segmentation=6, timeout=30):
    """Return text, preserving line breaks. OCR execution failures raise."""
    process = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", language, "--psm", str(page_segmentation)],
        input=png_bytes, capture_output=True, check=True, timeout=timeout,
    )
    return process.stdout.decode("utf-8")
