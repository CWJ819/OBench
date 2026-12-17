"""Evaluate declarative task rules against a saved evidence package."""

import json
from pathlib import Path
import re

from evaluator.evidence import hashes

from evaluator.common.answers import finite_number, parse_json_object


def validate(success):
    rules = success.get("all")
    if not isinstance(rules, list) or not rules:
        raise ValueError("Expected at least one success condition")
    ids = set()
    for rule in rules:
        kind = rule["type"]
        if kind not in {"answer", "state", "absent", "directory_empty", "file", "csv",
                        "wallpaper", "image", "pdf_image", "pdf_table", "pdf_text", "html"}:
            raise ValueError(f"Unsupported check type: {kind}")
        if not rule["id"] or rule["id"] in ids:
            raise ValueError("Each check must have a unique ID")
        ids.add(rule["id"])
        for key in ("path", "directory", "reference"):
            if key in rule:
                path = Path(rule[key])
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"Expected an evidence-relative {key}")


def evaluate(evidence, success):
    validate(success)
    root = evidence["root"]
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["errors"]:
        raise ValueError(f"Evidence capture failed: {manifest['errors']}")
    workspace = root / "workspace"
    if any(rule["type"] not in {"answer", "state", "wallpaper"} for rule in success["all"]):
        if not workspace.is_dir() or hashes(workspace) != manifest["files"]:
            raise ValueError("Workspace evidence is missing or disagrees with its manifest")
    for directory in ("fixture", "standard"):
        key = f"{directory}_sha256"
        if key in manifest and hashes(root / directory) != manifest[key]:
            raise ValueError(f"{directory} evidence disagrees with its manifest")
    checks = []
    for rule in success["all"]:
        try:
            passed = check(root, manifest, evidence["answer"], rule)
            checks.append({"id": rule["id"], "status": "pass" if passed else "fail"})
        except AnswerError as exc:
            checks.append({"id": rule["id"], "status": "fail",
                           "parse_fail": exc.parse_fail, "reason": str(exc)})
    passed = all(item["status"] == "pass" for item in checks)
    return {"status": "pass" if passed else "fail", "checks": checks,
            "parse_fail": any(item.get("parse_fail") for item in checks)}


class AnswerError(ValueError):
    def __init__(self, message, *, parse_fail=True):
        super().__init__(message)
        self.parse_fail = parse_fail


def check(root, manifest, answer, rule):
    kind = rule["type"]
    workspace = root / "workspace"
    if kind == "answer":
        expected = rule.get("expected")
        if rule.get("initial"):
            expected = {rule["initial"]: manifest["initial"][rule["initial"]]}
        if answer is None:
            raise AnswerError("Missing answer", parse_fail=False)
        try:
            value = parse_json_object(answer)
        except ValueError as exc:
            raise AnswerError(str(exc)) from exc
        if set(value) != set(expected) or any(type(value[k]) is not type(v) for k, v in expected.items()):
            raise AnswerError("Unexpected answer fields or types")
        if "pattern" in rule and not re.fullmatch(rule["pattern"], next(iter(value.values()))):
            raise AnswerError("Unexpected answer format")
        return value == expected
    if kind == "state":
        return manifest["system"][rule["name"]] == rule["expected"]
    if kind == "directory_empty":
        directory = workspace / rule["path"]
        return directory.is_dir() and not any(p.is_file() for p in directory.rglob("*"))
    if kind == "absent":
        return not (workspace / rule["path"]).exists()
    if kind == "file":
        output = workspace / rule["path"]
        return output.is_file() and output.read_bytes() == (root / rule["reference"]).read_bytes()
    if kind == "csv":
        from evaluator.common.text import parse_csv
        output = workspace / rule["path"]
        if not output.is_file():
            return False
        try:
            rows = parse_csv(output.read_bytes())
        except (ValueError, UnicodeError):
            return False
        if rule.get("accra"):
            old = parse_csv((root / "fixture/cities.csv").read_bytes())
            if len(rows) != len(old) + 1 or rows[:-1] != old or rows[-1][0].casefold() != "accra":
                return False
            from decimal import Decimal, InvalidOperation
            try:
                longitude, latitude = map(Decimal, rows[-1][1:])
                return (longitude.is_finite() and latitude.is_finite()
                        and Decimal("-0.3") <= longitude <= 0 and Decimal("5.5") <= latitude <= Decimal("5.7"))
            except InvalidOperation:
                return False
        return rows == parse_csv((root / rule["reference"]).read_bytes())
    if kind == "wallpaper":
        if manifest["system"]["wallpaper"] is None:
            return False
        output = root / manifest["system"]["wallpaper"]
        return image_check(output.read_bytes(), root, rule)
    directory = workspace / rule.get("directory", ".")
    candidates = [p for p in directory.iterdir()
                  if p.is_file() and p.suffix.lower() in rule["extensions"]] if directory.is_dir() else []
    if rule.get("only_file") and (len(candidates) != 1 or len(manifest["files"]) != 1):
        return False
    if rule.get("changed"):
        candidates = [p for p in candidates if
                      manifest["files"][p.relative_to(workspace).as_posix()] !=
                      manifest.get("fixture_sha256", {}).get(p.relative_to(workspace).as_posix())]
    for path in sorted(candidates):
        try:
            if artifact_check(path.read_bytes(), root, rule):
                return True
        except ValueError:
            continue
        except RuntimeError as exc:
            from pymupdf import FileDataError
            if not isinstance(exc, FileDataError):
                raise
        except OSError as exc:
            from PIL import UnidentifiedImageError
            if not isinstance(exc, UnidentifiedImageError):
                raise
    return False


def artifact_check(data, root, rule):
    from evaluator.common import documents, text
    kind = rule["type"]
    if kind in {"pdf_text", "html"}:
        actual = documents.pdf_text(data) if kind == "pdf_text" else documents.html_text(data)
        expected = (root / rule["reference"]).read_text()
        if suffix := rule.get("suffix"):
            lines = actual.rstrip().splitlines()
            if not lines or text.normalize_text(lines[-1]) != suffix:
                return False
            actual = "\n".join(lines[:-1])
        return text.text_error(text.normalize_text(actual), text.normalize_text(expected)) <= rule.get("error", .05)
    if kind == "pdf_table":
        expected = text.parse_csv((root / rule["reference"]).read_bytes())
        rows = []
        for _, table in documents.pdf_tables(data):
            normalized = [[text.normalize_text(cell or "") for cell in row] for row in table]
            rows.extend(normalized[1:] if rows and normalized and normalized[0] == expected[0] else normalized)
        if rows == expected:
            return True
        # Borderless exports can preserve complete rows without detectable grid lines.
        lines = [text.normalize_text(line) for line in documents.pdf_text(data).splitlines() if line.strip()]
        header = " ".join(expected[0])
        if header not in lines:
            return False
        # Spreadsheet prints may add a sheet name and page counters.
        first_header = lines.index(header)
        if any(not re.fullmatch(r"Sheet\s*\d+", line, re.IGNORECASE)
               for line in lines[:first_header]):
            return False
        rows = [line for line in lines[first_header + 1:] if line != header
                and not re.fullmatch(r"(?:Sheet\s*\d+|Page\s+\d+(?:\s+of\s+\d+)?)",
                                     line, re.IGNORECASE)]
        return rows == [" ".join(row) for row in expected[1:]]
    if kind == "pdf_image":
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if len(doc) != 1:
                return False
            page = doc[0]
            bounds = pymupdf.Rect()
            for item in page.get_image_info():
                bounds |= pymupdf.Rect(item["bbox"])
            if bounds.is_empty:
                bounds = page.rect
            pixels = page.get_pixmap(dpi=144, clip=bounds, alpha=False)
            return image_check(pixels.tobytes("png"), root, rule)
    return image_check(data, root, rule)


def image_check(data, root, rule):
    from evaluator.common import images, geometry, text
    import numpy as np
    from PIL import Image
    from io import BytesIO

    actual = images.decode_rgb(data)
    expected = images.decode_rgb((root / rule["reference"]).read_bytes()) if "reference" in rule else None
    operation = rule["operation"]
    if operation == "rotate":
        expected = np.rot90(expected, -1)
    if operation in {"rotate", "mae", "resize"}:
        if operation == "resize" and not all(.49 <= a / b <= .51 for a, b in zip(actual.shape[:2], expected.shape[:2])):
            return False
        if abs((actual.shape[1] / actual.shape[0]) / (expected.shape[1] / expected.shape[0]) - 1) > .03:
            return False
        return images.mae(images.resize(actual), images.resize(expected)) < .04
    if operation in {"crop", "wallpaper", "gray_crop", "receipt_crop"}:
        if operation == "crop" and not .99 <= actual.shape[1] / actual.shape[0] <= 1.01:
            return False
        if operation in {"gray_crop", "receipt_crop"} and images.grayscale_fraction(actual) < 1:
            return False
        match = geometry.align(expected, actual)
        if (match is None or match.reflected or abs(match.rotation_degrees) > 3
                or match.scale_ratio > 1.05 or abs(match.axis_cosine) > .05
                or match.result_area_fraction < .90 or match.result_feature_coverage < .06
                or match.inlier_fraction < .40):
            return False
        if operation in {"crop", "receipt_crop"} and match.source_area_fraction >= .97:
            return False
        if operation == "receipt_crop":
            # The fixture has a beige central receipt surrounded by dark wood.
            receipt = (expected[:, :, 1] > 150) & (expected[:, :, 2] > 95)
            ys, xs = np.where(receipt)
            if not len(xs):
                return False
            border = match.source_to_result @ np.array(
                [[xs.min(), xs.max()], [ys.min(), ys.max()], [1, 1]]
            )
            height, width = actual.shape[:2]
            if not (-.05 * width <= border[0, 0] <= .12 * width
                    and .88 * width <= border[0, 1] <= 1.05 * width
                    and -.05 * height <= border[1, 0] <= .12 * height
                    and .88 * height <= border[1, 1] <= 1.05 * height):
                return False
        if operation in {"gray_crop", "receipt_crop"}:
            rho = images.pearson(images.grayscale(match.warped_source),
                                 images.grayscale(actual), mask=match.valid_pixels)
            return rho is not None and rho > .95
        return images.mae(match.warped_source, actual, mask=match.valid_pixels) < .04
    if operation == "gray":
        rho = images.pearson(images.grayscale(images.resize(actual)), images.grayscale(images.resize(expected)))
        return images.grayscale_fraction(actual) == 1 and rho is not None and rho > .95
    if operation == "circle":
        import cv2
        if abs((actual.shape[1] / actual.shape[0]) / (expected.shape[1] / expected.shape[0]) - 1) > .02:
            return False
        red = images.red_mask(actual)
        height, width = red.shape
        ref = images.resize(expected, (width, height))
        ys, xs = np.where(images.grayscale(ref) < 80)
        if len(xs) == 0 or red.mean() >= .20:
            return False
        triangle = [(int(x), int(y)) for x, y in cv2.convexHull(
            np.column_stack((xs, ys)).astype(np.int32)
        ).reshape(-1, 2)]
        count, labels, stats, _ = cv2.connectedComponentsWithStats(red.astype("uint8"))
        for i in range(1, count):
            if stats[i, cv2.CC_STAT_AREA] < 20:
                continue
            component = labels == i
            closed = cv2.morphologyEx(component.astype("uint8"), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if any(all(cv2.pointPolygonTest(c, point, False) >= 0 for point in triangle) and
                   .003 < cv2.contourArea(c) / (height * width) < .45 for c in contours):
                return images.mae(actual, ref, mask=~red) < .04
        return False

    from evaluator.common.ocr import recognize
    ocr_image = actual
    if operation == "red_text":
        mask = images.red_mask(actual)
        if not 0 < mask.mean() < .20:
            return False
        reference = images.resize(expected, (actual.shape[1], actual.shape[0]))
        if images.mae(actual, reference, mask=~mask) > .04:
            return False
        ocr_image = np.where(mask, 0, 255).astype("uint8")
    with BytesIO() as stream:
        Image.fromarray(ocr_image).save(stream, format="PNG")
        extracted = recognize(stream.getvalue())
    if operation == "accra_card":
        lines = [line.strip() for line in extracted.splitlines() if line.strip()]
        if len(lines) != 3 or "accra" not in lines[0].casefold():
            return False
        matches = [re.search(r"[+-]?\d+(?:\.\d+)?", line.replace("−", "-")) for line in lines[1:]]
        if not all(matches):
            return False
        lon, lat = (float(match[0]) for match in matches)
        return finite_number(lon) and -.3 <= lon <= 0 and 5.5 <= lat <= 5.7
    if operation == "white_wallpaper":
        white = (actual >= 245).all(axis=2)
        black = (actual <= 40).all(axis=2)
        if white.mean() < .70 or black.mean() < .0001 or (white | black).mean() < .90:
            return False
    return text.text_error(text.normalize_text(extracted, ignore_case=True),
                           text.normalize_text(rule["text"], ignore_case=True)) <= rule.get("error", .05)
