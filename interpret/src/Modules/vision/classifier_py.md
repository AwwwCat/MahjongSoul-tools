# classifier.py

## 职责、依赖与输入

提供统一的 create_tile_classifier 工厂，读取视觉配置与 PROJECT_ROOT，延迟加载本地 YOLO 单牌分类器；不导入训练依赖。

## 执行顺序与重要接口

1. 读取 vision.tile_model，缺省为 yolo；其他模型名明确报错。
2. 延迟导入 YoloTileClassifier，传入 models/yolo、调用方提供的设备偏好、yolo_confidence_threshold（默认 0.8）及 yolo_batch_size（默认 16）。未传设备时通过 inference_device 与界面和定位模型共用偏好。
3. 返回分类器，模型文件缺失、设备错误及参数错误由构造方报告，上层检测器包装为 VisionError。

## 调用关系与边界

MahjongVision 在 hybrid、model 和 yolo 模式下调用；smoke_test、dataset_crops 的可选教师建议与 yolo_toolbox 也复用入口。template 后端不创建模型。工厂不联网、不写配置、不训练或自动导出模型；修改磁盘配置需重启应用。
