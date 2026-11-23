"""Calibrated Mahjong Soul table and tile-body recognition."""

from .detector import MahjongVision, VisionError, VisionResult, annotate, read_image, write_image
from .templates import DEFAULT_SKIN, TILE_SKINS, TileTemplateBank, TemplateMatch

__all__ = [
    "MahjongVision",
    "DEFAULT_SKIN",
    "TILE_SKINS",
    "TemplateMatch",
    "TileTemplateBank",
    "VisionError",
    "VisionResult",
    "annotate",
    "read_image",
    "write_image",
]
