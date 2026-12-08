"""Confirm recognized settlement screens, without using fixed blind clicks."""

from dataclasses import dataclass
from pathlib import Path
import re

import cv2
import numpy as np

from .config import PROJECT_ROOT


@dataclass(frozen=True)
class SettlementPlan:
    stage: str | None = None
    bbox: tuple | None = None
    status: str = ""


class SettlementMatcher:
    def __init__(self, reader=None):
        self._reader = reader
        self._error = ""
        self._key = None
        self._frames = 0
        self._anchor = None
        directory = PROJECT_ROOT/"resources/templates/buttons"
        path = directory/"win_result.png"
        if path.is_file():
            self._anchor = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
        self._draw_anchor = None
        draw_path = directory/"result_draw.png"
        if draw_path.is_file():
            template = cv2.imdecode(np.fromfile(draw_path, np.uint8), cv2.IMREAD_COLOR)
            if template is None:
                raise ValueError("流局结算模板无法读取。")
            self._draw_anchor = self._result_mask(template)

    @staticmethod
    def _result_mask(image):
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (130, 30, 80), (165, 200, 255))
        return cv2.GaussianBlur(mask, (3, 3), 0)

    @staticmethod
    def _buttons(reference):
        hsv = cv2.cvtColor(reference[640:768, 1000:1366], cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (10, 65, 110), (42, 255, 255))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 9), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        boxes = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if 90 <= w <= 330 and 28 <= h <= 100 and 1.6 <= w/h <= 7 and cv2.contourArea(contour)/(w*h) >= .35:
                boxes.append((x+1000, y+640, w, h))
        # Some result screens use an unfilled/dark button. Locate its bright
        # text line instead of assuming every confirm button has a gold fill.
        text_hsv = cv2.cvtColor(reference[660:758, 1120:1350], cv2.COLOR_BGR2HSV)
        text_mask = cv2.inRange(text_hsv, (0, 0, 190), (179, 95, 255))
        text_mask |= cv2.inRange(text_hsv, (10, 65, 110), (42, 255, 255))
        text_mask = cv2.morphologyEx(text_mask, cv2.MORPH_CLOSE, np.ones((3, 17), np.uint8))
        contours, _ = cv2.findContours(text_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            x, y = x+1120, y+660
            if 38 <= w <= 180 and 14 <= h <= 48 and 1.1 <= w/h <= 6:
                if not any(bx <= x+w/2 <= bx+bw and by <= y+h/2 <= by+bh for bx, by, bw, bh in boxes):
                    boxes.append((x-4, y-4, w+8, h+8))
        return boxes

    def _text(self, crop):
        text, score = self._reader.read(crop)
        return re.sub(r"\s", "", text), score

    def _stage(self, reference):
        # Final ranking wins over a hand-level decoration if both are visible.
        for box in ((450, 20, 920, 120), (605, 40, 815, 85), (530, 30, 840, 85)):
            x, y, right, bottom = box
            text, score = self._text(reference[y:bottom, x:right])
            if score >= .90 and text in {"终局", "終局", "对局结算", "對局結算", "对局结果", "對局結果", "対局結果", "最终排名", "最終順位", "对局结束", "對局結束"}:
                return "match"
            if score >= .90 and re.fullmatch(r"[东東南西北][1-4一二三四]局[0-9]{1,2}本[场場]", text):
                return "hand"
        if self._anchor is not None:
            gray = cv2.cvtColor(reference[:500, 800:], cv2.COLOR_BGR2GRAY)
            if self._anchor.shape[0] <= gray.shape[0] and self._anchor.shape[1] <= gray.shape[1]:
                if cv2.minMaxLoc(cv2.matchTemplate(gray, self._anchor, cv2.TM_CCOEFF_NORMED))[1] >= .94:
                    return "hand"
        # Draw/abort screens do not have the round/honba title at the top.
        if self._draw_anchor is not None:
            mask = self._result_mask(reference[240:380, 480:890])
            if self._draw_anchor.std() > 5 and cv2.minMaxLoc(cv2.matchTemplate(mask, self._draw_anchor, cv2.TM_CCOEFF_NORMED))[1] >= .90:
                return "hand"
        for x, y, right, bottom in ((530, 260, 840, 350), (430, 245, 930, 370)):
            text, score = self._text(reference[y:bottom, x:right])
            if score >= .90 and text in {"荒牌流局", "流局", "九种九牌", "九種九牌", "四风连打", "四風連打",
                                         "四家立直", "四杠散了", "四槓散了", "三家和了", "途中流局"}:
                return "hand"
        return None

    def match(self, image):
        if image.ndim != 3 or min(image.shape[:2]) < 64 or abs(image.shape[1]/image.shape[0]/(16/9)-1) > .015:
            self._key, self._frames = None, 0
            return SettlementPlan()
        reference = cv2.resize(image, (1366, 768), interpolation=cv2.INTER_AREA)
        candidates = self._buttons(reference)
        if not candidates:
            self._key, self._frames = None, 0
            return SettlementPlan()
        if self._error:
            return SettlementPlan(status=self._error)
        if self._reader is None:
            try:
                from ..vision.text import TextReader
                self._reader = TextReader()
            except (ImportError, OSError, ValueError, RuntimeError) as error:
                self._error = f"结算文字识别不可用：{error}"
                return SettlementPlan(status=self._error)
        accepted = []
        for x, y, w, h in candidates:
            for top, side in ((.15, .20), (.02, .02)):
                text, score = self._text(reference[y+round(h*top):y+round(h*(1-top)), x+round(w*side):x+round(w*(1-side))])
                if score >= .90 and re.fullmatch(r"(?:[（(][0-9]{1,2}[）)])?(?:确定|確定|确认|確認)", text):
                    accepted.append((x, y, w, h))
                    break
        stage = self._stage(reference) if len(accepted) == 1 else None
        if stage is None:
            self._key, self._frames = None, 0
            return SettlementPlan(status="已识别确认按钮，尚未确认结算类型。" if len(accepted) == 1 else "")
        box = accepted[0]
        # Quantization avoids a one-pixel glow animation resetting stability.
        previous = self._key
        key = (stage, box)
        same_button = previous is not None and previous[0] == stage and all(abs(a-b) <= 8 for a, b in zip(previous[1], box))
        self._frames = self._frames+1 if same_button else 1
        self._key = key
        sx, sy = image.shape[1]/1366, image.shape[0]/768
        scaled = tuple(round(value*(sx if index % 2 == 0 else sy)) for index, value in enumerate(box))
        return SettlementPlan(stage, scaled if self._frames >= 2 else None, "等待结算确认按钮稳定" if self._frames < 2 else "已确认结算页面")
