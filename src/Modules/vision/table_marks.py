"""Read the game-mode banner, riichi indicators and extracted north tiles at 1366 × 768."""

import cv2
import numpy as np

from .config import PROJECT_ROOT


STICK_AREAS = {
    "self": (631, 353, 104, 19),
    "right": (770, 265, 26, 77),
    "top": (630, 226, 106, 20),
    "left": (568, 260, 26, 80),
}

SCORE_AREAS = {
    "top": (640, 248, 86, 22),
    "left": (601, 269, 31, 77),
    "right": (733, 268, 32, 77),
}

KITA_AREAS = {
    "self": (970, 514, 280, 102),
    "top": (292, 50, 276, 67),
    "left": (172, 345, 107, 217),
    "right": (1055, 110, 143, 246),
}


def kita_counts(reference, empty_seat, *, vision=None):
    """Single-image convenience entry point. Live capture batches these regions with the table."""
    if empty_seat not in SCORE_AREAS:
        return None
    if vision is None:
        from .detector import MahjongVision
        vision = MahjongVision()
    regions = tuple(f"kita_{seat}" for seat in KITA_AREAS if seat != empty_seat)
    return vision.recognize(reference, regions=regions).kita_candidates


def vacant_seat(reference):
    """Only accept an empty score panel when both other opponents show digits."""
    missing = []
    for seat, (x, y, w, h) in SCORE_AREAS.items():
        crop = reference[y:y+h, x:x+w].astype(np.int16)
        b, g, r = cv2.split(crop)
        gold = (r > 170) & (g > 125) & (r-b > 50)
        if gold.sum() <= 5:
            missing.append(seat)
        elif gold.sum() < 40 or gold.any(axis=int(h > w)).sum() < 10:
            return None
    return missing[0] if len(missing) == 1 else None


class PlayerBanner:
    def __init__(self):
        self.templates = {}
        for players in (3, 4):
            path = PROJECT_ROOT / "resources/templates/table" / f"players_{players}.png"
            try:
                template = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
            except (OSError, cv2.error):
                continue
            if template is not None and template.shape == (25, 45) and template.std() > 5:
                self.templates[players] = template
        self.reset()

    def reset(self):
        self._candidate = self._confirmed = None
        self._last_empty = self.empty_seat = None

    def observe(self, reference):
        # The text shifts horizontally in one-hand rooms. Compare both candidates.
        crop = cv2.cvtColor(reference[128:170, 110:190], cv2.COLOR_BGR2GRAY)
        candidate = None
        if len(self.templates) == 2 and crop.max() > 160:
            best, other = sorted(((float(cv2.matchTemplate(crop, template, cv2.TM_CCOEFF_NORMED).max()), n)
                                  for n, template in self.templates.items()), reverse=True)
            if best[0] >= .86 and best[0] - other[0] >= .06:
                candidate = best[1]
        if candidate is not None:
            self._confirmed = candidate if candidate == self._candidate else None
        self._candidate = candidate if candidate is not None else self._confirmed
        if self._candidate == 3:
            empty = vacant_seat(reference)
            if empty is not None and empty == self._last_empty:
                self.empty_seat = empty
            self._last_empty = empty
        else:
            self._last_empty = self.empty_seat = None
        return self._confirmed


def riichi_markers(reference, players, empty_seat=None):
    markers = {}
    for seat, (x, y, w, h) in STICK_AREAS.items():
        if players == 3 and seat == empty_seat:
            continue
        crop = reference[y:y+h, x:x+w]
        if h > w:
            crop = crop.transpose(1, 0, 2)
        pale = (crop.min(axis=2) > 155) & (np.ptp(crop, axis=2) < 67)
        # Reject short highlights, seat winds and solid white transition frames.
        if not .24 <= pale.mean() <= .75 or pale.any(axis=0).mean() < .60:
            continue
        width = crop.shape[1]
        center = crop[:, width*3//8:width*5//8]
        red = (center[:, :, 2] > 160) & (center[:, :, :2].max(axis=2) < 120)
        markers[seat] = "stick" if red.sum() >= 6 else "decorated"
    return markers
