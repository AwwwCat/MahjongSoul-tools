from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .templates import DEFAULT_SKIN, TILE_SKINS, TEMPLATE_ROOT, TileTemplateBank


REFERENCE_SIZE = (1366, 768)
ASPECT_TOLERANCE = 0.01
BODY_SATURATION_MAX = 100
BODY_VALUE_MIN = 145

# Normalized client regions calibrated against the sample Steam table layout.
# Rotated river crops are turned upright before tile detection and matching.
REGIONS = {
    "hand": {
        "kind": "hand",
        "rect": (0.112006, 0.838542, 0.722548, 0.161458),
        "slots": (
            (5, 11, 67, 108), (72, 11, 67, 108), (139, 11, 67, 108),
            (206, 11, 68, 108), (274, 11, 67, 108), (341, 11, 68, 108),
            (409, 11, 67, 108), (476, 11, 68, 108), (544, 11, 67, 108),
            (611, 11, 68, 108), (679, 11, 67, 108), (746, 11, 68, 108),
            (814, 11, 68, 108),
        ),
        "minimum_fill": 0.45,
        "presence_bands": ((0.08, 0.15), (0.91, 0.98)),
    },
    "draw": {
        "kind": "draw",
        "rect": (0.77, 0.838, 0.081, 0.162),
        "rotation": 0,
        "min_size": (30, 45),
        "max_size": (90, 120),
        "minimum_fill": 0.45,
    },
    "dora": {
        "kind": "dora",
        "rect": (0.011, 0.037, 0.154, 0.09),
        "rotation": 0,
        "min_size": (18, 25),
        "max_size": (50, 75),
        "minimum_fill": 0.45,
    },
    "river_self": {
        "kind": "river",
        "rect": (0.380673, 0.494792, 0.240117, 0.272135),
        "rotation": 0,
        "min_size": (15, 20),
        "max_size": (68, 68),
        "minimum_fill": 0.3,
        "grid": {
            "origin": (49, 28),
            "basis": ((44.5, 0), (-3, 49)),
            "rows": 4,
            "columns": 6,
            "tolerance": 13,
        },
    },
    "river_right": {
        "kind": "river",
        "rect": (0.590044, 0.235677, 0.178624, 0.277344),
        "rotation": 270,
        "min_size": (15, 20),
        "max_size": (58, 68),
        "minimum_fill": 0.3,
        "grid": {
            "origin": (26, 42),
            "basis": ((28.8, -2.2), (0, 56)),
            "rows": 4,
            "columns": 6,
            "tolerance": 13,
        },
    },
    "river_top": {
        "kind": "river",
        "rect": (0.396779, 0.085938, 0.190337, 0.200521),
        "rotation": 180,
        "min_size": (15, 20),
        "max_size": (58, 68),
        "minimum_fill": 0.3,
        "grid": {
            "origin": (23, 25.5),
            "basis": ((38, 0), (1.5, 35)),
            "rows": 4,
            "columns": 6,
            "tolerance": 13,
        },
    },
    "river_left": {
        "kind": "river",
        "rect": (0.245242, 0.265625, 0.162518, 0.272135),
        "rotation": 90,
        "min_size": (15, 20),
        "max_size": (58, 68),
        "minimum_fill": 0.3,
        "grid": {
            "origin": (15.5, 30),
            "basis": ((30, 2.5), (0, 53)),
            "rows": 4,
            "columns": 6,
            "tolerance": 13,
        },
    },
    "meld_self": {
        "kind": "meld",
        "rect": (0.439239, 0.826823, 0.560761, 0.173177),
        "rotation": 0,
        "min_size": (15, 20),
        "max_size": (90, 100),
        "minimum_fill": 0.65,
    },
    "meld_right": {
        "kind": "meld",
        "rect": (0.759883, 0.0, 0.131772, 0.445312),
        "rotation": 270,
        "min_size": (15, 20),
        "max_size": (90, 100),
        "minimum_fill": 0.65,
    },
    "meld_top": {
        "kind": "meld",
        "rect": (0.175695, 0.0, 0.202782, 0.101562),
        "rotation": 180,
        "min_size": (15, 16),
        "max_size": (90, 100),
        "minimum_fill": 0.65,
    },
    "meld_left": {
        "kind": "meld",
        "rect": (0.021962, 0.533854, 0.128111, 0.394531),
        "rotation": 90,
        "min_size": (15, 20),
        "max_size": (90, 100),
        "minimum_fill": 0.65,
    },
}


class VisionError(ValueError):
    pass


@dataclass(frozen=True)
class VisionResult:
    image_size: tuple[int, int]
    reference_scale: tuple[float, float]
    regions: dict
    template_bank: dict

    @property
    def tile_count(self):
        return sum(len(region["tiles"]) for region in self.regions.values())

    def as_dict(self):
        return {
            "image_size": list(self.image_size),
            "reference_scale": [round(value, 6) for value in self.reference_scale],
            "tile_count": self.tile_count,
            "score_kind": "geometric_evidence_not_probability",
            "template_bank": self.template_bank,
            "regions": self.regions,
        }


def read_image(path: str | Path) -> np.ndarray:
    """Read an image path through OpenCV, including non-ASCII Windows paths."""
    path = Path(path)
    encoded = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if image is None:
        raise VisionError(f"Unable to read image: {path}")
    return image


def write_image(path: str | Path, image: np.ndarray):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower() or ".png"
    success, encoded = cv2.imencode(suffix, image)
    if not success:
        raise VisionError(f"Unable to encode image as {suffix}.")
    encoded.tofile(path)


def _reference_image(image: np.ndarray):
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.ndim != 3 or image.shape[2] not in (3, 4):
        raise VisionError("Expected a color image or grayscale image.")
    if image.dtype != np.uint8:
        raise VisionError("Vision input must use 8-bit image pixels.")
    if image.shape[2] == 4:
        image = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)

    original_height, original_width = image.shape[:2]
    if min(original_width, original_height) < 64:
        raise VisionError("Screenshot is too small for table recognition.")
    expected_ratio = REFERENCE_SIZE[0] / REFERENCE_SIZE[1]
    if abs(original_width / original_height / expected_ratio - 1) > ASPECT_TOLERANCE:
        raise VisionError(
            f"Screenshot aspect ratio {original_width}x{original_height} "
            f"does not match the calibrated 16:9 table."
        )
    scaled = cv2.resize(image, REFERENCE_SIZE, interpolation=cv2.INTER_AREA)
    return image, scaled


def _extract_region(image: np.ndarray, rect):
    height, width = image.shape[:2]
    x1 = round(rect[0] * width)
    y1 = round(rect[1] * height)
    x2 = round((rect[0] + rect[2]) * width)
    y2 = round((rect[1] + rect[3]) * height)
    return image[y1:y2, x1:x2], (x1, y1)


def _rotate_region(image: np.ndarray, degrees: int):
    rotations = {
        0: image,
        90: cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE),
        180: cv2.rotate(image, cv2.ROTATE_180),
        270: cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE),
    }
    return rotations[degrees]


def _unrotate_box(box, crop_size, degrees):
    x, y, width, height = box
    original_width, original_height = crop_size
    if degrees == 90:
        return original_width - y - height, x, height, width
    if degrees == 180:
        return original_width - x - width, original_height - y - height, width, height
    if degrees == 270:
        return y, original_height - x - width, height, width
    return x, y, width, height


def _body_mask(image: np.ndarray):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(
        hsv,
        np.array((0, 0, BODY_VALUE_MIN), dtype=np.uint8),
        np.array((179, BODY_SATURATION_MAX, 255), dtype=np.uint8),
    )
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8))


def _is_tile_back(image: np.ndarray) -> bool:
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    blue = (
        (hsv[:, :, 0] >= 95)
        & (hsv[:, :, 0] <= 115)
        & (hsv[:, :, 1] > 30)
        & (hsv[:, :, 1] < 110)
        & (hsv[:, :, 2] > 175)
    )
    pale = (hsv[:, :, 1] <= 110) & (hsv[:, :, 2] >= 175)
    return blue.mean() >= 0.28 and pale.mean() >= 0.55


def _tile_from_box(region, box, confidence, origin=(0, 0), degrees=0, crop_size=None):
    x, y, width, height = box
    if crop_size is not None:
        x, y, width, height = _unrotate_box(box, crop_size, degrees)
    return {
        "region": region,
        "bbox": [origin[0] + x, origin[1] + y, width, height],
        "shape_score": round(float(confidence), 4),
        "label": None,
        "template_score": None,
    }


def _hand_tiles(image, base_rect, config):
    crop, origin = _extract_region(image, base_rect)
    mask = _body_mask(crop)
    height, width = crop.shape[:2]
    boxes = []
    for slot_index, box in enumerate(config["slots"]):
        x, y, tile_width, tile_height = box
        if x + tile_width > width or y + tile_height > height:
            continue
        patch = mask[y:y+tile_height, x:x+tile_width]
        fill = float(np.mean(patch > 0))
        band_scores = [
            float(np.mean(patch[round(start * tile_height):round(end * tile_height)] > 0))
            for start, end in config["presence_bands"]
        ]
        if fill < config["minimum_fill"] or min(band_scores) < 0.45:
            continue
        confidence = min(fill, *band_scores)
        boxes.append(_tile_from_box("hand", box, confidence, origin))
        boxes[-1]["slot"] = slot_index
    return boxes


def _contour_tiles(image, name, config, origin, degrees, original_crop_size):
    mask = _body_mask(image)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    minimum_width, minimum_height = config["min_size"]
    maximum_width, maximum_height = config["max_size"]
    boxes = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if not minimum_width <= width <= maximum_width:
            continue
        if not minimum_height <= height <= maximum_height:
            continue
        aspect = width / height
        if not 0.35 <= aspect <= 1.4:
            continue
        fill = cv2.contourArea(contour) / (width * height)
        if fill < config["minimum_fill"]:
            continue
        if "grid" in config and not _aligned_to_grid((x, y, width, height), config["grid"]):
            continue
        box = _tile_from_box(
            name, (x, y, width, height), fill, origin,
            degrees, original_crop_size,
        )
        boxes.append(box)
    if name == "dora":
        boxes = _merge_overlapping(boxes)
    return sorted(boxes, key=lambda item: (item["bbox"][1], item["bbox"][0]))


def _merge_overlapping(boxes):
    pending = list(boxes)
    merged = []
    while pending:
        current = pending.pop(0)
        grew = True
        while grew:
            grew = False
            for index, other in enumerate(pending):
                if not MahjongVision._overlaps(current["bbox"], other["bbox"]):
                    continue
                first = current["bbox"]
                second = other["bbox"]
                left, top = min(first[0], second[0]), min(first[1], second[1])
                right = max(first[0] + first[2], second[0] + second[2])
                bottom = max(first[1] + first[3], second[1] + second[3])
                current["bbox"] = [left, top, right - left, bottom - top]
                current["shape_score"] = max(current["shape_score"], other["shape_score"])
                pending.pop(index)
                grew = True
                break
        merged.append(current)
    return merged


def _aligned_to_grid(box, grid):
    x, y, width, height = box
    point = np.array((x + width / 2, y + height / 2), dtype=np.float64)
    origin = np.asarray(grid["origin"], dtype=np.float64)
    basis = np.column_stack(grid["basis"])
    try:
        column, row = np.rint(np.linalg.solve(basis, point - origin)).astype(int)
    except np.linalg.LinAlgError:
        return False
    residual = np.max(np.abs(point - origin - basis @ np.array((column, row))))
    return (
        residual <= grid["tolerance"]
        and 0 <= row < grid["rows"]
        and 0 <= column < grid["columns"]
    )


class MahjongVision:
    """Detect Mahjong Soul tile bodies in normalized table regions.

    This stage detects geometry only. It labels faces only when a compatible,
    user-supplied screenshot template exists for the detected tile.
    """

    def __init__(self, template_dir: str | Path | None = None, *, skin: str = DEFAULT_SKIN):
        if skin not in TILE_SKINS:
            choices = ", ".join(TILE_SKINS)
            raise VisionError(f"Unknown tile skin {skin!r}. Choose one of: {choices}.")
        self.skin = skin
        directory = Path(template_dir) if template_dir is not None else TEMPLATE_ROOT / skin
        self.template_bank = TileTemplateBank(directory)

    def recognize(self, source: str | Path | np.ndarray) -> VisionResult:
        image = read_image(source) if isinstance(source, (str, Path)) else source
        original, reference = _reference_image(image)
        height, width = original.shape[:2]
        reference_height, reference_width = reference.shape[:2]
        scale = (width / reference_width, height / reference_height)
        result_regions = {}

        for name, config in REGIONS.items():
            crop, origin = _extract_region(reference, config["rect"])
            if name == "hand":
                tiles = _hand_tiles(reference, config["rect"], config)
            else:
                original_crop_size = (crop.shape[1], crop.shape[0])
                rotated = _rotate_region(crop, config.get("rotation", 0))
                tiles = _contour_tiles(
                    rotated, name, config, origin,
                    config.get("rotation", 0), original_crop_size,
                )
            visible_tiles = []
            for tile in tiles:
                x, y, tile_width, tile_height = tile["bbox"]
                if config["kind"] == "meld" and any(
                    self._overlaps(
                        tile["bbox"],
                        [
                            round(hand_tile["bbox"][0] / scale[0]),
                            round(hand_tile["bbox"][1] / scale[1]),
                            round(hand_tile["bbox"][2] / scale[0]),
                            round(hand_tile["bbox"][3] / scale[1]),
                        ],
                    )
                    for hand_tile in result_regions.get("hand", {}).get("tiles", [])
                ):
                    continue
                if config["kind"] == "meld" and _is_tile_back(
                    reference[y:y+tile_height, x:x+tile_width]
                ):
                    continue
                original_box = [
                    round(x * scale[0]), round(y * scale[1]),
                    round(tile_width * scale[0]), round(tile_height * scale[1]),
                ]
                if self.template_bank.ready and _is_tile_back(
                    _rotate_region(
                        reference[y:y+tile_height, x:x+tile_width],
                        config.get("rotation", 0),
                    )
                ):
                    tile["template_score"] = {
                        "label": None,
                        "score": 0.0,
                        "margin": 0.0,
                        "candidate": None,
                        "reason": "tile_back",
                    }
                elif self.template_bank.ready:
                    face = reference[y:y+tile_height, x:x+tile_width]
                    face = _rotate_region(face, config.get("rotation", 0))
                    match = self.template_bank.classify(face)
                    tile["label"] = match.label
                    tile["template_score"] = match.as_dict()
                tile["bbox"] = original_box
                visible_tiles.append(tile)
            result_regions[name] = {"kind": config["kind"], "tiles": visible_tiles}

        return VisionResult(
            (width, height),
            scale,
            result_regions,
            {**self.template_bank.status, "skin": self.skin, "skin_name": TILE_SKINS[self.skin]},
        )

    @staticmethod
    def _overlaps(first, second):
        x1 = max(first[0], second[0])
        y1 = max(first[1], second[1])
        x2 = min(first[0] + first[2], second[0] + second[2])
        y2 = min(first[1] + first[3], second[1] + second[3])
        overlap = max(0, x2 - x1) * max(0, y2 - y1)
        smaller_area = min(first[2] * first[3], second[2] * second[3])
        return smaller_area > 0 and overlap / smaller_area >= 0.5


def annotate(image: np.ndarray, result: VisionResult) -> np.ndarray:
    output = image.copy()
    scale = max(output.shape[:2]) / 1366
    for name, region in result.regions.items():
        for index, item in enumerate(region["tiles"]):
            x, y, width, height = item["bbox"]
            color = (58, 210, 115) if item["label"] else (40, 195, 245)
            thickness = max(1, round(2 * scale))
            cv2.rectangle(output, (x, y), (x + width, y + height), color, thickness)
            prefix = {
                "hand": "H", "draw": "D", "dora": "D",
                "river_self": "S", "river_right": "R",
                "river_top": "T", "river_left": "L",
                "meld_self": "MS", "meld_right": "MR",
                "meld_top": "MT", "meld_left": "ML",
            }.get(name, "?")
            caption = item["label"] or f"{prefix}{item.get('slot', index)}"
            cv2.putText(
                output, caption, (x, min(output.shape[0] - 2, y + round(16 * scale))),
                cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA,
            )
    return output
