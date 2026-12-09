from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations, combinations_with_replacement
from typing import Iterable, Sequence

from mahjong.shanten import Shanten

from .config import YakumanConfig, load_yakuman_config
from .models import (
    YAKUMAN_NAMES,
    DiscardOption,
    MeldGroup,
    YakumanEstimate,
    YakumanRecommendation,
    tile_display,
)


ORPHANS = frozenset({0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33})
TERMINALS = frozenset({0, 8, 9, 17, 18, 26})
WINDS = frozenset({27, 28, 29, 30})
DRAGONS = frozenset({31, 32, 33})
HONORS = WINDS | DRAGONS
GREEN_TILES = frozenset({19, 20, 21, 23, 25, 32})
CLOSED_ONLY_TARGETS = frozenset({
    "kokushi_musou",
    "kokushi_musou_13_wait",
    "suuankou",
    "suuankou_tanki",
    "chuuren_poutou",
    "junsei_chuuren_poutou",
})
NO_CHI_TARGETS = frozenset({"tsuuiisou", "chinroutou", "suukantsu"})
CHUUREN_BASE = (3, 1, 1, 1, 1, 1, 1, 1, 3)
_IMPOSSIBLE_DISTANCE = 99


@dataclass(frozen=True)
class _TargetProfile:
    draws_needed: int
    acceptance_tiles: tuple[int, ...] = ()
    completed: bool = False
    impossible: bool = False
    required_tiles: tuple[tuple[int, int], ...] = ()
    pair_pool: tuple[int, ...] = ()
    call_tiles: tuple[int, ...] = ()
    suit: int | None = None


@dataclass(frozen=True)
class _HandState:
    concealed: tuple[int, ...]
    melds: tuple[MeldGroup, ...]

    @property
    def counts(self) -> tuple[int, ...]:
        return _counts(self.concealed + tuple(tile for meld in self.melds for tile in meld.tiles))

    @property
    def shape_counts(self) -> tuple[int, ...]:
        shape_tiles = list(self.concealed)
        for meld in self.melds:
            shape_tiles.extend(meld.normalized_tiles)
        return _counts(shape_tiles)

    @property
    def opened(self) -> bool:
        return any(meld.opened for meld in self.melds)


@dataclass(frozen=True)
class _StructurePlan:
    draws_needed: int
    demand: tuple[int, ...]


class YakumanAdvisor:
    """Estimate weighted yakuman opportunities and select one discard."""

    def __init__(self, config: YakumanConfig | None = None):
        self.config = config or load_yakuman_config()

    def recommend_from_vision(self, vision_result) -> YakumanRecommendation:
        from ..validation import validate_position
        try:
            position = validate_position(vision_result)
            return self.recommend(position.concealed, melds=position.melds, visible=position.visible)
        except ValueError as error:
            return _no_recommendation(f"等待牌面确认：{error}")

    def recommend(
        self,
        concealed: Sequence[int],
        melds: Iterable[MeldGroup] = (),
        visible: Sequence[int] = (),
        *,
        draws_remaining: int | None = None,
        preferred_target: str | None = None,
        allow_target_switch: bool = True,
    ) -> YakumanRecommendation:
        concealed_tuple = tuple(int(tile) for tile in concealed)
        meld_tuple = tuple(melds)
        visible_tuple = tuple(int(tile) for tile in visible)
        _validate_tiles(concealed_tuple)
        _validate_tiles(visible_tuple)
        _validate_melds(meld_tuple)

        if len(meld_tuple) > 4 or len(concealed_tuple) != 14 - 3 * len(meld_tuple):
            return _no_recommendation(
                "待切牌时暗手牌应为 14 减去每组副露的 3 张，当前手牌不完整。"
            )
        _validate_tiles(concealed_tuple + tuple(tile for meld in meld_tuple for tile in meld.tiles) + visible_tuple)

        current_state = _HandState(concealed_tuple, meld_tuple)
        if _normal_shanten(current_state.shape_counts) == Shanten.AGARI_STATE:
            reached = detect_yakuman(
                concealed_tuple,
                melds=meld_tuple,
            )
            detail = "、".join(YAKUMAN_NAMES[target] for target in reached)
            suffix = f"：{detail}" if detail else ""
            if reached or not current_state.opened:
                return _no_recommendation(f"当前手牌已经成型，等待游戏和牌提示{suffix}。")
            # Open standard shapes may have no yaku. A real win button takes priority
            # in the pipeline; otherwise retain a discard instead of waiting forever.

        own_visible = concealed_tuple + tuple(
            tile for meld in meld_tuple for tile in meld.tiles
        )
        visible_counts = _counts(own_visible + visible_tuple)
        unknown_counts = tuple(max(0, 4 - count) for count in visible_counts)
        unseen_total = sum(unknown_counts)
        if draws_remaining is not None and (isinstance(draws_remaining, bool)
                or not isinstance(draws_remaining, int) or draws_remaining < 0):
            raise ValueError("剩余摸牌次数必须是非负整数。")
        draws_remaining = min(self.config.draws_remaining if draws_remaining is None else draws_remaining, unseen_total)
        candidate_tiles = sorted(set(concealed_tuple))
        options = []

        for discard_tile in candidate_tiles:
            remaining = list(concealed_tuple)
            remaining.remove(discard_tile)
            state = _HandState(tuple(remaining), meld_tuple)
            estimates = _estimate_targets(state, unknown_counts, draws_remaining, self.config)
            options.append(
                DiscardOption(
                    discard_tile=discard_tile,
                    total_score=_route_score(estimates),
                    normal_shanten=_normal_shanten(state.shape_counts),
                    targets=tuple(estimates),
                )
            )

        multi_route = self.config.selection_mode == "multi_route"
        if multi_route:
            has_value = any(option.total_score > 0 for option in options)
            original_counts = _counts(concealed_tuple)
            options.sort(key=lambda option: (
                -option.total_score if has_value else -_structural_score(option.targets, self.config.structural_decay),
                -_full_route_score(option.targets),
                _shanten_sort_value(option.normal_shanten),
                original_counts[option.discard_tile] == 3,
                option.discard_tile,
            ))
            selected = options[0]
            target_id = _display_target(selected.targets, preferred_target, allow_target_switch)
            return YakumanRecommendation(
                discard_tile=selected.discard_tile, score=selected.total_score,
                reason=_multi_route_reason(selected, options, target_id, has_value, original_counts),
                options=tuple(options), selected=selected, target_id=target_id, selection_mode="multi_route",
            )
        target_id, target_reason = _select_target(options, preferred_target, self.config.target_switch_ratio,
                                                   self.config.target_distance_slack,
                                                   self.config.target_switch_distance_gain, allow_target_switch)
        original_counts = _counts(concealed_tuple)
        options.sort(
            key=lambda option: (
                _target_distance(option.targets, target_id),
                -_target_score(option.targets, target_id),
                _shanten_sort_value(option.normal_shanten),
                original_counts[option.discard_tile] == 3,
                -option.total_score,
                option.discard_tile,
            )
        )
        selected = options[0]
        return YakumanRecommendation(
            discard_tile=selected.discard_tile,
            score=_target_score(selected.targets, target_id),
            reason=_recommendation_reason(selected, target_id, target_reason, original_counts),
            options=tuple(options),
            selected=selected,
            target_id=target_id,
        )

    def evaluate_call(self, concealed, offered_tile, *, melds=(), visible=(), kind="pon",
                      draws_remaining=None, offered_visible=False, preferred_target=None):
        """Compare keeping the hand with an actual call followed by its best discard."""
        concealed, melds, visible = tuple(concealed), tuple(melds), tuple(visible)
        _validate_tiles(concealed)
        _validate_tiles((offered_tile,))
        _validate_melds(melds)
        if len(concealed) != 13-3*len(melds) or len(melds) >= 4:
            return False, "当前手牌不适合响应鸣牌。"
        groups = _call_groups(concealed, offered_tile, kind)
        if len(groups) != 1:
            return False, "鸣牌组合不唯一或缺少所需手牌，跳过。"
        remaining_visible = list(visible)
        if offered_visible:
            if offered_tile not in remaining_visible:
                return False, "当前来牌不在已确认牌河中。"
            remaining_visible.remove(offered_tile)
        known = concealed + tuple(tile for meld in melds for tile in meld.tiles) + tuple(remaining_visible) + (offered_tile,)
        _validate_tiles(known)
        unknown = tuple(4-count for count in _counts(known))
        budget = self.config.draws_remaining if draws_remaining is None else draws_remaining
        if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
            raise ValueError("剩余摸牌次数必须是非负整数。")
        budget = min(budget, sum(unknown))
        estimates = _estimate_targets(_HandState(concealed, melds), unknown, budget, self.config)
        if (self.config.selection_mode == "focused" and preferred_target in CLOSED_ONLY_TARGETS
                and _target_distance(estimates, preferred_target) < _IMPOSSIBLE_DISTANCE):
            return False, f"保持已确认的{YAKUMAN_NAMES[preferred_target]}闭门路线，不为单次吃碰换目标。"
        target, _ = _select_target((DiscardOption(-1, 0, None, estimates),), preferred_target,
                                   self.config.target_switch_ratio, self.config.target_distance_slack,
                                   self.config.target_switch_distance_gain)
        before = _route_score(estimates) if self.config.selection_mode == "multi_route" else _target_score(estimates, target)
        group = groups[0]
        remaining = list(concealed)
        companions = list(group)
        companions.remove(offered_tile)
        for tile in companions:
            remaining.remove(tile)
        after = self.recommend(remaining, melds=(*melds, MeldGroup(group, kind=kind)),
                               visible=remaining_visible, draws_remaining=budget, preferred_target=target)
        if after.selected is None or after.score <= before + max(1e-300, abs(before)*1e-9):
            return False, "鸣牌后的最佳切牌没有提高役满路线评分，跳过。"
        prefix = "多路线综合收益提高，" if self.config.selection_mode == "multi_route" else ""
        return True, f"{prefix}{'碰' if kind == 'pon' else '吃'}牌后主要机会为{YAKUMAN_NAMES.get(after.target_id, '当前目标')}。"

    def evaluate_kan(self, concealed, *, melds=(), offered_tile=None, visible=(),
                     draws_remaining=None, preferred_target=None, offered_visible=False):
        concealed, melds, visible = tuple(concealed), tuple(melds), tuple(visible)
        _validate_tiles(concealed)
        _validate_tiles(visible)
        _validate_melds(melds)
        if offered_tile is not None:
            _validate_tiles((offered_tile,))
        if len(melds) > 4:
            return False, "副露数量不合法。"
        candidates = _kan_options(concealed, melds, offered_tile)
        if len(candidates) != 1:
            return False, "杠牌对象不唯一或无法确认，跳过。"
        kind, tile, index = candidates[0]
        if (self.config.selection_mode == "focused" and kind != "ankan" and preferred_target in CLOSED_ONLY_TARGETS
                and not _target_profile(preferred_target, _HandState(concealed, melds)).impossible):
            return False, f"保持已确认的{YAKUMAN_NAMES[preferred_target]}闭门路线，跳过开门杠。"
        remaining, after_melds, visible_after = list(concealed), list(melds), list(visible)
        if kind == "kakan":
            remaining.remove(tile)
            after_melds[index] = MeldGroup((tile,)*4, opened=True, kind="kan")
        else:
            for _ in range(4 if kind == "ankan" else 3):
                remaining.remove(tile)
            after_melds.append(MeldGroup((tile,)*4, opened=kind != "ankan", kind="kan"))
            if kind == "daiminkan" and offered_visible:
                if tile not in visible_after:
                    return False, "来牌不在已确认牌河中。"
                visible_after.remove(tile)
        known = tuple(remaining) + tuple(t for meld in after_melds for t in meld.tiles) + tuple(visible_after)
        _validate_tiles(known)
        unknown = tuple(4-count for count in _counts(known))
        budget = self.config.draws_remaining if draws_remaining is None else draws_remaining
        if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
            raise ValueError("剩余摸牌次数必须是非负整数。")
        budget = min(budget, sum(unknown))
        if len(concealed) == 14-3*len(melds):
            before_rec = self.recommend(concealed, melds, visible, draws_remaining=budget, preferred_target=preferred_target)
            target, before = before_rec.target_id, before_rec.score
        else:
            estimates = _estimate_targets(_HandState(concealed, melds), unknown, budget, self.config)
            target, _ = _select_target((DiscardOption(-1, 0, None, estimates),), preferred_target,
                                       self.config.target_switch_ratio, self.config.target_distance_slack,
                                       self.config.target_switch_distance_gain)
            before = _route_score(estimates) if self.config.selection_mode == "multi_route" else _target_score(estimates, target)
        estimates_after = _estimate_targets(_HandState(tuple(remaining), tuple(after_melds)), unknown, budget, self.config)
        after_target, _ = _select_target((DiscardOption(-1, 0, None, estimates_after),), target,
                                        self.config.target_switch_ratio, self.config.target_distance_slack,
                                        self.config.target_switch_distance_gain)
        after = _route_score(estimates_after) if self.config.selection_mode == "multi_route" else _target_score(estimates_after, after_target)
        tolerance = max(1e-300, abs(before)*1e-9)
        if kind == "ankan" and after+tolerance >= before:
            return True, f"暗杠{tile_display(tile)}，保留闭门结构，补牌后继续{YAKUMAN_NAMES.get(after_target, '普通效率')}。"
        if after > before+tolerance:
            return True, f"{'加杠' if kind == 'kakan' else '明杠'}{tile_display(tile)}推进{YAKUMAN_NAMES.get(target, '当前路线')}。"
        return False, "杠牌会损害当前路线或收益不足，跳过。"



def _estimate_targets(state, unknown_counts, draws_remaining, config):
    estimates = []
    for target_id in config.enabled_targets():
        profile = _target_profile(target_id, state)
        pon_tiles, chi_tiles = _call_acceptance_tiles(
            target_id,
            state,
            profile.acceptance_tiles,
        )
        draw_copies = sum(
            unknown_counts[tile] for tile in profile.acceptance_tiles
        )
        call_copies = sum(
            unknown_counts[tile] for tile in (*pon_tiles, *chi_tiles)
        )
        probability = _completion_probability(
            replace(profile, call_tiles=(*pon_tiles, *chi_tiles)),
            unknown_counts,
            draws_remaining,
            call_copies,
            config.call_opportunity_weight,
        )
        preference = config.preference(target_id)
        core = _core_profile(target_id, state, profile)
        if core.suit is not None:
            profile = _best_chuuren_profile(state.counts, junsei=False, suit_choice=core.suit)
            probability = _completion_probability(profile, unknown_counts, draws_remaining, 0, config.call_opportunity_weight)
        core_pon, core_chi = _call_acceptance_tiles(target_id, state, core.acceptance_tiles)
        core_probability = _completion_probability(replace(core, call_tiles=(*core_pon, *core_chi)),
                                                   unknown_counts, draws_remaining, 0, config.call_opportunity_weight)
        support = 0.0
        if core.suit is not None:
            offset = core.suit*9
            support = .1*sum(state.counts[offset+rank] > 0 for rank in range(1, 8))/7
        route_value = (core_probability*(1+support) + (probability if core.completed else 0.0))*preference/100
        all_acceptance = tuple(
            sorted(set(profile.acceptance_tiles) | set(pon_tiles) | set(chi_tiles))
        )
        estimate = YakumanEstimate(
            target_id=target_id,
            name=YAKUMAN_NAMES[target_id],
            completion_probability=probability,
            preference_percent=preference,
            pursuit_probability=probability * preference / 100.0,
            draws_needed=profile.draws_needed,
            acceptance_tiles=all_acceptance,
            acceptance_copies=draw_copies + call_copies,
            draw_acceptance_tiles=profile.acceptance_tiles,
            pon_acceptance_tiles=pon_tiles,
            chi_acceptance_tiles=chi_tiles,
            draw_acceptance_copies=draw_copies,
            call_acceptance_copies=call_copies,
            core_draws_needed=0 if core.completed else core.draws_needed,
            core_probability=core_probability,
            route_value=route_value if config.selection_mode == "multi_route" else None,
            core_details=_core_details(target_id, state, core),
        )
        estimates.append(estimate)

    return tuple(estimates)


def _core_profile(target_id, state, full_profile):
    """Honor yakuman cores do not reward unrelated ordinary melds early."""
    if full_profile.impossible:
        return full_profile
    if target_id in {"chuuren_poutou", "junsei_chuuren_poutou"}:
        plans = []
        for suit in range(3):
            terminals = (suit*9, suit*9+8)
            missing = tuple((tile, 3-state.counts[tile]) for tile in terminals if state.counts[tile] < 3)
            plans.append(_TargetProfile(sum(amount for _, amount in missing), tuple(tile for tile, _ in missing),
                                        completed=not missing, required_tiles=missing, suit=suit))
        return min(plans, key=lambda plan: (plan.draws_needed, -sum(state.counts[plan.suit*9:plan.suit*9+9])))
    if target_id == "daisangen":
        demands = [(tuple(sorted(DRAGONS)), None)]
    elif target_id == "daisuushii":
        demands = [(tuple(sorted(WINDS)), None)]
    elif target_id == "shousuushii":
        demands = [(tuple(tile for tile in sorted(WINDS) if tile != pair), pair) for pair in sorted(WINDS)]
    else:
        return full_profile
    counts = state.counts
    fixed_winds = {meld.tiles[0] for meld in state.melds if len(set(meld.tiles)) == 1 and meld.tiles[0] in WINDS}
    plans = []
    for triplets, pair in demands:
        if pair is not None and not fixed_winds.issubset(triplets):
            continue
        demand = [0]*34
        for tile in triplets:
            demand[tile] = 4 if any(meld.kind == "kan" and meld.tiles[0] == tile for meld in state.melds) else 3
        if pair is not None:
            demand[pair] = 2
        missing = _required_tiles(counts, demand)
        plans.append(_TargetProfile(sum(amount for _, amount in missing), tuple(tile for tile, _ in missing),
                                    completed=not missing, required_tiles=missing))
    return min(plans, key=lambda item: item.draws_needed) if plans else _impossible_profile()


def _core_details(target_id, state, core):
    counts = state.counts
    if target_id.startswith("suuankou"):
        concealed = _counts(state.concealed)
        triples = sum(amount >= 3 for amount in concealed)+sum(not meld.opened and meld.kind == "kan" for meld in state.melds)
        return f"暗刻{triples}组、对子{sum(amount == 2 for amount in concealed)}组"
    if target_id == "daisangen":
        return "、".join(f"{tile_display(tile)}{min(3, counts[tile])}/3" for tile in sorted(DRAGONS))
    if target_id in {"shousuushii", "daisuushii"}:
        return "、".join(f"{tile_display(tile)}{counts[tile]}张" for tile in sorted(WINDS))
    if core.suit is not None:
        first, last = core.suit*9, core.suit*9+8
        return f"{tile_display(first)}{min(3, counts[first])}/3、{tile_display(last)}{min(3, counts[last])}/3；同色{sum(counts[first:last+1])}张"
    if target_id.startswith("kokushi"):
        return f"幺九字牌{sum(counts[tile] > 0 for tile in ORPHANS)}/13种，{'已有' if any(counts[tile] >= 2 for tile in ORPHANS) else '缺少'}对子"
    return ""


def detect_yakuman(
    concealed: Sequence[int],
    melds: Iterable[MeldGroup] = (),
    win_tile: int | None = None,
) -> tuple[str, ...]:
    """Return the supported yakuman present in a complete hand."""
    concealed_tuple = tuple(int(tile) for tile in concealed)
    meld_tuple = tuple(melds)
    _validate_tiles(concealed_tuple)
    _validate_melds(meld_tuple)
    if win_tile is not None:
        _validate_tiles((win_tile,))
        if _counts(concealed_tuple + tuple(tile for meld in meld_tuple for tile in meld.tiles))[
            win_tile
        ] == 0:
            raise ValueError("和牌张不在手牌中。")

    state = _HandState(concealed_tuple, meld_tuple)
    counts = state.shape_counts
    physical_counts = state.counts
    complete = _normal_shanten(counts) == Shanten.AGARI_STATE
    found: list[str] = []

    if not meld_tuple and Shanten.calculate_shanten_for_kokushi_hand(physical_counts) == Shanten.AGARI_STATE:
        found.append("kokushi_musou")
        if win_tile is not None:
            before_win = list(physical_counts)
            before_win[win_tile] -= 1
            if before_win[win_tile] < 0:
                raise ValueError("和牌张不在手牌中。")
            if sum(before_win[tile] > 0 for tile in ORPHANS) == 13 and not any(
                before_win[tile] >= 2 for tile in ORPHANS
            ):
                found.append("kokushi_musou_13_wait")

    if complete and not state.opened and sum(count >= 3 for count in physical_counts) >= 4:
        found.append("suuankou")
        pair = _pair_tile(physical_counts)
        if win_tile is not None and pair == win_tile:
            found.append("suuankou_tanki")

    if complete and all(counts[tile] >= 3 for tile in DRAGONS):
        found.append("daisangen")
    if complete and all(counts[tile] >= 3 for tile in WINDS):
        found.append("daisuushii")
    elif complete and sum(counts[tile] >= 3 for tile in WINDS) == 3 and any(
        counts[tile] >= 2 for tile in WINDS
    ):
        found.append("shousuushii")
    if complete and _only_uses(counts, HONORS):
        found.append("tsuuiisou")
    if complete and _only_uses(counts, TERMINALS):
        found.append("chinroutou")
    if complete and _only_uses(counts, GREEN_TILES):
        found.append("ryuuiisou")

    found.extend(_chuuren_results(counts, meld_tuple, win_tile))
    if _is_suukantsu(_counts(concealed_tuple), meld_tuple):
        found.append("suukantsu")

    return tuple(dict.fromkeys(found))


def _target_profile(target_id: str, state: _HandState) -> _TargetProfile:
    handlers = {
        "kokushi_musou": _kokushi_profile,
        "kokushi_musou_13_wait": _kokushi_13_profile,
        "suuankou": _suuankou_profile,
        "suuankou_tanki": _suuankou_tanki_profile,
        "daisangen": _daisangen_profile,
        "shousuushii": _shousuushii_profile,
        "daisuushii": _daisuushii_profile,
        "tsuuiisou": lambda value: _restricted_yakuman_profile(value, HONORS),
        "chinroutou": lambda value: _restricted_yakuman_profile(value, TERMINALS),
        "ryuuiisou": lambda value: _restricted_yakuman_profile(value, GREEN_TILES),
        "chuuren_poutou": _chuuren_profile,
        "junsei_chuuren_poutou": _junsei_chuuren_profile,
        "suukantsu": _suukantsu_profile,
    }
    return handlers[target_id](state)


def _kokushi_profile(state: _HandState) -> _TargetProfile:
    if state.melds:
        return _impossible_profile()
    counts = state.counts
    present = sum(counts[tile] > 0 for tile in ORPHANS)
    pair = any(counts[tile] >= 2 for tile in ORPHANS)
    missing = 13 - present
    distance = missing + (0 if pair else 1)
    acceptance = [tile for tile in ORPHANS if counts[tile] == 0]
    if missing == 0 and not pair:
        acceptance = list(ORPHANS)
    return _TargetProfile(
        draws_needed=max(1, distance),
        acceptance_tiles=tuple(sorted(set(acceptance))),
        required_tiles=tuple((tile, 1) for tile in sorted(ORPHANS) if counts[tile] == 0),
        pair_pool=() if pair else tuple(sorted(ORPHANS)),
    )


def _kokushi_13_profile(state: _HandState) -> _TargetProfile:
    if state.melds:
        return _impossible_profile()
    counts = state.counts
    present = sum(counts[tile] > 0 for tile in ORPHANS)
    if present == 13:
        return _TargetProfile(1, tuple(sorted(ORPHANS)), pair_pool=tuple(sorted(ORPHANS)))
    missing = 13 - present
    return _TargetProfile(
        draws_needed=missing + 1,
        acceptance_tiles=tuple(tile for tile in ORPHANS if counts[tile] == 0),
        required_tiles=tuple((tile, 1) for tile in sorted(ORPHANS) if counts[tile] == 0),
        pair_pool=tuple(sorted(ORPHANS)),
    )


def _suuankou_profile(state: _HandState) -> _TargetProfile:
    if any(meld.opened for meld in state.melds):
        return _impossible_profile()
    plan = _best_triplet_plan(state.counts, tuple(range(34)), 4, state.melds)
    if plan.draws_needed >= _IMPOSSIBLE_DISTANCE:
        return _impossible_profile()
    return _TargetProfile(plan.draws_needed, _missing_types(state.counts, plan.demand),
                          required_tiles=_required_tiles(state.counts, plan.demand))


def _suuankou_tanki_profile(state: _HandState) -> _TargetProfile:
    if any(meld.opened for meld in state.melds):
        return _impossible_profile()
    plan = _best_triplet_plan(state.counts, tuple(range(34)), 4, state.melds)
    if plan.draws_needed >= _IMPOSSIBLE_DISTANCE:
        return _impossible_profile()
    missing = _missing_types(state.counts, plan.demand)
    pair_tile = _pair_tile(plan.demand)
    if pair_tile is not None:
        missing = tuple(sorted(set(missing) | {pair_tile}))
    return _TargetProfile(plan.draws_needed, missing, required_tiles=_required_tiles(state.counts, plan.demand))


def _daisangen_profile(state: _HandState) -> _TargetProfile:
    return _specific_triplet_profile(state, tuple(sorted(DRAGONS)))


def _shousuushii_profile(state: _HandState) -> _TargetProfile:
    plans = [
        _specific_triplet_plan(state, required, pair_choices=tuple(sorted(WINDS)))
        for required in combinations(sorted(WINDS), 3)
    ]
    return _best_specific_profile(state, plans)


def _daisuushii_profile(state: _HandState) -> _TargetProfile:
    return _specific_triplet_profile(state, tuple(sorted(WINDS)))


def _specific_triplet_profile(
    state: _HandState,
    required: tuple[int, ...],
) -> _TargetProfile:
    plan = _specific_triplet_plan(state, required)
    return _profile_from_specific_plan(state, plan)


def _best_specific_profile(
    state: _HandState,
    plans: Iterable[tuple[int, _StructurePlan] | None],
) -> _TargetProfile:
    valid = [plan for plan in plans if plan is not None]
    if not valid:
        return _impossible_profile()
    distance, plan = min(valid, key=lambda item: (item[0], item[1].draws_needed))
    profile = _profile_from_specific_plan(state, (distance, plan))
    return replace(profile, draws_needed=distance)


def _profile_from_specific_plan(
    state: _HandState,
    plan_data: tuple[int, _StructurePlan] | None,
) -> _TargetProfile:
    if plan_data is None:
        return _impossible_profile()
    distance, plan = plan_data
    target_accepts = set(_missing_types(state.counts, plan.demand))
    if not target_accepts:
        target_accepts.update(_shape_acceptance(state.shape_counts))
    return _TargetProfile(max(1, distance), tuple(sorted(target_accepts)),
                          required_tiles=_required_tiles(state.counts, plan.demand))


def _specific_triplet_plan(
    state: _HandState,
    required: tuple[int, ...],
    pair_choices: tuple[int, ...] | None = None,
) -> tuple[int, _StructurePlan] | None:
    counts = state.counts
    fixed_other = [meld for meld in state.melds if not (len(set(meld.tiles)) == 1 and meld.tiles[0] in required)]
    free_groups = 4-len(required)-len(fixed_other)
    if free_groups not in (0, 1):
        return None
    blocks = _allowed_blocks(frozenset(range(34))) if free_groups else ((),)
    pair_candidates = pair_choices or tuple(range(34))
    pair_candidates = tuple(tile for tile in pair_candidates if tile not in required)
    if not pair_candidates:
        return None

    best: tuple[int, _StructurePlan] | None = None
    for pair_tile in pair_candidates:
        demand = [0] * 34
        for tile in required:
            demand[tile] = 3
        for meld in state.melds:
            if meld in fixed_other:
                for tile in meld.tiles:
                    demand[tile] += 1
            elif meld.kind == "kan":
                demand[meld.tiles[0]] = 4
        demand[pair_tile] += 2
        best_block = None
        for block in blocks:
            additions = Counter(block)
            if any(demand[tile]+amount > 4 for tile, amount in additions.items()):
                continue
            extra = sum(max(0, demand[tile]+amount-counts[tile])-max(0, demand[tile]-counts[tile])
                        for tile, amount in additions.items())
            if best_block is None or extra < best_block[0]:
                best_block = (extra, block)
        if best_block is None:
            continue
        for tile in best_block[1]:
            demand[tile] += 1
        if any(amount > 4 for amount in demand):
            continue
        target_missing = _missing_copy_count(counts, demand)
        distance = max(1, target_missing)
        candidate = (distance, _StructurePlan(target_missing, tuple(demand)))
        if best is None or (candidate[0], candidate[1].draws_needed) < (
            best[0],
            best[1].draws_needed,
        ):
            best = candidate
    return best


def _restricted_yakuman_profile(
    state: _HandState,
    allowed_tiles: frozenset[int],
) -> _TargetProfile:
    if any(any(tile not in allowed_tiles for tile in meld.tiles) for meld in state.melds):
        return _impossible_profile()
    plan = _best_restricted_structure(state.counts, allowed_tiles, state.melds)
    if plan.draws_needed >= _IMPOSSIBLE_DISTANCE:
        return _impossible_profile()
    return _TargetProfile(
        draws_needed=max(1, plan.draws_needed),
        acceptance_tiles=_missing_types(state.counts, plan.demand),
        required_tiles=_required_tiles(state.counts, plan.demand),
    )


def _chuuren_profile(state: _HandState) -> _TargetProfile:
    if state.melds:
        return _impossible_profile()
    return _best_chuuren_profile(state.counts, junsei=False)


def _junsei_chuuren_profile(state: _HandState) -> _TargetProfile:
    if state.melds:
        return _impossible_profile()
    return _best_chuuren_profile(state.counts, junsei=True)


def _best_chuuren_profile(counts: tuple[int, ...], junsei: bool, suit_choice=None) -> _TargetProfile:
    best: _TargetProfile | None = None
    for suit in (range(3) if suit_choice is None else (suit_choice,)):
        offset = suit * 9
        suit_counts = counts[offset:offset + 9]
        bad_count = sum(counts[:offset]) + sum(counts[offset + 9:])
        if junsei:
            base_missing = sum(max(0, need - have) for need, have in zip(CHUUREN_BASE, suit_counts))
            distance = max(1, base_missing + bad_count + 1)
            if base_missing == 0 and bad_count > 0:
                acceptance = tuple(range(offset, offset + 9))
            else:
                acceptance = tuple(
                    offset + index
                    for index, (need, have) in enumerate(zip(CHUUREN_BASE, suit_counts))
                    if have < need
                )
            candidate = _TargetProfile(distance, acceptance)
        else:
            candidates = []
            for extra in range(9):
                demand = list(CHUUREN_BASE)
                demand[extra] += 1
                hand = list(counts)
                missing = sum(max(0, need - hand[offset + index]) for index, need in enumerate(demand))
                acceptance = tuple(
                    offset + index
                    for index, need in enumerate(demand)
                    if hand[offset + index] < need
                )
                candidates.append(_TargetProfile(max(1, missing), acceptance, required_tiles=tuple(
                    (offset+index, need-hand[offset+index]) for index, need in enumerate(demand)
                    if need > hand[offset+index]
                )))
            candidate = min(
                candidates,
                key=lambda item: (item.draws_needed, len(item.acceptance_tiles)),
            )
        if best is None or (candidate.draws_needed, len(candidate.acceptance_tiles)) < (
            best.draws_needed,
            len(best.acceptance_tiles),
        ):
            best = candidate
    return best or _impossible_profile()


def _suukantsu_profile(state: _HandState) -> _TargetProfile:
    if any(meld.kind == "chi" for meld in state.melds):
        return _impossible_profile()
    counts = state.counts
    best: _StructurePlan | None = None
    for pair_tile in range(34):
        demand = [0] * 34
        demand[pair_tile] = 2
        available = [tile for tile in range(34) if tile != pair_tile]
        kan_tiles = sorted(
            available,
            key=lambda tile: (max(0, 4 - counts[tile]), -counts[tile], tile),
        )[:4]
        for tile in kan_tiles:
            demand[tile] = 4
        missing = _missing_copy_count(counts, demand)
        candidate = _StructurePlan(missing, tuple(demand))
        if best is None or candidate.draws_needed < best.draws_needed:
            best = candidate
    if best is None:
        return _impossible_profile()
    accepts = _missing_types(counts, best.demand)
    return _TargetProfile(max(1, best.draws_needed), accepts, required_tiles=_required_tiles(counts, best.demand))


def _best_triplet_plan(
    counts: tuple[int, ...],
    allowed_tiles: tuple[int, ...],
    triplet_count: int,
    fixed_melds=(),
) -> _StructurePlan:
    best: _StructurePlan | None = None
    fixed = {meld.tiles[0]: len(meld.tiles) for meld in fixed_melds}
    for pair_tile in (tile for tile in allowed_tiles if tile not in fixed):
        demand = [0] * 34
        for tile, amount in fixed.items():
            demand[tile] = amount
        demand[pair_tile] = 2
        other_tiles = [tile for tile in allowed_tiles if tile != pair_tile and tile not in fixed]
        triplets = sorted(
            other_tiles,
            key=lambda tile: (max(0, 3 - counts[tile]), -counts[tile], tile),
        )[:triplet_count-len(fixed)]
        for tile in triplets:
            demand[tile] = 3
        missing = _missing_copy_count(counts, demand)
        candidate = _StructurePlan(missing, tuple(demand))
        if best is None or candidate.draws_needed < best.draws_needed:
            best = candidate
    return best or _StructurePlan(_IMPOSSIBLE_DISTANCE, (0,) * 34)


def _best_restricted_structure(
    counts: tuple[int, ...],
    allowed_tiles: frozenset[int],
    fixed_melds=(),
) -> _StructurePlan:
    blocks = _allowed_blocks(allowed_tiles)
    pair_tiles = tuple(sorted(allowed_tiles))
    best: _StructurePlan | None = None
    fixed = Counter(tile for meld in fixed_melds for tile in meld.tiles)
    for selected_blocks in combinations_with_replacement(blocks, 4-len(fixed_melds)):
        block_demand = fixed+Counter(tile for block in selected_blocks for tile in block)
        for pair_tile in pair_tiles:
            demand = Counter(block_demand)
            demand[pair_tile] += 2
            if any(amount > 4 for amount in demand.values()):
                continue
            demand_tuple = tuple(demand[tile] for tile in range(34))
            candidate = _StructurePlan(
                _missing_copy_count(counts, demand_tuple),
                demand_tuple,
            )
            if best is None or candidate.draws_needed < best.draws_needed:
                best = candidate

    if not fixed_melds and len(allowed_tiles) >= 7:
        for pair_tiles in combinations(sorted(allowed_tiles), 7):
            demand = [0] * 34
            for tile in pair_tiles:
                demand[tile] = 2
            candidate = _StructurePlan(
                _missing_copy_count(counts, demand),
                tuple(demand),
            )
            if best is None or candidate.draws_needed < best.draws_needed:
                best = candidate
    return best or _StructurePlan(_IMPOSSIBLE_DISTANCE, (0,) * 34)


def _allowed_blocks(allowed_tiles: frozenset[int]) -> tuple[tuple[int, ...], ...]:
    blocks = [(tile, tile, tile) for tile in sorted(allowed_tiles)]
    for suit in range(3):
        offset = suit * 9
        for number in range(7):
            block = (offset + number, offset + number + 1, offset + number + 2)
            if all(tile in allowed_tiles for tile in block):
                blocks.append(block)
    return tuple(blocks)


def _completion_probability(
    profile: _TargetProfile,
    unknown_counts: tuple[int, ...],
    draws_remaining: int,
    call_acceptance_copies: int,
    call_opportunity_weight: float,
) -> float:
    draws_remaining = min(draws_remaining, sum(unknown_counts))
    if profile.completed:
        return 1.0
    if profile.impossible or draws_remaining <= 0 or profile.draws_needed <= 0:
        return 0.0
    if profile.draws_needed > draws_remaining and not profile.call_tiles:
        return 0.0
    if profile.required_tiles or profile.pair_pool:
        probability = _collection_probability(profile.required_tiles, unknown_counts, draws_remaining,
                                              profile.call_tiles, call_opportunity_weight)
        if profile.pair_pool:
            # Remove draws that collect each missing type exactly once but never form a pair.
            remaining = draws_remaining - len(profile.required_tiles)
            non_orphans = sum(unknown_counts) - sum(unknown_counts[tile] for tile in profile.pair_pool)
            if 0 <= remaining <= non_orphans:
                no_pair = math.prod(unknown_counts[tile] for tile, _ in profile.required_tiles)
                no_pair *= math.comb(non_orphans, remaining)
                probability -= no_pair / math.comb(sum(unknown_counts), draws_remaining)
        return min(1.0, max(0.0, probability))
    draw_acceptance = sum(unknown_counts[tile] for tile in profile.acceptance_tiles)
    acceptance = draw_acceptance + call_acceptance_copies * call_opportunity_weight
    unseen_total = sum(unknown_counts)
    if acceptance <= 0 or unseen_total <= 0:
        return 0.0
    success = acceptance / unseen_total
    failures = sum(
        math.comb(draws_remaining, success_count)
        * success ** success_count
        * (1.0 - success) ** (draws_remaining - success_count)
        for success_count in range(profile.draws_needed)
    )
    return min(1.0, max(0.0, 1.0 - failures))


@lru_cache(maxsize=8192)
def _collection_probability(required, unknown_counts, draws, call_tiles=(), call_weight=0.0):
    """Multivariate hypergeometric quotas; optional calls remain a weighted approximation."""
    total = sum(unknown_counts)
    draws = min(draws, total)
    if draws < 0 or total == 0:
        return 0.0
    coefficients = [1.0] + [0.0] * draws
    constrained = 0
    for tile, needed in required:
        available = unknown_counts[tile]
        if available < needed:
            return 0.0
        constrained += available
        factors = []
        for taken in range(min(available, draws) + 1):
            weight = 1.0 if taken >= needed else 0.0
            if needed == 1 and taken == 0 and tile in call_tiles and call_weight > 0:
                opportunity = min(1.0, available / max(1, total-draws))
                weight = 1.0 - (1.0-opportunity) ** (3 * draws * call_weight)
            factors.append(math.comb(available, taken) * weight)
        updated = [0.0] * (draws + 1)
        for count, coefficient in enumerate(coefficients):
            if not coefficient:
                continue
            for taken, factor in enumerate(factors[:draws-count+1]):
                updated[count+taken] += coefficient * factor
        coefficients = updated
    other = total-constrained
    numerator = sum(coefficient * math.comb(other, draws-count)
                    for count, coefficient in enumerate(coefficients) if 0 <= draws-count <= other)
    return min(1.0, max(0.0, numerator / math.comb(total, draws)))


def _required_tiles(counts, demand):
    return tuple((tile, need-counts[tile]) for tile, need in enumerate(demand) if need > counts[tile])


TARGET_FAMILIES = {"kokushi_musou_13_wait": "kokushi_musou", "suuankou_tanki": "suuankou",
                   "junsei_chuuren_poutou": "chuuren_poutou"}


def _target_score(estimates, target_id):
    family = TARGET_FAMILIES.get(target_id, target_id)
    return max((estimate.pursuit_probability for estimate in estimates
                if TARGET_FAMILIES.get(estimate.target_id, estimate.target_id) == family), default=0.0)


def _target_distance(estimates, target_id):
    family = TARGET_FAMILIES.get(target_id, target_id)
    return min((estimate.draws_needed for estimate in estimates
                if TARGET_FAMILIES.get(estimate.target_id, estimate.target_id) == family), default=_IMPOSSIBLE_DISTANCE)


def _select_target(options, preferred, switch_ratio, distance_slack=1, distance_gain=0, allow_switch=True):
    viable = [estimate for option in options for estimate in option.targets if estimate.draws_needed < _IMPOSSIBLE_DISTANCE]
    estimates = [estimate for estimate in viable if estimate.pursuit_probability > 0] or viable
    if not estimates:
        return None, "各役满路线暂不可推进，按普通向听选牌"
    closest = min(estimate.draws_needed for estimate in estimates)
    near = [estimate for estimate in estimates if estimate.draws_needed <= closest+distance_slack]
    best = max(near, key=lambda estimate: estimate.pursuit_probability)
    previous_score = max((_target_score(option.targets, preferred) for option in options), default=0.0) if preferred else 0.0
    previous_distance = min((_target_distance(option.targets, preferred) for option in options), default=_IMPOSSIBLE_DISTANCE)
    if preferred and previous_distance < _IMPOSSIBLE_DISTANCE:
        if not allow_switch:
            return preferred, "保持本局当前路线"
        if TARGET_FAMILIES.get(best.target_id, best.target_id) == TARGET_FAMILIES.get(preferred, preferred):
            return preferred, "继续当前路线"
        if distance_gain and best.draws_needed > previous_distance-distance_gain:
            return preferred, "新路线没有明显更近，继续当前路线"
        if previous_score == best.pursuit_probability == 0:
            return preferred, "当前预算内估算为零，保留目标按距离推进"
        if best.pursuit_probability < previous_score*switch_ratio:
            return preferred, "其他路线优势不足，继续当前路线"
        return best.target_id, f"由{YAKUMAN_NAMES.get(preferred, preferred)}切换：新路线优势达到换目标门槛"
    return best.target_id, "原路线已无可估算进张，重新选择目标" if preferred else "优先接近的役满，再比较路线估算"


def _route_score(estimates):
    values = {}
    for estimate in estimates:
        family = TARGET_FAMILIES.get(estimate.target_id, estimate.target_id)
        value = getattr(estimate, "route_value", None)
        values[family] = max(values.get(family, 0.0), estimate.pursuit_probability if value is None else value)
    return sum(values.values())


def _full_route_score(estimates):
    values = {}
    for estimate in estimates:
        family = TARGET_FAMILIES.get(estimate.target_id, estimate.target_id)
        values[family] = max(values.get(family, 0.0), estimate.pursuit_probability)
    return sum(values.values())


def _structural_score(estimates, decay=.55):
    values = {}
    for estimate in estimates:
        distance = estimate.core_draws_needed if estimate.core_draws_needed is not None else estimate.draws_needed
        if distance >= _IMPOSSIBLE_DISTANCE:
            continue
        family = TARGET_FAMILIES.get(estimate.target_id, estimate.target_id)
        values[family] = max(values.get(family, 0.0), estimate.preference_percent/100*decay**distance)
    return sum(values.values())


def _display_target(estimates, preferred=None, allow_switch=True):
    viable = [item for item in estimates if item.draws_needed < _IMPOSSIBLE_DISTANCE]
    if not viable:
        return None
    value = lambda item: item.route_value if item.route_value is not None else item.pursuit_probability
    best = max(viable, key=lambda item: (value(item), -(item.core_draws_needed if item.core_draws_needed is not None else item.draws_needed)))
    previous = next((item for item in viable if item.target_id == preferred), None)
    if previous is not None and (not allow_switch or value(previous) >= value(best)/1.5):
        return previous.target_id
    return best.target_id


def _multi_route_reason(selected, options, target_id, has_value, original_counts=()):
    families = {}
    for item in selected.targets:
        family = TARGET_FAMILIES.get(item.target_id, item.target_id)
        value = item.route_value if item.route_value is not None else item.pursuit_probability
        if item.draws_needed < _IMPOSSIBLE_DISTANCE and (family not in families or value > families[family][0]):
            families[family] = (value, item)
    ordered = sorted(families.values(), key=lambda pair: (-pair[0], pair[1].core_draws_needed or pair[1].draws_needed))
    names = "、".join(item.name for _, item in ordered[:3])
    if not names:
        return f"普通效率：切 {tile_display(selected.discard_tile)}，未启用可行役满路线。"
    basis = "综合多条路线的核心收益" if has_value else "预算内估算为零，按目标距离综合多路线结构潜力"
    if original_counts and any(amount == 3 for amount in original_counts) and original_counts[selected.discard_tile] != 3:
        basis += "，保留已成暗刻"
    core = next((item for item in selected.targets if item.target_id == target_id), None)
    detail = ""
    if core is not None and target_id in {"daisangen", "shousuushii", "daisuushii"}:
        detail = f" {core.name}核心条件还缺 {core.core_draws_needed} 张，未齐时不因普通顺子加分。"
    return f"多路线取舍：切 {tile_display(selected.discard_tile)}；兼顾{names}，{basis}选择。{detail}"


def _call_acceptance_tiles(
    target_id: str,
    state: _HandState,
    acceptance_tiles: tuple[int, ...],
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    if target_id in CLOSED_ONLY_TARGETS:
        return (), ()
    counts = _counts(state.concealed)
    pon_tiles = []
    chi_tiles = []
    chi_tiles_allowed = None if target_id != "ryuuiisou" else GREEN_TILES
    for tile in acceptance_tiles:
        if counts[tile] >= 2:
            pon_tiles.append(tile)
            continue
        if target_id not in NO_CHI_TARGETS and _can_chi(
            tile,
            counts,
            allowed_tiles=chi_tiles_allowed,
        ):
            chi_tiles.append(tile)
    return tuple(pon_tiles), tuple(chi_tiles)


def _call_groups(concealed, offered_tile, kind):
    counts = _counts(concealed)
    if kind == "pon":
        return ((offered_tile,)*3,) if counts[offered_tile] >= 2 else ()
    if kind != "chi" or offered_tile >= 27:
        return ()
    rank, offset = offered_tile % 9, offered_tile // 9 * 9
    groups = []
    for start in range(max(0, rank-2), min(rank, 6)+1):
        group = tuple(offset+start+index for index in range(3))
        if all(counts[tile] > 0 for tile in group if tile != offered_tile):
            groups.append(group)
    return tuple(groups)


def _kan_options(concealed, melds, offered_tile=None):
    counts = _counts(concealed)
    own_turn = len(concealed) == 14-3*len(melds)
    if own_turn:
        options = [("ankan", tile, None) for tile, count in enumerate(counts) if count == 4 and len(melds) < 4]
        options.extend(("kakan", meld.tiles[0], index) for index, meld in enumerate(melds)
                       if meld.kind in {"pon", "set"} and len(set(meld.tiles)) == 1
                       and len(meld.tiles) == 3 and counts[meld.tiles[0]] > 0)
        return tuple(options)
    if (len(melds) < 4 and len(concealed) == 13-3*len(melds) and offered_tile is not None and counts[offered_tile] == 3):
        return (("daiminkan", offered_tile, None),)
    return ()


def _can_chi(
    tile: int,
    counts: tuple[int, ...],
    allowed_tiles: frozenset[int] | None = None,
) -> bool:
    if tile >= 27:
        return False
    suit_offset = tile // 9 * 9
    rank = tile % 9
    for start in range(max(0, rank - 2), min(rank, 6) + 1):
        sequence = (suit_offset + start, suit_offset + start + 1, suit_offset + start + 2)
        if allowed_tiles is not None and any(
            sequence_tile not in allowed_tiles for sequence_tile in sequence
        ):
            continue
        if tile in sequence and all(
            counts[companion] >= 1
            for companion in sequence
            if companion != tile
        ):
            return True
    return False


@lru_cache(maxsize=4096)
def _shape_acceptance(counts_tuple: tuple[int, ...]) -> tuple[int, ...]:
    counts = list(counts_tuple)
    if sum(counts) % 3 != 1:
        return tuple(range(34))
    try:
        base_shanten = Shanten.calculate_shanten(counts)
    except ValueError:
        return ()
    if base_shanten == Shanten.AGARI_STATE:
        return tuple(range(34))

    accepted = []
    for draw_tile in range(34):
        drawn = list(counts)
        drawn[draw_tile] += 1
        try:
            if Shanten.calculate_shanten(drawn) == Shanten.AGARI_STATE:
                accepted.append(draw_tile)
                continue
        except ValueError:
            continue
        for discard_tile in range(34):
            if drawn[discard_tile] == 0:
                continue
            drawn[discard_tile] -= 1
            try:
                improved = Shanten.calculate_shanten(drawn)
            except ValueError:
                improved = base_shanten
            drawn[discard_tile] += 1
            if improved < base_shanten:
                accepted.append(draw_tile)
                break
    return tuple(accepted)


def _shape_draws(counts: tuple[int, ...]) -> int:
    if sum(counts) == 0:
        return 8
    try:
        shanten = _normal_shanten(counts)
    except ValueError:
        return _IMPOSSIBLE_DISTANCE
    if shanten is None:
        return _IMPOSSIBLE_DISTANCE
    if shanten == Shanten.AGARI_STATE:
        return 0
    return shanten + 1


def _normal_shanten(counts: tuple[int, ...]) -> int | None:
    try:
        return Shanten.calculate_shanten(counts)
    except ValueError:
        return None


def _missing_copy_count(counts: tuple[int, ...], demand: Iterable[int]) -> int:
    return sum(max(0, need - have) for need, have in zip(demand, counts))


def _missing_types(counts: tuple[int, ...], demand: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(
        tile
        for tile, (need, have) in enumerate(zip(demand, counts))
        if need > have
    )


def _pair_tile(counts: Sequence[int]) -> int | None:
    pairs = [tile for tile, count in enumerate(counts) if count >= 2]
    if not pairs:
        return None
    return min(pairs, key=lambda tile: (counts[tile], tile))


def _only_uses(counts: Sequence[int], allowed: frozenset[int]) -> bool:
    return all(count == 0 for tile, count in enumerate(counts) if tile not in allowed)


def _chuuren_results(
    counts: tuple[int, ...],
    melds: tuple[MeldGroup, ...],
    win_tile: int | None,
) -> tuple[str, ...]:
    if melds:
        return ()
    for suit in range(3):
        offset = suit * 9
        if sum(counts[offset:offset + 9]) != 14:
            continue
        if any(counts[tile] for tile in range(34) if not offset <= tile < offset + 9):
            continue
        remainder = [counts[offset + index] - CHUUREN_BASE[index] for index in range(9)]
        if min(remainder) < 0 or sum(remainder) != 1:
            continue
        if win_tile is not None and offset <= win_tile < offset + 9:
            before_win = list(counts)
            before_win[win_tile] -= 1
            before_counts = tuple(before_win[offset:offset + 9])
            if before_counts == CHUUREN_BASE:
                return ("chuuren_poutou", "junsei_chuuren_poutou")
        return ("chuuren_poutou",)
    return ()


def _is_suukantsu(
    concealed_counts: Sequence[int],
    melds: tuple[MeldGroup, ...],
) -> bool:
    kan_count = sum(meld.kind == "kan" for meld in melds)
    kan_count += sum(count >= 4 for count in concealed_counts)
    return kan_count >= 4


def _impossible_profile() -> _TargetProfile:
    return _TargetProfile(_IMPOSSIBLE_DISTANCE, (), impossible=True)


def _validate_tiles(tiles: tuple[int, ...]) -> None:
    if any(not 0 <= tile <= 33 for tile in tiles):
        raise ValueError("牌索引必须位于 0 到 33。")
    if any(count > 4 for count in _counts(tiles)):
        raise ValueError("同一种牌不能超过四张。")


def _validate_melds(melds: tuple[MeldGroup, ...]) -> None:
    for meld in melds:
        _validate_tiles(meld.tiles)
        ordered = sorted(meld.tiles)
        chi = (
            len(ordered) == 3 and ordered[0] < 27
            and ordered[0] // 9 == ordered[-1] // 9
            and ordered[1] == ordered[0] + 1 and ordered[2] == ordered[1] + 1
        )
        pon = len(ordered) == 3 and len(set(ordered)) == 1
        kan = len(ordered) == 4 and len(set(ordered)) == 1
        if not {"chi": chi, "pon": pon, "kan": kan, "set": chi or pon or kan}[meld.kind]:
            raise ValueError("副露必须是同花色顺子、三张相同牌或四张相同牌。")


def _counts(tiles: Iterable[int]) -> tuple[int, ...]:
    counts = [0] * 34
    for tile in tiles:
        counts[tile] += 1
    return tuple(counts)


def _shanten_sort_value(shanten: int | None) -> int:
    return 99 if shanten is None else shanten


def _recommendation_reason(option: DiscardOption, target_id=None, target_reason="", original_counts=()) -> str:
    best = max(
        [target for target in option.targets if target_id is None
         or TARGET_FAMILIES.get(target.target_id, target.target_id) == TARGET_FAMILIES.get(target_id, target_id)],
        key=lambda item: (item.pursuit_probability, item.completion_probability),
        default=None,
    )
    if best is None or target_id is None:
        return f"普通效率：切 {tile_display(option.discard_tile)}，暂无可推进的役满路线。"
    structure = "保留已成暗刻" if original_counts and any(count == 3 for count in original_counts) and original_counts[option.discard_tile] != 3 else "按主目标选择进张"
    probability = (f"{best.completion_probability:.2%}" if best.completion_probability >= .0001
                   else "低于 0.01%" if best.completion_probability > 0 else "当前预算内为 0，按目标距离推进")
    return (
        f"追 {YAKUMAN_NAMES.get(target_id, best.name)}：切 {tile_display(option.discard_tile)}；"
        f"{structure}，最少还需补 {best.draws_needed} 张（估算），路线估算 {probability}。{target_reason}。"
    )


def _no_recommendation(reason: str) -> YakumanRecommendation:
    return YakumanRecommendation(
        discard_tile=None,
        score=0.0,
        reason=reason,
        options=(),
    )


def _region_tile_ids(region: dict) -> list[int]:
    tiles = []
    for tile in region.get("tiles", ()):
        label = tile.get("label") if isinstance(tile, dict) else None
        if label is None:
            raise ValueError("手牌区存在未识别牌，暂时无法进行役满分析。")
        tiles.append(_label_to_tile(label))
    return tiles


def _label_to_tile(label: str) -> int:
    honors = {"east": 27, "south": 28, "west": 29, "north": 30, "white": 31, "green": 32, "red": 33}
    if isinstance(label, str) and label.lower() in honors:
        return honors[label.lower()]
    if not isinstance(label, str) or len(label) < 2:
        raise ValueError(f"无法解析牌面标签：{label!r}")
    suit = label[-1].lower()
    try:
        number = int(label[:-1])
    except ValueError as error:
        raise ValueError(f"无法解析牌面标签：{label!r}") from error
    if suit == "z":
        if not 1 <= number <= 7:
            raise ValueError(f"字牌标签超出范围：{label!r}")
        return 26 + number
    if suit not in {"m", "p", "s"}:
        raise ValueError(f"未知牌面花色：{label!r}")
    number = 5 if number == 0 else number
    if not 1 <= number <= 9:
        raise ValueError(f"数牌标签超出范围：{label!r}")
    return {"m": 0, "p": 9, "s": 18}[suit] + number - 1


def _visible_tiles_outside_hand(regions: dict) -> tuple[int, ...]:
    visible = []
    for name, region in regions.items():
        if name in {"hand", "draw", "meld_self"} or not isinstance(region, dict):
            continue
        for tile in region.get("tiles", ()):
            label = tile.get("label") if isinstance(tile, dict) else None
            if label is not None:
                visible.append(_label_to_tile(label))
    return tuple(visible)


def _self_melds(region: object, *, vertical: bool = False) -> tuple[MeldGroup, ...]:
    if not isinstance(region, dict):
        return ()
    entries = list(region.get("tiles", ()))
    if any(not isinstance(tile, dict) or (tile.get("label") is None and tile.get("is_back") is not True) for tile in entries):
        raise ValueError("副露中存在未识别牌。")
    if not entries:
        return ()
    for tile in entries:
        box = tile.get("bbox")
        if box is not None and (
            not isinstance(box, (list, tuple)) or len(box) != 4
            or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in box)
            or box[2] <= 0 or box[3] <= 0
        ):
            raise ValueError("副露牌框坐标无效。")
    entries.sort(
        key=lambda tile: (
            (tile.get("bbox") or [0, 0])[int(vertical)],
            (tile.get("bbox") or [0, 0])[int(not vertical)],
        )
    )
    tiles = [None if tile.get("is_back") is True else _label_to_tile(tile["label"]) for tile in entries]
    if len(tiles) > 16:
        raise ValueError("副露牌数超过四组杠。")
    solutions = []

    def visit(index, groups):
        if len(solutions) > 1:
            return
        if index == len(tiles):
            solutions.append(tuple(groups))
            return
        if len(groups) == 4:
            return
        for count in (3, 4):
            chunk = tuple(tiles[index:index + count])
            if len(chunk) != count:
                continue
            if None in chunk:
                visible = [tile for tile in chunk if tile is not None]
                if count != 4 or len(visible) != 2 or len(set(visible)) != 1:
                    continue
                visit(index+4, (*groups, MeldGroup((visible[0],)*4, opened=False, kind="kan")))
                continue
            kind = "kan" if count == 4 else ("pon" if len(set(chunk)) == 1 else "chi")
            group = MeldGroup(chunk, opened=True, kind=kind)
            try:
                _validate_melds((group,))
            except ValueError:
                continue
            visit(index + count, (*groups, group))

    visit(0, ())
    if len(solutions) != 1:
        raise ValueError("副露不完整或分组不明确，暂不计算。")
    return solutions[0]
