"""识别牌桌鸣牌、和/自摸与跳过提示；仅从当前客户区模板取得按钮坐标。"""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .config import PROJECT_ROOT


@dataclass(frozen=True)
class CallPrompt:
    pon: tuple | None
    cancel: tuple | None
    chi: tuple | None = None
    kan: tuple | None = None
    win: tuple | None = None
    riichi: tuple | None = None


class RiverOfferTracker:
    """Track a new river tail without trusting historical tile labels."""

    def __init__(self):
        self._frontiers = {}
        self._candidate = None
        self._label = None
        self._stable_frames = 0
        self.first_seen = 0.0

    @staticmethod
    def _slots(region):
        if not isinstance(region, dict) or not isinstance(region.get("tiles"), (list, tuple)):
            return None
        slots = {}
        for tile in region["tiles"]:
            if not isinstance(tile, dict):
                return None
            slot = tile.get("slot")
            if (not isinstance(slot, (list, tuple)) or len(slot) != 2
                    or any(isinstance(value, bool) or not isinstance(value, int) for value in slot)
                    or not 0 <= slot[0] < 4 or not 0 <= slot[1] < 6):
                return None
            index = slot[0] * 6 + slot[1]
            if index in slots:
                return None
            slots[index] = tile
        return slots

    def update(self, regions, now):
        from ..analysis.yakuman.evaluator import _label_to_tile

        snapshots = {}
        advances = []
        for name in ("river_self", "river_right", "river_top", "river_left"):
            slots = self._slots(regions.get(name))
            if slots is None:
                continue
            snapshots[name] = slots
            frontier = max(slots, default=-1)
            previous = self._frontiers.get(name)
            if previous is not None and frontier > previous:
                advances.append((name, frontier, frontier == previous + 1))
            # Never treat a recovered old slot as a fresh discard after a missing frame.
            self._frontiers[name] = max(frontier, previous if previous is not None else -1)
        if len(snapshots) == 4 and all(not slots for slots in snapshots.values()):
            self._frontiers = {name: -1 for name in snapshots}
            self._candidate = None
            self._label = None
            self._stable_frames = 0
            self.first_seen = 0.0
            return None
        if advances:
            self._candidate = None
            self._label = None
            self._stable_frames = 0
            if len(advances) == 1:
                name, index, consecutive = advances[0]
                if consecutive and name != "river_self":
                    self._candidate = (name, index)
                    self.first_seen = now
        if self._candidate is None or now - self.first_seen > 3:
            self._candidate = None
            return None
        name, index = self._candidate
        slots = snapshots.get(name, {})
        tile = slots.get(index) if max(slots, default=-1) == index else None
        try:
            label = _label_to_tile(tile.get("label")) if tile is not None else None
        except ValueError:
            label = None
        if label is None:
            self._label = None
            self._stable_frames = 0
            return None
        self._stable_frames = self._stable_frames + 1 if label == self._label else 1
        self._label = label
        return label if self._stable_frames >= 2 else None


class CallMatcher:
    def __init__(self, directory=None):
        directory = Path(directory) if directory is not None else PROJECT_ROOT / "resources/templates/buttons"
        self.templates = {}
        for name in ("pon", "cancel", "chi", "kan", "win", "tsumo", "riichi"):
            path = directory / f"call_{name}.png"
            if not path.exists():
                continue
            image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
            if image is None or min(image.shape) < 8 or image.std() < 5:
                raise ValueError(f"无效鸣牌按钮模板：{path.name}")
            self.templates[name] = image

    def match(self, image):
        height, width = image.shape[:2]
        if abs(width/height/(16/9)-1) > .015:
            return None
        reference = cv2.resize(image, (1366, 768), interpolation=cv2.INTER_AREA)
        # Three choices shift the leftmost ribbon beyond the two-choice layout.
        left, top = 400, 510
        gray = cv2.cvtColor(reference[top:640, left:1150], cv2.COLOR_BGR2GRAY)
        buttons = {}
        for name, template in self.templates.items():
            if template.shape[0] > gray.shape[0] or template.shape[1] > gray.shape[1]:
                continue
            _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED))
            patch = gray[y:y+template.shape[0], x:x+template.shape[1]]
            if score >= .92 and abs(float(patch.mean())-float(template.mean())) <= 30:
                # The glyph protrudes above the actual clickable ribbon.
                buttons[name] = (round((x+left-8)*width/1366), round((y+top+43)*height/768),
                                 round((template.shape[1]+16)*width/1366), round(20*height/768))
        if (not any(name in buttons for name in ("pon", "chi", "kan", "win", "tsumo"))
                and not ("riichi" in buttons and "cancel" in buttons)):
            return None
        return CallPrompt(buttons.get("pon"), buttons.get("cancel"), buttons.get("chi"), buttons.get("kan"),
                          buttons.get("win") or buttons.get("tsumo"), buttons.get("riichi"))


def choose_call(prompt, recommendation, offered_tile, concealed, *, evaluator=None):
    """仅接受已确认目标明确需要的碰，其余可选鸣牌跳过。"""
    if prompt.win is not None:
        return "win", prompt.win, "已识别可用的和牌按钮，优先和牌。"
    if getattr(prompt, "riichi", None) is not None:
        return "cancel", prompt.cancel, "跳过立直提示，继续等待正常切牌。"
    selected = getattr(recommendation, "selected", None)
    targets = getattr(selected, "targets", ())
    best = max(targets, key=lambda target: target.pursuit_probability, default=None)
    if evaluator is not None and prompt.kan is not None:
        accepted, reason = evaluator("kan")
        if accepted:
            return "kan", prompt.kan, reason
    if evaluator is not None and offered_tile is not None:
        for kind, bbox in (("pon", prompt.pon), ("chi", prompt.chi)):
            if bbox is not None:
                accepted, reason = evaluator(kind)
                if accepted:
                    return kind, bbox, reason
        return "cancel", prompt.cancel, "鸣牌没有改善役满路线，跳过。"
    if (prompt.pon is not None and best is not None and best.pursuit_probability > 0
            and offered_tile in best.pon_acceptance_tiles and concealed.count(offered_tile) >= 2):
        return "pon", prompt.pon, f"碰牌推进{best.name}。"
    reason = f"保持{best.name}路线，跳过鸣牌。" if best is not None else "未确认可碰目标，跳过可选鸣牌。"
    return "cancel", prompt.cancel, reason
