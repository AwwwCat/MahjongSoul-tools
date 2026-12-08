from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class TileObservation:
    face: np.ndarray
    sample_box: tuple | None = None
    classification_face: np.ndarray | None = None
    stable_frames: int = 1
    classified_at: float = 0.0
    model_attempt_at: float = 0.0
    classification: dict = field(default_factory=dict)


class TileHistory:
    """Keep only tiles seen in the immediately preceding frame."""

    def __init__(self, difference_threshold, refresh_seconds=0):
        self.difference_threshold = difference_threshold
        self.refresh_seconds = refresh_seconds
        self._previous = {}
        self._current = {}
        self._image_size = None
        self._used_previous = set()

    def begin(self, image_size):
        if image_size != self._image_size:
            self._previous.clear()
        self._image_size = image_size
        self._current = {}
        self._used_previous = set()

    def observe(self, region, bbox, face):
        key = (region, *bbox)
        if key in self._current:
            return self._current[key]
        previous = self._previous.get(key) if key not in self._used_previous else None
        previous_key = key
        if previous is None:
            nearby = [old for old in self._previous if old[0] == region and old not in self._used_previous
                      and max(abs(a-b) for a, b in zip(old[1:], bbox)) <= 2]
            if nearby:
                previous_key = min(nearby, key=lambda old: sum(abs(a-b) for a,b in zip(old[1:],bbox)))
                previous = self._previous[previous_key]
        if previous is not None:
            self._used_previous.add(previous_key)
        height, width = face.shape[:2]
        mx, my = max(1, round(width*.08)), max(1, round(height*.08))
        sample_box = (bbox[0]+mx, bbox[1]+my, width-2*mx, height-2*my)
        current_box = sample_box
        if previous is not None and previous.sample_box is not None:
            sx, sy, sw, sh = previous.sample_box
            if bbox[0] <= sx and bbox[1] <= sy and sx+sw <= bbox[0]+width and sy+sh <= bbox[1]+height:
                sample_box = previous.sample_box
        sx, sy, sw, sh = sample_box
        center = face[sy-bbox[1]:sy-bbox[1]+sh, sx-bbox[0]:sx-bbox[0]+sw]
        sample = cv2.resize(center if center.size else face, (32, 48), interpolation=cv2.INTER_AREA)
        if previous is not None and sample_box != current_box and not self._similar(previous.face, sample):
            # A physical 1px tile movement keeps its local glyph unchanged;
            # contour-only jitter instead keeps the screen-coordinate crop unchanged.
            local = face[my:height-my, mx:width-mx]
            local_sample = cv2.resize(local if local.size else face, (32,48), interpolation=cv2.INTER_AREA)
            if self._similar(previous.face, local_sample):
                sample, sample_box = local_sample, current_box
        observation = TileObservation(sample, sample_box=sample_box)
        if previous is not None:
            if self._similar(previous.face, sample):
                observation.stable_frames = previous.stable_frames + 1
                observation.model_attempt_at = previous.model_attempt_at
            anchor = previous.classification_face
            if anchor is not None and self._similar(anchor, sample):
                observation.classification_face = anchor
                observation.classified_at = previous.classified_at
                observation.classification = previous.classification.copy()
        self._current[key] = observation
        return observation

    def _similar(self, first, second):
        difference = cv2.absdiff(first, second)
        return (
            float(difference.mean()) <= self.difference_threshold
            and float((difference.max(axis=2) > 24).mean()) <= 0.02
        )

    @staticmethod
    def remember(observation, classification, now):
        observation.classification = classification
        observation.classified_at = now
        observation.classification_face = (
            observation.face.copy() if classification.get("label") is not None else None
        )

    def reusable(self, observation, now):
        return (
            observation.classification.get("label") is not None
            and (self.refresh_seconds == 0 or now - observation.classified_at < self.refresh_seconds)
        )

    def current(self, region, bbox):
        return self._current.get((region,*bbox))

    def finish(self):
        self._previous = self._current
        self._current = {}
