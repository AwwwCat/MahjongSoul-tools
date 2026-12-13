from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import cv2
import numpy as np

from .config import PROJECT_ROOT, VISION_CONFIG

TEMPLATE_SIZE = (48, 72)
MATCH_SCORE_THRESHOLD = VISION_CONFIG["match_score_threshold"]
TEMPLATE_ROTATIONS = tuple(VISION_CONFIG["template_rotations"])
FACE_PARAMETERS = VISION_CONFIG["face_parameters"]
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
    orientation: int | None = None

    def as_dict(self):
        return {
            "label": self.label,
            "score": round(self.score, 4),
            "margin": round(self.margin, 4),
            "candidate": self.candidate,
            "reason": self.reason,
            "orientation": self.orientation,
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
    if len(polygon) in (5, 6):
        # Small projected faces can retain a rounded corner as an extra vertex.
        # Keep the largest observed quadrilateral, rather than dropping a long
        # face edge while simplifying a tiny rounded corner.
        simplified = max((polygon[list(indices)] for indices in combinations(range(len(polygon)), 4)),
                         key=cv2.contourArea)
        if cv2.contourArea(simplified) >= .85 * cv2.contourArea(hull):
            polygon = simplified
    area = cv2.contourArea(polygon) / (normalized.shape[0] * normalized.shape[1])
    hull_area = cv2.contourArea(hull) / (normalized.shape[0] * normalized.shape[1])
    if len(polygon) != 4 or (area < minimum_area and (
            hull_area < minimum_area or area < .85*hull_area)):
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
        # A foreshortened trapezoid can have the same extreme for both right corners.
        # Reorder the observed vertices only if the top and bottom are distinguishable.
        by_y = points[np.argsort(points[:, 1])]
        if by_y[1, 1] >= by_y[2, 1]:
            return None
        tl, tr = sorted(by_y[:2], key=lambda point: point[0])
        bl, br = sorted(by_y[2:], key=lambda point: point[0])
        if max(tl[0], bl[0]) >= min(tr[0], br[0]):
            return None
        quad = np.array([tl, tr, br, bl], dtype=np.float32)
        if not cv2.isContourConvex(quad):
            return None
    return quad


def face_surface_mask(image: np.ndarray) -> np.ndarray:
    minimum = image.min(axis=2)
    chroma = image.max(axis=2) - minimum
    return (
        (minimum >= FACE_PARAMETERS["surface_min_channel"])
        & (chroma <= FACE_PARAMETERS["surface_max_chroma"])
    )


def _normalized_surface(image: np.ndarray):
    if image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
        return None
    if min(image.shape[:2]) < FACE_PARAMETERS["minimum_crop_side"]:
        return None
    if float(face_surface_mask(image).mean()) < FACE_PARAMETERS["surface_min_fraction"]:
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
    return normalized, quad


def surface_views(image: np.ndarray) -> list[np.ndarray]:
    """Trim only the observed thick body edge, without warping the tile glyph."""
    surface = _normalized_surface(image)
    if surface is None:
        return []
    _, quad = surface
    height, width = image.shape[:2]
    margins = [int(quad[:, 0].min()), int(quad[:, 1].min()),
               width-1-int(quad[:, 0].max()), height-1-int(quad[:, 1].max())]
    side = int(np.argmax(margins))
    views = []
    seen = set()
    for fraction in (1/3, 1/2, 2/3):
        edges = [0, 0, width, height]
        trim = round(margins[side]*fraction)
        edges[side] += trim if side < 2 else -trim
        left, top, right, bottom = edges
        view = image[top:bottom, left:right]
        if tuple(edges) not in seen and min(view.shape[:2]) >= FACE_PARAMETERS["minimum_crop_side"]:
            views.append(view)
            seen.add(tuple(edges))
    return views


def normalize_face(image: np.ndarray) -> np.ndarray | None:
    """Rectify a tile's white face and normalize its colored glyph."""
    surface = _normalized_surface(image)
    if surface is None:
        return None
    normalized, quad = surface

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


def is_blank_face(feature: np.ndarray | None) -> bool:
    return feature is not None and float(
        (feature.min(axis=2) < FACE_PARAMETERS["blank_ink_min_channel"]).mean()
    ) <= FACE_PARAMETERS["blank_max_ink_fraction"]


class TileTemplateBank:
    """Match upright face crops against labeled PNGs in a template directory."""

    def __init__(self, directory: str | Path = DEFAULT_TEMPLATE_DIR,
                 threshold: float = MATCH_SCORE_THRESHOLD,
                 minimum_margin: float = VISION_CONFIG["minimum_match_margin"]):
        self.directory = Path(directory)
        if not 0 <= threshold <= 1 or not 0 <= minimum_margin <= 1:
            raise ValueError("Template thresholds must be between zero and one.")
        self.threshold = threshold
        self.minimum_margin = minimum_margin
        self._templates = self._load_templates()
        self._variant_degrees = []
        self._variant_vectors = []
        self._variant_offsets = {}
        variant_count = 0
        for label, orientations in self._templates.items():
            self._variant_offsets[label] = variant_count
            for degrees, feature in orientations:
                self._variant_degrees.append(degrees)
                self._variant_vectors.append(feature.reshape(-1))
                variant_count += 1
        if self._variant_vectors:
            vectors = np.stack(self._variant_vectors)
            self._variant_centered = vectors - vectors.mean(axis=1, keepdims=True)
            self._variant_norms = np.linalg.norm(self._variant_centered, axis=1)
            self._variant_squared_means = np.mean(vectors * vectors, axis=1)
            self._variant_vectors = vectors
        else:
            self._variant_centered = np.empty((0, 0), dtype=np.float32)
            self._variant_norms = np.empty((0,), dtype=np.float32)
            self._variant_squared_means = np.empty((0,), dtype=np.float32)
            self._variant_vectors = np.empty((0, 0), dtype=np.float32)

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
            original = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
            if original is None:
                continue
            orientations = []
            for degrees in TEMPLATE_ROTATIONS:
                image = original if degrees == 0 else cv2.rotate(
                    original,
                    {
                        90: cv2.ROTATE_90_CLOCKWISE,
                        180: cv2.ROTATE_180,
                        270: cv2.ROTATE_90_COUNTERCLOCKWISE,
                    }[degrees],
                )
                feature = normalize_face(image)
                if feature is not None:
                    orientations.append((degrees, feature))
            if orientations:
                templates[path.stem.lower()] = tuple(orientations)
        return templates

    def classify(self, face: np.ndarray) -> TemplateMatch:
        if not self.ready:
            return TemplateMatch(None, 0.0, 0.0, None, "template_set_incomplete")

        query = normalize_face(face)
        if query is None:
            return TemplateMatch(None, 0.0, 0.0, None, "tile_face_not_found")
        query_vector = query.reshape(-1)
        centered_query = query_vector - query_vector.mean()
        products = self._variant_vectors @ query_vector / len(query_vector)
        mse = np.maximum(
            0,
            self._variant_squared_means
            + np.mean(query_vector * query_vector)
            - 2 * products,
        )
        denominator = self._variant_norms * np.linalg.norm(centered_query)
        correlations = np.divide(
            self._variant_centered @ centered_query,
            denominator,
            out=1 - mse * FACE_PARAMETERS["constant_mse_scale"],
            where=denominator > 1e-8,
        )
        scores = np.clip(
            FACE_PARAMETERS["correlation_weight"] * correlations
            + FACE_PARAMETERS["mse_weight"]
            * (1 - np.minimum(1, mse * FACE_PARAMETERS["mse_scale"])),
            -1,
            1,
        )
        ranked = []
        for label, start in self._variant_offsets.items():
            stop = start + len(self._templates[label])
            index = start + int(np.argmax(scores[start:stop]))
            ranked.append((float(scores[index]), label, self._variant_degrees[index]))
        ranked.sort(reverse=True)
        score, candidate, orientation = ranked[0]
        margin = score - ranked[1][0] if len(ranked) > 1 else score
        if score < self.threshold:
            return TemplateMatch(None, score, margin, candidate, "low_template_score", orientation)
        if margin < self.minimum_margin:
            return TemplateMatch(None, score, margin, candidate, "ambiguous_template_match", orientation)
        if candidate == "white" and not is_blank_face(query):
            return TemplateMatch(None, score, margin, candidate, "nonblank_white_candidate", orientation)
        return TemplateMatch(candidate, score, margin, candidate, None, orientation)
