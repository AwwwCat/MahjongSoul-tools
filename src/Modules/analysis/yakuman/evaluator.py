from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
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
        regions = getattr(vision_result, "regions", None)
        if not isinstance(regions, dict):
            return _no_recommendation("视觉结果不包含可分析牌区。")
        hand_region = regions.get("hand")
        if not isinstance(hand_region, dict):
            return _no_recommendation("未识别到自己的手牌。")

        try:
            concealed = _region_tile_ids(hand_region)
            draw_region = regions.get("draw")
            if isinstance(draw_region, dict):
                concealed.extend(_region_tile_ids(draw_region))
            melds = _self_melds(regions.get("meld_self"))
            visible = _visible_tiles_outside_hand(regions)
        except ValueError as error:
            return _no_recommendation(str(error))

        if not concealed:
            return _no_recommendation("未识别到可用于分析的手牌。")
        return self.recommend(concealed, melds=melds, visible=visible)

    def recommend(
        self,
        concealed: Sequence[int],
        melds: Iterable[MeldGroup] = (),
        visible: Sequence[int] = (),
    ) -> YakumanRecommendation:
        concealed_tuple = tuple(int(tile) for tile in concealed)
        meld_tuple = tuple(melds)
        visible_tuple = tuple(int(tile) for tile in visible)
        _validate_tiles(concealed_tuple)
        _validate_tiles(visible_tuple)
        _validate_melds(meld_tuple)

        if len(concealed_tuple) % 3 != 2:
            return _no_recommendation(
                "当前需要 3n+2 张暗手牌（通常为摸牌后的 14 张）才能选择切牌。"
            )

        current_state = _HandState(concealed_tuple, meld_tuple)
        if _normal_shanten(current_state.shape_counts) == Shanten.AGARI_STATE:
            reached = detect_yakuman(
                concealed_tuple,
                melds=meld_tuple,
            )
            detail = "、".join(YAKUMAN_NAMES[target] for target in reached)
            suffix = f"：{detail}" if detail else ""
            return _no_recommendation(f"当前手牌已经和牌，无需切牌{suffix}。")

        own_visible = concealed_tuple + tuple(
            tile for meld in meld_tuple for tile in meld.tiles
        )
        visible_counts = _counts(own_visible + visible_tuple)
        unknown_counts = tuple(max(0, 4 - count) for count in visible_counts)
        unseen_total = sum(unknown_counts)
        draws_remaining = min(self.config.draws_remaining, unseen_total)
        candidate_tiles = sorted(set(concealed_tuple))
        options = []

        for discard_tile in candidate_tiles:
            remaining = list(concealed_tuple)
            remaining.remove(discard_tile)
            state = _HandState(tuple(remaining), meld_tuple)
            estimates = []
            for target_id in self.config.enabled_targets():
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
                    profile,
                    unknown_counts,
                    draws_remaining,
                    call_copies,
                    self.config.call_opportunity_weight,
                )
                preference = self.config.preference(target_id)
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
                )
                estimates.append(estimate)

            options.append(
                DiscardOption(
                    discard_tile=discard_tile,
                    total_score=sum(item.pursuit_probability for item in estimates),
                    normal_shanten=_normal_shanten(state.shape_counts),
                    targets=tuple(estimates),
                )
            )

        options.sort(
            key=lambda option: (
                -option.total_score,
                _shanten_sort_value(option.normal_shanten),
                option.discard_tile,
            )
        )
        selected = options[0]
        return YakumanRecommendation(
            discard_tile=selected.discard_tile,
            score=selected.total_score,
            reason=_recommendation_reason(selected),
            options=tuple(options),
            selected=selected,
        )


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
    )


def _kokushi_13_profile(state: _HandState) -> _TargetProfile:
    if state.melds:
        return _impossible_profile()
    counts = state.counts
    present = sum(counts[tile] > 0 for tile in ORPHANS)
    if present == 13:
        return _TargetProfile(1, tuple(sorted(ORPHANS)))
    missing = 13 - present
    return _TargetProfile(
        draws_needed=missing + 1,
        acceptance_tiles=tuple(tile for tile in ORPHANS if counts[tile] == 0),
    )


def _suuankou_profile(state: _HandState) -> _TargetProfile:
    if any(meld.opened for meld in state.melds):
        return _impossible_profile()
    plan = _best_triplet_plan(state.counts, tuple(range(34)), 4)
    if plan.draws_needed >= _IMPOSSIBLE_DISTANCE:
        return _impossible_profile()
    return _TargetProfile(plan.draws_needed, _missing_types(state.counts, plan.demand))


def _suuankou_tanki_profile(state: _HandState) -> _TargetProfile:
    if any(meld.opened for meld in state.melds):
        return _impossible_profile()
    plan = _best_triplet_plan(state.counts, tuple(range(34)), 4)
    if plan.draws_needed >= _IMPOSSIBLE_DISTANCE:
        return _impossible_profile()
    missing = _missing_types(state.counts, plan.demand)
    pair_tile = _pair_tile(plan.demand)
    if pair_tile is not None:
        missing = tuple(sorted(set(missing) | {pair_tile}))
    return _TargetProfile(plan.draws_needed, missing)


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
    return _TargetProfile(distance, profile.acceptance_tiles)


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
    return _TargetProfile(max(1, distance), tuple(sorted(target_accepts)))


def _specific_triplet_plan(
    state: _HandState,
    required: tuple[int, ...],
    pair_choices: tuple[int, ...] | None = None,
) -> tuple[int, _StructurePlan] | None:
    counts = state.counts
    pair_candidates = pair_choices or tuple(range(34))
    pair_candidates = tuple(tile for tile in pair_candidates if tile not in required)
    if not pair_candidates:
        return None

    best: tuple[int, _StructurePlan] | None = None
    for pair_tile in pair_candidates:
        demand = [0] * 34
        for tile in required:
            demand[tile] = 3
        demand[pair_tile] = 2
        target_missing = _missing_copy_count(counts, demand)
        shape_distance = _shape_draws(state.shape_counts)
        distance = max(1, target_missing) if target_missing else max(1, shape_distance)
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
    plan = _best_restricted_structure(state.counts, allowed_tiles)
    if plan.draws_needed >= _IMPOSSIBLE_DISTANCE:
        return _impossible_profile()
    return _TargetProfile(
        draws_needed=max(1, plan.draws_needed),
        acceptance_tiles=_missing_types(state.counts, plan.demand),
    )


def _chuuren_profile(state: _HandState) -> _TargetProfile:
    if state.melds:
        return _impossible_profile()
    return _best_chuuren_profile(state.counts, junsei=False)


def _junsei_chuuren_profile(state: _HandState) -> _TargetProfile:
    if state.melds:
        return _impossible_profile()
    return _best_chuuren_profile(state.counts, junsei=True)


def _best_chuuren_profile(counts: tuple[int, ...], junsei: bool) -> _TargetProfile:
    best: _TargetProfile | None = None
    for suit in range(3):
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
                candidates.append(_TargetProfile(max(1, missing), acceptance))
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
    return _TargetProfile(max(1, best.draws_needed), accepts)


def _best_triplet_plan(
    counts: tuple[int, ...],
    allowed_tiles: tuple[int, ...],
    triplet_count: int,
) -> _StructurePlan:
    best: _StructurePlan | None = None
    for pair_tile in allowed_tiles:
        demand = [0] * 34
        demand[pair_tile] = 2
        other_tiles = [tile for tile in allowed_tiles if tile != pair_tile]
        triplets = sorted(
            other_tiles,
            key=lambda tile: (max(0, 3 - counts[tile]), -counts[tile], tile),
        )[:triplet_count]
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
) -> _StructurePlan:
    blocks = _allowed_blocks(allowed_tiles)
    pair_tiles = tuple(sorted(allowed_tiles))
    best: _StructurePlan | None = None
    for selected_blocks in combinations(blocks, 4):
        block_demand = Counter(tile for block in selected_blocks for tile in block)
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

    if len(allowed_tiles) >= 7:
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
    if profile.completed:
        return 1.0
    if profile.impossible or draws_remaining <= 0 or profile.draws_needed <= 0:
        return 0.0
    if profile.draws_needed > draws_remaining:
        return 0.0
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
        if meld.kind == "chi":
            ordered = sorted(meld.tiles)
            if len(meld.tiles) != 3 or ordered[1] != ordered[0] + 1 or ordered[2] != ordered[1] + 1:
                raise ValueError("吃副露必须是同花色的连续三张。")
        if meld.kind in {"pon", "kan"} and len(set(meld.tiles)) != 1:
            raise ValueError("碰或杠副露必须由相同牌组成。")


def _counts(tiles: Iterable[int]) -> tuple[int, ...]:
    counts = [0] * 34
    for tile in tiles:
        counts[tile] += 1
    return tuple(counts)


def _shanten_sort_value(shanten: int | None) -> int:
    return 99 if shanten is None else shanten


def _recommendation_reason(option: DiscardOption) -> str:
    best = max(
        option.targets,
        key=lambda item: (item.pursuit_probability, item.completion_probability),
        default=None,
    )
    if best is None or best.completion_probability <= 0:
        return f"建议切 {tile_display(option.discard_tile)}，当前没有可估算的役满进张。"
    return (
        f"建议切 {tile_display(option.discard_tile)}；"
        f"最高权重目标是{best.name}，完成率约 {best.completion_probability:.1%}，"
        f"按 {best.preference_percent:.0f}% 需求折算为 {best.pursuit_probability:.1%}。"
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


def _self_melds(region: object) -> tuple[MeldGroup, ...]:
    if not isinstance(region, dict):
        return ()
    entries = [
        tile for tile in region.get("tiles", ())
        if isinstance(tile, dict) and tile.get("label") is not None
    ]
    if not entries:
        return ()
    entries.sort(
        key=lambda tile: (
            (tile.get("bbox") or [0, 0])[0],
            (tile.get("bbox") or [0, 0])[1],
        )
    )
    tiles = [_label_to_tile(tile["label"]) for tile in entries]
    groups: list[MeldGroup] = []
    index = 0
    while index < len(tiles):
        remaining = len(tiles) - index
        if remaining % 3 == 1 and remaining >= 4:
            chunk = tiles[index:index + 4]
            kind = "kan" if len(set(chunk)) == 1 else "set"
            groups.append(MeldGroup(tuple(chunk), opened=True, kind=kind))
            index += 4
        elif remaining >= 3:
            chunk = tiles[index:index + 3]
            ordered = sorted(chunk)
            if len(set(chunk)) == 1:
                kind = "pon"
            elif ordered[1] == ordered[0] + 1 and ordered[2] == ordered[1] + 1:
                kind = "chi"
            else:
                kind = "set"
            groups.append(MeldGroup(tuple(chunk), opened=True, kind=kind))
            index += 3
        else:
            break
    return tuple(groups)
