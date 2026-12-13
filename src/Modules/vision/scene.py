"""Observe table phase and central text independently of mouse enablement."""

from dataclasses import dataclass, field
from time import monotonic
import re

import cv2
import numpy as np

from .calls import CallMatcher
from .geometry import valid_scene_image
from .settlement import SettlementMatcher, SettlementPlan
from .lobby import LobbyMatcher
from .table_marks import PlayerBanner, riichi_markers
from .winds import WindTemplates


@dataclass(frozen=True)
class SceneObservation:
    phase: str
    metadata: dict = field(default_factory=dict)
    settlement: SettlementPlan | None = None
    call_prompt: object = None
    lobby_matches: object = None
    lobby_status: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ObservedFrame:
    frame: object
    observation: SceneObservation

    def __getattr__(self, name):
        return getattr(self.frame, name)


class SceneObserver:
    def __init__(self, reader=None, *, read_auxiliary=True, read_overlays=True, wind_templates=None):
        self.reader = reader
        self.winds = wind_templates if wind_templates is not None else WindTemplates()
        self.calls = CallMatcher()
        self.settlements = None
        self._image_size = None
        self._read_auxiliary = read_auxiliary
        self._read_overlays = read_overlays
        self._lobby = None
        self._banner = PlayerBanner()
        self._reset_geometry()

    def _read_auxiliary_fields(self, reference):
        def read(name, crop):
            fingerprint = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) >= 150
            old = self._aux_anchors.get(name)
            candidate, frames = self._auxiliary.get(name, (None, 0))
            if (old is not None and old.shape == fingerprint.shape and frames >= 2
                    and float((old != fingerprint).mean()) < .02):
                return candidate, 1.0, True
            self._aux_anchors[name] = fingerprint
            if name == "self_wind":
                label, confidence = self.winds.match(crop, "self")
                if label is not None:
                    return label, confidence, False
            text, score = self.reader.read(crop)
            return text, score, False

        wind, score, cached = read("self_wind", reference[345:380, 564:609])
        fields = {"self_wind": wind.replace("東", "东") if score >= .90 and wind in "东東南西北" and len(wind) == 1 else None}
        for name, left, right in (("riichi_sticks", 78, 101), ("honba", 171, 197)):
            text, confidence, cached = read(name, reference[95:124, left:right])
            fields[name] = text if cached else int(text) if confidence >= .85 and re.fullmatch(r"[0-9]{1,2}", text) else None
        for name, value in fields.items():
            previous, frames = self._auxiliary.get(name, (None, 0))
            frames = frames+1 if value is not None and value == previous else 1
            self._auxiliary[name] = (value, frames)
            self._metadata[name] = value if frames >= 2 else None

    def _read_remaining(self, reference):
        # Widely spaced digits (especially 11) can produce low-confidence spaces.
        text, score = self.reader.read(reference[305:332, 642:715])
        match = re.fullmatch(r"[余餘]?([0-9]{1,2})", "".join(text.split()))
        if not match or int(match[1]) > 70:
            return None
        if score >= .90:
            return int(match[1])
        # Only retry plausible readings. Require independent agreement on the digits.
        digits, confidence = self.reader.read(reference[305:332, 670:715])
        if confidence >= .90 and digits.strip() == match[1]:
            return int(match[1])
        return None

    def _reset_geometry(self):
        self._banner.reset()
        self._read_at = self._result_at = self._lobby_at = float("-inf")
        self._anchor = self._central_key = self._last_stage = self._overlay = None
        self._central_frames = 0
        self._metadata = {}
        self._auxiliary = {}
        self._aux_anchors = {}
        self._lobby_matches = {}
        self._lobby_status = {}
        if self.settlements is not None:
            self.settlements.reset()

    def observe(self, image, now=None, *, friendly_start=False):
        now = monotonic() if now is None else now
        size = image.shape[:2] if valid_scene_image(image) else None
        if size != self._image_size:
            self._reset_geometry()
            self._image_size = size
        if size is None:
            return SceneObservation("unknown")
        reference = cv2.resize(image, (1366, 768), interpolation=cv2.INTER_AREA)
        if friendly_start:
            if self._lobby is None:
                self._lobby = LobbyMatcher()
            self._lobby_at = float("-inf")
            matches = self._lobby.friendly_matches(reference, (image.shape[1], image.shape[0]))
            if matches:
                self._banner.reset()
                self._central_frames = 0
                self._last_stage = self._overlay = None
                if self.settlements is not None:
                    self.settlements.reset()
                return SceneObservation("lobby", {"confirmed": False}, SettlementPlan(),
                                        lobby_matches=matches, lobby_status=dict(self._lobby.room_status))
        patch = cv2.resize(cv2.cvtColor(reference[273:332, 642:715], cv2.COLOR_BGR2GRAY), (48, 32))
        similar = self._anchor is not None and float(np.abs(patch.astype(float)-self._anchor).mean()) < 12
        visible = similar and now-self._read_at < 1.5 and self._central_frames >= 2
        if now-self._read_at >= .5:
            if self.reader is None:
                from .text import TextReader
                self.reader = TextReader()
            title_crop = reference[273:302, 642:715]
            round_label, title_score = self.winds.match(title_crop, "round")
            source = "template"
            if round_label is None:
                title, title_score = self.reader.read(title_crop)
                title_match = re.fullmatch(r"([东東南西北])([1-4一二三四])局", title.strip())
                if title_match:
                    wind, number = title_match.groups()
                    round_label = (wind.replace("東", "东"), int(number) if number.isdigit() else "一二三四".index(number)+1)
                source = "ocr"
            remaining = self._read_remaining(reference) if round_label is not None and title_score >= .85 else None
            self._read_at = now
            if remaining is not None:
                key = round_label
                if key != self._central_key:
                    self._banner.reset()
                self._central_frames = self._central_frames+1 if key == self._central_key else 1
                self._central_key = key
                self._metadata = {"round_wind": round_label[0], "round_wind_source": source,
                                  "players": self._banner.observe(reference),
                                  "empty_seat": self._banner.empty_seat,
                                  "hand_number": round_label[1],
                                  "remaining_tiles": remaining, "confirmed": self._central_frames >= 2,
                                  "self_wind": None, "honba": None, "riichi_sticks": None,
                                  "observed_at": now}
                if self._read_auxiliary:
                    self._read_auxiliary_fields(reference)
                self._anchor = patch.astype(float)
                visible = self._central_frames >= 2
            else:
                visible = False
                self._central_frames = 0
        prompt = self.calls.match(image) if visible else None
        if visible:
            self._last_stage = None
            self._overlay = None
            if self.settlements is not None:
                self.settlements.reset()
        plan = (SettlementPlan(self._last_stage, status="等待下一次结算复核")
                if not visible and self._last_stage is not None else SettlementPlan())
        if not visible and now-self._result_at >= .5:
            self._result_at = now
            if self.settlements is None:
                self.settlements = SettlementMatcher(self.reader)
            plan = self.settlements.match(image)
            self._last_stage = plan.stage
            self._overlay = None
            if plan.stage is None and self._read_overlays:
                text, score = self.reader.read(reference[103:144, 640:727])
                text = text.strip()
                if score >= .90:
                    if text in {"设置", "設定", "设定", "設置"}:
                        self._overlay = "settings"
                    elif text in {"暂停", "暫停", "暂停中", "暫停中"}:
                        self._overlay = "paused"
        phase = "playing" if visible else "settlement" if plan.stage is not None else "unknown"
        if phase == "unknown" and self._overlay is not None:
            phase = self._overlay
        metadata = {**self._metadata, "confirmed": visible}
        lobby_matches = {}
        lobby_status = {}
        if phase == "unknown" and not friendly_start:
            if self._lobby is None:
                self._lobby = LobbyMatcher()
            if now-self._lobby_at >= .5:
                self._lobby_at = now
                self._lobby_matches = self._lobby.matches(image)
                self._lobby_status = dict(self._lobby.room_status)
            lobby_matches = dict(self._lobby_matches)
            lobby_status = dict(self._lobby_status)
            if lobby_matches:
                phase = "lobby"
        else:
            self._lobby_at = float("-inf")
        if visible:
            metadata["riichi_markers"] = riichi_markers(reference, metadata["players"], metadata["empty_seat"])
        elif phase in {"settlement", "lobby"}:
            self._banner.reset()
        return SceneObservation(phase, metadata, plan, prompt, lobby_matches, lobby_status)
