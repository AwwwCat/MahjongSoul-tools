from dataclasses import dataclass
from datetime import datetime, timezone
from random import Random
from time import monotonic

from .config import ControlSettings
from .mouse import FrameExpired, FrameGuard, MouseController


FRAME_MAX_AGE = 2.0


def table_read_only_reason(result, fallback_players=4):
    metadata = getattr(result, "metadata", None) or {}
    players = metadata.get("players", fallback_players)
    if players == 3:
        return "三人麻将仅观察牌桌，暂不自动操作。"
    if players != 4:
        return "等待确认牌桌人数。"
    return ""


@dataclass(frozen=True)
class ControlResult:
    performed: bool = False
    action: object | None = None
    status: str = ""
    handled: bool = False


class ControlAdapter:
    """Explicitly enabled mouse control, shared by lobby and discard actions."""
    retry_decision = True

    def __init__(self, hwnd=None, settings=None, *, mouse=None, automation=None, rng=None, settlement=None):
        self.hwnd = hwnd
        self.settings = settings or ControlSettings()
        self.mouse = mouse or MouseController(self.settings)
        self._automation = automation
        self._rng = rng or Random()
        self._frame = None
        self._last_action = float("-inf")
        self._decision_enabled = False
        self._call_matcher = None
        self._hand_only = False
        self._call_evaluator = None
        self._needs_park = False
        self._settlement = settlement
        self._settlement_stage = None
        self._settlement_attempts = 0
        self._settlement_sent_at = float("-inf")
        self._hold_settlement_cursor = False
        self.reset_round()

    def _reset_reactions(self):
        self._call_key = None
        self._call_frames = 0
        self._call_started_at = 0
        self._call_sent = False
        self._call_sent_at = 0
        self._call_attempts = 0
        self._call_missing = 0
        self._river_prefixes = {}
        self._river_offer_tracker = None
        self._offered_tile = None
        self._offer_at = 0
        self._last_recommendation = None
        self._expected_hand = None

    def reset_round(self):
        """Forget the last table without changing mouse permission or lobby progress."""
        self._reset_reactions()
        self._acted_key = None
        self._table_active = False
        self._table_missing = 0

    @property
    def enabled(self):
        return self.mouse.enabled

    @property
    def friendly_start_active(self):
        return (self.enabled and self.settings.auto_start and self.settings.room == "friendly"
                and not self._table_active)

    def enable(self):
        if self.enabled:
            return
        self.mouse.enable()
        self._needs_park = True
        self._settlement_stage = None
        self._hold_settlement_cursor = False
        if self._automation is not None:
            self._automation.rearm()

    def disable(self):
        self.mouse.disable()

    def configure(self, settings):
        self.disable()
        self.settings = settings.validate()
        self.mouse.configure(settings)
        self._acted_key = None
        self._last_recommendation = None
        self._expected_hand = None
        if self._automation is not None:
            self._automation.rearm()

    def set_decision_enabled(self, enabled):
        self._decision_enabled = bool(enabled)

    def set_call_evaluator(self, evaluator):
        if evaluator is not None and not callable(evaluator):
            raise ValueError("鸣牌分析接口必须可调用。")
        self._call_evaluator = evaluator

    def set_hand_only(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("仅手牌控制开关必须为布尔值。")
        if enabled != self._hand_only:
            self._hand_only = enabled
            self._reset_reactions()

    def set_target(self, hwnd):
        self.disable()
        self.hwnd = hwnd
        self._frame = None
        self.reset_round()
        self._settlement_stage = None
        self._hold_settlement_cursor = False
        if self._automation is not None:
            self._automation.reset()

    def _fresh(self, frame, *, reserve=0.0):
        stamp = datetime.fromisoformat(frame.captured_at)
        return (stamp.tzinfo is not None
                and 0 <= (datetime.now(timezone.utc)-stamp).total_seconds() <= FRAME_MAX_AGE - reserve)

    def _send_input(self, frame, bbox, *, size=None, scroll=0, reuse_position=False, skip_reaction=False):
        """Drop stale input without committing it or changing automation permission."""
        reserve = (0 if skip_reaction else self.settings.reaction_min) + (0 if reuse_position else self.settings.move_min)
        if reserve >= FRAME_MAX_AGE:
            return False, "最短反应与移动时间已达到截图有效期，请缩短鼠标时间设置。"
        if not self._fresh(frame, reserve=reserve):
            return False, "截图剩余时间不足，等待新截图。"
        if size is None:
            size = (frame.pixels.shape[1], frame.pixels.shape[0])

        guard = FrameGuard(self._fresh, frame)

        try:
            if scroll:
                return self.mouse.scroll_client(self.hwnd, bbox, size, scroll, guard=guard), ""
            options = {"reuse_position": True} if reuse_position else {}
            if skip_reaction:
                options["skip_reaction"] = True
            return self.mouse.click_client(self.hwnd, bbox, size, guard=guard, **options), ""
        except FrameExpired as error:
            return False, str(error)

    def process_frame(self, frame):
        self._frame = frame
        observation = getattr(frame, "observation", None)
        if (getattr(observation, "phase", None) in {"playing", "unknown"}
                and table_read_only_reason(observation)):
            return ControlResult()
        if self.enabled and frame.hwnd == self.hwnd:
            result = self._process_settlement(frame)
            if result.handled or result.status:
                return result
        if (self.enabled and self._needs_park and frame.hwnd == self.hwnd
                and not (self.friendly_start_active and getattr(observation, "lobby_matches", None))):
            self._park_mouse(frame)
            self._needs_park = False
        if self._table_active or not self.enabled or not self.settings.auto_start or frame.hwnd != self.hwnd:
            return ControlResult()
        if self._automation is None:
            from ..coordination import AutoStart
            self._automation = AutoStart()
        plan = (self._automation.plan(frame.pixels, self.settings, matches=observation.lobby_matches or {},
                                      room_status=observation.lobby_status)
                if observation is not None else self._automation.plan(frame.pixels, self.settings))
        interval = 0 if self.settings.lobby_no_interval else self.settings.action_interval
        if plan.bbox is None or monotonic()-self._last_action < interval:
            return ControlResult(status=plan.status, handled=plan.handled)
        performed, waiting = self._send_input(
            frame, plan.bbox, scroll=plan.scroll,
            skip_reaction=self.friendly_start_active and self.settings.lobby_no_interval)
        if waiting:
            return ControlResult(status=waiting, handled=True)
        if performed:
            self._last_action = monotonic()
            self._automation.committed(plan.template)
            if plan.template.startswith(("friendly_start_ready_", "mode_")):
                self._park_mouse(frame)
                self._needs_park = False
        return ControlResult(performed, plan.template, plan.status, True)

    def _process_settlement(self, frame):
        observation = getattr(frame, "observation", None)
        if observation is not None:
            plan = observation.settlement
            if plan is None:
                return ControlResult(status="等待有效的 16:9 游戏画面。", handled=True)
        else:
            if self._settlement is None:
                from ..vision.settlement import SettlementMatcher
                self._settlement = SettlementMatcher()
            plan = self._settlement.match(frame.pixels)
        if plan.stage is None:
            self._settlement_stage = None
            self._settlement_attempts = 0
            return ControlResult(status=plan.status)
        if plan.stage != self._settlement_stage:
            self._settlement_stage = plan.stage
            self._settlement_attempts = 0
            self._settlement_sent_at = float("-inf")
        self.reset_round()
        action = {"type": "settlement", "stage": plan.stage}
        if plan.stage == "match" and not self.settings.auto_start:
            return ControlResult(action=action, status="整局已结束；未开启自动开局，等待手动确认。", handled=True)
        if plan.bbox is None:
            return ControlResult(action=action, status=plan.status, handled=True)
        if self._settlement_attempts >= 2:
            return ControlResult(action=action, status="结算确认未退出，已暂停重复点击。", handled=True)
        if monotonic()-self._settlement_sent_at < 2:
            return ControlResult(action=action, status="已点击结算确认，等待页面退出。", handled=True)
        performed, waiting = self._send_input(frame, plan.bbox, reuse_position=plan.stage == "hand")
        if waiting:
            return ControlResult(action=action, status=waiting, handled=True)
        if performed:
            self._settlement_attempts += 1
            self._settlement_sent_at = self._last_action = monotonic()
            self._hold_settlement_cursor = plan.stage == "hand"
            self._needs_park = not self._hold_settlement_cursor
        status = ("已点击小局结算确认。" if plan.stage == "hand" else "已点击整局结算确认。") if performed else "结算鼠标动作未执行。"
        return ControlResult(performed, action, status, True)

    def observe_vision(self, result):
        if self._automation is not None:
            self._automation.observe_game(result)
        regions = getattr(result, "regions", {})
        known = sum(tile.get("label") is not None for name in ("hand", "draw")
                    for tile in regions.get(name, {}).get("tiles", []))
        if known >= 8:
            self._table_active = True
            self._table_missing = 0
            if self._hold_settlement_cursor:
                self._hold_settlement_cursor = False
                self._needs_park = True
        elif self._table_active:
            self._table_missing += 1
            if self._table_missing >= 3:
                self._table_active = False
        if sum(len(regions.get(name, {}).get("tiles", [])) for name in ("hand", "draw")) % 3 != 2:
            self._acted_key = None

    def execute(self, analysis_result) -> ControlResult:
        if not self.enabled or not self._decision_enabled or self.hwnd is None or self._frame is None:
            return ControlResult(status="鼠标控制或自动决策未开启。")
        reason = table_read_only_reason(getattr(analysis_result, "vision_result", None), self.settings.players)
        if reason:
            return ControlResult(status=reason)
        if not getattr(analysis_result, "decision_ready", False) or analysis_result.discard_tile is None:
            return ControlResult(status="等待可靠的切牌建议。")
        if self._frame.hwnd != self.hwnd or not self._fresh(self._frame):
            return ControlResult(status="等待目标窗口的新截图。")
        if monotonic()-self._last_action < self.settings.action_interval:
            return ControlResult(status="等待动作间隔。")
        from ..state import label_id as _label_to_tile
        result = analysis_result.vision_result
        frame = self._frame
        regions = result.regions
        hand = {name: regions.get(name, {}).get("tiles", []) for name in ("hand", "draw")}
        key = tuple((name, tuple(tile.get("label") for tile in tiles)) for name, tiles in hand.items())
        if key == self._acted_key:
            return ControlResult(status="已发送切牌，等待牌面变化。")
        indexed = [(_label_to_tile(tile.get("label")), tile) for tiles in hand.values() for tile in tiles]
        candidates = [tile for number, tile in indexed if number == analysis_result.discard_tile]
        candidates.sort(key=lambda tile: tile["label"].startswith("0"))
        if not candidates:
            return ControlResult(status="建议牌不在当前手牌中。")
        performed, waiting = self._send_input(frame, candidates[0]["bbox"], size=result.image_size)
        if waiting:
            return ControlResult(status=waiting, handled=True)
        if performed:
            self._last_action = monotonic()
            self._acted_key = key
            self._last_recommendation = getattr(analysis_result, "recommendation", None)
            expected = [number for number, _ in indexed]
            expected.remove(analysis_result.discard_tile)
            self._expected_hand = tuple(sorted(expected))
            self._park_mouse(frame, from_bbox=candidates[0]["bbox"], vision_result=result)
        status = "已点击切牌，等待视觉确认。" if performed else "鼠标动作未执行。"
        return ControlResult(performed, {"type": "discard", "label": candidates[0]["label"]}, status)

    def _park_mouse(self, frame, *, from_bbox=None, vision_result=None):
        move = getattr(self.mouse, "move_client", None)
        if not callable(move):
            return
        from ..vision.detector import REGIONS

        height, width = frame.pixels.shape[:2]
        size = max(8, round(16 * width / 1366))
        padding = max(4, round(8 * width / 1366))
        obstacles = [
            (rect[0]*width, rect[1]*height, rect[2]*width, rect[3]*height)
            for name, config in REGIONS.items() if name.startswith("river_")
            for rect in (config["rect"],)
        ]
        if vision_result is not None:
            obstacles.extend(
                tile["bbox"] for region in vision_result.regions.values()
                for tile in (*region.get("tiles", []), *region.get("pending_boxes", []))
                if isinstance(tile, dict) and isinstance(tile.get("bbox"), (list, tuple)) and len(tile["bbox"]) == 4
            )
        # Above the hand and action ribbons, outside rivers; prefer the discarded tile's x.
        center_x = from_bbox[0] + from_bbox[2]/2 if from_bbox is not None else None
        for attempt in range(64):
            if center_x is not None and attempt < 24:
                x = center_x if attempt == 0 else self._rng.uniform(center_x - width*.08, center_x + width*.08)
            else:
                x = self._rng.uniform(width*.14, width*.85)
            y = self._rng.uniform(height*.55, height*.65)
            box = (round(x-size/2), round(y-size/2), size, size)
            bx, by, bw, bh = box
            if bx < width*.12 or bx+bw > width*.88:
                continue
            if any(bx < ox+ow+padding and bx+bw > ox-padding
                   and by < oy+oh+padding and by+bh > oy-padding
                   for ox, oy, ow, oh in obstacles):
                continue
            move(self.hwnd, box, (width, height))
            return

    def process_reactions(self, frame, vision_result):
        reason = table_read_only_reason(vision_result, self.settings.players)
        if reason:
            return ControlResult(status=reason, handled=True)
        from ..analysis.actions import choose_call, confirmed_call_context
        from ..state import label_id as _label_to_tile
        from ..state.offers import RiverOfferTracker
        from ..vision.calls import CallMatcher
        now = monotonic()
        regions = vision_result.regions
        if self._hand_only:
            if self._river_offer_tracker is None:
                self._river_offer_tracker = RiverOfferTracker()
            self._offered_tile = self._river_offer_tracker.update(regions, now)
            self._offer_at = self._river_offer_tracker.first_seen
            if hasattr(vision_result, "offered_tile"):
                highlighted = vision_result.offered_tile
                self._offered_tile = None
                if (isinstance(highlighted, dict) and highlighted.get("complete") is True
                        and highlighted.get("seat") in {"river_right", "river_top", "river_left"}):
                    try:
                        self._offered_tile = _label_to_tile(highlighted.get("label"))
                        self._offer_at = now
                    except ValueError:
                        pass
        for name in (() if self._hand_only else ("river_right", "river_top", "river_left")):
            region = regions.get(name, {})
            labels = tuple(tile.get("label") for tile in region.get("tiles", []))
            if region.get("complete") is not True or any(label is None for label in labels):
                continue
            previous = self._river_prefixes.get(name)
            if previous is not None and len(labels) == len(previous)+1 and labels[:-1] == previous:
                self._offered_tile = _label_to_tile(labels[-1])
                self._offer_at = now
            self._river_prefixes[name] = labels
        observation = getattr(frame, "observation", None)
        if observation is not None:
            prompt = observation.call_prompt
        else:
            if self._call_matcher is None:
                self._call_matcher = CallMatcher()
            prompt = self._call_matcher.match(frame.pixels)
        if prompt is None:
            self._call_missing += 1
            if self._call_missing >= 2:
                self._call_key = None
                self._call_frames = 0
                self._call_sent = False
                self._call_attempts = 0
            return ControlResult()
        self._call_missing = 0
        key = (prompt.pon, prompt.cancel, prompt.chi, prompt.kan, prompt.win, getattr(prompt, "riichi", None))
        if key != self._call_key:
            self._call_started_at = now
        self._call_frames = self._call_frames+1 if key == self._call_key else 1
        self._call_key = key
        if self._call_sent:
            if now-self._call_sent_at < 2:
                return ControlResult(status="已响应鸣牌，等待提示消失。", handled=True)
            if self._call_attempts >= 2:
                raise OSError("鸣牌按钮连续两次操作后仍未消失，已暂停鼠标控制。")
            self._call_sent = False
        if self._call_frames < 2 or not self.enabled or not self._decision_enabled or frame.hwnd != self.hwnd:
            return ControlResult(status="等待鸣牌按钮稳定或开启控制。", handled=True)
        concealed, offered = confirmed_call_context(
            vision_result, hand_only=self._hand_only, expected_hand=self._expected_hand,
            offered_tile=self._offered_tile, offer_age=now-self._offer_at)
        if (prompt.win is None and getattr(prompt, "riichi", None) is None
                and offered is None and getattr(vision_result, "offered_tile", None) is not None
                and now-self._call_started_at < .75):
            return ControlResult(status="等待当前高亮来牌确认。", handled=True)
        evaluations = []
        def evaluate_call(kind):
            accepted, reason = self._call_evaluator(vision_result, kind, offered)
            evaluations.append({"kind": kind, "accepted": accepted, "reason": reason})
            return accepted, reason
        evaluate = evaluate_call if self._call_evaluator else None
        name, bbox, reason = choose_call(prompt, self._last_recommendation, offered, concealed, evaluator=evaluate)
        if bbox is None or now-self._last_action < self.settings.action_interval:
            return ControlResult(status="等待可用的鸣牌响应按钮。", handled=True)
        performed, waiting = self._send_input(frame, bbox)
        if waiting:
            return ControlResult(status=waiting, handled=True)
        if performed:
            self._last_action = monotonic()
            self._call_sent = True
            self._call_sent_at = monotonic()
            self._call_attempts += 1
        return ControlResult(performed, {"type": "call", "choice": name, "offered_tile": offered,
                                         "evaluations": evaluations}, reason, True)
