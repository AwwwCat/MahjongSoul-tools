import json
import os


if __package__ == "Pages":
    from config_document import loads_config, set_config_value
    from runtime_paths import PROJECT_ROOT
else:
    from ..config_document import loads_config, set_config_value
    from ..runtime_paths import PROJECT_ROOT
CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_VERSION = "0.2.0"


def load_config():
    try:
        config = loads_config(CONFIG_PATH.read_text(encoding="utf-8"))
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
    _write_config("announcement", "read", bool(read))


def set_window_title(title):
    _write_config("window", "title", title)


def _write_config(section, key, value):
    try:
        with CONFIG_PATH.open("r", encoding="utf-8", newline="") as config_file:
            text = config_file.read()
    except FileNotFoundError:
        text = "{}\n"
    updated = set_config_value(text, section, key, value)
    temporary_path = CONFIG_PATH.with_suffix(".json.tmp")
    try:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as config_file:
            config_file.write(updated)
        os.replace(temporary_path, CONFIG_PATH)
    except OSError as error:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise OSError(f"无法写入配置文件 {CONFIG_PATH}: {error}") from error
