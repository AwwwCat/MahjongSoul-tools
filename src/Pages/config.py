import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QSettings

if __package__ == "Pages":
    from runtime_paths import PROJECT_ROOT
else:
    from ..runtime_paths import PROJECT_ROOT

CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_APP_NAME = "雀魂小工具箱"
DEFAULT_VERSION = "0.2.0"
DEFAULT_WINDOW_TITLE = "雀魂麻將"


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


def app_name():
    application = load_config().get("application", {})
    name = application.get("name") if isinstance(application, dict) else None
    return name.strip() if isinstance(name, str) and name.strip() else DEFAULT_APP_NAME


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


def _window_settings():
    settings = QSettings(str(CONFIG_PATH.with_name("settings.ini")), QSettings.Format.IniFormat)
    if settings.status() != QSettings.Status.NoError:
        raise OSError("无法读取 settings.ini，请检查格式和权限。")
    return settings


def window_title():
    settings = _window_settings()
    if settings.contains("window/title"):
        title = settings.value("window/title")
        return title if isinstance(title, str) and title.strip() else DEFAULT_WINDOW_TITLE

    # Older releases stored the selected title in config.json.
    window = load_config().get("window", {})
    title = window.get("title") if isinstance(window, dict) else None
    if not isinstance(title, str) or not title.strip():
        title = DEFAULT_WINDOW_TITLE
    try:
        set_window_title(title)
    except OSError:
        # A read-only installation can still use the previous selection.
        logging.getLogger(__name__).warning("无法将窗口名写入 settings.ini，将沿用当前窗口名。")
    return title


def set_window_title(title):
    if not isinstance(title, str) or not title.strip():
        raise ValueError("窗口名不能为空。")
    settings = _window_settings()
    settings.setValue("window/title", title)
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise OSError("无法保存窗口名，请检查 settings.ini 的写入权限。")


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
