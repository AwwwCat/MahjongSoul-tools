import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

if __package__ == "Pages":
    from runtime_paths import PROJECT_ROOT
else:
    from ..runtime_paths import PROJECT_ROOT

CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_VERSION = "0.2.0"


def load_config():
    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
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
    config = load_config()
    group = config.setdefault(section, {})
    if not isinstance(group, dict):
        raise ValueError(f"config.json 的 {section} 必须是对象。")
    group[key] = value
    updated = json.dumps(config, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    temporary_path = None
    try:
        with NamedTemporaryFile("w", dir=CONFIG_PATH.parent, prefix=CONFIG_PATH.name + ".",
                                suffix=".tmp", encoding="utf-8", newline="\n", delete=False) as config_file:
            temporary_path = Path(config_file.name)
            config_file.write(updated)
        os.replace(temporary_path, CONFIG_PATH)
    except OSError as error:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise OSError(f"无法写入配置文件 {CONFIG_PATH}: {error}") from error
