"""Read-only table events derived from stable river and meld observations."""

from collections import Counter
from dataclasses import dataclass
from math import isfinite

from .strategy_log import StrategyLog, _tile_text
from .yakuman.config import PROJECT_ROOT
from .yakuman.evaluator import _label_to_tile, _self_melds
from .yakuman.models import tile_label


SEATS = {"self": "自家", "right": "右家", "top": "对家", "left": "左家"}


@dataclass(frozen=True)
class MeldView:
    kind: str
    opened: bool
    tiles: tuple
    labels: tuple


@dataclass
class StableRegion:
    accepted: tuple | None = None
    candidate: tuple | None = None
    frames: int = 0

    def observe(self, value, required):
        if value is None:
            self.candidate, self.frames = None, 0
            return None
        self.frames = self.frames+1 if value == self.candidate else 1
        self.candidate = value
        if self.frames < required or value == self.accepted:
            return None
        previous, self.accepted = self.accepted, value
        return previous, value


def _text(labels):
    return " ".join(_tile_text(label) for label in labels) or "无"


def _river(region):
    if not isinstance(region, dict) or region.get("complete") is not True:
        return None
    tiles = region.get("tiles")
    if not isinstance(tiles, (tuple, list)) or len(tiles) > 24:
        return None
    if any(not isinstance(tile, dict) or tile.get("label") is None or tile.get("is_back") for tile in tiles):
        return None
    if any("slot" in tile for tile in tiles):
        slots = [tile.get("slot") for tile in tiles]
        if any(not isinstance(slot, (tuple, list)) or len(slot) != 2
               or any(isinstance(v, bool) or not isinstance(v, int) for v in slot)
               or not 0 <= slot[0] < 4 or not 0 <= slot[1] < 6 for slot in slots):
            return None
        if sorted(row*6+column for row, column in slots) != list(range(len(tiles))):
            return None
        tiles = sorted(tiles, key=lambda tile: tuple(tile["slot"]))
    try:
        for tile in tiles:
            _label_to_tile(tile["label"])
    except (ValueError, TypeError):
        return None
    return tuple(tile["label"] for tile in tiles)


def _melds(region, vertical):
    if not isinstance(region, dict) or region.get("complete") is not True:
        return None
    entries = region.get("tiles")
    if not isinstance(entries, (tuple, list)):
        return None
    try:
        groups = _self_melds(region, vertical=vertical)
    except (ValueError, TypeError):
        return None
    entries = sorted(entries, key=lambda tile: (
        (tile.get("bbox") or [0, 0])[int(vertical)],
        (tile.get("bbox") or [0, 0])[int(not vertical)],
    ))
    views, offset = [], 0
    for group in groups:
        chunk = entries[offset:offset+len(group.tiles)]
        labels = tuple(tile.get("label") or tile_label(value) for tile, value in zip(chunk, group.tiles))
        views.append(MeldView(group.kind, group.opened, tuple(sorted(group.tiles)), labels))
        offset += len(group.tiles)
    # Melds may change their display order when another group is added.
    return tuple(sorted(views, key=lambda group: (group.kind, group.opened, group.tiles, group.labels)))


class TableEventTracker:
    def __init__(self, stable_frames=2, *, include_evidence=False):
        if isinstance(stable_frames, bool) or not isinstance(stable_frames, int) or stable_frames < 1:
            raise ValueError("读牌事件确认帧数必须为正整数。")
        self.stable_frames = stable_frames
        self.include_evidence = include_evidence
        self.round_number = 0
        self.reset()

    def reset(self):
        self.regions = {f"{kind}_{seat}": StableRegion() for kind in ("river", "meld") for seat in SEATS}
        self.active = False
        self._empty_frames = 0
        self._tick = 0
        self._claims = []

    @staticmethod
    def _own_hand_visible(regions):
        own = [regions.get(name) for name in ("hand", "draw", "meld_self")]
        if any(not isinstance(region, dict) or region.get("complete") is not True
               or not isinstance(region.get("tiles"), (tuple, list)) for region in own):
            return False
        try:
            groups = _self_melds(own[2])
            if any(not isinstance(tile, dict) for region in own[:2] for tile in region["tiles"]):
                return False
            labels = [tile.get("label") for region in own[:2] for tile in region["tiles"] if isinstance(tile, dict)]
            for label in labels:
                _label_to_tile(label)
        except (ValueError, TypeError):
            return False
        return len(labels) in (13-3*len(groups), 14-3*len(groups))

    def update(self, result):
        regions = getattr(result, "regions", None)
        if not isinstance(regions, dict):
            return []
        own_visible = self._own_hand_visible(regions)
        values = {name: (_river(regions.get(name)) if name.startswith("river_")
                         else _melds(regions.get(name), name.endswith(("right", "left"))))
                  for name in self.regions}
        cleared = own_visible and all(value == () for value in values.values())
        self._empty_frames = self._empty_frames+1 if cleared else 0
        had_tiles = any(state.accepted for state in self.regions.values())
        if self.active and had_tiles and self._empty_frames >= self.stable_frames:
            self.reset()
        if not self.active:
            if not own_visible:
                return []
            self.active = True
            self.round_number += 1
            events = [f"开始观察第 {self.round_number} 段牌局"]
        else:
            events = []
        self._tick += 1
        self._claims = [claim for claim in self._claims if claim[2] >= self._tick]
        changes = {}
        for name, value in values.items():
            change = self.regions[name].observe(value, self.stable_frames)
            if change is not None:
                changes[name] = change
        for name, (previous, current) in changes.items():
            if not name.startswith("meld_") or previous is None:
                continue
            added = list((Counter(current)-Counter(previous)).elements())
            removed = list((Counter(previous)-Counter(current)).elements())
            if not removed:
                self._claims.extend((name[5:], group.tiles, self._tick+5) for group in added if group.opened)
        claimed = {}
        for claim in self._claims:
            caller, tiles, _ = claim
            sources = []
            for name, (previous, current) in changes.items():
                if (name.startswith("river_") and name[6:] != caller and previous
                        and current[:len(previous)] != previous
                        and current[:len(previous)-1] == previous[:-1]
                        and _label_to_tile(previous[-1]) in tiles):
                    sources.append(name)
            if len(sources) == 1:
                claimed.setdefault(sources[0], []).append(claim)
        for name, change in changes.items():
            previous, current = change
            seat = SEATS[name.split("_", 1)[1]]
            if name.startswith("river_"):
                if previous is None:
                    events.append(f"{seat} 初始牌河：{_text(current)}")
                elif current[:len(previous)] == previous:
                    events.extend(self._discard(name, index, label, regions)
                                  for index, label in enumerate(current[len(previous):], len(previous)))
                elif len(claimed.get(name, ())) == 1:
                    claim = claimed[name][0]
                    self._claims.remove(claim)
                    events.append(f"{seat} 弃牌被{SEATS[claim[0]]}鸣牌取走：{_tile_text(previous[-1])}")
                    events.extend(self._discard(name, index, label, regions)
                                  for index, label in enumerate(current[len(previous)-1:], len(previous)-1))
                else:
                    events.append(f"{seat} 牌河读数变化：{_text(previous)} → {_text(current)}（非新增出牌，可能被鸣牌取走或识别变化）")
            else:
                events.extend(self._meld_events(seat, previous, current))
        return events

    def _discard(self, name, index, label, regions):
        text = f"{SEATS[name[6:]]} 打出：{_tile_text(label)}"
        if not self.include_evidence:
            return text
        tiles = regions[name]["tiles"]
        if tiles and all("slot" in tile for tile in tiles):
            tiles = sorted(tiles, key=lambda tile: tuple(tile["slot"]))
        tile = tiles[index]
        source = tile.get("classification_source")
        if not isinstance(source, str) or not source:
            return text
        sources = {"template": "模板", "template_fallback": "模板回退", "template_red_five": "模板赤五",
                   "yolo": "YOLO", "yolo_fallback": "YOLO回退", "yolo_verified": "YOLO复核",
                   "yolo_conflict_check": "YOLO数量复核"}

        def evidence(score):
            if not isinstance(score, dict):
                return "未调用"
            value = score.get("score")
            try:
                number = float(value)
            except (ValueError, TypeError, OverflowError):
                return "分数不可用"
            if not isfinite(number) or isinstance(value, bool):
                return "分数不可用"
            return f"{_tile_text(score.get('candidate') or score.get('label'))}/{number:.3f}"

        return (f"{text}【来源：{sources.get(source, source)}；模板：{evidence(tile.get('template_score'))}；"
                f"YOLO：{evidence(tile.get('classifier_score'))}】")

    @staticmethod
    def _meld_events(seat, previous, current):
        if previous is None:
            return [f"{seat} 已存在副露："+"；".join(_text(group.labels) for group in current)] if current else []
        added = list((Counter(current)-Counter(previous)).elements())
        removed = list((Counter(previous)-Counter(current)).elements())
        events = []
        for group in added:
            old_pon = next((old for old in removed if old.kind == "pon" and group.kind == "kan" and group.opened
                            and old.tiles[0] == group.tiles[0]), None)
            if old_pon is not None:
                removed.remove(old_pon)
                name = "加杠"
            else:
                name = {"chi": "吃", "pon": "碰", "kan": "明杠" if group.opened else "暗杠"}[group.kind]
            events.append(f"{seat} {name}：{_text(group.labels)}")
        if removed:
            before = "；".join(_text(group.labels) for group in previous) or "无"
            after = "；".join(_text(group.labels) for group in current) or "无"
            return [f"{seat} 副露读数变化：{before} → {after}（不记为新的吃碰杠）"]
        return events


class TableEventLog(StrategyLog):
    """Reuse the UTF-8/file-safety sink; never read decisions or sent clicks."""
    log_name = "读牌"
    directory = PROJECT_ROOT / "logs/table"
    prefix = "table"
    step_name = "条"

    def __init__(self, path=None, *, console=True, warning=None, stable_frames=2):
        super().__init__(path, console=console, warning=warning)
        self.tracker = TableEventTracker(stable_frames, include_evidence=True)

    def _header(self):
        return ("雀魂四家读牌事件（UTC+08:00）\n"
                "只记录稳定识别到的出牌、吃碰杠和读数变化，不输出决策。\n"
                "初始快照不计为新出牌；记录顺序取决于采样，不能补回未捕获的瞬时动作。\n\n")

    def _record(self, update, state):
        self._start()
        action = getattr(getattr(update, "control_result", None), "action", None)
        if isinstance(action, dict) and action.get("type") == "settlement":
            if self._settlement is None:
                self._write("牌局结束", [])
                self.tracker.reset()
            self._settlement = action.get("stage") or "hand"
            return
        if isinstance(action, str):
            self.tracker.reset()
        result = getattr(update, "vision_result", None)
        if result is None:
            return
        self._settlement = None
        for event in self.tracker.update(result):
            self._write(event, [])
