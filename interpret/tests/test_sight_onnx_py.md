# test_sight_onnx.py

## 职责、依赖与输入

使用 unittest、Mock、NumPy 和极小模型元数据验证 ONNX 单牌推理的 CPU/GPU 回退。临时文件仅位于 tests/output，测试后自动清理。Runtime 与会话均为替身，不要求显卡，不启动截图或鼠标。

## 执行顺序与断言

1. setUp 创建 2×2 图像参数、两类标签和默认 CPU 会话，记录模拟 Runtime 调用。
2. 无 CUDA 接口时直接用 CPU，验证白图归一化为全 1、softmax 归一化及分类方向。
3. CUDA 初始化报错时用 CPU 重新创建，保留失败原因。
4. Runtime 静默拒绝 CUDA 时以真实会话 provider 判断 CPU，不能误报 GPU。
5. CUDA 执行报错时切为 CPU，重试相同输入并返回有效结果。
6. 用户显式指定 CPU 时不预加载 CUDA；CUDA 接口存在但系统运行库缺失时也直接用 CPU，仍可预测。

## 约束

与冻结 exe 的实际 CPU/外部 CUDA 冒烟测试互补；替身测试不证明真实驱动或 DLL 可用。模型数值等价由导出工具和真实模板回归另行验证。
