"""连续跟踪当前来牌，不处理按钮或策略。"""
class RiverOfferTracker:
    """Track a new river tail without trusting historical tile labels."""

    def __init__(self):
        self._frontiers = {}
        self._candidate = None
        self._label = None
        self._stable_frames = 0
        self.first_seen = 0.0

    @staticmethod
    def _slots(region):
        if not isinstance(region, dict) or not isinstance(region.get("tiles"), (list, tuple)):
            return None
        slots = {}
        for tile in region["tiles"]:
            if not isinstance(tile, dict):
                return None
            slot = tile.get("slot")
            if (not isinstance(slot, (list, tuple)) or len(slot) != 2
                    or any(isinstance(value, bool) or not isinstance(value, int) for value in slot)
                    or not 0 <= slot[0] < 4 or not 0 <= slot[1] < 6):
                return None
            index = slot[0] * 6 + slot[1]
            if index in slots:
                return None
            slots[index] = tile
        return slots

    def update(self, regions, now):
        from . import label_id as _label_to_tile

        snapshots = {}
        advances = []
        for name in ("river_self", "river_right", "river_top", "river_left"):
            slots = self._slots(regions.get(name))
            if slots is None:
                continue
            snapshots[name] = slots
            frontier = max(slots, default=-1)
            previous = self._frontiers.get(name)
            if previous is not None and frontier > previous:
                advances.append((name, frontier, frontier == previous + 1))
            # Never treat a recovered old slot as a fresh discard after a missing frame.
            self._frontiers[name] = max(frontier, previous if previous is not None else -1)
        if len(snapshots) == 4 and all(not slots for slots in snapshots.values()):
            self._frontiers = {name: -1 for name in snapshots}
            self._candidate = None
            self._label = None
            self._stable_frames = 0
            self.first_seen = 0.0
            return None
        if advances:
            self._candidate = None
            self._label = None
            self._stable_frames = 0
            if len(advances) == 1:
                name, index, consecutive = advances[0]
                if consecutive and name != "river_self":
                    self._candidate = (name, index)
                    self.first_seen = now
        if self._candidate is None or now - self.first_seen > 3:
            self._candidate = None
            return None
        name, index = self._candidate
        slots = snapshots.get(name, {})
        tile = slots.get(index) if max(slots, default=-1) == index else None
        try:
            label = _label_to_tile(tile.get("label")) if tile is not None else None
        except ValueError:
            label = None
        if label is None:
            self._label = None
            self._stable_frames = 0
            return None
        self._stable_frames = self._stable_frames + 1 if label == self._label else 1
        self._label = label
        return label if self._stable_frames >= 2 else None


