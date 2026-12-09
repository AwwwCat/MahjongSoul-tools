# yolo_classifier.py

## 职责与输入

YOLO26n 单牌分类 ONNX 推理，包含 37 种牌和 unknown，不读取整幅截图。依赖 OpenCV、NumPy、Pillow、现有 ONNX 会话与 CPU/系统 CUDA 回退机制；不依赖 Ultralytics 或 PyTorch。

## 执行顺序

YoloOnnxModel 复用 OnnxTileModel 的模型目录、设备与会话初始化，要求索引连续且标签集合完整，明确要求网络输出已为概率，防止重复 softmax。预处理按训练规则转 RGB，长边缩到 224，以 Pillow bilinear 和 Python round 计算短边，补 RGB114 灰边，float32/255，连续 NCHW。不使用 ViT 的拉伸或均值标准差。

YoloTileClassifier 校验阈值、批大小、BGR 输入与角度列表，展开各方向的单牌请求，分批执行，验证概率矩阵形状/有限值/归一化。每张牌选择整体最大置信度的方向；候选为 unknown 则返回 label=None/reason=unknown_tile；低于阈值返回 low_yolo_confidence。其余原样返回牌名、概率、差值、方向，与现有管线接口一致。不使用旧模型的西/白强改或透视重试。

## 调用与边界

classifier.py 的 create_tile_classifier 构造本类；现有 hybrid 流程仍手牌模板、牌河/副露模板失败后回退模型，单帧三张预算不变。unknown 拒识不等同于牌背几何确认，牌体/合法张数仍由原管线检查。多方向可能产生过度自信，需用新对局实测；当前 0.8 为初步门限。默认 CPU，DirectML 本轮未接入/测试。
