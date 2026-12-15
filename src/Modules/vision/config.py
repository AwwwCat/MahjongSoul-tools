import json
import logging
from configparser import ConfigParser, Error as ConfigError

if __package__.startswith("Modules"):
    from runtime_paths import PROJECT_ROOT
else:
    from ...runtime_paths import PROJECT_ROOT

CONFIG_PATH = PROJECT_ROOT / "config.json"
CLASSIFIER_BACKENDS = ("template", "hybrid", "model", "yolo")

DEFAULT_CONFIG = {
    "match_score_threshold": 0.55,
    "minimum_match_margin": 0.035,
    "template_rotations": [0, 90, 180, 270],
    "reference_size": [1366, 768],
    "aspect_tolerance": 0.01,
    "body_saturation_max": 100,
    "body_value_min": 145,
    "fallback_body_value_min": 120,
    "meld_minimum_fill": 0.3,
    "classifier_backend": "template",
    "hybrid_max_tiles_per_frame": 3,
    "hybrid_stable_frames": 2,
    "hybrid_retry_seconds": 1.0,
    "hybrid_verify_labels": ["2m", "3m", "7m"],
    "temporal_difference_threshold": 1.5,
    "temporal_refresh_seconds": 0,
    "temporal_box_tolerance": 6,
    "temporal_brightness_tolerance": 4,
    "temporal_pixel_noise_tolerance": 4,
    "river_match_score_threshold": 0.70,
    "meld_match_score_threshold": 0.70,
    "tile_model": "yolo",
    "yolo_device": "auto",
    "yolo_batch_size": 16,
    "yolo_confidence_threshold": 0.8,
    "river_recover_missing_slots": True,
    "river_stable_frames": 2,
    "region_overrides": {},
    "face_parameters": {
        "surface_min_channel": 140,
        "surface_max_chroma": 45,
        "surface_min_fraction": 0.45,
        "background_percentile": 85,
        "minimum_background": 64,
        "minimum_crop_side": 8,
        "white_min_channel": 0.94,
        "fallback_white_min_channel": 0.84,
        "polygon_epsilon": 0.03,
        "minimum_area_fraction": 0.2,
        "fallback_minimum_area_fraction": 0.5,
        "warp_size": [40, 60],
        "face_trim": 3,
        "glyph_min_channel": 0.7,
        "blank_ink_min_channel": 0.96,
        "blank_max_ink_fraction": 0.01,
        "glyph_size": [30, 50],
        "glyph_padding": 2,
        "blur_kernel": [3, 3],
        "blur_sigma": 1.0,
        "ink_offset": 0.15,
        "ink_contrast": 0.45,
        "red_contrast": 0.3,
        "green_contrast": 0.2,
        "correlation_weight": 0.65,
        "mse_weight": 0.35,
        "mse_scale": 6.0,
        "constant_mse_scale": 5.0,
    },
}


def _merge_config(overrides):
    if not isinstance(overrides, dict):
        raise ValueError("config.json 的 vision 必须是对象。")
    config = {**DEFAULT_CONFIG, **overrides}
    face_parameters = overrides.get("face_parameters", {})
    if not isinstance(face_parameters, dict):
        raise ValueError("config.json 的 vision.face_parameters 必须是对象。")
    config["face_parameters"] = {
        **DEFAULT_CONFIG["face_parameters"],
        **face_parameters,
    }
    for key, maximum in (
        ("surface_min_channel", 255), ("surface_max_chroma", 255),
        ("surface_min_fraction", 1),
    ):
        value = config["face_parameters"][key]
        if (
            isinstance(value, bool) or not isinstance(value, (int, float))
            or not 0 <= value <= maximum
            or (key == "surface_min_fraction" and value == 0)
        ):
            raise ValueError(f"vision.face_parameters.{key} 超出有效范围。")
    region_overrides = overrides.get("region_overrides", {})
    if not isinstance(region_overrides, dict):
        raise ValueError("config.json 的 vision.region_overrides 必须是对象。")
    config["region_overrides"] = region_overrides
    return config


def load_config():
    try:
        document = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _merge_config({})
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取配置文件 {CONFIG_PATH}: {error}") from error
    if not isinstance(document, dict):
        raise ValueError("config.json 顶层必须是对象。")
    return _merge_config(document.get("vision", {}))


VISION_CONFIG = load_config()


def inference_device(settings_path=None):
    """Read the same saved preference for the GUI and command-line capture."""
    path = settings_path or PROJECT_ROOT / "settings.ini"
    store = ConfigParser(interpolation=None)
    try:
        with open(path, encoding="utf-8-sig") as stream:
            store.read_file(stream)
    except FileNotFoundError:
        pass
    except (ConfigError, OSError, UnicodeError) as error:
        logging.getLogger(__name__).warning("无法读取识别设备设置，使用配置默认值：%s", error)
        store.clear()
    value = store.get("vision", "device", fallback=VISION_CONFIG.get("yolo_device", "auto"))
    if value == "cuda:0":
        return "cuda"
    if value not in ("cpu", "auto", "cuda"):
        logging.getLogger(__name__).warning("无效识别设备 %r，改为自动选择", value)
        return "auto"
    return value
