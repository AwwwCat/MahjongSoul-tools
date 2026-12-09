from dataclasses import dataclass

from .yakuman.config import CONFIG_PATH, _config_document
from .yakuman.evaluator import _region_tile_ids, _self_melds, _validate_tiles
from .yakuman.models import MeldGroup


REQUIRED_REGIONS = (
    "hand", "draw", "meld_self",
    "river_self", "river_right", "river_top", "river_left",
    "meld_right", "meld_top", "meld_left",
)
REGION_NAMES = {
    "hand": "自家手牌", "draw": "摸牌区", "meld_self": "自家副露",
    "river_self": "自家牌河", "river_right": "右家牌河",
    "river_top": "对家牌河", "river_left": "左家牌河",
    "meld_right": "右家副露", "meld_top": "对家副露", "meld_left": "左家副露",
}


@dataclass(frozen=True)
class ValidatedPosition:
    concealed: tuple[int, ...]
    melds: tuple[MeldGroup, ...]
    visible: tuple[int, ...]
    key: tuple


def load_stable_frames():
    analysis = _config_document(CONFIG_PATH).get("analysis", {})
    if not isinstance(analysis, dict):
        raise ValueError("config.json 的 analysis 必须是对象。")
    frames = analysis.get("validation_stable_frames", 3)
    if isinstance(frames, bool) or not isinstance(frames, int) or frames < 1:
        raise ValueError("analysis.validation_stable_frames 必须是正整数。")
    return frames


def load_max_pending_frames():
    analysis = _config_document(CONFIG_PATH).get("analysis", {})
    if not isinstance(analysis, dict):
        raise ValueError("config.json 的 analysis 必须是对象。")
    frames = analysis.get("validation_max_pending_frames", 2)
    if isinstance(frames, bool) or not isinstance(frames, int) or not 0 <= frames <= 5:
        raise ValueError("analysis.validation_max_pending_frames 必须是 0～5 的整数。")
    return frames


def validate_position(vision_result, *, waiting_for_draw=False, hand_only=False) -> ValidatedPosition:
    regions = getattr(vision_result, "regions", None)
    if not isinstance(regions, dict):
        raise ValueError("没有可校验的牌面数据。")
    parsed = {}
    signatures = []
    required=("hand","draw","meld_self") if hand_only else REQUIRED_REGIONS
    for name in required:
        caption = REGION_NAMES[name]
        region = regions.get(name)
        if not isinstance(region, dict) or not isinstance(region.get("tiles"), (tuple, list)):
            raise ValueError(f"缺少完整牌区：{caption}。")
        if region.get("complete", True) is not True:
            raise ValueError(f"{caption}正在变化、遮挡或等待确认。")
        entries = region["tiles"]
        if any(not isinstance(tile, dict) or (tile.get("label") is None
               and not (name.startswith("meld_") and tile.get("is_back") is True)) for tile in entries):
            raise ValueError(f"{caption}存在未识别牌。")
        if name.startswith("meld_"):
            groups = _self_melds(region, vertical=name in {"meld_right", "meld_left"})
            parsed[name] = tuple(tile for group in groups for tile in group.tiles)
        else:
            parsed[name] = tuple(_region_tile_ids(region))
        signatures.append((name, tuple((tile.get("label"), tile.get("is_back", False)) for tile in entries)))
        if name.startswith("river_"):
            if len(entries) > 24:
                raise ValueError(f"{caption}牌数超出校准区域。")
            if entries and all("slot" in tile for tile in entries):
                slots = [tile["slot"] for tile in entries]
                if any(
                    not isinstance(slot, (list, tuple)) or len(slot) != 2
                    or any(isinstance(value, bool) or not isinstance(value, int) for value in slot)
                    or not 0 <= slot[0] < 4 or not 0 <= slot[1] < 6
                    for slot in slots
                ):
                    raise ValueError(f"{caption}格子坐标无效。")
                indexes = sorted(row * 6 + column for row, column in slots)
                if indexes != list(range(len(indexes))):
                    raise ValueError(f"{caption}存在空洞或重复格子。")
    if len(parsed["draw"]) > 1:
        raise ValueError("摸牌区不应有多张候选牌。")
    melds = _self_melds(regions["meld_self"])
    for name in ("meld_right", "meld_top", "meld_left"):
        if name in parsed:
            _self_melds(regions[name], vertical=name in {"meld_right", "meld_left"})
    concealed = parsed["hand"] + parsed["draw"]
    if waiting_for_draw and parsed["draw"]:
        raise ValueError("响应鸣牌时摸牌区应为空。")
    if len(concealed) != (13 if waiting_for_draw else 14) - 3 * len(melds):
        raise ValueError("当前不是完整的待切牌手牌，或手牌/副露有漏检。")
    visible = tuple(
        tile for name in required
        if name not in {"hand", "draw", "meld_self"}
        for tile in parsed[name]
    )
    own_meld_tiles = tuple(tile for meld in melds for tile in meld.tiles)
    _validate_tiles(concealed + own_meld_tiles + visible)
    size = getattr(vision_result, "image_size", ())
    if (
        not isinstance(size, (tuple, list)) or len(size) not in (0, 2)
        or any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in size)
    ):
        raise ValueError("截图尺寸无效。")
    size_key = tuple(size)
    return ValidatedPosition(concealed, melds, visible, (size_key, tuple(signatures)))
