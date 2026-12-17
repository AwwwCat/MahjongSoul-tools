# onnx_model.py

## 职责、依赖与输入

为本地单牌分类器提供通用 ONNX Runtime 会话与设备回退。输入为模型目录及 auto/cpu/cuda/cuda:0 设备偏好；读取 config.json 的 id2label、preprocessor_config.json 和 model.onnx。依赖 ONNX Runtime 及标准库，不依赖训练框架，不下载模型或运行库。

## 执行顺序

1. OnnxSession 接收模型文件路径与设备偏好，默认自动选择。OnnxTileModel 另读取分类元数据并复用相同会话逻辑。CPU 模式跳过 CUDA 探测，使用两个内部计算线程、一个跨算子线程。
2. auto、cuda 在 Runtime 提供 CUDA 接口时优先使用显卡。Windows 注册系统 CUDA_PATH、CUDNN_PATH 与 PATH 的 DLL 目录。源码环境还检查当前 Python 包路径下的 torch/lib 和 nvidia/cudnn/bin，无需导入 torch。打包程序只使用外部系统运行库。检查 CUDA 12 和 cuDNN 9 后预加载，保留 DLL 句柄。卷积算法使用 HEURISTIC，避免每种输入尺寸首次出现时穷举测试。
3. CUDA 初始化失败时重新创建 CPU 会话；以实际 session.get_providers() 判断 device，并保留 fallback_reason，不能把静默回退报告为 GPU。
4. 单牌 predict 调用子类 preprocess，区域模型直接传入张量，二者均调用 run_tensor。CUDA 推理失败时用相同输入在 CPU 重试，CPU 错误继续上抛。每次核对会话是否已自行降级。原样返回模型输出，不自动执行 softmax。

## 接口与调用关系

YoloOnnxModel 继承本类，按训练约定实现 RGB 补边预处理并验证概率输出。preprocess 基类明确抛出 NotImplementedError，预处理由具体分类器定义。

## 约束与边界

CPU 不要求 CUDA；可选 GPU 只使用外部系统运行库，发布包不携带 CUDA/cuDNN。会话输入名从模型读取；具体形状、标签与概率合法性由分类器检查。实例用于单条识别流，不支持并发更改 provider。回退行为由 test_onnx_model.py 覆盖，真实模型另做离线验证。
