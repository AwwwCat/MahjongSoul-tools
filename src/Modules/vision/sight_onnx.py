"""Local ViT inference with optional system CUDA and a CPU fallback."""

import json
import logging
import os
import ctypes
from pathlib import Path

import numpy as np
from PIL import Image


LOGGER = logging.getLogger(__name__)


class OnnxSightModel:
    def __init__(self, directory, device="auto"):
        import onnxruntime as ort

        if device not in ("auto", "cpu", "cuda", "cuda:0"):
            raise ValueError("sight_device 必须是 auto、cpu 或 cuda。")
        directory = Path(directory)
        self.preprocessing = json.loads((directory/"preprocessor_config.json").read_text(encoding="utf-8"))
        config = json.loads((directory/"config.json").read_text(encoding="utf-8"))
        self.labels = {int(key): str(value) for key, value in config["id2label"].items()}
        self._dll_handles = []
        self.fallback_reason = None
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        providers = ["CPUExecutionProvider"]
        if device != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers():
            if os.name == "nt":
                directories = set()
                for name, value in os.environ.items():
                    if name.upper().startswith(("CUDA_PATH", "CUDNN_PATH")):
                        for suffix in ("bin", "bin/x64"):
                            directories.add(Path(value)/suffix)
                directories.update(Path(value) for value in os.environ.get("PATH", "").split(os.pathsep) if value)
                for path in directories:
                    if path.is_absolute() and path.is_dir():
                        try:
                            self._dll_handles.append(os.add_dll_directory(str(path)))
                        except OSError as error:
                            LOGGER.debug("无法注册系统 DLL 目录 %s：%s", path, error)
            if self._system_cuda_ready():
                # Uses already installed external runtimes; never downloads DLLs.
                try:
                    if hasattr(ort, "preload_dlls"):
                        ort.preload_dlls(cuda=True, cudnn=True, msvc=False)
                    providers.insert(0, "CUDAExecutionProvider")
                except (OSError, RuntimeError) as error:
                    self.fallback_reason = str(error)
        errors = (RuntimeError, ValueError, ort.capi.onnxruntime_pybind11_state.Fail,
                  ort.capi.onnxruntime_pybind11_state.RuntimeException)
        self._runtime_errors = errors
        try:
            self.session = ort.InferenceSession(str(directory/"model.onnx"), sess_options=options, providers=providers)
        except errors as error:
            if len(providers) == 1:
                raise
            self.fallback_reason = str(error)
            LOGGER.warning("CUDA 初始化失败，单牌分类切换 CPU：%s", error)
            self.session = ort.InferenceSession(str(directory/"model.onnx"), sess_options=options,
                                                providers=["CPUExecutionProvider"])
        self.device = "cuda" if "CUDAExecutionProvider" in self.session.get_providers() else "cpu"
        if device != "cpu" and self.device == "cpu" and self.fallback_reason is None:
            self.fallback_reason = "CUDA provider or compatible system CUDA/cuDNN unavailable"
        self.input_name = self.session.get_inputs()[0].name

    def _system_cuda_ready(self):
        if os.name != "nt":
            return True
        self._cuda_libraries = []
        try:
            for name in ("cudart64_12.dll", "cublas64_12.dll", "cublasLt64_12.dll", "cudnn64_9.dll"):
                self._cuda_libraries.append(ctypes.WinDLL(name))
        except OSError as error:
            self.fallback_reason = f"System CUDA/cuDNN unavailable: {error}"
            return False
        return True

    def preprocess(self, images):
        config = self.preprocessing
        tensors = []
        for image in images:
            value = Image.fromarray(image)
            if config.get("do_resize", True):
                size = config["size"]
                value = value.resize((size["width"], size["height"]), resample=config.get("resample", 2))
            value = np.asarray(value, dtype=np.float32)
            if config.get("do_rescale", True):
                value = value*config.get("rescale_factor", 1/255)
            if config.get("do_normalize", True):
                mean = np.asarray(config["image_mean"], dtype=np.float32)
                std = np.asarray(config["image_std"], dtype=np.float32)
                if np.any(std <= 0):
                    raise ValueError("模型 image_std 必须大于 0。")
                value = (value-mean)/std
            tensors.append(value.transpose(2, 0, 1))
        return np.ascontiguousarray(tensors, dtype=np.float32)

    def predict(self, images):
        tensor = self.preprocess(images)
        try:
            logits = self.session.run(None, {self.input_name: tensor})[0]
        except self._runtime_errors as error:
            if self.device == "cpu":
                raise
            LOGGER.warning("CUDA 推理失败，单牌分类切换 CPU：%s", error)
            self.session.set_providers(["CPUExecutionProvider"])
            self.device = "cpu"
            self.fallback_reason = str(error)
            logits = self.session.run(None, {self.input_name: tensor})[0]
        logits = logits-logits.max(axis=-1, keepdims=True)
        probabilities = np.exp(logits)
        return probabilities/probabilities.sum(axis=-1, keepdims=True)

