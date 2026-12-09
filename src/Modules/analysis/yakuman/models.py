from __future__ import annotations

from dataclasses import dataclass


YAKUMAN_NAMES = {
    "kokushi_musou": "国士无双",
    "kokushi_musou_13_wait": "国士无双十三面",
    "suuankou": "四暗刻",
    "suuankou_tanki": "四暗刻单骑",
    "daisangen": "大三元",
    "shousuushii": "小四喜",
    "daisuushii": "大四喜",
    "tsuuiisou": "字一色",
    "chinroutou": "清老头",
    "ryuuiisou": "绿一色",
    "chuuren_poutou": "九莲宝灯",
    "junsei_chuuren_poutou": "纯正九莲宝灯",
    "suukantsu": "四杠子",
}

SUIT_NAMES = ("万", "筒", "索")
HONOR_NAMES = ("东", "南", "西", "北", "白", "发", "中")


def tile_label(tile: int) -> str:
    """Convert a 34-format tile index to the project's compact notation."""
    if not 0 <= tile <= 33:
        raise ValueError(f"无效的牌索引：{tile}")
    if tile >= 27:
        return f"{tile - 26}z"
    return f"{tile % 9 + 1}{('m', 'p', 's')[tile // 9]}"


def tile_display(tile: int) -> str:
    """Convert a 34-format tile index to a concise Chinese display label."""
    if not 0 <= tile <= 33:
        raise ValueError(f"无效的牌索引：{tile}")
    if tile >= 27:
        return HONOR_NAMES[tile - 27]
    suit, number = divmod(tile, 9)
    return f"{number + 1}{SUIT_NAMES[suit]}"


@dataclass(frozen=True)
class MeldGroup:
    """A fixed group already exposed or declared by the player."""

    tiles: tuple[int, ...]
    opened: bool = True
    kind: str = "set"

    def __post_init__(self):
        if self.kind not in {"set", "chi", "pon", "kan"}:
            raise ValueError(f"未知的副露类型：{self.kind}")
        if len(self.tiles) not in (3, 4):
            raise ValueError("副露必须包含三张或四张牌。")
        if any(not 0 <= tile <= 33 for tile in self.tiles):
            raise ValueError("副露包含无效的牌索引。")

    @property
    def normalized_tiles(self) -> tuple[int, ...]:
        """Return three tiles for normal hand-shape calculations."""
        return self.tiles[:3]


@dataclass(frozen=True)
class YakumanEstimate:
    target_id: str
    name: str
    completion_probability: float
    preference_percent: float
    pursuit_probability: float
    draws_needed: int
    acceptance_tiles: tuple[int, ...]
    acceptance_copies: int
    draw_acceptance_tiles: tuple[int, ...] = ()
    pon_acceptance_tiles: tuple[int, ...] = ()
    chi_acceptance_tiles: tuple[int, ...] = ()
    draw_acceptance_copies: int = 0
    call_acceptance_copies: int = 0
    core_draws_needed: int | None = None
    core_probability: float = 0.0
    route_value: float | None = None
    core_details: str = ""

    def as_dict(self) -> dict:
        return {
            "target_id": self.target_id,
            "name": self.name,
            "completion_probability": round(self.completion_probability, 6),
            "preference_percent": round(self.preference_percent, 2),
            "pursuit_probability": round(self.pursuit_probability, 6),
            "draws_needed": self.draws_needed,
            "acceptance_tiles": [tile_label(tile) for tile in self.acceptance_tiles],
            "acceptance_copies": self.acceptance_copies,
            "draw_acceptance_tiles": [
                tile_label(tile) for tile in self.draw_acceptance_tiles
            ],
            "pon_acceptance_tiles": [
                tile_label(tile) for tile in self.pon_acceptance_tiles
            ],
            "chi_acceptance_tiles": [
                tile_label(tile) for tile in self.chi_acceptance_tiles
            ],
            "draw_acceptance_copies": self.draw_acceptance_copies,
            "call_acceptance_copies": self.call_acceptance_copies,
            "core_draws_needed": self.core_draws_needed,
            "core_probability": self.core_probability,
            "route_value": self.route_value,
            "core_details": self.core_details,
        }


@dataclass(frozen=True)
class DiscardOption:
    discard_tile: int
    total_score: float
    normal_shanten: int | None
    targets: tuple[YakumanEstimate, ...]

    @property
    def discard_label(self) -> str:
        return tile_label(self.discard_tile)

    @property
    def discard_display(self) -> str:
        return tile_display(self.discard_tile)

    def as_dict(self) -> dict:
        return {
            "discard_tile": self.discard_label,
            "discard_display": self.discard_display,
            "total_score": round(self.total_score, 6),
            "normal_shanten": self.normal_shanten,
            "targets": [target.as_dict() for target in self.targets],
        }


@dataclass(frozen=True)
class YakumanRecommendation:
    """Final recommendation returned by the analysis stage."""

    discard_tile: int | None
    score: float
    reason: str
    options: tuple[DiscardOption, ...]
    selected: DiscardOption | None = None
    target_id: str | None = None
    selection_mode: str = "focused"

    @property
    def discard_label(self) -> str | None:
        if self.discard_tile is None:
            return None
        return tile_label(self.discard_tile)

    @property
    def discard_display(self) -> str | None:
        if self.discard_tile is None:
            return None
        return tile_display(self.discard_tile)

    def as_dict(self) -> dict:
        return {
            "discard_tile": self.discard_label,
            "discard_display": self.discard_display,
            "score": round(self.score, 6),
            "reason": self.reason,
            "target_id": self.target_id,
            "selection_mode": self.selection_mode,
            "selected": None if self.selected is None else self.selected.as_dict(),
            "options": [option.as_dict() for option in self.options],
        }
