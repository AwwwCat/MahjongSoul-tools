from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from .models import YAKUMAN_NAMES


if __package__.startswith("Modules"):
    from runtime_paths import PROJECT_ROOT
else:
    from ....runtime_paths import PROJECT_ROOT
CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_DRAWS_REMAINING = 18
DEFAULT_PREFERENCE_PERCENT = 100.0
DEFAULT_CALL_OPPORTUNITY_WEIGHT = 0.35
EXCLUDED_YAKUMAN = {
    "tenhou": "天和",
    "chiihou": "地和",
}


@dataclass(frozen=True)
class YakumanConfig:
    preferences_percent: Mapping[str, float]
    draws_remaining: int = DEFAULT_DRAWS_REMAINING
    call_opportunity_weight: float = DEFAULT_CALL_OPPORTUNITY_WEIGHT
    target_switch_ratio: float = 1.5
    target_distance_slack: int = 1
    target_min_hold_turns: int = 3
    target_switch_confirm_turns: int = 2
    target_switch_distance_gain: int = 2
    selection_mode: str = "multi_route"
    structural_decay: float = .55

    def preference(self, target_id: str) -> float:
        return float(self.preferences_percent.get(target_id, 0.0))

    def enabled_targets(self) -> tuple[str, ...]:
        return tuple(
            target_id
            for target_id in YAKUMAN_NAMES
            if self.preference(target_id) > 0.0
        )


def default_preference_percent() -> dict[str, float]:
    return {target_id: DEFAULT_PREFERENCE_PERCENT for target_id in YAKUMAN_NAMES}


def _config_document(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as config_file:
            document = json.load(config_file)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取役满配置 {path}：{error}") from error
    if not isinstance(document, dict):
        raise ValueError("config.json 顶层必须是对象。")
    return document


def load_yakuman_config(path: str | Path | None = None) -> YakumanConfig:
    """Load user percentages from ``analysis.yakuman`` in project config."""
    config_path = Path(path) if path is not None else CONFIG_PATH
    document = _config_document(config_path)
    analysis = document.get("analysis", {})
    if not isinstance(analysis, dict):
        raise ValueError("config.json 的 analysis 必须是对象。")
    section = analysis.get("yakuman", {})
    if not isinstance(section, dict):
        raise ValueError("config.json 的 analysis.yakuman 必须是对象。")

    preferences = default_preference_percent()
    configured = section.get("preferences_percent", {})
    if not isinstance(configured, dict):
        raise ValueError("analysis.yakuman.preferences_percent 必须是对象。")
    for target_id, value in configured.items():
        if target_id in EXCLUDED_YAKUMAN:
            name = EXCLUDED_YAKUMAN[target_id]
            raise ValueError(f"{name}依赖开局局况，不参与当前手牌役满概率分析。")
        if target_id not in YAKUMAN_NAMES:
            raise ValueError(f"未知役满目标：{target_id}")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{target_id} 的需求百分比必须是数字。")
        if not 0 <= value <= 100:
            raise ValueError(f"{target_id} 的需求百分比必须在 0 到 100 之间。")
        preferences[target_id] = float(value)

    draws_remaining = section.get("draws_remaining", DEFAULT_DRAWS_REMAINING)
    if isinstance(draws_remaining, bool) or not isinstance(draws_remaining, int):
        raise ValueError("analysis.yakuman.draws_remaining 必须是整数。")
    if not 1 <= draws_remaining <= 70:
        raise ValueError("analysis.yakuman.draws_remaining 必须在 1 到 70 之间。")

    call_weight = section.get(
        "call_opportunity_weight",
        DEFAULT_CALL_OPPORTUNITY_WEIGHT,
    )
    if isinstance(call_weight, bool) or not isinstance(call_weight, (int, float)):
        raise ValueError("analysis.yakuman.call_opportunity_weight 必须是数字。")
    if not 0 <= call_weight <= 1:
        raise ValueError("analysis.yakuman.call_opportunity_weight 必须在 0 到 1 之间。")
    switch_ratio = section.get("target_switch_ratio", 1.5)
    if isinstance(switch_ratio, bool) or not isinstance(switch_ratio, (int, float)) or not 1 <= switch_ratio <= 10:
        raise ValueError("analysis.yakuman.target_switch_ratio 必须在 1 到 10 之间。")
    distance_slack = section.get("target_distance_slack", 1)
    if isinstance(distance_slack, bool) or not isinstance(distance_slack, int) or not 0 <= distance_slack <= 10:
        raise ValueError("analysis.yakuman.target_distance_slack 必须是 0 到 10 的整数。")
    turn_settings = {}
    for key, default, low, high in (("target_min_hold_turns", 3, 1, 20),
                                    ("target_switch_confirm_turns", 2, 1, 10),
                                    ("target_switch_distance_gain", 2, 1, 10)):
        value = section.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"analysis.yakuman.{key} 必须是 {low} 到 {high} 的整数。")
        turn_settings[key] = value
    selection_mode = section.get("selection_mode", "multi_route")
    if selection_mode not in ("multi_route", "focused"):
        raise ValueError("analysis.yakuman.selection_mode 必须为 multi_route 或 focused。")
    structural_decay = section.get("structural_decay", .55)
    if (isinstance(structural_decay, bool) or not isinstance(structural_decay, (int, float))
            or not 0 < structural_decay < 1):
        raise ValueError("analysis.yakuman.structural_decay 必须大于 0 且小于 1。")

    return YakumanConfig(
        preferences_percent=MappingProxyType(preferences),
        draws_remaining=draws_remaining,
        call_opportunity_weight=float(call_weight),
        target_switch_ratio=float(switch_ratio),
        target_distance_slack=distance_slack,
        **turn_settings,
        selection_mode=selection_mode,
        structural_decay=float(structural_decay),
    )
