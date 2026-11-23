import argparse
import json
from datetime import datetime
from pathlib import Path

from .detector import MahjongVision, annotate, read_image, write_image
from .templates import DEFAULT_SKIN, TILE_SKINS


def main():
    parser = argparse.ArgumentParser(description="Detect Mahjong Soul tiles in a screenshot.")
    parser.add_argument("image", type=Path, help="Path to a Mahjong Soul screenshot.")
    parser.add_argument(
        "--skin",
        choices=tuple(TILE_SKINS),
        default=DEFAULT_SKIN,
        help="Tile skin template set to use.",
    )
    parser.add_argument("--templates", type=Path, help="Directory of labeled tile PNG templates.")
    parser.add_argument(
        "--log-file",
        type=Path,
        default=Path("logs/vision/recognition.jsonl"),
        help="Append full recognition results to this JSON Lines file.",
    )
    parser.add_argument("--debug-output", type=Path, help="Optional path for the annotated screenshot.")
    arguments = parser.parse_args()

    image = read_image(arguments.image)
    result = MahjongVision(arguments.templates, skin=arguments.skin).recognize(image)
    payload = {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "image": str(arguments.image),
        "result": result.as_dict(),
    }
    arguments.log_file.parent.mkdir(parents=True, exist_ok=True)
    with arguments.log_file.open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")

    labeled = sum(
        tile["label"] is not None
        for region in result.regions.values()
        for tile in region["tiles"]
    )
    print(
        f"识别完成：牌肤 {TILE_SKINS[result.template_bank['skin']]}，"
        f"检测 {result.tile_count} 张牌体，成功命名 {labeled} 张。"
    )
    print(f"详细结果：{arguments.log_file}")
    if arguments.debug_output:
        write_image(arguments.debug_output, annotate(image, result))


if __name__ == "__main__":
    main()
