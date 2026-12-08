import json
import os
from pathlib import Path


if __package__ == "Pages":
    from runtime_paths import PROJECT_ROOT
else:
    from ..runtime_paths import PROJECT_ROOT
CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_VERSION = "0.2.0"


def load_config():
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取配置文件 {CONFIG_PATH}: {error}") from error

    if not isinstance(config, dict):
        raise ValueError("config.json 顶层必须是对象。")
    return config


def app_version():
    application = load_config().get("application", {})
    version = application.get("version") if isinstance(application, dict) else None
    return version if isinstance(version, str) and version else DEFAULT_VERSION


def announcement_read():
    announcement = load_config().get("announcement", {})
    read = announcement.get("read", False) if isinstance(announcement, dict) else False
    return read is True


def set_announcement_read(read=True):
    config = load_config()
    announcement = config.setdefault("announcement", {})
    if not isinstance(announcement, dict):
        raise ValueError("config.json 的 announcement 必须是对象。")
    announcement["read"] = bool(read)
    _write_config(config)


def set_window_title(title):
    config = load_config()
    window = config.setdefault("window", {})
    if not isinstance(window, dict):
        raise ValueError("config.json 的 window 必须是对象。")
    window["title"] = title
    _write_config(config)


def _write_config(config):
    temporary_path = CONFIG_PATH.with_suffix(".json.tmp")
    try:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as config_file:
            json.dump(config, config_file, ensure_ascii=False, indent=2)
            config_file.write("\n")
        os.replace(temporary_path, CONFIG_PATH)
    except OSError as error:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise OSError(f"无法写入配置文件 {CONFIG_PATH}: {error}") from error
