from dataclasses import dataclass, replace

from .yakuman import YakumanAdvisor, YakumanRecommendation
from .validation import load_max_pending_frames, load_stable_frames, validate_position


@dataclass(frozen=True)
class AnalysisResult:
    vision_result: object
    recommendation: YakumanRecommendation | None = None
    decision_ready: bool = False
    decision_updated: bool = False
    status: str = "等待牌面确认"

    @property
    def discard_tile(self) -> int | None:
        if self.recommendation is None:
            return None
        return self.recommendation.discard_tile

    @property
    def discard_label(self) -> str | None:
        if self.recommendation is None:
            return None
        return self.recommendation.discard_label


class AnalysisEngine:
    """Convert recognized tiles into the current yakuman-oriented discard."""

    def __init__(self, advisor: YakumanAdvisor | None = None, *, stable_frames: int | None = None, hand_only=False):
        if not isinstance(hand_only,bool):
            raise ValueError("仅手牌分析开关必须为布尔值。")
        self.hand_only=hand_only
        self._advisor = advisor or YakumanAdvisor()
        self._required_frames = load_stable_frames() if stable_frames is None else stable_frames
        self._max_pending_frames = load_max_pending_frames()
        self._active_target = None
        self._target_proposal = None
        self._proposal_turns = 0
        self._target_turns = 0
        self._last_turn_hand = None
        if isinstance(self._required_frames, bool) or not isinstance(self._required_frames, int) or self._required_frames < 1:
            raise ValueError("分析确认帧数必须是正整数。")
        self.reset()

    def reset(self):
        self._pending_key = None
        self._stable_count = 0
        self._pending_gaps = 0
        self._accepted_key = None
        self._recommendation = None

    def _can_resume_pending(self, vision_result):
        """Allow brief river stability gaps, never changed or unknown tiles."""
        if self.hand_only or self._pending_key is None or self._pending_gaps >= self._max_pending_frames:
            return False
        size, expected_regions = self._pending_key
        actual_size = getattr(vision_result, "image_size", ())
        if not isinstance(actual_size, (tuple, list)) or tuple(actual_size) != size:
            return False
        regions = getattr(vision_result, "regions", {})
        if not isinstance(regions, dict):
            return False
        waiting = False
        for name, expected in expected_regions:
            region = regions.get(name)
            if not isinstance(region, dict) or not isinstance(region.get("tiles"), (tuple, list)):
                return False
            tiles = region["tiles"]
            if any(not isinstance(tile, dict) for tile in tiles):
                return False
            current = tuple((tile.get("label"), tile.get("is_back", False)) for tile in tiles)
            if region.get("complete", True) is True:
                if current != expected:
                    return False
            else:
                pending = region.get("pending_tiles", 0)
                diagnostics = region.get("diagnostics", {})
                if (not name.startswith("river_") or isinstance(pending, bool)
                        or not isinstance(pending, int) or pending < 1
                        or not isinstance(diagnostics, dict)
                        or any(value for key, value in diagnostics.items() if key != "incomplete")
                        or current != expected[:len(current)]):
                    return False
                waiting = True
        return waiting

    def reset_target(self):
        self._active_target = None
        self._target_proposal = None
        self._proposal_turns = self._target_turns = 0
        self._last_turn_hand = None
        self.reset()

    @property
    def strategy_state(self):
        """Return a detached explanation snapshot; logging never changes it."""
        config = getattr(self._advisor, "config", None)
        return {
            "target_id": self._active_target,
            "target_turns": self._target_turns,
            "min_hold_turns": getattr(config, "target_min_hold_turns", None),
            "candidate_id": self._target_proposal,
            "candidate_turns": self._proposal_turns,
            "confirm_turns": getattr(config, "target_switch_confirm_turns", None),
        }

    def analyze(self, vision_result) -> AnalysisResult:
        try:
            position = validate_position(vision_result,hand_only=self.hand_only)
        except ValueError as error:
            # Only a legal waiting hand separates own turns. Occlusion and
            # changing historical labels must not count as a new turn.
            try:
                validate_position(vision_result, waiting_for_draw=True, hand_only=self.hand_only)
            except ValueError:
                pass
            else:
                self._last_turn_hand = None
            if self._can_resume_pending(vision_result):
                self._pending_gaps += 1
                # Keep only confirmation progress, never an executable suggestion.
                self._accepted_key = None
                self._recommendation = None
            else:
                self.reset()
            return AnalysisResult(vision_result, status=f"等待牌面确认：{error}")
        self._pending_gaps = 0
        budget = self._draw_budget(vision_result)
        key = (position.key, budget)
        if position.key != self._pending_key:
            self._pending_key = position.key
            self._stable_count = 1
        else:
            self._stable_count = min(self._stable_count + 1, self._required_frames)
        if self._stable_count < self._required_frames:
            return AnalysisResult(
                vision_result,
                status=f"等待牌面确认（{self._stable_count}/{self._required_frames} 帧）",
            )
        updated = key != self._accepted_key
        if updated:
            options = {} if budget is None else {"draws_remaining": budget}
            if isinstance(self._advisor, YakumanAdvisor):
                options["preferred_target"] = self._active_target
            recommendation = self._advisor.recommend(
                position.concealed, melds=position.melds, visible=position.visible,
                **options,
            )
            if isinstance(self._advisor, YakumanAdvisor):
                recommendation = self._stabilize_target(position, recommendation, options)
            if recommendation.discard_tile is not None and recommendation.discard_tile not in position.concealed:
                self.reset()
                return AnalysisResult(vision_result, status="分析输出不在当前手牌内，已暂停建议。")
            self._accepted_key = key
            self._recommendation = recommendation
            if recommendation.target_id is not None or recommendation.discard_tile is not None:
                self._active_target = recommendation.target_id
        return AnalysisResult(
            vision_result=vision_result,
            recommendation=self._recommendation,
            decision_ready=True,
            decision_updated=updated,
            status=("仅按自家牌分析 · " if self.hand_only else "")+self._recommendation.reason,
        )

    def _stabilize_target(self, position, recommendation, options):
        from .yakuman.evaluator import _target_distance
        from .yakuman.models import YAKUMAN_NAMES

        own_hand = (tuple(sorted(position.concealed)), position.melds)
        new_turn = own_hand != self._last_turn_hand
        self._last_turn_hand = own_hand
        if new_turn:
            self._target_turns += 1
        proposed = recommendation.target_id
        previous = self._active_target
        previous_possible = previous is not None and any(
            _target_distance(option.targets, previous) < 99 for option in recommendation.options)
        if proposed is None or proposed == previous:
            if new_turn:
                self._target_proposal, self._proposal_turns = None, 0
            return recommendation
        if not previous_possible:
            self._target_proposal, self._proposal_turns = None, 0
            self._target_turns = 1
            return recommendation
        if new_turn:
            self._proposal_turns = self._proposal_turns+1 if proposed == self._target_proposal else 1
            self._target_proposal = proposed
        config = self._advisor.config
        if (self._target_proposal == proposed and self._proposal_turns >= config.target_switch_confirm_turns
                and self._target_turns >= config.target_min_hold_turns):
            reason = f"{recommendation.reason} 新目标连续 {self._proposal_turns} 个自己回合更优，确认换线。"
            self._target_proposal, self._proposal_turns = None, 0
            self._target_turns = 1
            return replace(recommendation, reason=reason)
        locked = self._advisor.recommend(position.concealed, melds=position.melds, visible=position.visible,
                                         **options, allow_target_switch=False)
        detail = f"换线候选{YAKUMAN_NAMES.get(proposed, proposed)}尚未满足连续回合确认，保持{YAKUMAN_NAMES.get(previous, previous)}。"
        if self._advisor.config.selection_mode == "multi_route":
            detail = f"主要机会显示暂保持{YAKUMAN_NAMES.get(previous, previous)}；切牌始终综合全部启用路线。"
        return replace(locked, reason=f"{locked.reason} {detail}")

    def _draw_budget(self, vision_result):
        cap = getattr(getattr(self._advisor, "config", None), "draws_remaining", None)
        if isinstance(cap, bool) or not isinstance(cap, int):
            return None
        river = vision_result.regions.get("river_self", {})
        entries = river.get("tiles")
        if river.get("complete") is not True or not isinstance(entries, (list, tuple)):
            return None
        indexes = []
        for tile in entries:
            slot = tile.get("slot") if isinstance(tile, dict) else None
            if (not isinstance(slot, (list, tuple)) or len(slot) != 2
                    or any(isinstance(value, bool) or not isinstance(value, int) for value in slot)
                    or not 0 <= slot[0] < 4 or not 0 <= slot[1] < 6):
                return None
            indexes.append(slot[0]*6+slot[1])
        if sorted(indexes) != list(range(len(entries))):
            return None
        return max(0, cap-len(entries))

    def evaluate_call(self, vision_result, kind, offered_tile):
        try:
            own_turn = kind == "kan" and sum(len(vision_result.regions.get(name, {}).get("tiles", []))
                                             for name in ("hand", "draw")) % 3 == 2
            position = validate_position(vision_result, waiting_for_draw=not own_turn, hand_only=self.hand_only)
        except ValueError as error:
            return False, f"无法确认鸣牌局面：{error}"
        if kind == "kan":
            return self._advisor.evaluate_kan(position.concealed, melds=position.melds, offered_tile=offered_tile,
                                              visible=position.visible, draws_remaining=self._draw_budget(vision_result),
                                              preferred_target=self._active_target, offered_visible=not self.hand_only)
        if kind == "chi":
            from .yakuman.evaluator import _call_groups
            groups = _call_groups(position.concealed, offered_tile, "chi")
            labels = {tile.get("label") for name in ("hand", "draw")
                      for tile in vision_result.regions.get(name, {}).get("tiles", [])}
            if len(groups) == 1 and any(tile in groups[0] and tile != offered_tile
                                       and f"0{suit}" in labels and f"5{suit}" in labels
                                       for tile, suit in ((4, "m"), (13, "p"), (22, "s"))):
                return False, "吃牌涉及赤五选择，暂不自动选择组合。"
        evaluate = getattr(self._advisor, "evaluate_call", None)
        if not callable(evaluate):
            return False, "当前分析器不支持鸣牌收益比较。"
        return evaluate(position.concealed, offered_tile, melds=position.melds, visible=position.visible,
                        kind=kind, draws_remaining=self._draw_budget(vision_result),
                        offered_visible=not self.hand_only, preferred_target=self._active_target)
