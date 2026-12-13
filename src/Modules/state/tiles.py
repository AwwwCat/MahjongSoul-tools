"""共享麻将实体约束，不依赖视觉、策略或控制。"""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter
import math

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


def validate_tiles(tiles: tuple[int, ...]) -> None:
    if any(not 0 <= tile <= 33 for tile in tiles):
        raise ValueError("牌索引必须位于 0 到 33。")
    if any(count > 4 for count in Counter(tiles).values()):
        raise ValueError("同一种牌不能超过四张。")

def validate_melds(melds: tuple[MeldGroup, ...]) -> None:
    for meld in melds:
        validate_tiles(meld.tiles)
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

def tile_id(label: str) -> int:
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

def parse_melds(region: object, *, vertical: bool = False) -> tuple[MeldGroup, ...]:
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
    tiles = [None if tile.get("is_back") is True else tile_id(tile["label"]) for tile in entries]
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
                validate_melds((group,))
            except ValueError:
                continue
            visit(index + count, (*groups, group))

    visit(0, ())
    if len(solutions) != 1:
        raise ValueError("副露不完整或分组不明确，暂不计算。")
    return solutions[0]
