from dataclasses import asdict, dataclass
import math
from pathlib import Path

from PySide6.QtCore import QSettings


if __package__.startswith("Modules"):
    from runtime_paths import PROJECT_ROOT
else:
    from ...runtime_paths import PROJECT_ROOT
SETTINGS_PATH = PROJECT_ROOT / "settings.ini"
ROOMS = {"bronze": "铜之间", "silver": "银之间", "gold": "金之间", "friendly": "友人场"}


def parse_hotkey(text):
    if not isinstance(text, str):
        raise ValueError("快捷键必须是文本。")
    parts = text.upper().replace(" ", "").split("+")
    modifiers = {"CTRL": 2, "ALT": 1, "SHIFT": 4}
    mask = 0
    for part in parts[:-1]:
        if part not in modifiers or mask & modifiers[part]:
            raise ValueError("快捷键仅支持 Ctrl、Alt、Shift 组合。")
        mask |= modifiers[part]
    key = parts[-1]
    if key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 11:
        return mask, 111 + int(key[1:])
    if len(key) == 1 and key in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789" and mask:
        return mask, ord(key)
    raise ValueError("快捷键请选择 F1～F11，或带 Ctrl/Alt/Shift 的字母、数字。")


@dataclass(frozen=True)
class ControlSettings:
    enable_key: str = "F10"
    disable_key: str = "F11"
    auto_start: bool = False
    room: str = "bronze"
    players: int = 4
    move_min: float = 0.20
    move_max: float = 0.55
    curvature: float = 0.18
    jitter: int = 3
    click_hold: float = 0.06
    action_interval: float = 0.80
    sample_hz: int = 90
    reaction_min: float = 0.12
    reaction_max: float = 0.30
    friendly_add_computers: bool = False
    lobby_no_interval: bool = False

    def validate(self):
        if parse_hotkey(self.enable_key) == parse_hotkey(self.disable_key):
            raise ValueError("开启和关闭鼠标控制不能使用同一个快捷键。")
        if (
            not isinstance(self.auto_start, bool)
            or not isinstance(self.friendly_add_computers, bool) or not isinstance(self.lobby_no_interval, bool)
            or not isinstance(self.room, str) or self.room not in ROOMS
            or isinstance(self.players, bool) or not isinstance(self.players, int) or self.players not in (3, 4)
        ):
            raise ValueError("自动开局的场次或人数无效。")
        ranges = {
            "move_min": (0.05, 5), "move_max": (0.05, 5), "curvature": (0, 0.8),
            "jitter": (0, 15), "click_hold": (0.02, 0.5), "action_interval": (0.2, 10),
            "sample_hz": (30, 240), "reaction_min": (0, 3), "reaction_max": (0, 3),
        }
        for key, (low, high) in ranges.items():
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"鼠标参数 {key} 超出范围 {low}～{high}。")
        if not isinstance(self.jitter, int) or not isinstance(self.sample_hz, int):
            raise ValueError("落点偏移和轨迹采样率必须是整数。")
        if self.move_min > self.move_max or self.reaction_min > self.reaction_max:
            raise ValueError("最短时间不能大于最长时间。")
        return self


def load_settings(path=SETTINGS_PATH):
    store = QSettings(str(path), QSettings.Format.IniFormat)
    defaults = asdict(ControlSettings())
    try:
        values = {key: store.value(f"control/{key}", value, type=type(value)) for key, value in defaults.items()}
    except (TypeError, ValueError) as error:
        raise ValueError("settings.ini 的鼠标控制参数无法读取。") from error
    if store.status() != QSettings.Status.NoError:
        raise OSError("无法读取鼠标控制设置。")
    return ControlSettings(**values).validate()


def save_settings(settings, path=SETTINGS_PATH):
    settings.validate()
    store = QSettings(str(path), QSettings.Format.IniFormat)
    for key, value in asdict(settings).items():
        store.setValue(f"control/{key}", value)
    store.sync()
    if store.status() != QSettings.Status.NoError:
        raise OSError("鼠标控制设置保存失败。")
