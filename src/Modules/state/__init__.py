"""Confirmed table memory. No screenshotting, inference, strategy or mouse APIs."""

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from .tiles import parse_melds


SEATS = ("self", "right", "top", "left")
OWN_REGIONS = ("hand", "draw", "meld_self")
REQUIRED = (*OWN_REGIONS, *(f"river_{seat}" for seat in SEATS), "meld_right", "meld_top", "meld_left")
TRACKED_REGIONS = (*REQUIRED, "dora")
SANMA_EXCLUDED = frozenset(f"{rank}m" for rank in range(2, 9))
LABELS = tuple(f"{rank}{suit}" for suit in "mps" for rank in range(1, 10)) + (
    "east", "south", "west", "north", "white", "green", "red")


def regions_for_players(regions, players, empty_seat=None):
    """Select occupied seats and add the optional extraction areas for sanma."""
    if players == 3 and empty_seat in ("left", "top", "right"):
        active = (name for name in regions if not name.endswith("_" + empty_seat))
        kita = (f"kita_{seat}" for seat in SEATS if seat != empty_seat)
        return tuple(dict.fromkeys((*active, *kita)))
    return regions


def calibration_regions(regions):
    if regions is None:
        return None
    if (not isinstance(regions, (tuple, list, set, frozenset)) or not regions
            or any(not isinstance(name, str) or name not in TRACKED_REGIONS for name in regions)):
        raise ValueError("局部校准必须指定有效的非空牌区列表。")
    return tuple(dict.fromkeys(regions))


def canonical(label):
    if not isinstance(label, str):
        return None
    return "5"+label[1] if label in {"0m", "0p", "0s"} else label


def label_id(label):
    value = canonical(label)
    if value not in LABELS:
        raise ValueError(f"无效牌名：{label!r}")
    return LABELS.index(value)


def signature(region):
    return tuple((tile.get("label"), tile.get("is_back", False)) for tile in region["tiles"])


def _verified_river_correction(old, current):
    """Allow a verified relabel at the same slot, never a removal or a shift."""
    if len(current["tiles"]) < len(old["tiles"]):
        return False
    for before, after in zip(old["tiles"], current["tiles"]):
        if before.get("is_back") or after.get("is_back"):
            return False
        if before["label"] == after["label"]:
            continue
        if (before.get("classification_source") != "template"
                or after.get("verified_from") != before["label"] or not after.get("conflict_checked")
                or before.get("slot") is None or before["slot"] != after.get("slot")
                or len(before.get("bbox") or ()) != 4 or len(after.get("bbox") or ()) != 4
                or max(abs(a-b) for a, b in zip(before["bbox"], after["bbox"])) > 6):
            return False
    return True


def readable(region):
    return (isinstance(region, dict) and region.get("complete") is True
            and isinstance(region.get("tiles"), (list, tuple))
            and all(isinstance(tile, dict) and
                    (canonical(tile.get("label")) in LABELS or
                     (region.get("kind") == "meld" and tile.get("is_back") is True))
                    for tile in region["tiles"]))


@dataclass(frozen=True)
class TableEvent:
    kind: str
    region: str
    before: tuple
    after: tuple


@dataclass(frozen=True)
class TableSnapshot:
    image_size: tuple
    reference_scale: tuple
    _regions: dict = field(repr=False)
    template_bank: dict
    offered_tile: object
    round_id: int
    revision: int
    ready: bool
    pending: tuple
    events: tuple
    known_counts: dict
    unseen_counts: dict
    counts_complete: bool
    phase: str = "playing"
    metadata: dict = field(default_factory=dict)

    @property
    def regions(self):
        # Existing consumers accept dicts. Never expose the tracker's own memory.
        return deepcopy(self._regions)

    @property
    def tile_count(self):
        return sum(len(region["tiles"]) for region in self._regions.values())

    def as_dict(self):
        return {"image_size": list(self.image_size), "reference_scale": list(self.reference_scale),
                "regions": self.regions, "tile_count": self.tile_count,
                "template_bank": deepcopy(self.template_bank), "offered_tile": deepcopy(self.offered_tile),
                "state": {"round_id": self.round_id, "revision": self.revision, "ready": self.ready,
                          "phase": self.phase, "pending": self.pending,
                          "known_counts": self.known_counts, "unseen_counts": self.unseen_counts,
                          "counts_complete": self.counts_complete, "metadata": self.metadata,
                          "events": [event.__dict__ for event in self.events]}}


class TableTracker:
    """Bootstrap once; commit confirmed deltas; keep history across occlusion."""

    def __init__(self, stable_frames=2):
        if isinstance(stable_frames, bool) or not isinstance(stable_frames, int) or stable_frames < 1:
            raise ValueError("牌局状态确认帧数必须为正整数。")
        self.stable_frames = stable_frames
        self.round_id = 1
        self.revision = 0
        self._accepted = {}
        self._candidates = {}
        self._size = None
        self._initialized = False
        self._tick = 0
        self._claims = []
        self._calibrating = False
        self._calibration_regions = set()
        self._round_key = None
        self.players = None
        self.empty_seat = None
        self._riichi = set()
        self._marker_frames = Counter()
        self._kita = {}
        self._kita_candidate = None
        self._kita_frames = 0

    def reset_round(self):
        self.round_id += 1
        self.revision = 0
        self._tick = 0
        self._accepted.clear()
        self._candidates.clear()
        self._initialized = False
        self._claims.clear()
        self._round_key = None
        self.players = None
        self.empty_seat = None
        self._riichi.clear()
        self._marker_frames.clear()
        self._kita.clear()
        self._kita_candidate = None
        self._kita_frames = 0
        self._calibrating = False
        self._calibration_regions.clear()

    def request_calibration(self, regions=None):
        """Keep the old snapshot, replace it only after a full stable read."""
        regions = calibration_regions(regions)
        if regions is not None:
            if self._calibrating:
                return
            self._calibration_regions.update(regions)
            for name in regions:
                self._candidates.pop(name, None)
            self._claims.clear()
            return
        self._initialized = False
        self._calibrating = True
        self._calibration_regions.clear()
        self._candidates.clear()
        self._claims.clear()

    def confirmed_regions(self):
        if self._calibrating:
            return {}
        return {name: deepcopy(region) for name, region in self._accepted.items()
                if name not in self._calibration_regions}

    def prepare_frame(self, image_size, metadata=None):
        """Invalidate stale geometry and round history before vision reuses them."""
        size = tuple(image_size)
        resized = self._size is not None and self._size != size
        self._size = size
        if resized:
            self.request_calibration()
            self._marker_frames.clear()
            self._kita_frames = 0
        changed = False
        if metadata and metadata.get("confirmed") is True:
            players = metadata.get("players")
            empty = metadata.get("empty_seat")
            if players != 3 or empty not in ("left", "top", "right"):
                empty = None
            key = (metadata.get("round_wind"), metadata.get("hand_number"), metadata.get("honba"))
            has_round = all(value is not None for value in key[:2])
            previous = self._round_key
            changed = players in (3, 4) and self.players != players and self._tick > 0
            if empty and self.empty_seat != empty and self._tick:
                changed = True
            if has_round and previous is not None:
                changed |= previous[:2] != key[:2] or (
                    previous[2] is not None and key[2] is not None and previous[2] != key[2])
            if changed:
                self.reset_round()
            if has_round:
                self._round_key = previous if not changed and previous and key[2] is None else key
            if players in (3, 4):
                self.players = players
            if empty:
                self.empty_seat = empty
        return changed or resized

    def _observe_riichi(self, metadata, regions, events, phase):
        seats = [seat for seat in SEATS if seat != self.empty_seat]
        markers = metadata.get("riichi_markers") or {}
        for seat in seats:
            if seat in self._riichi:
                continue
            marker = markers.get(seat)
            if phase != "playing" or not metadata.get("confirmed") or marker not in ("stick", "decorated"):
                self._marker_frames.pop(seat, None)
                continue
            name = f"river_{seat}"
            river = regions.get(name)
            sideways = readable(river) and any(t.get("sideways") for t in river["tiles"])
            # A called declaration tile may be absent. Give decorated sticks an extra frame.
            needed = max(2, self.stable_frames) + int(marker == "decorated" and not sideways)
            self._marker_frames[seat] += 1
            if self._marker_frames[seat] >= needed:
                self._riichi.add(seat)
                events.append(TableEvent("riichi", name, (), (seat,)))
        metadata["riichi"] = {seat: seat in self._riichi for seat in seats}

    def _observe_kita(self, metadata, events, phase):
        """Confirm north extractions independently of discard and meld changes."""
        raw = metadata.get("kita_candidates")
        seats = set(SEATS) - {self.empty_seat}
        valid = (phase == "playing" and metadata.get("confirmed") and isinstance(raw, dict)
                 and set(raw) == seats and all(type(n) is int and 0 <= n <= 4 for n in raw.values()))
        # The turn timer can cover a previously confirmed north tile.
        candidate = {s: max(n, self._kita.get(s, 0)) for s, n in raw.items()} if valid else None
        if not candidate or sum(candidate.values()) > 4:
            self._kita_frames = 0
        else:
            self._kita_frames = self._kita_frames + 1 if candidate == self._kita_candidate else 1
            self._kita_candidate = candidate
            if self._kita_frames >= self.stable_frames:
                for seat, count in candidate.items():
                    before = self._kita.get(seat, 0)
                    if count > before:
                        events.append(TableEvent("kita", f"kita_{seat}", (before,), (count,)))
                self._kita = candidate
        metadata["kita"] = self._kita.copy() or None

    def update(self, observation, *, phase="playing", metadata=None):
        # Direct callers can also supply observations without a capture pipeline.
        self.prepare_frame(observation.image_size, metadata)
        self._tick += 1
        self._claims = [claim for claim in self._claims if claim[1] >= self._tick]
        regions = observation.regions
        pending, updates, events = [], {}, []
        metadata = deepcopy(metadata or {})
        self._observe_riichi(metadata, regions, events, phase)
        required = REQUIRED
        if self.players == 3:
            metadata["empty_seat"] = self.empty_seat
            if not self.empty_seat:
                pending.append("三麻空位待确认")
            else:
                required = tuple(name for name in REQUIRED if not name.endswith("_" + self.empty_seat))
                candidates = getattr(observation, "kita_candidates", None)
                if candidates is not None:
                    metadata["kita_candidates"] = candidates
                self._observe_kita(metadata, events, phase)
        counts_pending = False
        observed_melds = {}
        for name in (*required, "dora"):
            current = regions.get(name)
            if not readable(current) or (name == "dora" and not 1 <= len(current["tiles"]) <= 5):
                if name == "dora":
                    counts_pending = True
                if name in REQUIRED:
                    pending.append(name+":未确认")
                self._candidates.pop(name, None)
                continue
            if name.startswith("meld_"):
                # Confirmed regions bypass classification on the next frame.
                # Never freeze an invalid group or use it to claim a discard.
                try:
                    observed_melds[name] = parse_melds(current, vertical=name in {"meld_right", "meld_left"})
                except ValueError:
                    pending.append(name+":副露结构未确认")
                    self._candidates.pop(name, None)
                    continue
            key = signature(current)
            old = None if self._calibrating or name in self._calibration_regions else self._accepted.get(name)
            old_key = signature(old) if old is not None else None
            if old_key == key:
                # Refresh coordinates from this frame; retain semantic identity.
                updates[name] = deepcopy(current)
                self._candidates.pop(name, None)
                continue
            if old_key is not None and name.startswith("river_"):
                append = len(key) >= len(old_key) and key[:len(old_key)] == old_key
                claim = len(key)+1 == len(old_key) and key == old_key[:-1]
                if not append and not claim and not _verified_river_correction(old, current):
                    self._candidates.pop(name, None)
                    pending.append(name+":历史矛盾，需校准")
                    continue
            previous_key, frames = self._candidates.get(name, (None, 0))
            frames = frames+1 if previous_key == key else 1
            self._candidates[name] = (key, frames)
            if frames < self.stable_frames:
                if name == "dora":
                    counts_pending = True
                if name in REQUIRED:
                    pending.append(name+":变化待确认")
                continue
            if old_key is not None and name == "dora" and key[:len(old_key)] != old_key:
                pending.append("dora:指示牌矛盾")
                continue
            updates[name] = deepcopy(current)
        if not self._initialized:
            if (self.players != 3 or self.empty_seat) and set(required).issubset(updates):
                self._initialized = True
                if self._calibrating:
                    self._accepted.clear()
                    self._calibrating = False
            else:
                updates = {}
        # A river tail may disappear only together with a confirmed meld change.
        meld_additions = Counter()
        meld_additions.update(label for label, _ in self._claims)
        for name, current in updates.items():
            if name.startswith("meld_") and name in self._accepted and name not in self._calibration_regions:
                before = Counter(canonical(t.get("label")) for t in self._accepted[name]["tiles"])
                after = Counter(canonical(t.get("label")) for t in current["tiles"])
                for label in after-before:
                    if label in LABELS:
                        self._claims.append((label, self._tick+10))
                        meld_additions[label] += 1
        for name, current in list(updates.items()):
            old = self._accepted.get(name)
            if old is not None and name not in self._calibration_regions and name.startswith("river_") and len(current["tiles"])+1 == len(old["tiles"]):
                taken = canonical(old["tiles"][-1].get("label"))
                if not meld_additions[taken]:
                    updates.pop(name)
                    pending.append(name+":等待副露转移确认")
                else:
                    meld_additions[taken] -= 1
                    index = next(i for i, (label, _) in enumerate(self._claims) if label == taken)
                    self._claims.pop(index)
        for name, current in updates.items():
            old = self._accepted.get(name)
            if old is None or signature(old) != signature(current):
                kind = "initial" if old is None else "update"
                if old is not None and name.startswith("river_"):
                    delta = len(current["tiles"]) - len(old["tiles"])
                    kind = "discard" if delta > 0 else "claim" if delta < 0 else "calibration"
                if old is not None and name.startswith("meld_"):
                    kind = "meld"
                if name in self._calibration_regions:
                    kind = "calibration"
                events.append(TableEvent(kind, name, signature(old) if old else (), signature(current)))
            self._accepted[name] = current
            self._calibration_regions.discard(name)
        if events:
            self.revision += 1
        visible = deepcopy(self._accepted)
        # Preserve history, but never make an uncertain current frame actionable.
        for name in required:
            if name not in visible:
                visible[name] = {"kind": "meld" if name.startswith("meld_") else "river" if name.startswith("river_") else name,
                                 "tiles": [], "complete": False}
            if self._calibrating or any(reason.startswith(name+":") for reason in pending):
                visible[name]["complete"] = False
        counts = Counter()
        for region_name, region in self._accepted.items():
            if region_name.startswith("meld_"):
                groups = (observed_melds[region_name] if region_name in updates else
                          parse_melds(region, vertical=region_name in {"meld_right", "meld_left"}))
                for group in groups:
                    counts.update(LABELS[tile] for tile in group.tiles)
                continue
            for tile in region["tiles"]:
                name = canonical(tile.get("label"))
                if name in LABELS:
                    counts[name] += 1
        if self._kita:
            counts["north"] += sum(self._kita.values())
        excluded = SANMA_EXCLUDED if self.players == 3 else ()
        bad_counts = any(count > 4 or name in excluded for name, count in counts.items())
        if bad_counts:
            pending.append("实体牌数量矛盾")
        # Sanma counts remain partial while not all seat/skin combinations are calibrated.
        complete = (self.players != 3 and not pending and not counts_pending
                    and "dora" in self._accepted)
        unseen = {name: max(0, 4-counts[name]) if complete else None for name in LABELS}
        unseen.update(dict.fromkeys(excluded, 0))
        return TableSnapshot(tuple(observation.image_size), tuple(observation.reference_scale), visible,
                             deepcopy(observation.template_bank), deepcopy(observation.offered_tile),
                             self.round_id, self.revision, not pending and phase == "playing", tuple(pending),
                             tuple(events), {name: counts[name] for name in LABELS},
                             unseen, complete, phase, metadata)
