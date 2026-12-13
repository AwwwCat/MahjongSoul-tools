"""大厅图像观测，只返回已识别锚点。"""
from pathlib import Path
import cv2
import numpy as np
from .config import PROJECT_ROOT
from .geometry import valid_scene_image

TEMPLATE_DIR = PROJECT_ROOT / "resources" / "templates" / "buttons"
BUTTON_NAMES = {
    "lobby_ranked", "lobby_friendly", "rooms_header", "mode_four_east", "mode_three_east",
    "room_bronze", "room_silver", "room_gold", "selected_bronze", "selected_silver", "selected_gold",
    "friendly_header", "friendly_create", "friendly_create_header", "friendly_confirm",
    "friendly_players_3", "friendly_players_4", "friendly_selected_3", "friendly_selected_4",
    "friendly_time_300", "friendly_time_selected_300",
    "friendly_room_header", "friendly_room_3", "friendly_room_4", "friendly_ready_stamp",
    "friendly_invite", "friendly_start_label", "friendly_add_computer",
}

# Search windows on the 1366 x 768 reference, never click coordinates.
FRIENDLY_AREAS = {
    "friendly_create_header": (95, 16, 340, 115),
    "friendly_room_header": (100, 16, 300, 115),
    "friendly_header": (904, 140, 1100, 237),
    "friendly_create": (832, 222, 1150, 351),
    "friendly_players_3": (452, 158, 685, 260),
    "friendly_selected_3": (452, 158, 685, 260),
    "friendly_players_4": (268, 158, 495, 260),
    "friendly_selected_4": (268, 158, 495, 260),
    "friendly_time_300": (1030, 391, 1240, 480),
    "friendly_time_selected_300": (1030, 391, 1240, 480),
    "friendly_confirm": (570, 615, 800, 729),
    "friendly_room_3": (1155, 107, 1350, 192),
    "friendly_room_4": (1155, 107, 1350, 192),
    "friendly_start_label": (704, 670, 926, 754),
    "lobby_ranked": (805, 148, 1170, 300),
    "lobby_friendly": (805, 464, 1170, 615),
}


class LobbyMatcher:
    def __init__(self, directory=TEMPLATE_DIR, threshold=0.92):
        self.directory = Path(directory)
        self.threshold = threshold
        self._templates = {}
        self._ready_mask = None
        self.room_status = {}
        for file in self.directory.glob("*.png"):
            if file.stem not in BUTTON_NAMES:
                continue
            template = cv2.imdecode(np.fromfile(file, np.uint8), cv2.IMREAD_GRAYSCALE)
            if template is None or min(template.shape) < 8 or template.std() < 5:
                raise ValueError(f"自动开局模板无效：{file.name}")
            self._templates[file.stem] = template
            if file.stem == "friendly_ready_stamp":
                color = cv2.imdecode(np.fromfile(file, np.uint8), cv2.IMREAD_COLOR)
                self._ready_mask = self._green_mask(color)

    def _find(self, gray, name, area, sx, sy):
        template = self._templates.get(name)
        if template is None:
            return None
        left, top, right, bottom = area
        crop = gray[top:bottom, left:right]
        h, w = template.shape
        if h > crop.shape[0] or w > crop.shape[1]:
            return None
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(crop, template, cv2.TM_CCOEFF_NORMED))
        if score < self.threshold or abs(float(crop[y:y+h, x:x+w].mean())-float(template.mean())) > 30:
            return None
        return (round((x+left)*sx), round((y+top)*sy), max(1, round(w*sx)), max(1, round(h*sy)))

    def friendly_matches(self, reference, image_size):
        """Identify the page first, then inspect only its controls on this frame."""
        self.room_status = {}
        if reference.shape[:2] != (768, 1366):
            return {}
        sx, sy = image_size[0]/1366, image_size[1]/768
        gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
        found = {}

        def find(name):
            box = self._find(gray, name, FRIENDLY_AREAS[name], sx, sy)
            if box is not None:
                found[name] = box
            return box is not None

        if find("friendly_create_header"):
            for name in ("friendly_selected_3", "friendly_selected_4", "friendly_players_3",
                         "friendly_players_4", "friendly_time_300", "friendly_time_selected_300",
                         "friendly_confirm"):
                find(name)
        elif find("friendly_room_header"):
            for name in ("friendly_room_3", "friendly_room_4", "friendly_start_label"):
                find(name)
            self._check_friend_room(reference, found, sx, sy)
        elif find("friendly_header"):
            find("friendly_create")
        elif not (find("lobby_friendly") and find("lobby_ranked")):
            return {}
        return found

    def matches(self, image):
        self.room_status = {}
        if not valid_scene_image(image):
            return {}
        reference = cv2.resize(image, (1366, 768), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
        found = {}
        sx, sy = image.shape[1]/1366, image.shape[0]/768
        for name in self._templates:
            if name in {"friendly_ready_stamp", "friendly_invite", "friendly_add_computer"}:
                continue
            left = 0 if name.startswith("friendly_") else round(1366*.54)
            area = FRIENDLY_AREAS[name] if name.startswith("friendly_time_") else (left, 0, 1366, 768)
            box = self._find(gray, name, area, sx, sy)
            if box is not None:
                found[name] = box
        self._check_friend_room(reference, found, sx, sy)
        return found

    @staticmethod
    def _green_mask(image):
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        return cv2.inRange(hsv, (35, 150, 150), (80, 255, 255))

    def _check_friend_room(self, reference, found, sx, sy):
        self.room_status = {}
        players = [count for count in (3, 4) if f"friendly_room_{count}" in found]
        if "friendly_room_header" not in found or len(players) != 1:
            return
        count = players[0]
        self.room_status = {"players": count, "ready": 0}
        if self._ready_mask is None or self._ready_mask.std() < 5 or "friendly_invite" not in self._templates:
            return
        gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
        mask = self._green_mask(reference)
        for seat, left in enumerate((60, 332, 605, 877)[:count]):
            card_gray = gray[275:380, left:left+250]
            invite = self._templates["friendly_invite"]
            empty = float(cv2.minMaxLoc(cv2.matchTemplate(card_gray, invite, cv2.TM_CCOEFF_NORMED))[1]) >= self.threshold
            status = mask[400:610, left:left+250]
            ready = float(cv2.minMaxLoc(cv2.matchTemplate(status, self._ready_mask, cv2.TM_CCOEFF_NORMED))[1]) >= .84
            if not empty and ready:
                self.room_status["ready"] += 1
            add = self._templates.get("friendly_add_computer")
            if seat > 0 and empty and not ready and add is not None:
                crop = gray[385:480, left:left+250]
                if add.shape[0] > crop.shape[0] or add.shape[1] > crop.shape[1]:
                    continue
                _, score, _, origin = cv2.minMaxLoc(cv2.matchTemplate(crop, add, cv2.TM_CCOEFF_NORMED))
                x, y = origin
                patch = crop[y:y+add.shape[0], x:x+add.shape[1]]
                if score >= self.threshold and abs(float(patch.mean())-float(add.mean())) <= 30:
                    bbox = (left+x, 385+y, add.shape[1], add.shape[0])
                    found[f"friendly_add_computer_{seat}"] = tuple(round(value*scale) for value, scale in zip(bbox, (sx, sy, sx, sy)))
        # Fixed footer button ROI is calibrated from both the 3p and 4p screenshots.
        # All occupied seats must independently show the ready stamp, and the button must be enabled.
        bbox = (711, 680, 203, 62)
        x, y, w, h = bbox
        button = cv2.cvtColor(reference[y:y+h, x:x+w], cv2.COLOR_BGR2HSV)
        gold = (button[:,:,0] >= 10) & (button[:,:,0] <= 40) & (button[:,:,1] > 100) & (button[:,:,2] > 150)
        label = found.get("friendly_start_label")
        label_inside = label is not None and x*sx <= label[0] <= (x+w)*sx and y*sy <= label[1] <= (y+h)*sy
        if self.room_status["ready"] == count and float(gold.mean()) > .35 and label_inside:
            found[f"friendly_start_ready_{count}"] = tuple(round(value*scale) for value, scale in zip(bbox, (sx, sy, sx, sy)))

    def has_template(self, name):
        return name in self._templates


