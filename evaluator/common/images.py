"""Image decoding and numeric comparison. Image arrays are uint8."""

from io import BytesIO

import numpy as np
from PIL import Image, ImageOps


def decode_rgb(data, *, apply_orientation=True):
    """Decode an image with transparency composited over white."""
    with Image.open(BytesIO(data)) as image:
        if apply_orientation:
            image = ImageOps.exif_transpose(image)
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        return np.asarray(Image.alpha_composite(background, rgba).convert("RGB")).copy()


def resize(image, size=(256, 256)):
    """Resize to (width, height), stretching when the aspect ratio differs."""
    return np.asarray(Image.fromarray(image).resize(size, Image.Resampling.LANCZOS))


def _paired_pixels(actual, expected, mask):
    if actual.shape != expected.shape or not actual.size:
        raise ValueError("Compare nonempty images of the same shape")
    if mask is not None:
        if mask.shape != actual.shape[:2] or mask.dtype != np.bool_ or not mask.any():
            raise ValueError("Expected a nonempty boolean mask matching image dimensions")
        actual, expected = actual[mask], expected[mask]
    return actual.astype(np.float64).ravel(), expected.astype(np.float64).ravel()


def mae(actual, expected, *, mask=None):
    """Return mean absolute pixel error normalized to [0, 1]."""
    left, right = _paired_pixels(actual, expected, mask)
    return float(np.mean(np.abs(left - right)) / 255)


def pearson(actual, expected, *, mask=None):
    """Return Pearson correlation, or None when a sample is constant."""
    left, right = _paired_pixels(actual, expected, mask)
    left -= left.mean()
    right -= right.mean()
    denominator = np.linalg.norm(left) * np.linalg.norm(right)
    if denominator == 0:
        return None
    return float(np.clip(np.dot(left, right) / denominator, -1, 1))


def grayscale(image):
    return np.asarray(Image.fromarray(image).convert("L"))


def grayscale_fraction(rgb, *, tolerance=0.05):
    """Return fraction of pixels whose RGB spread is within tolerance × 255."""
    return float(np.mean(np.ptp(rgb, axis=2) <= tolerance * 255))


def red_mask(rgb, *, min_red=128, min_excess=40):
    """Find pixels with strong red and sufficient separation from green/blue."""
    red, green, blue = rgb.astype(np.int16).transpose(2, 0, 1)
    return (red >= min_red) & (red - np.maximum(green, blue) >= min_excess)


def capture_time(data):
    """Return embedded EXIF DateTimeOriginal, if present."""
    with Image.open(BytesIO(data)) as image:
        exif = image.getexif()
        return exif.get_ifd(34665).get(36867, exif.get(36867))


def image_size(data):
    """Return stored pixel dimensions, before EXIF orientation."""
    with Image.open(BytesIO(data)) as image:
        return image.size
