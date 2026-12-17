"""Estimate crop geometry with feature matching and RANSAC."""

from dataclasses import dataclass

import cv2
import numpy as np

from evaluator.common.images import grayscale


@dataclass(frozen=True)
class Alignment:
    """Source warped to result coordinates, with match quality and geometry."""

    warped_source: np.ndarray
    valid_pixels: np.ndarray
    source_to_result: np.ndarray
    inliers: int
    inlier_fraction: float
    result_feature_coverage: float
    source_area_fraction: float
    result_area_fraction: float
    rotation_degrees: float
    scale_ratio: float
    axis_cosine: float
    reflected: bool


def align(source, result, *, ratio=0.75, reprojection_error=3.0, min_inliers=8):
    """Return alignment evidence or None when reliable matching is unavailable.

    A full affine fit exposes nonuniform scaling and shear. Callers decide
    allowed rotation, scale, reflection, coverage, and aligned pixel error.
    """
    if min_inliers < 3:
        raise ValueError("An affine fit needs at least three inliers")
    detector = cv2.SIFT_create(nfeatures=4000)
    source_points, source_desc = detector.detectAndCompute(grayscale(source), None)
    result_points, result_desc = detector.detectAndCompute(grayscale(result), None)
    if source_desc is None or result_desc is None or len(result_desc) < 2 or len(source_desc) < 2:
        return None

    matcher = cv2.BFMatcher(cv2.NORM_L2)

    def matches(left, right):
        return {pair[0].queryIdx: pair[0].trainIdx for pair in matcher.knnMatch(left, right, k=2)
                if len(pair) == 2 and pair[0].distance < ratio * pair[1].distance}

    forward = matches(source_desc, result_desc)
    backward = matches(result_desc, source_desc)
    pairs = [(i, j) for i, j in forward.items() if backward.get(j) == i]
    if len(pairs) < min_inliers:
        return None
    src = np.float32([source_points[i].pt for i, _ in pairs])
    dst = np.float32([result_points[j].pt for _, j in pairs])
    matrix, inlier_mask = cv2.estimateAffine2D(
        src, dst, method=cv2.RANSAC, ransacReprojThreshold=reprojection_error,
    )
    if matrix is None or not np.isfinite(matrix).all():
        return None
    selected = inlier_mask.ravel().astype(bool)
    inliers = int(selected.sum())
    linear = matrix[:, :2]
    singular = np.linalg.svd(linear, compute_uv=False)
    if inliers < min_inliers or singular[-1] < 1e-8:
        return None

    height, width = result.shape[:2]
    hull_area = cv2.contourArea(cv2.convexHull(dst[selected]))
    if hull_area <= 0:
        return None
    warped = cv2.warpAffine(source, matrix, (width, height))
    coverage = cv2.warpAffine(
        np.full(source.shape[:2], 255, dtype=np.uint8), matrix, (width, height),
    ) == 255
    if not coverage.any():
        return None
    determinant = float(np.linalg.det(linear))
    x_axis, y_axis = linear.T
    return Alignment(
        warped_source=warped, valid_pixels=coverage, source_to_result=matrix,
        inliers=inliers, inlier_fraction=inliers / len(pairs),
        result_feature_coverage=hull_area / (height * width),
        source_area_fraction=float(coverage.sum()) / (abs(determinant) * np.prod(source.shape[:2])),
        result_area_fraction=float(coverage.mean()),
        rotation_degrees=float(np.degrees(np.arctan2(x_axis[1], x_axis[0]))),
        scale_ratio=float(singular[0] / singular[-1]),
        axis_cosine=float(np.dot(x_axis, y_axis) / (np.linalg.norm(x_axis) * np.linalg.norm(y_axis))),
        reflected=determinant < 0,
    )
