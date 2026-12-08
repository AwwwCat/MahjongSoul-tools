from dataclasses import dataclass
from pathlib import Path
from time import monotonic

import cv2
import numpy as np

from .config import PROJECT_ROOT


TEMPLATE_DIR = PROJECT_ROOT / "resources" / "templates" / "buttons"
BUTTON_NAMES = {
    "lobby_ranked", "lobby_friendly", "rooms_header", "mode_four_east", "mode_three_east",
    "room_bronze", "room_silver", "room_gold", "selected_bronze", "selected_silver", "selected_gold",
    "friendly_header", "friendly_create", "friendly_create_header", "friendly_confirm",
    "friendly_players_3", "friendly_players_4", "friendly_selected_3", "friendly_selected_4",
    "friendly_room_header", "friendly_room_3", "friendly_room_4", "friendly_ready_stamp",
    "friendly_invite", "friendly_start_label", "friendly_add_computer",
}


@dataclass(frozen=True)
class LobbyAction:
    template: str | None
    bbox: tuple | None
    status: str
    handled: bool = True
    scroll: int = 0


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

    def matches(self, image):
        self.room_status = {}
        if image.ndim != 3 or image.shape[2] != 3 or min(image.shape[:2]) < 64 or abs(image.shape[1]/image.shape[0]/(16/9)-1) > .015:
            return {}
        reference = cv2.resize(image, (1366, 768), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
        found = {}
        for name, template in self._templates.items():
            if name in {"friendly_ready_stamp", "friendly_invite", "friendly_add_computer"}:
                continue
            left = 0 if name.startswith("friendly_") else round(1366*.54)
            crop = gray[:, left:]
            if template.shape[0] > crop.shape[0] or template.shape[1] > crop.shape[1]:
                continue
            scores = cv2.matchTemplate(crop, template, cv2.TM_CCOEFF_NORMED)
            _, score, _, origin = cv2.minMaxLoc(scores)
            if score >= self.threshold:
                x, y = origin
                patch = crop[y:y+template.shape[0], x:x+template.shape[1]]
                if abs(float(patch.mean())-float(template.mean())) > 30:
                    continue
                sx, sy = image.shape[1]/1366, image.shape[0]/768
                found[name] = (round((x+left)*sx), round(y*sy), max(1,round(template.shape[1]*sx)), max(1,round(template.shape[0]*sy)))
        self._check_friend_room(reference, found, image.shape[1]/1366, image.shape[0]/768)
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
            card_gray = gray[115:645, left:left+250]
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


class AutoStart:
    """Only advance when a configured visual anchor confirms the current step."""
    def __init__(self, matcher=None, *, clock=monotonic):
        self.matcher = matcher or LobbyMatcher()
        self.clock = clock
        self.reset()

    def reset(self):
        self._pending = None
        self._pending_at = 0
        self._selected_room = None
        self._match_requested = False
        self._failed = False
        self._last_scene = None
        self._stable = 0
        self._scrolls = 0

    def rearm(self):
        if not self._match_requested:
            self.reset()

    def plan(self, image, settings):
        matches = self.matcher.matches(image)
        now = self.clock()
        if self._failed:
            return LobbyAction(None, None, "自动开局已暂停，请关闭再开启鼠标控制后重试。")
        if self._match_requested:
            if "lobby_ranked" in matches and "lobby_friendly" in matches:
                self.reset()
            else:
                return LobbyAction(None, None, "已请求匹配，等待进入对局。", handled=bool(matches))
        if self._pending:
            selected = self._pending.replace("friendly_players_", "friendly_selected_")
            waiting = selected not in matches if self._pending.startswith("friendly_players_") else self._pending in matches
            if waiting:
                if now - self._pending_at > 6:
                    self._failed = True
                    return LobbyAction(None, None, "页面没有按预期切换，已暂停自动开局。")
                return LobbyAction(None, None, "等待页面响应。")
            self._pending = None
        action = None
        if settings.room == "friendly" and "friendly_room_header" in matches:
            status = getattr(self.matcher, "room_status", {})
            if status and status.get("players") != settings.players:
                return LobbyAction(None, None, "当前房间人数模式与设置不同，请返回重新创建。")
            action = f"friendly_start_ready_{settings.players}"
            if action not in matches:
                computers = [f"friendly_add_computer_{seat}" for seat in range(1, settings.players)]
                action = None
                if settings.friendly_add_computers and status.get("players") == settings.players:
                    action = next((name for name in computers if name in matches), None)
                if action is None:
                    detail = f"（已准备 {status.get('ready', 0)}/{settings.players}）" if status else ""
                    return LobbyAction(None, None, f"友人房等待人数满足且全员准备{detail}。")
        elif settings.room == "friendly" and "friendly_create_header" in matches:
            selected = f"friendly_selected_{settings.players}"
            action = "friendly_confirm" if selected in matches else f"friendly_players_{settings.players}"
        elif settings.room == "friendly" and "friendly_header" in matches:
            action = "friendly_create"
        elif "lobby_ranked" in matches and "lobby_friendly" in matches:
            action = "lobby_friendly" if settings.room == "friendly" else "lobby_ranked"
        elif "rooms_header" in matches:
            if settings.room == "friendly":
                return LobbyAction(None, None, "请返回大厅进入友人场。")
            action = f"room_{settings.room}"
            if action not in matches and self.matcher.has_template(action):
                action = "scroll_rooms"
        elif settings.room != "friendly" and "mode_four_east" in matches:
            current = next((room for room in ("bronze", "silver", "gold") if f"selected_{room}" in matches), self._selected_room)
            if current != settings.room:
                return LobbyAction(None, None, "当前场次与设置不符，请先返回场次列表。")
            action = f"mode_{'three' if settings.players == 3 else 'four'}_east"
        else:
            return LobbyAction(None, None, "等待可识别的大厅或友人房页面。", handled=False)
        scene = (action, tuple(matches.get(action, ())))
        self._stable = self._stable+1 if scene == self._last_scene else 1
        self._last_scene = scene
        if action == "scroll_rooms":
            if self._stable < 2:
                return LobbyAction(None, None, "等待场次列表稳定。")
            if self._scrolls >= 4:
                return LobbyAction(None, None, "未找到可用场次，请检查段位限制或按钮模板。")
            order = ("bronze", "silver", "gold")
            visible = [index for index, room in enumerate(order) if f"room_{room}" in matches]
            steps = 3 if visible and order.index(settings.room) < min(visible) else -3
            height, width = image.shape[:2]
            return LobbyAction(action, (round(width*.76), round(height*.45), round(width*.12), round(height*.12)), "滚动查找目标场次。", scroll=steps)
        if action not in matches:
            name = f"{action}.png"
            return LobbyAction(None, None, f"等待按钮可用或补充模板：{name}")
        if self._stable < 2:
            return LobbyAction(None, None, "等待大厅按钮稳定。")
        message = "友人场：为空位添加电脑。" if action.startswith("friendly_add_computer_") else "自动开局：确认按钮后点击。"
        return LobbyAction(action, matches[action], message)

    def committed(self, action):
        if action == "scroll_rooms":
            self._scrolls += 1
            self._pending = None
            self._stable = 0
            return
        self._pending, self._pending_at = action, self.clock()
        self._stable = 0
        if action.startswith("room_"):
            self._selected_room = action[5:]
        if action.startswith("mode_") or action.startswith("friendly_start_ready_"):
            self._match_requested = True

    def observe_game(self, vision_result):
        regions = getattr(vision_result, "regions", {})
        if len(regions.get("hand", {}).get("tiles", [])) >= 8:
            self.reset()
