"""Local ONNX inference with optional system CUDA and a CPU fallback."""

import json
import logging
import os
import ctypes
import site
import sys
from pathlib import Path

LOGGER = logging.getLogger(__name__)


class OnnxSession:
    """One model, with independent CUDA initialization and CPU recovery."""

    def __init__(self, path, device="auto"):
        import onnxruntime as ort

        if device not in ("auto", "cpu", "cuda", "cuda:0"):
            raise ValueError("模型设备必须是 auto、cpu 或 cuda。")
        self.path = Path(path)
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
                        for suffix in ("", "bin", "bin/x64"):
                            directories.add(Path(value)/suffix)
                if not getattr(sys, "frozen", False):
                    # Reuse DLLs already installed in this Python environment.
                    # No torch import or bundled CUDA libraries are needed.
                    for root in site.getsitepackages():
                        directories.add(Path(root)/"torch/lib")
                        directories.add(Path(root)/"nvidia/cudnn/bin")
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
                    # Avoid benchmarking convolutions for every new tile batch size.
                    providers.insert(0, ("CUDAExecutionProvider", {"cudnn_conv_algo_search": "HEURISTIC"}))
                except (OSError, RuntimeError) as error:
                    self.fallback_reason = str(error)
        errors = (RuntimeError, ValueError, ort.capi.onnxruntime_pybind11_state.Fail,
                  ort.capi.onnxruntime_pybind11_state.RuntimeException)
        self._runtime_errors = errors
        try:
            self.session = ort.InferenceSession(str(self.path), sess_options=options, providers=providers)
        except errors as error:
            if len(providers) == 1:
                raise
            self.fallback_reason = str(error)
            LOGGER.warning("CUDA 初始化失败，%s 切换 CPU：%s", self.path.name, error)
            self.session = ort.InferenceSession(str(self.path), sess_options=options,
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

    def run_tensor(self, tensor):
        try:
            output = self.session.run(None, {self.input_name: tensor})[0]
        except self._runtime_errors as error:
            if self.device == "cpu":
                raise
            LOGGER.warning("CUDA 推理失败，%s 切换 CPU：%s", self.path.name, error)
            self.session.set_providers(["CPUExecutionProvider"])
            self.device = "cpu"
            self.fallback_reason = str(error)
            output = self.session.run(None, {self.input_name: tensor})[0]
        if self.device == "cuda" and "CUDAExecutionProvider" not in self.session.get_providers():
            self.device = "cpu"
            self.fallback_reason = "ONNX Runtime switched to CPU"
        return output


class OnnxTileModel(OnnxSession):
    def __init__(self, directory, device="auto"):
        directory = Path(directory)
        self.preprocessing = json.loads((directory/"preprocessor_config.json").read_text(encoding="utf-8"))
        config = json.loads((directory/"config.json").read_text(encoding="utf-8"))
        self.labels = {int(key): str(value) for key, value in config["id2label"].items()}
        super().__init__(directory/"model.onnx", device)

    def preprocess(self, images):
        """Subclasses implement preprocessing to match their training pipeline."""
        raise NotImplementedError("单牌模型必须实现对应的预处理。")

    def predict(self, images):
        return self.run_tensor(self.preprocess(images))

