"""Learn the current tile back from the covered dora indicators."""

import cv2
import numpy as np


class TileBackReference:
    def __init__(self):
        self._patch = None

    @staticmethod
    def _gray(image):
        return cv2.cvtColor(cv2.resize(image, (32, 48)), cv2.COLOR_BGR2GRAY)

    def observe(self, reference):
        # Coordinates belong to the existing 1366 x 768 table calibration.
        # After a kan the second indicator may turn face up: require agreement
        # with two other covered indicators before learning/replacing the back.
        crops = [reference[33:91, left:left+39] for left in (60, 100, 140, 180)]
        if any(crop.shape[:2] != (58, 39) for crop in crops):
            return
        grays = [self._gray(crop) for crop in crops]
        first = grays[0]
        if first.std() < 14:
            return
        agreement = sum(float(cv2.matchTemplate(gray, first, cv2.TM_CCOEFF_NORMED)[0, 0]) >= .9
                        for gray in grays[1:])
        if agreement >= 2:
            self._patch = first[10:40, 4:28].copy()

    def matches(self, image):
        if self._patch is None or image.size == 0 or min(image.shape[:2]) < 8:
            return False
        # Match the artwork rather than the tile edge; perspective places the
        # white edge above or below the same back design on different seats.
        for rotation in range(4):
            rotated = np.rot90(image, rotation).copy()
            for width, height in ((32, 48), (29, 58), (35, 58), (38, 67), (32, 67), (32, 77)):
                gray = cv2.cvtColor(cv2.resize(rotated, (width, height)), cv2.COLOR_BGR2GRAY)
                if float(cv2.minMaxLoc(cv2.matchTemplate(gray, self._patch, cv2.TM_CCOEFF_NORMED))[1]) >= .84:
                    return True
        return False
