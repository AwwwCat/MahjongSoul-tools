"""Construct the local tile classifier without importing training dependencies."""

from .config import PROJECT_ROOT, VISION_CONFIG, inference_device


def create_tile_classifier(device=None):
    selected = VISION_CONFIG.get("tile_model", "yolo")
    if selected != "yolo":
        raise ValueError("vision.tile_model 仅支持 yolo。")
    from .yolo_classifier import YoloTileClassifier

    return YoloTileClassifier(
        PROJECT_ROOT / "models/yolo",
        inference_device() if device is None else device,
        threshold=VISION_CONFIG.get("yolo_confidence_threshold", 0.8),
        batch_size=VISION_CONFIG.get("yolo_batch_size", 16),
    )
