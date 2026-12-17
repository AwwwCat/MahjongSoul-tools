# export_yolo.py

在 yolo 训练环境执行，将用户自己训练的 best.pt 导出到工具箱 models/yolo；拒绝已有输出目录或测试参考文件，不覆盖原权重。输入为权重、可信训练项目目录和 tests/output 下参考输出路径；训练目录加入导入路径，以加载 checkpoint 中的整牌预处理类。

依赖开发/导出环境的 PyTorch、Ultralytics、ONNX、Pillow 和 NumPy。检查为分类任务，类别须为 37 牌加 unknown；网络转 float32、CPU、eval。包装 forward 只输出原概率，固定 224 输入、动态 batch、opset17、旧导出器，无外部权重文件。ONNX checker 检查结构；保存类别 config.json、整牌预处理清单和 checkpoint SHA256。使用现有三张模板和训练预处理保存 PyTorch 输入/输出到独立 npz，供工具箱 CPU Runtime 比较数值等价。

导出本身不证明麻将准确率，也不执行鼠标或采集。浮点 ONNX 约 6.3MB，源半精度 best.pt 约3.3MB，未做量化。原训练权重仅只读保留。
