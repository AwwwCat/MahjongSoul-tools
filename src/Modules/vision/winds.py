"""Small fixed-region templates for table winds and round labels."""

from pathlib import Path

import cv2
import numpy as np

from .config import PROJECT_ROOT


class WindTemplates:
    def __init__(self, directory=None):
        directory = Path(directory) if directory is not None else PROJECT_ROOT/"resources/templates/table"
        self._templates = {"self": [], "round": []}
        for english, wind in (("east", "东"), ("south", "南"), ("west", "西"), ("north", "北")):
            self._load(directory/f"self_{english}.png", "self", wind)
            for number in range(1, 5):
                self._load(directory/f"round_{english}_{number}.png", "round", (wind, number))

    def _load(self, path, kind, label):
        if not path.is_file():
            return
        image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if image is None or image.std() < 5:
            raise ValueError(f"无效的风位模板：{path.name}")
        self._templates[kind].append((label, image))

    def match(self, crop, kind):
        """Return (label, score); reject blank, dimmed and ambiguous patches."""
        if kind not in self._templates:
            raise ValueError(f"未知的风位区域：{kind}")
        if crop.size == 0:
            return None, 0.0
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
        if gray.std() < 5:
            return None, 0.0
        scores = []
        for label, template in self._templates[kind]:
            resized = cv2.resize(gray, (template.shape[1], template.shape[0]), interpolation=cv2.INTER_AREA)
            # Correlation alone would also accept a dimmed label below a result overlay.
            contrast = float(resized.std()/template.std())
            if not .65 <= contrast <= 1.5:
                continue
            score = float(cv2.matchTemplate(resized, template, cv2.TM_CCOEFF_NORMED)[0, 0])
            if np.isfinite(score):
                scores.append((score, label))
        scores.sort(key=lambda item: item[0], reverse=True)
        if not scores:
            return None, 0.0
        best, label = scores[0]
        runner_up = scores[1][0] if len(scores) > 1 else 0.0
        return (label if best >= .93 and best-runner_up >= .04 else None), best
