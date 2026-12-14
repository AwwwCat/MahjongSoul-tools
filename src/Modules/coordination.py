"""开局流程编排，消费视觉锚点并返回动作计划。"""
from dataclasses import dataclass
from functools import cached_property
from time import monotonic
from .vision.lobby import LobbyMatcher

@dataclass(frozen=True)
class LobbyAction:
    template: str | None
    bbox: tuple | None
    status: str
    handled: bool = True
    scroll: int = 0


class AutoStart:
    """Only advance when a configured visual anchor confirms the current step."""
    def __init__(self, matcher=None, *, clock=monotonic):
        if matcher is not None:
            self.matcher = matcher
        self.clock = clock
        self.reset()

    @cached_property
    def matcher(self):
        """Load local templates only for raw frames or template checks."""
        return LobbyMatcher()

    def reset(self):
        self._pending = None
        self._pending_at = 0
        self._selected_room = None
        self._match_requested = False
        self._failed = False
        self._last_scene = None
        self._stable = 0
        self._scrolls = 0
        self._empty_seats = {}

    def rearm(self):
        if not self._match_requested:
            self.reset()

    def plan(self, image, settings, *, matches=None, room_status=None):
        matches = self.matcher.matches(image) if matches is None else matches
        now = self.clock()
        previous_seats = self._empty_seats
        self._empty_seats = {}
        in_friend_room = settings.room == "friendly" and "friendly_room_header" in matches
        if in_friend_room:
            status = getattr(self.matcher, "room_status", {}) if room_status is None else room_status
            if settings.friendly_add_computers and status.get("players") == settings.players:
                self._empty_seats = {name: tuple(box) for name, box in matches.items()
                                     if name.startswith("friendly_add_computer_")}
        if self._failed:
            return LobbyAction(None, None, "自动开局已暂停，请关闭再开启鼠标控制后重试。")
        if self._match_requested:
            if "lobby_ranked" in matches and "lobby_friendly" in matches:
                self.reset()
            else:
                return LobbyAction(None, None, "已请求匹配，等待进入对局。", handled=bool(matches))
        if self._pending:
            if self._pending == "friendly_time_300":
                waiting = "friendly_time_selected_300" not in matches
            elif self._pending.startswith("friendly_players_"):
                waiting = self._pending.replace("friendly_players_", "friendly_selected_") not in matches
            else:
                waiting = self._pending in matches
            if waiting:
                if now - self._pending_at > 6:
                    self._failed = True
                    return LobbyAction(None, None, "页面没有按预期切换，已暂停自动开局。")
                return LobbyAction(None, None, "等待页面响应。")
            self._pending = None
        action = None
        if in_friend_room:
            if status and status.get("players") != settings.players:
                return LobbyAction(None, None, "当前房间人数模式与设置不同，请返回重新创建。")
            action = f"friendly_start_ready_{settings.players}"
            if action not in matches:
                computers = [f"friendly_add_computer_{seat}" for seat in range(1, settings.players)]
                action = next((name for name in computers if name in self._empty_seats), None)
                if action is None:
                    detail = f"（已准备 {status.get('ready', 0)}/{settings.players}）" if status else ""
                    return LobbyAction(None, None, f"友人房等待人数满足且全员准备{detail}。")
        elif settings.room == "friendly" and "friendly_create_header" in matches:
            selected = f"friendly_selected_{settings.players}"
            if selected not in matches:
                action = f"friendly_players_{settings.players}"
            elif "friendly_time_selected_300" in matches and "friendly_time_300" not in matches:
                action = "friendly_confirm"
            elif "friendly_time_300" in matches and "friendly_time_selected_300" not in matches:
                action = "friendly_time_300"
            else:
                self._stable = 0
                return LobbyAction(None, None, "等待确认友人场 300+0 秒选项。")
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
        if action in self._empty_seats:
            # Other empty seats were checked while the preceding addition was pending.
            self._stable = 2 if previous_seats.get(action) == scene[1] else 1
        else:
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
        if action == "friendly_time_300":
            message = "友人场选择 300+0 秒长考时间。"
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
