"""Region-level YOLO detection and local training crop collection."""
from hashlib import sha256
import logging

import cv2
import numpy as np

from .config import PROJECT_ROOT, inference_device
from .onnx_model import OnnxSession

LOG = logging.getLogger(__name__)
SIZE = 416


def detect(session, image, classes):
    height, width = image.shape[:2]
    scale = SIZE / max(width, height)
    w, h = round(width * scale), round(height * scale)
    left, top = (SIZE-w)//2, (SIZE-h)//2
    canvas = np.full((SIZE, SIZE, 3), 114, np.uint8)
    canvas[top:top+h, left:left+w] = cv2.resize(image, (w, h))
    tensor = np.ascontiguousarray(canvas[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32)
    raw = session.run_tensor(tensor / 255)
    if raw.ndim != 3 or raw.shape[:2] != (1, 4+classes) or not np.isfinite(raw).all():
        raise ValueError("定位模型输出不匹配")
    scores = raw[0, 4:].max(axis=0)
    candidates = raw[0, :, scores >= .4]
    boxes, labels, confidence = [], [], []
    for row in candidates:
        x, y, bw, bh = row[:4]
        x1 = max(0, round((x-bw/2-left)/scale))
        y1 = max(0, round((y-bh/2-top)/scale))
        x2 = min(width, round((x+bw/2-left)/scale))
        y2 = min(height, round((y+bh/2-top)/scale))
        if min(x2-x1, y2-y1) >= 8:
            boxes.append([x1, y1, x2-x1, y2-y1])
            labels.append(int(row[4:].argmax()))
            confidence.append(float(row[4:].max()))
    keep = cv2.dnn.NMSBoxes(boxes, confidence, .399, .55)
    return [(boxes[i], labels[i], confidence[i]) for i in np.asarray(keep).flatten()]


def order_river(found, grid):
    basis = np.column_stack(grid["basis"])
    pitch, depth = np.linalg.norm(basis, axis=0)
    ordered = []
    for box, cls, score in found:
        x, y, w, h = box
        # A full-height, single-column face cannot shift the row like a riichi tile.
        if cls == 1 and w <= 1.1 * pitch and h >= .9 * depth:
            cls = 0
        col, row = np.linalg.solve(basis, np.array([x+w/2, y+h/2])-grid["origin"])
        ordered.append((round(row), col, box, cls, score))
    if sum(cls == 1 for _, _, _, cls, _ in ordered) > 1:
        return None
    ordered.sort()
    shift = 0
    for i, (row, col, box, cls, _) in enumerate(ordered):
        expected, slot = divmod(i, grid["columns"])
        if not slot:
            shift = 0
        extra = max(0, box[2]/pitch-1) if cls else 0
        if row != expected or row >= grid["rows"] or abs(col-slot-shift-extra/2) > .65:
            return None
        shift += extra
    return [(box, cls, score) for _, _, box, cls, score in ordered]


class RegionLocator:
    def __init__(self, enabled=True, directory=None, *, device=None, warmup=False):
        self.directory = directory
        self.sessions = {}
        self.reset()
        if enabled:
            if device is None:
                device = inference_device()
            for kind in ("river", "meld"):
                try:
                    path = PROJECT_ROOT / "models/yolo" / (kind+".onnx")
                    session = OnnxSession(path, device)
                    if warmup and session.device == "cuda":
                        session.run_tensor(np.zeros((1, 3, SIZE, SIZE), np.float32))
                    self.sessions[kind] = session
                except Exception as error:
                    LOG.warning("%s 定位模型加载失败，改用轮廓定位：%s", kind, error)

    def reset(self):
        self.riichi = set()
        self.cache = {}
        self.rejected_rivers = {}
        self.pending = {}
        self.saved = {}

    def locate(self, name, image, config):
        kind = config["kind"]
        if kind not in self.sessions:
            return None
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if name in self.cache:
            old, found = self.cache[name]
            if old.shape == gray.shape:
                changed = cv2.compare(cv2.absdiff(old, gray), 25, cv2.CMP_GT)
                if cv2.countNonZero(changed) < 60:
                    return found
                # Scattered light effects need not trigger a full location pass.
                # Always compare to the last inference, not to the preceding frame.
                if found is not None and cv2.boxFilter(changed, -1, (12, 12)).max() < 32:
                    return found
        try:
            found = detect(self.sessions[kind], image, 2 if kind == "river" else 3)
        except Exception as error:
            LOG.warning("%s 定位失败，改用轮廓定位：%s", name, error)
            del self.sessions[kind]
            return None
        if kind == "river":
            found = order_river(found, config["grid"])
            rejected = self.rejected_rivers.get(name)
            if rejected and found:
                # Background animation can invalidate the pixel cache without
                # changing the crop that the classifier already rejected.
                if len(found) == len(rejected) and all(
                    cls == old_cls and max(abs(a-b) for a, b in zip(box, old_box)) <= 3
                    for (box, cls, _), (old_box, old_cls, _) in zip(found, rejected)
                ):
                    found = None
                else:
                    del self.rejected_rivers[name]
        elif found and (len(found) < 3 or len(found) == 5 or len(found) > 16):
            found = None
        self.cache[name] = gray, found
        return found

    def check_result(self, name, region, *, review_sideways=False):
        # Retry a failed crop with contours until the region changes. Do not
        # penalize tiles that have only been queued for classification.
        if name not in self.cache or not self.cache[name][1]:
            return
        for tile in region["tiles"]:
            if tile.get("label") is not None or tile.get("is_back"):
                continue
            # Keep the full layout for a multi-view retry of a rejected
            # lateral call. Contours may merge the adjacent exposed groups.
            reviewed = tile.get("meld_classifier_score")
            if (review_sideways and name in {"meld_left", "meld_right"} and region.get("complete")
                    and tile.get("orientation_detected") and tile.get("sideways") and not reviewed):
                continue
            if tile.get("classifier_score") or reviewed:
                if name.startswith("river_"):
                    self.rejected_rivers[name] = self.cache[name][1]
                self.cache[name] = self.cache[name][0], None
                break

    def collect(self, name, image, tiles, complete):
        if self.directory is None:
            return
        river = name.startswith("river_")
        signature = tuple((bool(t.get("sideways")), bool(t.get("is_back"))) for t in tiles)
        if river:
            eligible = bool(tiles) and (name in self.riichi or any(t[0] for t in signature))
        else:
            eligible = len(tiles) >= 3
        if not complete or not eligible:
            self.pending.pop(name, None)
            return
        if self.pending.get(name) != signature:
            self.pending[name] = signature
            return
        if self.saved.get(name) == signature:
            return
        folder = self.directory / ("riichi" if river else "meld")
        path = folder / f"{name}_{sha256(image.tobytes()).hexdigest()[:24]}.png"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                ok, data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 2])
                if not ok:
                    raise OSError("PNG 编码失败")
                with path.open("xb") as stream:
                    stream.write(data.tobytes())
            self.saved[name] = signature
        except (OSError, cv2.error) as error:
            LOG.warning("保存训练图失败，暂停本次采集：%s", error)
            self.directory = None
