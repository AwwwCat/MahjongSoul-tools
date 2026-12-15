from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from time import monotonic

import cv2
import numpy as np

from ..state import canonical
from .templates import DEFAULT_SKIN, REQUIRED_LABELS, TILE_SKINS, TEMPLATE_ROOT, TileTemplateBank, face_surface_mask, normalize_face, surface_views
from .config import CLASSIFIER_BACKENDS, VISION_CONFIG, PROJECT_ROOT, inference_device
from .locator import RegionLocator
from .temporal import TileHistory
from .backs import TileBackReference
from .geometry import grid_edges_visible, row_boundary_visible, split_touching, variable_river
from .table_marks import KITA_AREAS


REFERENCE_SIZE = tuple(VISION_CONFIG["reference_size"])
ASPECT_TOLERANCE = VISION_CONFIG["aspect_tolerance"]
BODY_SATURATION_MAX = VISION_CONFIG["body_saturation_max"]
BODY_VALUE_MIN = VISION_CONFIG["body_value_min"]
FALLBACK_BODY_VALUE_MIN = VISION_CONFIG["fallback_body_value_min"]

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
        "minimum_fill": VISION_CONFIG["meld_minimum_fill"],
    },
    "meld_right": {
        "kind": "meld",
        "rect": (0.759883, 0.0, 0.131772, 0.445312),
        "rotation": 270,
        "min_size": (15, 20),
        "max_size": (90, 100),
        "minimum_fill": VISION_CONFIG["meld_minimum_fill"],
    },
    "meld_top": {
        "kind": "meld",
        "rect": (0.175695, 0.0, 0.202782, 0.101562),
        "rotation": 180,
        "min_size": (15, 16),
        "max_size": (90, 100),
        "minimum_fill": VISION_CONFIG["meld_minimum_fill"],
    },
    "meld_left": {
        "kind": "meld",
        "rect": (0.021962, 0.533854, 0.128111, 0.394531),
        "rotation": 90,
        "min_size": (15, 20),
        "max_size": (90, 100),
        "minimum_fill": VISION_CONFIG["meld_minimum_fill"],
    },
}

# Rectangles are in screen coordinates. Tile sizes refer to the rotated crop.
for _seat, (_x, _y, _w, _h) in KITA_AREAS.items():
    _width, _height = {"self": (54, 56), "top": (36, 36), "left": (43, 64), "right": (33, 54)}[_seat]
    REGIONS[f"kita_{_seat}"] = {
        "kind": "kita", "rotation": REGIONS[f"meld_{_seat}"]["rotation"],
        "rect": (_x/1366, _y/768, _w/1366, _h/768),
        "tile_size": (_width, _height),
        "min_size": (round(.72*_width), round(.72*_height)),
        "max_size": (round(1.24*_width), round(1.24*_height)),
        "minimum_fill": .60,
    }

for _region_name, _region_override in VISION_CONFIG["region_overrides"].items():
    if _region_name not in REGIONS or not isinstance(_region_override, dict):
        raise ValueError(f"config.json 中存在无效的视觉区域配置：{_region_name}")
    for _key, _value in _region_override.items():
        if _key == "grid" and isinstance(_value, dict):
            REGIONS[_region_name]["grid"] = {
                **REGIONS[_region_name].get("grid", {}),
                **_value,
            }
        else:
            REGIONS[_region_name][_key] = _value


class VisionError(ValueError):
    pass


@dataclass(frozen=True)
class VisionResult:
    image_size: tuple[int, int]
    reference_scale: tuple[float, float]
    regions: dict
    template_bank: dict
    offered_tile: dict | None = None

    @property
    def kita_candidates(self):
        counts = {name[5:]: sum(tile.get("label") == "north" for tile in region["tiles"])
                  for name, region in self.regions.items() if name.startswith("kita_")}
        return counts if len(counts) == 3 and sum(counts.values()) <= 4 else None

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
            "offered_tile": self.offered_tile,
        }


def _highlighted_offer(reference):
    hsv = cv2.cvtColor(reference, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (125, 80, 180), (170, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    candidates = []
    for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if not (25 < width < 150 and 25 < height < 120 and cv2.contourArea(contour) >= 100):
            continue
        for seat in ("river_right", "river_top", "river_left"):
            rx, ry, rw, rh = REGIONS[seat]["rect"]
            if (rx*reference.shape[1] < x+width/2 < (rx+rw)*reference.shape[1]
                    and ry*reference.shape[0] < y+height/2 < (ry+rh)*reference.shape[0]):
                candidates.append((seat, (x, y, width, height)))
    return candidates[0] if len(candidates) == 1 else None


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


def _rotate_box(box, crop_size, degrees):
    x, y, width, height = box
    original_width, original_height = crop_size
    if degrees == 90:
        return y, original_width-x-width, height, width
    if degrees == 180:
        return original_width-x-width, original_height-y-height, width, height
    if degrees == 270:
        return original_height-y-height, x, height, width
    return x, y, width, height


def _body_mask(
    image: np.ndarray,
    saturation_max: int = BODY_SATURATION_MAX,
    value_min: int = BODY_VALUE_MIN,
):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(
        hsv,
        np.array((0, 0, value_min), dtype=np.uint8),
        np.array((179, saturation_max, 255), dtype=np.uint8),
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
    lift = min(40, origin[1])
    mask = _body_mask(image[origin[1]-lift:origin[1]+crop.shape[0], origin[0]:origin[0]+crop.shape[1]])
    height, width = crop.shape[:2]
    boxes = []
    for slot_index, box in enumerate(config["slots"]):
        x, y, tile_width, tile_height = box
        if x + tile_width > width or y + tile_height > height:
            continue
        candidates = []
        for offset in range(lift+1):
            patch = mask[y+lift-offset:y+lift-offset+tile_height, x:x+tile_width]
            fill = float(np.mean(patch > 0))
            bands = [float(np.mean(patch[round(start*tile_height):round(end*tile_height)] > 0)) for start, end in config["presence_bands"]]
            if fill >= config["minimum_fill"] and min(bands) >= 0.45:
                candidates.append((min(fill, *bands), offset))
                if offset == 0:
                    break
        if not candidates:
            continue
        confidence, offset = max(candidates)
        boxes.append(_tile_from_box("hand", (x, y-offset, tile_width, tile_height), confidence, origin))
        boxes[-1]["slot"] = slot_index
    return boxes


def _face_angles(config, tile):
    rotation = config.get("rotation", 0)
    if config["kind"] not in {"river", "meld"}:
        return (rotation,)
    turns = ((rotation + 90) % 360, (rotation + 270) % 360)
    if tile.get("orientation_detected"):
        return turns if tile.get("sideways") else (rotation,)
    return (rotation, *turns)


def _grid_slot(box, grid):
    x, y, width, height = box
    point = np.array((x + width / 2, y + height / 2), dtype=np.float64)
    origin = np.asarray(grid["origin"], dtype=np.float64)
    basis = np.column_stack(grid["basis"])
    try:
        column, row = np.rint(np.linalg.solve(basis, point - origin)).astype(int)
    except np.linalg.LinAlgError:
        return None, float("inf")
    residual = np.max(np.abs(point - origin - basis @ np.array((column, row))))
    return (int(row), int(column)), float(residual)


def _recover_river_slots(boxes, grid, region_name, image, diagnostics=None):
    if not boxes:
        return boxes
    dynamic=variable_river(boxes,grid,image,diagnostics,VISION_CONFIG['river_recover_missing_slots'])
    if dynamic is not None:
        return dynamic
    slots = {}
    columns, rows = grid["columns"], grid["rows"]
    for tile in boxes:
        slot, residual = _grid_slot(tile["bbox"], grid)
        if (
            slot is not None and residual <= grid["tolerance"]
            and 0 <= slot[0] < rows and 0 <= slot[1] < columns
        ):
            tile["slot"] = slot
            previous = slots.get(slot)
            if previous is None or tile["shape_score"] > previous["shape_score"]:
                slots[slot] = tile
    if not slots:
        return []

    last_index = max(row * columns + column for row, column in slots)
    widths = [tile["bbox"][2] for tile in slots.values()]
    heights = [tile["bbox"][3] for tile in slots.values()]
    tile_width, tile_height = int(np.median(widths)), int(np.median(heights))
    origin = np.asarray(grid["origin"], dtype=np.float64)
    basis = np.column_stack(grid["basis"])
    recovered = []
    for index in range(last_index + 1):
        row, column = divmod(index, columns)
        if (row, column) in slots:
            recovered.append(slots[row, column])
            continue
        if not VISION_CONFIG["river_recover_missing_slots"]:
            if diagnostics is not None:
                diagnostics["incomplete"] = True
            break
        center = origin + basis @ np.array((column, row), dtype=np.float64)
        box = [
            int(round(center[0] - tile_width / 2)),
            int(round(center[1] - tile_height / 2)),
            tile_width, tile_height,
        ]
        x, y, width, height = box
        if x < 0 or y < 0 or x + width > image.shape[1] or y + height > image.shape[0]:
            if diagnostics is not None:
                diagnostics["incomplete"] = True
            break
        fill = float(face_surface_mask(image[y:y+height, x:x+width]).mean())
        if fill < VISION_CONFIG["face_parameters"]["surface_min_fraction"]:
            if diagnostics is not None:
                diagnostics["incomplete"] = True
            break
        recovered.append({
            "region": region_name,
            "bbox": box,
            "shape_score": round(fill, 4),
            "label": None,
            "template_score": None,
            "slot": (row, column),
            "recovered_from_grid": True,
        })
    return sorted(recovered, key=lambda item: item["slot"])


def _split_grid_contour(box, grid):
    x, y, width, height = box
    column_pitch = float(np.linalg.norm(grid["basis"][0]))
    row_pitch = float(np.linalg.norm(grid["basis"][1]))
    columns = max(1, int(round(width / column_pitch))) if width >= 1.6 * column_pitch else 1
    rows = max(1, int(round(height / row_pitch))) if height >= 1.6 * row_pitch else 1
    if columns == rows == 1:
        return [box]
    pieces = []
    for row in range(rows):
        top, bottom = round(y + row * height / rows), round(y + (row + 1) * height / rows)
        for column in range(columns):
            left, right = round(x + column * width / columns), round(x + (column + 1) * width / columns)
            pieces.append((left, top, right - left, bottom - top))
    return pieces


def _contour_tiles(image, name, config, origin, degrees, original_crop_size, diagnostics=None):
    minimum_width, minimum_height = config["min_size"]
    maximum_width, maximum_height = config["max_size"]
    side_river = name in {"river_left", "river_right"}
    candidates = {}
    thresholds = [BODY_VALUE_MIN]
    if config["kind"] == "meld":
        thresholds.append(FALLBACK_BODY_VALUE_MIN)
    for value_min in thresholds:
        if config["kind"] in {"river", "kita"}:
            mask = face_surface_mask(image).astype(np.uint8) * 255
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8))
        else:
            mask = _body_mask(image, value_min=value_min)
        # Perspective makes neighbouring bounding rectangles overlap. Keep the
        # live mask of the two newest tiles, never pixels from an older frame.
        frontier = []
        for x, y, width, height in config.get("frontier_boxes", ()):
            patch = mask[max(0,y):max(0,y+height), max(0,x):max(0,x+width)]
            frontier.append((patch, patch.copy()))
        for locked in config.get("locked_boxes", ()):
            x, y, width, height = locked["bbox"]
            if name == "river_self":
                # The front edge of a discard can cover the top of the next
                # row before that new tile has a confirmed frontier box.
                grid = config["grid"]
                row, column = locked["slot"]
                midline = round(grid["origin"][1] + column * grid["basis"][0][1]
                                + (row + .5) * grid["basis"][1][1])
                height = min(height, max(0, midline - y))
            mask[max(0,y):max(0,y+height), max(0,x):max(0,x+width)] = 0
        for patch, current_pixels in frontier:
            patch[:] = current_pixels
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            area = cv2.contourArea(contour)
            contour_box = cv2.boundingRect(contour)
            x, y, width, height = contour_box
            if config["kind"] == "river" and height > 1.6 * np.linalg.norm(config["grid"]["basis"][1]):
                row_pitch = np.linalg.norm(config["grid"]["basis"][1])
                column_pitch = np.linalg.norm(config["grid"]["basis"][0])
                rows = max(1, round(height/row_pitch))
                separated = width <= 1.5*column_pitch and rows >= 2
                for row in range(1, rows):
                    boundary = round(y+row*height/rows)
                    gutters = mask[max(y,boundary-3):min(y+height,boundary+4), x:x+width]
                    separated = separated and bool(gutters.size) and (
                        float((gutters > 0).mean(axis=1).min()) < .45
                        or row_boundary_visible(image, contour_box, boundary)
                    )
                if not separated and width > 1.5*column_pitch:
                    separated = grid_edges_visible(image, contour_box, config["grid"])
                if not separated:
                    if diagnostics is not None:
                        diagnostics["obstructed"] = True
                    continue
            if config['kind'] in {'meld', 'kita'}:
                nominal=config.get('tile_size',{'meld_self':(47,65),'meld_top':(35,40)}.get(name,(27,43)))
                # Near the viewer a single side meld grows in both dimensions.
                # A tall glyph stroke is not a seam between two tiles.
                if (name in {"meld_left", "meld_right"}
                        and width * nominal[1] < 1.5 * height * nominal[0]):
                    pieces = [contour_box]
                else:
                    pieces = split_touching(image, contour_box, nominal)
                # The clock can join the first exposed north into a much wider blob.
                # Only recover its calibrated slot when the top-left edge is present.
                if (name == "kita_self" and pieces[0][2] > maximum_width
                        and abs(x-18) <= 4 and abs(y-31) <= 4):
                    pieces[0] = (18, 31, *nominal)
            elif 'grid' in config:
                grid=config['grid']
                pitch = np.linalg.norm(grid['basis'][0])
                # The central stroke of a sideways wind can look like a seam.
                # Use the full side-seat pitch when testing for two tiles.
                nominal = (pitch if side_river else pitch * .9, np.linalg.norm(grid['basis'][1]) * .85)
                # Keep a single sideways tile intact; use real seams for columns.
                if height<1.6*np.linalg.norm(grid['basis'][1]):
                    pieces=split_touching(image,contour_box,nominal)
                else:
                    pieces=_split_grid_contour(contour_box,grid)
            else:
                pieces=[contour_box]
            for x, y, width, height in pieces:
                if name == "kita_self" and abs(y-31) > 3:
                    continue
                if side_river and len(pieces) > 1 and width > 1.22 * pitch:
                    # A split piece inherits its taller neighbour's box. Exclude
                    # detached pixels from the preceding row before testing tilt.
                    surface = mask[y:y+height, x:x+width]
                    count, _, stats, _ = cv2.connectedComponentsWithStats(surface)
                    if count <= 1:
                        continue
                    component = stats[1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])]
                    y += int(component[cv2.CC_STAT_TOP])
                    height = int(component[cv2.CC_STAT_HEIGHT])
                # A slanted group can be taller than its individual tiles. Fit
                # narrow split pieces to their own surface before aspect checks.
                if name in {"meld_left", "meld_right"} and len(pieces) > 1 and width < .35 * height:
                    surface = mask[y:y+height, x:x+width]
                    rows = np.flatnonzero(np.count_nonzero(surface, axis=1) >= width * config["minimum_fill"])
                    if not rows.size:
                        continue
                    y += int(rows[0])
                    height = int(rows[-1] - rows[0] + 1)
                if not minimum_width <= width <= maximum_width or not minimum_height <= height <= maximum_height:
                    continue
                aspect = width / height
                if not 0.35 <= aspect <= (2.2 if config["kind"] in {"meld","river"} else 1.4):
                    continue
                if name == "meld_self" and width*height < 1000:
                    continue
                minimum_fill = config["minimum_fill"]
                if config["kind"] == "river":
                    fill = float((mask[y:y+height, x:x+width] > 0).mean())
                    minimum_fill = max(minimum_fill, VISION_CONFIG["face_parameters"]["surface_min_fraction"])
                else:
                    fill = float((mask[y:y+height, x:x+width] > 0).mean())
                if fill < minimum_fill:
                    continue
                box = (x, y, width, height)
                if "grid" in config and config['kind']!='river' and not _aligned_to_grid(box, config["grid"]):
                    continue
                key = tuple(box)
                candidates[key] = max(fill, candidates.get(key, 0.0))
        if candidates:
            break
    local_boxes = [
        {"bbox": list(box), "shape_score": fill}
        for box, fill in candidates.items()
    ]
    local_boxes.extend(config.get("locked_boxes", ()))
    if config["kind"] in {"river", "meld", "kita"}:
        # A disconnected pale island inside a dark glyph can form a second
        # external contour. It is part of the enclosing tile, not another tile.
        # Allow a one-pixel contour edge discrepancy on compressed river faces.
        padding = 1 if config["kind"] == "river" else 0
        local_boxes = [item for item in local_boxes if "slot" in item or not any(
            outer[0]-padding <= item["bbox"][0] and outer[1]-padding <= item["bbox"][1]
            and outer[0]+outer[2]+padding >= item["bbox"][0]+item["bbox"][2]
            and outer[1]+outer[3]+padding >= item["bbox"][1]+item["bbox"][3]
            and outer[2]*outer[3] > 1.5*item["bbox"][2]*item["bbox"][3]
            for outer in candidates)]
    if "grid" in config and config["kind"] == "river":
        local_boxes = _recover_river_slots(local_boxes, config["grid"], name, image, diagnostics)
    boxes = []
    for item in local_boxes:
        box = _tile_from_box(name, item["bbox"], item["shape_score"], origin, degrees, original_crop_size)
        if "slot" in item:
            box["slot"] = item["slot"]
        if item.get("recovered_from_grid"):
            box["recovered_from_grid"] = True
        if item.get('sideways'):
            box['sideways']=True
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
    slot, residual = _grid_slot(box, grid)
    if slot is None:
        return False
    row, column = slot
    return (
        residual <= grid["tolerance"]
        and 0 <= row < grid["rows"]
        and 0 <= column < grid["columns"]
    )


class MahjongVision:
    """Detect tile geometry, then classify cropped faces with the configured backend."""
    supports_state_tracking = True

    def __init__(self, template_dir: str | Path | None = None, *, skin: str = DEFAULT_SKIN, device=None):
        self._locator = None
        self.device = inference_device() if device is None else device
        if skin not in TILE_SKINS:
            choices = ", ".join(TILE_SKINS)
            raise VisionError(f"Unknown tile skin {skin!r}. Choose one of: {choices}.")
        self.backend = VISION_CONFIG["classifier_backend"]
        if self.backend not in CLASSIFIER_BACKENDS:
            choices = ", ".join(CLASSIFIER_BACKENDS)
            raise VisionError(f"vision.classifier_backend 无效，请选择 {choices}。")
        self.skin = skin
        directory = Path(template_dir) if template_dir is not None else TEMPLATE_ROOT / skin
        self.template_bank = TileTemplateBank(directory)
        self._history = TileHistory(
            VISION_CONFIG["temporal_difference_threshold"],
            VISION_CONFIG["temporal_refresh_seconds"],
            box_tolerance=VISION_CONFIG["temporal_box_tolerance"],
            brightness_tolerance=VISION_CONFIG["temporal_brightness_tolerance"],
            pixel_noise_tolerance=VISION_CONFIG["temporal_pixel_noise_tolerance"],
        )
        self._last_offer = None
        self._offer_label_frames = 0
        self._own_meld_count = 0
        self._confirmed_regions = {}
        self._back_reference = TileBackReference()
        self._validate_stream_config()
        self.tile_classifier = None
        if self.backend != "template":
            from .classifier import create_tile_classifier

            try:
                self.tile_classifier = create_tile_classifier(self.device)
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                raise VisionError(
                    "无法加载单牌分类模型。请检查 vision.tile_model 设置，"
                    "并确认已训练模型文件位于 models/yolo。"
                ) from error

    @property
    def pure_model(self):
        return self.backend == "yolo"

    def enable_stream_location(self):
        directory = PROJECT_ROOT / "datasets" / "captures" if VISION_CONFIG.get("collect_regions") is True else None
        self._locator = RegionLocator(VISION_CONFIG.get("region_locator", "yolo") == "yolo", directory,
                                      device=self.device, warmup=True)
        # Initialize CUDA kernels before taking the first time-sensitive frame.
        if self.tile_classifier and self.tile_classifier.status.get("device") == "cuda":
            self.tile_classifier.classify_many([np.zeros((48, 32, 3), np.uint8)], [(0,)])

    def set_confirmed_riichi(self, seats):
        if self._locator is not None:
            self._locator.riichi = {f"river_{seat}" for seat, active in seats.items() if active}

    def set_confirmed_regions(self, regions):
        self._confirmed_regions = regions

    def reset_tracking(self):
        if self._locator is not None:
            self._locator.reset()
        self._history.begin(None)
        self._history.finish()
        self._confirmed_regions = {}
        self._own_meld_count = 0
        self._last_offer = None
        self._offer_label_frames = 0

    def _trusted_tile(self, name, tile, scale):
        trusted = getattr(self, "_confirmed_regions", {}).get(name, {}).get("tiles", [])
        if not name.startswith(("river_", "meld_")):
            return None
        candidates = trusted[:-2] if name.startswith("river_") else trusted
        box = [round(value*scale[index % 2]) for index, value in enumerate(tile["bbox"])]
        # Only the last confirmed discard can be claimed. A model crop of the
        # preceding face may omit the rim included by the contour fallback.
        if name.startswith("river_") and len(trusted) >= 2 and tile.get("orientation_detected"):
            old = trusted[-2]
            if (old.get("label") and old.get("bbox") and old.get("slot") == tile.get("slot")
                    and bool(old.get("sideways")) == bool(tile.get("sideways"))):
                x, y, w, h = box
                a, b, u, v = old["bbox"]
                overlap = (max(0, min(x+w, a+u) - max(x, a))
                           * max(0, min(y+h, b+v) - max(y, b)))
                if overlap > 0 and overlap >= .7 * (w*h + u*v - overlap):
                    return old
        return next((old for old in candidates if old.get("label") is not None and old.get("bbox")
                     and max(abs(a-b) for a, b in zip(old["bbox"], box)) <= 6
                     and (not name.startswith("river_") or old.get("slot") == tile.get("slot"))), None)

    @staticmethod
    def _validate_stream_config():
        labels = VISION_CONFIG["hybrid_verify_labels"]
        if (not isinstance(labels, list) or any(not isinstance(label, str) or label not in REQUIRED_LABELS for label in labels)
                or len(labels) != len(set(labels))):
            raise VisionError("hybrid_verify_labels 必须是无重复的合法牌名列表。")
        for key in ("river_match_score_threshold", "meld_match_score_threshold"):
            value = VISION_CONFIG[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
                raise VisionError(f"{key} 必须是 0 到 1 之间的数值。")
        for key in ("hybrid_max_tiles_per_frame", "hybrid_stable_frames", "river_stable_frames"):
            value = VISION_CONFIG[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise VisionError(f"{key} 必须是正整数。")
        initial_limit = VISION_CONFIG.get("hybrid_initial_river_limit", 0)
        if isinstance(initial_limit, bool) or not isinstance(initial_limit, int) or initial_limit < 0:
            raise VisionError("hybrid_initial_river_limit 必须是非负整数。")
        for key in (
            "hybrid_retry_seconds", "temporal_difference_threshold", "temporal_refresh_seconds",
        ):
            value = VISION_CONFIG[key]
            if (
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not np.isfinite(value)
                or (value < 0 if key == "temporal_refresh_seconds" else value <= 0)
            ):
                requirement = "非负数" if key == "temporal_refresh_seconds" else "正数"
                raise VisionError(f"{key} 必须是{requirement}。")

    def _requires_verification(self, match, kind):
        if kind == "kita":
            kind = "meld"
        return (self.backend == "hybrid" and kind in {"river", "meld"} and match.label is not None
                and (match.label in VISION_CONFIG["hybrid_verify_labels"]
                     or match.score < VISION_CONFIG[f"{kind}_match_score_threshold"]))

    def recognize(
        self,
        source: str | Path | np.ndarray,
        *,
        regions: tuple[str, ...] | None = None,
        incremental: bool = False,
    ) -> VisionResult:
        image = read_image(source) if isinstance(source, (str, Path)) else source
        original, reference = _reference_image(image)
        self._back_reference.observe(reference)
        height, width = original.shape[:2]
        reference_height, reference_width = reference.shape[:2]
        scale = (width / reference_width, height / reference_height)
        result_regions = {}
        selected_regions = (tuple(name for name in REGIONS if name != "dora" and not name.startswith("kita_"))
                            if regions is None else tuple(regions))
        unknown_regions = set(selected_regions) - REGIONS.keys()
        if unknown_regions:
            names = ", ".join(sorted(unknown_regions))
            raise VisionError(f"Unknown recognition regions: {names}.")
        now = monotonic()
        self._history.begin((width, height))
        model_requests = []
        statistics = {"reused_tiles": 0, "template_calls": 0, "model_tiles": 0}
        offered_tile = self._recognize_offer(reference, scale, now, incremental, statistics)
        unfiltered_hand_count = 0

        for name in selected_regions:
            config = REGIONS[name]
            if name == "draw" and self._own_meld_count:
                waiting = 13-3*self._own_meld_count
                hand_config = REGIONS["hand"]
                hand_x = round(hand_config["rect"][0]*reference_width)
                slot_x, _, slot_width, _ = hand_config["slots"][waiting]
                left = hand_x+slot_x-5
                config = {**config, "rect": (left/reference_width, config["rect"][1],
                                             (2*slot_width+10)/reference_width, config["rect"][3])}
            diagnostics = {}
            pending_tiles = 0
            pending_boxes = []
            crop, origin = _extract_region(reference, config["rect"])
            if name == "hand":
                tiles = _hand_tiles(reference, config["rect"], config)
                unfiltered_hand_count = len(tiles)
                if self._own_meld_count:
                    tiles = [tile for tile in tiles if tile["slot"] < 13-3*self._own_meld_count]
            else:
                original_crop_size = (crop.shape[1], crop.shape[0])
                rotated = _rotate_region(crop, config.get("rotation", 0))
                found = self._locator.locate(name, rotated, config) if self._locator else None
                if not found and incremental and config["kind"] == "river":
                    locked = []
                    frontier = []
                    previous = self._confirmed_regions.get(name, {}).get("tiles", [])
                    for index, old in enumerate(previous):
                        if old.get("label") is None or "slot" not in old or not old.get("bbox"):
                            continue
                        bx, by, bw, bh = [round(value/scale[axis % 2]) for axis, value in enumerate(old["bbox"])]
                        box = _rotate_box((bx-origin[0], by-origin[1], bw, bh), original_crop_size, config.get("rotation",0))
                        if index >= len(previous)-2:
                            frontier.append(box)
                        else:
                            locked.append({"bbox": list(box), "shape_score": old.get("shape_score",1), "slot": old["slot"]})
                    config = {**config, "locked_boxes": locked, "frontier_boxes": frontier if locked else ()}
                if found:
                    tiles = []
                    upright_heights = [box[3] for box, cls, _ in found if cls == 0]
                    for index, (box, cls, confidence) in enumerate(found):
                        tile = _tile_from_box(name, box, confidence, origin, config["rotation"], original_crop_size)
                        tile["orientation_detected"] = True
                        if config["kind"] == "river":
                            tile["slot"] = divmod(index, config["grid"]["columns"])
                        if cls == 1:
                            tile["sideways"] = True
                        elif (cls == 0 and name in {"meld_left", "meld_right"} and confidence < .8
                              and len(upright_heights) >= 3 and box[3] < .85 * np.median(upright_heights)):
                            tile["check_orientation"] = True
                        if cls == 2:
                            tile["is_back"] = True
                        tiles.append(tile)
                    tiles.sort(key=lambda t: (t["bbox"][1], t["bbox"][0]))
                else:
                    tiles = _contour_tiles(
                        rotated, name, config, origin,
                        config.get("rotation", 0), original_crop_size,
                        diagnostics,
                    )
                # At settlement the concealed row falls into the upper edge
                # of the meld crop. A real group has at least one base tile.
                if name == "meld_self" and found == [] and not any(
                    t["bbox"][1] + t["bbox"][3]/2 >= origin[1] + crop.shape[0]*.4 for t in tiles
                ):
                    tiles = []
                if name == "draw":
                    # Exposed tiles are smaller than concealed tiles and may enter the old draw ROI.
                    minimum_draw_height = REGIONS["hand"]["slots"][0][3]*.8
                    tiles = [tile for tile in tiles if tile["bbox"][3] >= minimum_draw_height]
            classifier_indices = []
            classifier_faces = []
            classifier_rotations = []
            if self.backend in {"model", "yolo"}:
                for index, tile in enumerate(tiles):
                    if incremental and self._trusted_tile(name, tile, scale) is not None:
                        continue
                    x, y, tile_width, tile_height = tile["bbox"]
                    face = reference[y:y+tile_height, x:x+tile_width]
                    if face.size:
                        if incremental:
                            observation = self._history.observe(name, tile["bbox"], face)
                            if self._history.reusable(observation, now) or (
                                config["kind"] == "river"
                                and observation.stable_frames < VISION_CONFIG["river_stable_frames"]
                            ):
                                continue
                        if tile.get("is_back") or self._is_back(face):
                            continue
                        classifier_indices.append(index)
                        classifier_faces.append(face)
                        classifier_rotations.append(_face_angles(config, tile))
                predictions = self.tile_classifier.classify_many(
                    classifier_faces, classifier_rotations
                ) if classifier_faces else []
                statistics["model_tiles"] += len(classifier_faces)
                prediction_by_index = dict(zip(classifier_indices, predictions))
            else:
                prediction_by_index = {}
            visible_tiles = []
            for tile_index, tile in enumerate(tiles):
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
                    for region in ("hand", "draw")
                    for hand_tile in result_regions.get(region, {}).get("tiles", [])
                ):
                    continue
                face = reference[y:y+tile_height, x:x+tile_width]
                if not face.size:
                    continue
                original_box = [
                    round(x * scale[0]), round(y * scale[1]),
                    round(tile_width * scale[0]), round(tile_height * scale[1]),
                ]
                if incremental and config["kind"] in {"river", "meld"}:
                    # Geometry remains observable even when a label is reusable.
                    fixed = self._trusted_tile(name, tile, scale)
                    if fixed is not None:
                        tile.update(self._classification(fixed))
                        tile["bbox"] = original_box
                        visible_tiles.append(tile)
                        statistics["reused_tiles"] += 1
                        continue
                observation = self._history.observe(name, tile["bbox"], face)
                if incremental and self._history.reusable(observation, now):
                    tile.update(observation.classification)
                    tile["bbox"] = original_box
                    visible_tiles.append(tile)
                    statistics["reused_tiles"] += 1
                    continue
                is_back = tile.get("is_back") or self._is_back(face)
                if config["kind"] == "meld" and not is_back and normalize_face(face) is None:
                    continue
                if (
                    incremental and config["kind"] == "river"
                    and observation.stable_frames < VISION_CONFIG["river_stable_frames"]
                ):
                    pending_tiles += 1
                    pending_boxes.append({"bbox": original_box, "stable_frames": observation.stable_frames})
                    continue
                if is_back:
                    tile["is_back"] = True
                    tile["label"] = None
                    tile["template_score"] = {
                        "label": None,
                        "score": 0.0,
                        "margin": 0.0,
                        "candidate": None,
                        "reason": "tile_back",
                    }
                else:
                    prediction = prediction_by_index.get(tile_index)
                    if prediction is not None:
                        tile["classifier_score"] = prediction
                        tile["label"] = prediction["label"]
                        tile["classification_source"] = "yolo"
                    if self.template_bank.ready and not self.pure_model:
                        match = self.template_bank.classify(face)
                        if (tile.get("check_orientation") and match.label is not None and match.orientation is not None
                                and (match.orientation - config["rotation"]) % 180 == 90):
                            tile["sideways"] = True
                        if (name in {"meld_left", "meld_right"} and match.candidate in {"0m", "0p", "0s"}
                                and (match.label is None or match.score < VISION_CONFIG["meld_match_score_threshold"])):
                            # Perspective normalization depends on the crop's axes.
                            rotation = config["rotation"]
                            upright = np.ascontiguousarray(np.rot90(face, rotation // 90))
                            retry = self.template_bank.classify(upright)
                            statistics["template_calls"] += 1
                            if (retry.label == match.candidate
                                    and retry.score >= VISION_CONFIG["meld_match_score_threshold"]):
                                match = replace(retry, orientation=(retry.orientation + rotation) % 360)
                        # Red pin and sou can match one another after a quarter
                        # turn. Check the face against the observed river layout.
                        red_axis_conflict = (
                            self.backend == "hybrid" and config["kind"] == "river"
                            and match.label in {"0p", "0s"} and match.orientation is not None
                            and ((match.orientation - config["rotation"]) % 180 == 90)
                            != bool(tile.get("sideways"))
                        )
                        if red_axis_conflict or self._requires_verification(match, config["kind"]):
                            match = replace(match, label=None, reason="template_requires_model_verification")
                        elif (self.backend == "template" and config["kind"] in {"meld", "kita"}
                              and match.label is not None and match.score < VISION_CONFIG["meld_match_score_threshold"]):
                            match = replace(match, label=None, reason="low_meld_template_score")
                        tile["template_score"] = match.as_dict()
                        statistics["template_calls"] += 1
                        if (
                            tile.get("label") in {"5m", "5p", "5s"}
                            and match.label in {"0m", "0p", "0s"}
                            and match.score >= self.template_bank.threshold
                            and match.margin >= self.template_bank.minimum_margin
                        ):
                            tile["label"] = match.label
                            tile["classification_source"] = "template_red_five"
                        elif tile.get("label") is None and match.label is not None:
                            tile["label"] = match.label
                            tile["classification_source"] = "template" if prediction is None else "template_fallback"
                if (
                    self.backend == "hybrid"
                    and config["kind"] in {"river", "meld", "kita"}
                    and tile.get("label") is None
                    and not is_back
                    and (not incremental or (
                        observation.stable_frames >= VISION_CONFIG["hybrid_stable_frames"]
                        and now - observation.model_attempt_at >= VISION_CONFIG["hybrid_retry_seconds"]
                    ))
                ):
                    angles = _face_angles(config, tile)
                    model_requests.append((observation, tile, face.copy(), angles))
                self._history.remember(observation, self._classification(tile), now)
                tile["bbox"] = original_box
                visible_tiles.append(tile)
            if config["kind"] == "meld":
                visible_tiles = self._keep_kan_backs(visible_tiles, vertical=name in {"meld_right", "meld_left"})
            if name == "dora":
                visible_tiles = [tile for tile in visible_tiles if not tile.get("is_back")]
            if config["kind"] == "river" and all("slot" in tile for tile in visible_tiles):
                by_slot = {tuple(tile["slot"]): tile for tile in visible_tiles}
                visible_tiles = []
                grid = config["grid"]
                previous_count = len(by_slot)
                for index in range(grid["rows"] * grid["columns"]):
                    tile = by_slot.get(divmod(index, grid["columns"]))
                    if tile is None:
                        break
                    visible_tiles.append(tile)
                if len(visible_tiles) != previous_count:
                    diagnostics["incomplete"] = True
            result_regions[name] = {
                "kind": config["kind"], "tiles": visible_tiles,
                "complete": not pending_tiles and not any(diagnostics.values()),
                "pending_tiles": pending_tiles,
                "pending_boxes": pending_boxes, "diagnostics": diagnostics,
            }

        if self.backend == "hybrid":
            self._review_melds(reference, result_regions, scale, now, statistics, incremental=incremental)
        if model_requests:
            # Two frames can share a Windows clock tick. Only suppress a
            # second inference when this frame actually reviewed the tile.
            model_requests = [request for request in model_requests
                              if request[1].get("label") is None and not request[1].get("meld_classifier_score")]
            model_requests.sort(key=lambda request: request[0].model_attempt_at)
            budget = max(0, VISION_CONFIG["hybrid_max_tiles_per_frame"]-statistics["model_tiles"])
            requests = model_requests[:budget]
            if incremental and self._locator is not None and not self._confirmed_regions:
                # Mid-hand calibration may queue several rows at once. Only
                # river crops may use the extra capacity before the first snapshot.
                limit = VISION_CONFIG.get("hybrid_initial_river_limit", 0)
                for request in model_requests[budget:]:
                    if statistics["model_tiles"] + len(requests) >= limit:
                        break
                    if request[1]["region"].startswith("river_"):
                        requests.append(request)
            predictions = self.tile_classifier.classify_many(
                [request[2] for request in requests],
                [request[3] for request in requests],
            ) if requests else []
            if len(predictions) != len(requests):
                raise VisionError("单牌模型返回数量与请求数量不一致。")
            for (observation, tile, _face, _rotations), prediction in zip(requests, predictions):
                observation.model_attempt_at = now
                tile["classifier_score"] = prediction
                tile["label"] = prediction["label"]
                verification = (tile.get("template_score") or {}).get("reason") == "template_requires_model_verification"
                tile["classification_source"] = "yolo_verified" if verification else "yolo_fallback"
                self._history.remember(observation, self._classification(tile), now)
            statistics["model_tiles"] += len(requests)
        if self.backend == "hybrid":
            self._review_conflicts(reference,result_regions,scale,now,statistics)
        own_melds = result_regions.get("meld_self")
        if own_melds is not None and own_melds.get("complete") is True:
            from ..state.tiles import parse_melds as _self_melds
            try:
                declared = _self_melds(own_melds)
            except ValueError:
                # Keep the previous layout until the exposed groups are fully identified.
                declared = None
            if declared or (declared == () and unfiltered_hand_count >= 12):
                self._own_meld_count = len(declared)
        if self._locator:
            for name, region in result_regions.items():
                if region["kind"] in {"river", "meld"}:
                    self._locator.check_result(
                        name, region, review_sideways=(
                            incremental and self.backend == "hybrid" and VISION_CONFIG["hybrid_max_tiles_per_frame"] >= 2
                        ),
                    )
                    if self._locator.directory is None:
                        continue
                    cfg = REGIONS[name]
                    crop, _ = _extract_region(reference, cfg["rect"])
                    self._locator.collect(name, _rotate_region(crop, cfg["rotation"]),
                                          region["tiles"], region["complete"])
        self._history.finish()
        return VisionResult(
            (width, height),
            scale,
            result_regions,
            {
                **self.template_bank.status,
                "classifier": self.tile_classifier.status if self.tile_classifier else {"name": "template"},
                "locator_devices": {kind: model.device for kind, model in self._locator.sessions.items()}
                                   if self._locator else {},
                "skin": self.skin,
                "skin_name": TILE_SKINS[self.skin],
                "processing": statistics,
                "backend": self.backend,
            },
            offered_tile,
        )

    def _is_back(self, face):
        return _is_tile_back(face) or self._back_reference.matches(face)

    @staticmethod
    def _keep_kan_backs(tiles, *, vertical=False):
        ordered = sorted(tiles, key=lambda tile: (tile["bbox"][int(vertical)], tile["bbox"][int(not vertical)]))
        keep = set()
        for start in range(len(ordered)-3):
            group = ordered[start:start+4]
            axis = int(vertical)
            cross = 1-axis
            adjacent = all(
                second[axis]-first[axis]-first[axis+2] <= .75*max(first[axis+2], second[axis+2])
                and abs((first[cross]+first[cross+2]/2)-(second[cross]+second[cross+2]/2))
                    <= .75*max(first[cross+2], second[cross+2])
                for first, second in zip((tile['bbox'] for tile in group),
                                         (tile['bbox'] for tile in group[1:]))
            )
            if not adjacent:
                continue
            faces = [tile.get("label") for tile in group if not tile.get("is_back")]
            faces = ["5"+face[1:] if face and face.startswith("0") else face for face in faces]
            if len(faces) == 2 and faces[0] is not None and faces[0] == faces[1]:
                keep.update(id(tile) for tile in group if tile.get("is_back"))
        # Opponents' concealed rows can touch the meld ROI. Covered tiles alone
        # are not a meld; keep backs only beside two matching revealed kan faces.
        return [tile for tile in tiles if not tile.get("is_back") or id(tile) in keep]

    def _recognize_offer(self, reference, scale, now, incremental, statistics):
        highlighted = _highlighted_offer(reference)
        if highlighted is None:
            self._last_offer = None
            self._offer_label_frames = 0
            return None
        seat, (x, y, width, height) = highlighted
        cx, cy, fw, fh = {
            "river_top": (.5, .5, .5, .72),
            "river_right": (.5, .36, .60, .47),
            "river_left": (.55, .39, .74, .55),
        }[seat]
        faces, boxes = [], []
        for factor in (.94, 1.0, 1.06):
            w, h = round(width*fw*factor), round(height*fh*factor)
            bx, by = round(x+width*cx-w/2), round(y+height*cy-h/2)
            boxes.append((bx, by, w, h))
            faces.append(reference[by:by+h, bx:bx+w])
        box, face = boxes[1], faces[1]
        observation = self._history.observe("offered_tile", box, face)
        result = {"seat": seat, "bbox": [round(value*scale[index % 2]) for index, value in enumerate(box)],
                  "label": None, "complete": False}
        if incremental and self._history.reusable(observation, now):
            result.update(observation.classification)
            statistics["reused_tiles"] += 1
            return self._confirm_offer(result, incremental)
        if float(face_surface_mask(face).mean()) < VISION_CONFIG["face_parameters"]["surface_min_fraction"]:
            return self._confirm_offer(result, incremental)
        matches = [] if self.pure_model else [self.template_bank.classify(crop) for crop in faces]
        statistics["template_calls"] += len(matches)
        accepted = [match for match in matches if match.label is not None]
        labels = {match.label for match in accepted}
        verification = any(self._requires_verification(match, "river") for match in accepted)
        if len(accepted) >= 2 and len(labels) == 1 and not verification:
            best = max(accepted, key=lambda match: match.score)
            result.update(label=best.label, complete=True, template_score=best.as_dict())
        elif (self.tile_classifier is not None
              and (not incremental or now-observation.model_attempt_at >= VISION_CONFIG["hybrid_retry_seconds"])):
            predictions = self.tile_classifier.classify_many([face], [(REGIONS[seat]["rotation"],)])
            if len(predictions) != 1:
                raise VisionError("当前来牌模型返回数量与请求数量不一致。")
            prediction = predictions[0]
            observation.model_attempt_at = now
            statistics["model_tiles"] += 1
            result.update(label=prediction["label"], complete=prediction["label"] is not None,
                          classifier_score=prediction,
                          classification_source="yolo_verified" if verification else "yolo_fallback")
        self._history.remember(observation, {key: value for key, value in result.items() if key not in {"seat", "bbox"}}, now)
        return self._confirm_offer(result, incremental)

    def _confirm_offer(self, result, incremental):
        previous = self._last_offer
        x, y, width, height = result["bbox"]
        key = (result["seat"], result["label"], x+width/2, y+height/2)
        same = (previous is not None and key[:2] == previous[:2]
                and abs(key[2]-previous[2]) <= max(4, width/4)
                and abs(key[3]-previous[3]) <= max(4, height/4))
        self._offer_label_frames = self._offer_label_frames+1 if same and result["label"] is not None else 1
        self._last_offer = key if result["label"] is not None else None
        result["complete"] = result["label"] is not None and (not incremental or self._offer_label_frames >= 2)
        return result

    @staticmethod
    def _meld_views(name, tile, face):
        if name in {"meld_left", "meld_right"} and tile.get("orientation_detected") and tile.get("sideways"):
            # Perspective squeezes the glyph between the tile rim and the
            # adjacent tile. Leave its vertical strokes intact in screen space.
            width = face.shape[1]
            trims = sorted({round(width * ratio) for ratio in (.04, .07, .10)})
            views = [face[:, trim:-trim] for trim in trims if trim and width - 2*trim >= 12]
            if len(views) >= 2:
                return views, (0, 180)
        rotation = REGIONS[name].get("rotation", 0)
        upright = np.ascontiguousarray(np.rot90(face, rotation//90))
        sideways = tile.get("sideways") if tile.get("orientation_detected") else upright.shape[1] > 1.2*upright.shape[0]
        return surface_views(upright), (90, 270) if sideways else (0,)

    def _review_melds(self, reference, regions, scale, now, statistics, *, incremental=True):
        """Review failed or contradictory meld labels from observed faces, never rule guesses."""
        from ..state.tiles import parse_melds as _self_melds

        budget = min(3, VISION_CONFIG["hybrid_max_tiles_per_frame"]-statistics["model_tiles"])
        if budget < 2:
            return
        requests = []
        for name, region in regions.items():
            if region["kind"] != "meld" or not region.get("complete", True):
                continue
            unknowns = any(tile.get("label") is None and not tile.get("is_back") for tile in region["tiles"])
            if not unknowns:
                try:
                    _self_melds(region, vertical=name in {"meld_right", "meld_left"})
                    continue
                except ValueError:
                    pass  # Contradictory labels invalidate the cached classification.
            for tile in region["tiles"]:
                if (tile.get("is_back") or tile.get("meld_review_checked")
                        or (unknowns and tile.get("label") is not None)):
                    continue
                bbox = [round(tile["bbox"][i]/scale[i % 2]) for i in range(4)]
                observation = self._history.current(name, bbox)
                if observation is None or (unknowns and not observation.model_attempt_at) or (incremental and (
                        observation.stable_frames < VISION_CONFIG["hybrid_stable_frames"]
                        or now-observation.model_attempt_at < VISION_CONFIG["hybrid_retry_seconds"])):
                    continue
                requests.append((observation.model_attempt_at, name, tile, observation, bbox))
        # A tightly cropped face may have no removable edge. It must not
        # prevent later tiles in this or another group from being reviewed.
        for _, name, tile, observation, (x, y, width, height) in sorted(requests, key=lambda item: item[0]):
            views, angles = self._meld_views(name, tile, reference[y:y+height, x:x+width])
            if len(views) >= 2:
                views = views[:budget]
                break
        else:
            return
        observation.model_attempt_at = now
        predictions = self.tile_classifier.classify_many(views, [angles]*len(views))
        if len(predictions) != len(views):
            raise VisionError("副露牌面复核返回数量与请求数量不一致。")
        statistics["model_tiles"] += len(views)
        candidates = {prediction.get("candidate", prediction.get("label")) for prediction in predictions}
        accepted = [prediction for prediction in predictions if prediction.get("label") is not None]
        tile["meld_classifier_score"] = {"views": predictions}
        if len(candidates) == 1 and None not in candidates and len(accepted) >= 2:
            best = max(accepted, key=lambda prediction: prediction["score"])
            tile.update(label=best["label"], classifier_score=best,
                        classification_source="yolo_meld_review", meld_review_checked=True)
        self._history.remember(observation, self._classification(tile), now)

    def _review_conflicts(self, reference, regions, scale, now, statistics):
        counts = Counter(canonical(tile["label"]) for region in regions.values() if region["kind"] != "kita"
                         for tile in region["tiles"] if tile.get("label"))
        if not any(count > 4 for count in counts.values()):
            return
        requests = []
        budget = VISION_CONFIG["hybrid_max_tiles_per_frame"] - statistics["model_tiles"]
        for name, region in regions.items():
            if region["kind"] not in {"river", "meld"}:
                continue
            for tile in region["tiles"]:
                label = tile.get("label")
                if (counts[canonical(label)] <= 4 or tile.get("conflict_checked")
                        or tile.get("classification_source", "").startswith("yolo")):
                    continue
                bbox = [round(value / scale[i % 2]) for i, value in enumerate(tile["bbox"])]
                x, y, w, h = bbox
                observation = self._history.current(name, bbox)
                frozen = observation is None
                if frozen:
                    # Only sample the conflicting slots skipped by the normal frozen prefix.
                    if (region["kind"] != "river" or tile.get("slot") is None or w <= 0 or h <= 0
                            or x < 0 or y < 0 or x+w > reference.shape[1] or y+h > reference.shape[0]):
                        continue
                    observation = self._history.observe(name, bbox, reference[y:y+h, x:x+w])
                    cached = observation.classification
                    if cached.get("conflict_checked") and cached.get("verified_from") == label:
                        tile.update(cached)
                        continue
                    if budget < 2:
                        continue
                if now - observation.model_attempt_at < VISION_CONFIG["hybrid_retry_seconds"]:
                    continue
                score = float((tile.get("template_score") or {}).get("score", 0))
                requests.append((score, tile, observation, bbox, REGIONS[name].get("rotation", 0), frozen))
        if not requests or budget <= 0:
            return
        _, tile, observation, (x, y, w, h), rotation, frozen = min(
            requests, key=lambda item: (item[2].model_attempt_at, item[0]))
        faces = [reference[y:y+h, x+dx:x+dx+w] for dx in (0, -1, 1)
                 if x+dx >= 0 and x+dx+w <= reference.shape[1]][:budget]
        predictions = self.tile_classifier.classify_many(faces, [(rotation,)] * len(faces))
        if len(predictions) != len(faces):
            raise VisionError("冲突复核返回数量与请求数量不一致。")
        candidates = {p.get("candidate", p.get("label")) for p in predictions}
        accepted = [p for p in predictions if p.get("label") is not None]
        tile["conflict_checked"] = False
        tile["conflict_classifier_score"] = {"views": predictions}
        strong = sum(p.get("score", 0) >= 0.90 for p in accepted) >= 2
        if len(candidates) == 1 and None not in candidates and accepted and (strong or not frozen):
            if strong:
                tile["verified_from"] = tile["label"]
            best = max(accepted, key=lambda p: p.get("score", 0))
            tile.update(label=best["label"], classifier_score=best, conflict_checked=True,
                        classification_source="yolo_conflict_check")
        self._history.remember(observation, self._classification(tile), now)
        observation.model_attempt_at = now
        statistics["model_tiles"] += len(predictions)

    @staticmethod
    def _classification(tile):
        result = {
            key: tile[key]
            for key in ("label", "is_back", "template_score", "classifier_score", "classification_source", "conflict_checked", "conflict_classifier_score", "verified_from", "meld_review_checked", "meld_classifier_score")
            if key in tile
        }
        if tile.get("check_orientation") and tile.get("sideways"):
            result["sideways"] = True
        return result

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
