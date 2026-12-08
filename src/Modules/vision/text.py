"""Small, local CTC reader for fixed settlement text crops."""

from collections import OrderedDict
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np

from .config import PROJECT_ROOT


class TextReader:
    def __init__(self, directory=None):
        import onnxruntime as ort

        directory = Path(directory) if directory is not None else PROJECT_ROOT/"models/ocr"
        manifest = json.loads((directory/"manifest.json").read_text(encoding="utf-8"))
        model = directory/manifest["model"]
        if hashlib.sha256(model.read_bytes()).hexdigest() != manifest["model_sha256"]:
            raise ValueError("结算文字模型校验失败。")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0].name
        self._characters = ["", *self._session.get_modelmeta().custom_metadata_map["character"].splitlines(), " "]
        self._cache = OrderedDict()

    def read(self, image):
        if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
            raise ValueError("文字输入必须是非空 BGR 图像。")
        key = (image.shape, hashlib.sha256(image.tobytes()).digest())
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        height, width = image.shape[:2]
        resized_width = max(1, math.ceil(48*width/height))
        if resized_width > 1600:
            raise ValueError("文字区域过宽。")
        tensor = np.zeros((1, 3, 48, max(320, resized_width)), np.float32)
        tensor[0, :, :, :resized_width] = cv2.resize(image, (resized_width, 48)).transpose(2, 0, 1)/127.5-1
        output = self._session.run(None, {self._input: tensor})[0][0]
        if output.shape[1] != len(self._characters):
            raise ValueError("文字模型和字典不一致。")
        indices = output.argmax(axis=1)
        chosen = [i for i, value in enumerate(indices) if value and (i == 0 or value != indices[i-1])]
        result = ("".join(self._characters[indices[i]] for i in chosen),
                  float(output.max(axis=1)[chosen].mean()) if chosen else 0.0)
        self._cache[key] = result
        while len(self._cache) > 32:
            self._cache.popitem(last=False)
        return result
