# export_sight.py

## 职责、依赖与输入

将 models/sight 原有 ViT 权重导出为同目录 model.onnx，不训练、不量化、不改原始模型。依赖开发环境的 PyTorch、Transformers、ONNX、ONNX Runtime、OpenCV、NumPy；导出工具不进入运行包。验证样本复用现有 lucky-cat 一万与红中模板。

## 执行流程

1. 已有 model.onnx 时拒绝覆盖，保留用户文件。只从本地加载处理器与模型，采用 eager attention 和 eval 模式。
2. 读取两张模板并转 RGB，由原处理器生成输入，包装网络只返回 logits。
3. 在模型目录内建立独立临时目录，导出 opset 17、固定三通道 224×224、动态批次、无外置权重文件的 ONNX。使用旧导出路径以适配当前 ViT，不需要额外 onnxscript。
4. ONNX checker 检查结构；CPU Runtime 与 PyTorch 逐项对比 logits（atol=1e-4、rtol=1e-3），新 NumPy/Pillow 预处理与原处理器以 atol=1e-6 比较。
5. 单独用批次 1 验证动态批次。全部通过后才以独占创建方式复制到最终路径并打印最大误差，避免临时目录的 Windows 私有 ACL 随移动保留。复制失败删除本次创建的残缺文件。临时目录自动释放，原始 safetensors 保留供开发；不覆盖已有文件。

## 调用与约束

从根目录执行 python -m tools.export_sight。build.py 在 ONNX 缺失时自动调用。校验范围为导出数值等价与批次兼容，不等于整局识别准确率验证；不控制真实游戏。
