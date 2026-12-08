# sight_onnx.py

## 职责、依赖与输入

为现有 sight 单牌分类模型提供 ONNX Runtime 推理，发布包不依赖 PyTorch、Transformers 或随包 CUDA。输入为本地模型目录、auto/cpu/cuda 设备偏好和 RGB 裁片批次。依赖 ONNX Runtime、NumPy、Pillow 及标准库；不下载模型或运行库。

## 执行流程

1. 读取 config.json 的标签和 preprocessor_config.json 的图像参数。会话固定使用 2 个内部线程和 1 个会话间线程。
2. CPU 模式直接创建 CPU 会话。auto/cuda 模式先检查运行库是否提供 CUDA 接口；Windows 从 CUDA_PATH、CUDNN_PATH 对应 bin 目录及 PATH 中已有的绝对目录注册 DLL 搜索路径，保持句柄随模型对象存活。注册失败记录 debug 信息后继续尝试其余路径。
3. Windows 预检查系统 cudart、cuBLAS、cuDNN 9 是否可加载。缺少其中之一就直接使用 CPU；已安装的兼容库才交由 preload_dlls 加载，不复制库也不安装依赖。
4. CUDA 会话初始化失败时显式重新创建 CPU 会话。即使 Runtime 自行拒绝 CUDA，也按实际 get_providers 结果记录设备和 fallback_reason，不把接口存在等同于 GPU 可用。
5. preprocess 用 Pillow 按原配置双线性缩放，再以 float32 做 rescale、均值/标准差归一化，输出连续 NCHW 数组。标准差必须为正。
6. predict 执行批次推理并做数值稳定的 softmax。CUDA 推理期间出现 Runtime/Fail/ValueError 时将会话永久切到 CPU，并重试当前相同批次；CPU 失败继续抛出，避免吞掉损坏模型或输入错误。

## 调用与边界

SightTileClassifier 检测到 models/sight/model.onnx 时使用本类，对外牌标签、置信度、方向、空白牌防护及重试接口不变。status 报告实际设备及回退原因。OCR 仍独立固定使用 CPU。

Windows 发布环境使用 onnxruntime-gpu 1.23～1.26 的 CUDA 12 分支；需要兼容的系统 CUDA 12.8+ 与 cuDNN 9。没有它们仍能离线运行 CPU。只安装显卡驱动或 CUDA Toolkit 不保证具备完整 cuDNN。普通 CPU 版 ONNX Runtime 同样支持本类，但不会提供 GPU 接口。
