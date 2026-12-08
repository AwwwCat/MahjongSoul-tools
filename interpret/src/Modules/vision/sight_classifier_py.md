# sight_classifier.py

## 1. 职责

封装本地 sight/Hugging Face 图像分类模型，对牌面裁剪图执行多旋转批量推理并输出统一牌标签。

## 2. 依赖与输入

延迟依赖 PyTorch、Transformers、OpenCV、配置与模板模块的表面预处理、空白检测。输入为牌面 BGR 数组及每张牌允许的旋转角度。

## 3. 执行流程

1. 首次创建分类器时优先检查本地 model.onnx，存在则创建 OnnxSightModel，不导入 PyTorch/Transformers；status 报告 runtime=onnxruntime、实际 device 和 device_fallback。仅开发环境尚未导出 ONNX 时保留原 PyTorch 路径。
2. `classify_many()` 为每个牌面和角度生成 RGB 请求。
3. 按批交给 ONNX 后端或原 PyTorch 后端，取 softmax 概率并保留每个类别、每个角度的最高分。
4. 对每张牌排序，转换模型标签，修正易混的“西/白”字牌，并按置信度阈值决定是否接受。模型候选为白板时，还必须通过与模板相同的牌面归一化、空白检查；否则返回 `label=None`、`reason=nonblank_white_candidate`，保留分数与候选用于诊断。
5. 仅原始结果为 low_sight_confidence 时，尝试把已通过实体牌面几何检查的裁片按允许方向旋正、用白色四边形透视矫正为 48×72，再推理一次（禁止递归重试）。只有重试通过原阈值且标签与原始候选一致才采用，已接受结果不改，白板拒绝不走此回退。不降低置信阈值、不对桌布进行强行拉伸。
6. 返回标签、候选、分数、margin、方向和拒绝原因；采用矫正重试时标记 rectified_retry。

## 4. 重要接口与变量

`_tile_label()` 把模型标签映射到项目牌记法；`_correct_honor_label()` 通过中心暗亮比例纠正西风和白板；`is_blank_face(normalize_face(...))` 拒绝带明显字形或遮挡的白板候选。`SightTileClassifier.status` 提供模型与设备信息。

## 5. 调用关系

`MahjongVision.__init__()` 在后端为 `sight` 或 `hybrid` 时创建本类，识别时调用 `classify_many()` 并接收结果字典；混合后端仅提交稳定且模板失败的牌河、副露裁片。

## 6. 约束与边界

模型必须已下载到 `models/sight`；默认优先系统可用 CUDA，ONNX 路径在运行库缺失、初始化或执行失败时回退 CPU。发布包只带 ONNX 权重和轻量推理接口，不带 CUDA 或 PyTorch。低置信度或白板证据不满足要求时不直接接受。推理批量大小和阈值来自视觉配置。模型分数不是实体牌存在的证据，牌河连续性和牌体证据由上层先检查。
