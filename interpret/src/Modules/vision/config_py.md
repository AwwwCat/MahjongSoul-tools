# config.py

tile_model 缺省且仅支持 yolo。YOLO 默认 yolo_device=auto、yolo_batch_size=16、yolo_confidence_threshold=0.8。

inference_device 在创建识别实例时读取根目录 settings.ini 的 [vision] device，缺省使用 config.json 的 vision.yolo_device。支持 auto、cuda、cpu，旧的 cuda:0 归一为 cuda。文件损坏时记录警告并使用配置默认值，未知设备值按自动处理。基础设置保存后正在采集的主窗口重建识别实例。

v0.2.0 路径适配：复用 runtime_paths 的项目根，源码模式读取项目目录，冻结程序读取 exe 旁的配置、模型和模板；不依赖当前工作目录或打包内部目录。

## 1. 职责

加载并合并视觉识别默认配置与根目录 `config.json` 的 `vision` 覆盖项。

## 2. 依赖与输入

依赖 JSON 和 Path。输入包括模板阈值、参考尺寸、识别后端、YOLO 模型参数、区域覆盖和牌面预处理参数。

## 3. 执行流程

1. 模块加载时定义完整 `DEFAULT_CONFIG`。
2. `load_config()` 在配置文件不存在时返回默认值。
3. 文件存在时解析并校验顶层和 `vision` 对象。
4. `_merge_config()` 合并顶层字段，并递归合并 `face_parameters`。新牌面证据参数校验类型与范围：通道下限、通道色差为 0～255，表面占比大于 0 且不超过 1，不接受布尔值或非有限值。
5. 结果保存为模块级 `VISION_CONFIG`。

## 4. 重要接口与变量

`DEFAULT_CONFIG` 是共同默认值；`region_overrides` 允许用户调整不同牌区的比例和网格；`face_parameters` 控制牌面归一化与模板评分。

## 5. 调用关系

`detector.py`、`templates.py` 和 `classifier.py` 在导入时读取 `VISION_CONFIG`。

## 6. 约束与边界

配置在模块导入时固定，修改后需重启应用。配置文件结构错误会抛出 `ValueError`，不会静默使用部分无效区域。

## 连续帧与混合分类参数

- `classifier_backend`：由 `CLASSIFIER_BACKENDS` 统一列出 `template`、`hybrid`、`model` 和 `yolo`，检测器、录像回放及实测入口共用。缺省兼容旧配置，仍为 `template`；当前根配置明确启用 `hybrid`。
- `hybrid_max_tiles_per_frame=3`：常规每帧模型最多处理的裁片张数。
- `hybrid_initial_river_limit=16`：连续采集初始校准期间允许额外复核历史弃牌时的单帧总上限，含已用常规额度。只接受非负整数。缺省、设为 0 或不超过常规上限时沿用常规额度。
- `hybrid_stable_frames=2`：进入模型前要求连续稳定的帧数。
- `hybrid_retry_seconds=1.0`：同一未知牌模型重试的最短间隔。
- `river_stable_frames=2`：新出现或变化的牌河裁片稳定后才分类和输出，模板与模型都遵守；5 FPS 下至少等待一个采样间隔。
- `temporal_difference_threshold=1.5`：32×48 BGR 缩略裁片的平均绝对像素差上限。另有变化幅度超过 24 的像素占比不超过 2% 的检查。
- `temporal_refresh_seconds=0`：默认不按时间重新分类，只在画面变化后分类；正数可启用最长有效秒数，按单调时钟计算。

上述帧数与数量由检测器校验为正整数；刷新时间为有限非负数，重试时间与像素差为有限正数。即使关闭模型，`incremental=True` 仍可复用模板结果。

## 原始牌面证据

`face_parameters.surface_min_channel=140` 要求浅色像素每个 BGR 通道达到下限；`surface_max_chroma=45` 限制最大与最小通道差；`surface_min_fraction=0.45` 要求裁片中符合条件的像素比例。检测器与模板预处理共用这些参数，先验证原始颜色，再做归一化，防止桌布被洗白。

`river_recover_missing_slots` 仅允许恢复有牌体证据但缺少轮廓的格子，不再凭后方检测框强行补满中间空格。关闭恢复后，连续性检查仍生效。

连续帧缓存新增 temporal_box_tolerance=6（参考像素）、temporal_brightness_tolerance=4（单通道整体偏移）、temporal_pixel_noise_tolerance=4（补偿后均值计算的像素噪声）。由检测器传给 TileHistory 校验；分类置信度不变，变化面积限制仍为 2%。

新增 hybrid_verify_labels，默认 ["2m", "3m", "7m"]，只接受无重复的合法牌名列表。混合模式的牌河、副露与当前高亮来牌在模板命中这些牌名时强制模型复核；空列表可关闭专项复核。置信阈值未降低，手牌模板与纯模板后端不受该名单影响。

使用标准库 json 读取 UTF-8 配置。文件缺失时合并默认值，解码失败或文档结构异常时报告错误。

混合模式下，river_match_score_threshold 和 meld_match_score_threshold 分别控制牌河与副露的模板分数下限，默认均为 0.70。检测器初始化时要求两项都是 0 到 1 的数值，不接受布尔值。基础 match_score_threshold 保持 0.55，六筒按分数处理。
