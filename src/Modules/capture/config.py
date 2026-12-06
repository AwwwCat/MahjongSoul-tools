import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_INTERVAL_MS = 200


def capture_interval_ms():
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except (OSError, json.JSONDecodeError):
        return DEFAULT_INTERVAL_MS

    capture = config.get("capture", {}) if isinstance(config, dict) else {}
    interval = capture.get("interval_ms") if isinstance(capture, dict) else None
    if isinstance(interval, bool) or not isinstance(interval, int) or interval < 20:
        return DEFAULT_INTERVAL_MS
    return interval
