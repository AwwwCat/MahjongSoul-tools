"""鸣牌按钮观测，不包含策略或鼠标操作。"""
from dataclasses import dataclass
from pathlib import Path
import cv2
import numpy as np
from .config import PROJECT_ROOT
from .geometry import valid_scene_image


@dataclass(frozen=True)
class CallPrompt:
    pon: tuple | None
    cancel: tuple | None
    chi: tuple | None = None
    kan: tuple | None = None
    win: tuple | None = None
    riichi: tuple | None = None
    kita: tuple | None = None


class CallMatcher:
    def __init__(self, directory=None):
        directory = Path(directory) if directory is not None else PROJECT_ROOT / "resources/templates/buttons"
        self.templates = {}
        for name in ("pon", "cancel", "chi", "kan", "win", "tsumo", "riichi", "kita"):
            path = directory / f"call_{name}.png"
            if not path.exists():
                continue
            image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
            if image is None or min(image.shape) < 8 or image.std() < 5:
                raise ValueError(f"无效鸣牌按钮模板：{path.name}")
            self.templates[name] = image

    def match(self, image):
        if not valid_scene_image(image):
            return None
        height, width = image.shape[:2]
        reference = cv2.resize(image, (1366, 768), interpolation=cv2.INTER_AREA)
        # Three choices shift the leftmost ribbon beyond the two-choice layout.
        left, top = 400, 510
        gray = cv2.cvtColor(reference[top:640, left:1150], cv2.COLOR_BGR2GRAY)
        buttons = {}
        for name, template in self.templates.items():
            if template.shape[0] > gray.shape[0] or template.shape[1] > gray.shape[1]:
                continue
            _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED))
            patch = gray[y:y+template.shape[0], x:x+template.shape[1]]
            if score >= .92 and abs(float(patch.mean())-float(template.mean())) <= 30:
                # The glyph protrudes above the actual clickable ribbon.
                buttons[name] = (round((x+left-8)*width/1366), round((y+top+43)*height/768),
                                 round((template.shape[1]+16)*width/1366), round(20*height/768))
        if (not any(name in buttons for name in ("pon", "chi", "kan", "win", "tsumo"))
                and not (("riichi" in buttons or "kita" in buttons) and "cancel" in buttons)):
            return None
        return CallPrompt(buttons.get("pon"), buttons.get("cancel"), buttons.get("chi"), buttons.get("kan"),
                          buttons.get("win") or buttons.get("tsumo"), buttons.get("riichi"), buttons.get("kita"))


