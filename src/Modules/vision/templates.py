from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


TEMPLATE_SIZE = (48, 72)
MATCH_SCORE_THRESHOLD = 0.6
FACE_PARAMETERS = {
    "background_percentile": 85,
    "minimum_background": 64,
    "minimum_crop_side": 8,
    "white_min_channel": 0.94,
    "fallback_white_min_channel": 0.84,
    "polygon_epsilon": 0.03,
    "minimum_area_fraction": 0.2,
    "fallback_minimum_area_fraction": 0.5,
    "warp_size": (40, 60),
    "face_trim": 3,
    "glyph_min_channel": 0.7,
    "blank_ink_min_channel": 0.96,
    "blank_max_ink_fraction": 0.01,
    "glyph_size": (30, 50),
    "glyph_padding": 2,
    "blur_kernel": (3, 3),
    "blur_sigma": 1.0,
    "ink_offset": 0.15,
    "ink_contrast": 0.45,
    "red_contrast": 0.3,
    "green_contrast": 0.2,
    "correlation_weight": 0.65,
    "mse_weight": 0.35,
    "mse_scale": 6.0,
    "constant_mse_scale": 5.0,
}
PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE_ROOT = PROJECT_ROOT / "resources" / "templates"
TILE_SKINS = {
    "default": "默认牌面",
    "lucky-cat": "猫咪雀圣",
    "birds-and-fish": "飞鸟与鱼",
}
DEFAULT_SKIN = "lucky-cat"
DEFAULT_TEMPLATE_DIR = TEMPLATE_ROOT / DEFAULT_SKIN
BASE_LABELS = tuple(
    f"{rank}{suit}"
    for suit in ("m", "p", "s")
    for rank in range(1, 10)
) + ("east", "south", "west", "north", "white", "green", "red")
RED_FIVE_LABELS = ("0m", "0p", "0s")
REQUIRED_LABELS = BASE_LABELS + RED_FIVE_LABELS


@dataclass(frozen=True)
class TemplateMatch:
    label: str | None
    score: float
    margin: float
    candidate: str | None
    reason: str | None

    def as_dict(self):
        return {
            "label": self.label,
            "score": round(self.score, 4),
            "margin": round(self.margin, 4),
            "candidate": self.candidate,
            "reason": self.reason,
        }


def _face_quad(normalized: np.ndarray, threshold: float, minimum_area: float):
    mask = (np.min(normalized, axis=2) >= threshold).astype(np.uint8) * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    perimeter = cv2.arcLength(hull, True)
    polygon = cv2.approxPolyDP(
        hull, FACE_PARAMETERS["polygon_epsilon"] * perimeter, True
    ).reshape(-1, 2)
    area = cv2.contourArea(polygon) / (normalized.shape[0] * normalized.shape[1])
    if len(polygon) != 4 or area < minimum_area:
        return None

    points = polygon.astype(np.float32)
    sums = points.sum(axis=1)
    differences = points[:, 0] - points[:, 1]
    quad = np.array(
        [
            points[np.argmin(sums)],
            points[np.argmax(differences)],
            points[np.argmax(sums)],
            points[np.argmin(differences)],
        ],
        dtype=np.float32,
    )
    if len({tuple(point) for point in quad}) != 4:
        return None
    return quad


def normalize_face(image: np.ndarray) -> np.ndarray | None:
    """Rectify a tile's white face and normalize its colored glyph."""
    if image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
        return None
    if min(image.shape[:2]) < FACE_PARAMETERS["minimum_crop_side"]:
        return None

    background = np.percentile(
        image, FACE_PARAMETERS["background_percentile"], axis=(0, 1)
    ).astype(np.float32)
    normalized = np.clip(
        image.astype(np.float32) / np.maximum(background, FACE_PARAMETERS["minimum_background"]),
        0,
        1,
    )
    quad = _face_quad(
        normalized,
        FACE_PARAMETERS["white_min_channel"],
        FACE_PARAMETERS["minimum_area_fraction"],
    )
    if quad is None:
        quad = _face_quad(
            normalized,
            FACE_PARAMETERS["fallback_white_min_channel"],
            FACE_PARAMETERS["fallback_minimum_area_fraction"],
        )
    if quad is None:
        return None

    width, height = FACE_PARAMETERS["warp_size"]
    destination = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(quad, destination)
    trim = FACE_PARAMETERS["face_trim"]
    face = cv2.warpPerspective(
        normalized, transform, (width, height), flags=cv2.INTER_LINEAR
    )[trim:-trim, trim:-trim]

    glyph_minimum = FACE_PARAMETERS["glyph_min_channel"]
    ys, xs = np.where(np.min(face, axis=2) < glyph_minimum)
    feature = np.ones_like(face)
    if not len(xs):
        return feature

    x1, x2 = max(0, xs.min() - 1), min(face.shape[1], xs.max() + 2)
    y1, y2 = max(0, ys.min() - 1), min(face.shape[0], ys.max() + 2)
    glyph = face[y1:y2, x1:x2]
    parameters = FACE_PARAMETERS
    ink = np.clip(
        (1 - np.min(glyph, axis=2) - parameters["ink_offset"]) / parameters["ink_contrast"],
        0,
        1,
    )
    red = np.clip(
        (glyph[:, :, 2] - np.maximum(glyph[:, :, 0], glyph[:, :, 1]))
        / parameters["red_contrast"],
        0,
        1,
    )
    green = np.clip(
        (glyph[:, :, 1] - np.maximum(glyph[:, :, 0], glyph[:, :, 2]))
        / parameters["green_contrast"],
        0,
        1,
    )
    color_feature = np.repeat((1 - ink)[:, :, None], 3, axis=2)
    color_feature[:, :, 1] += ink * green
    color_feature[:, :, 2] += ink * red
    padding = parameters["glyph_padding"]
    feature[padding:-padding, padding:-padding] = cv2.resize(
        color_feature, parameters["glyph_size"], interpolation=cv2.INTER_AREA
    )
    return cv2.GaussianBlur(
        feature, parameters["blur_kernel"], parameters["blur_sigma"]
    )


def _feature_similarity(left: np.ndarray, right: np.ndarray) -> float:
    mse = float(np.mean((left - right) ** 2))
    left_values, right_values = left.reshape(-1), right.reshape(-1)
    left_centered = left_values - left_values.mean()
    right_centered = right_values - right_values.mean()
    denominator = float(np.linalg.norm(left_centered) * np.linalg.norm(right_centered))
    if denominator > 1e-8:
        correlation = float(left_centered @ right_centered / denominator)
    else:
        correlation = 1 - mse * FACE_PARAMETERS["constant_mse_scale"]
    score = (
        FACE_PARAMETERS["correlation_weight"] * correlation
        + FACE_PARAMETERS["mse_weight"]
        * (1 - min(1, mse * FACE_PARAMETERS["mse_scale"]))
    )
    return float(np.clip(score, -1, 1))


class TileTemplateBank:
    """Match upright face crops against labeled PNGs in a template directory."""

    def __init__(self, directory: str | Path = DEFAULT_TEMPLATE_DIR,
                 threshold: float = MATCH_SCORE_THRESHOLD, minimum_margin: float = 0.035):
        self.directory = Path(directory)
        if not 0 <= threshold <= 1 or not 0 <= minimum_margin <= 1:
            raise ValueError("Template thresholds must be between zero and one.")
        self.threshold = threshold
        self.minimum_margin = minimum_margin
        self._templates = self._load_templates()

    @property
    def labels(self) -> tuple[str, ...]:
        return tuple(sorted(self._templates))

    @property
    def missing_labels(self) -> tuple[str, ...]:
        return tuple(label for label in REQUIRED_LABELS if label not in self._templates)

    @property
    def ready(self) -> bool:
        return not self.missing_labels

    @property
    def status(self):
        return {
            "state": "ready" if self.ready else "template_set_incomplete",
            "loaded": len(self._templates),
            "required": len(REQUIRED_LABELS),
            "missing": list(self.missing_labels),
        }

    def _load_templates(self):
        templates = {}
        if not self.directory.is_dir():
            return templates

        for path in sorted(self.directory.glob("*.png")):
            encoded = np.fromfile(path, dtype=np.uint8)
            image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
            if image is None:
                continue
            feature = normalize_face(image)
            if feature is not None:
                templates[path.stem.lower()] = feature
        return templates

    def classify(self, face: np.ndarray) -> TemplateMatch:
        if not self.ready:
            return TemplateMatch(None, 0.0, 0.0, None, "template_set_incomplete")

        query = normalize_face(face)
        if query is None:
            return TemplateMatch(None, 0.0, 0.0, None, "tile_face_not_found")
        ranked = sorted(
            (
                (_feature_similarity(query, template), label)
                for label, template in self._templates.items()
            ),
            reverse=True,
        )
        score, candidate = ranked[0]
        margin = score - ranked[1][0] if len(ranked) > 1 else score
        if score < self.threshold:
            return TemplateMatch(None, score, margin, candidate, "low_template_score")
        if margin < self.minimum_margin:
            return TemplateMatch(None, score, margin, candidate, "ambiguous_template_match")
        return TemplateMatch(candidate, score, margin, candidate, None)
