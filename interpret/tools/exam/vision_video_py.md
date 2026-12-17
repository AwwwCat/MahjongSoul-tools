# vision_video.py

## 职责、依赖与输入

以指定采样帧率回放完整对局视频，测试视觉模块连续帧路径，默认仅输出牌面变化 JSONL 和性能汇总。依赖 OpenCV、NumPy、标准库及 `MahjongVision`，不执行分析与控制。

## 执行流程

1. 解析视频路径、`--fps`（默认 5）、`--output`，校验帧率为有限正数且不超过源帧率。
2. 打开视频，按可选 `--backend` 覆盖本进程分类后端，计时初始化视觉实例。
3. 顺序解码，以源帧率选取采样帧。默认按视频时间等待，模拟真实采集间隔；`--unpaced` 用于尽快处理，但未知牌重试仍按实际秒数计时，启用定时刷新时也使用实际秒数。
4. 默认调用 `recognize(..., incremental=True)`，用 `--no-incremental` 关闭复用供基线比较。启用 `--state-tracking` 后与实机采集共用 regions_for_players，确认三麻空位后跳过空位的牌河和副露，并读取其余三个座位的拔北区。
5. `tile_state()` 提取各区牌名列表，牌河优先按槽位排序。`state_changes()` 与上一采样帧比较，只在列表变化时将相应区域写入 `<视频名>.jsonl`，不因分数、分类来源或牌框抖动本身写日志。未知牌用 `null` 表示，消失的区域用空列表表示；这是视觉变化，不代表已经验证的对局事件。
6. `--verbose-frames` 可恢复完整逐帧结果，专供调试。无论日志模式，所有实际执行牌面识别的采样帧参与耗时统计；场景不明的暂停帧另计suspended_frames；汇总包含 `log_mode`、`log_records`，以及初始化、均值、P95、最大耗时、首次模型帧耗时和超过采样间隔的帧数。
7. 无论成功或异常，`finally` 释放视频句柄。

## 调用关系与边界

从项目根目录执行 `python -m tools.exam.vision_video 视频路径`。默认输出 `tests/output/vision-video`，重跑同名视频更新对应测试结果。模型与视频解码异常直接报告。命名数量不代表正确率：没有逐牌真值时只验证执行与性能。真实等待、解码、日志写入和模型加载时间不计入每帧视觉耗时，初始化单独列出。未启用--state-tracking时日志仍为原始视觉变化；启用后另附状态事件及等待原因。

--backend 与检测器共用 CLASSIFIER_BACKENDS，可选 template、hybrid、model 和 yolo。


## v0.2.011 职责与接口更新

新增 --state-tracking 使用同一 SceneObserver、TableTracker 和历史冻结接口，场景时间以视频时间传入，换局清理状态。非对局帧计入 suspended_frames，不送牌面识别。--seconds 可限制测试长度，必须为正数；不传则处理完整视频。--backend yolo 为严格纯模型，template_calls 应为零。输出带状态事件、pending、处理帧与暂停帧统计，不以已分类比例宣称准确率。

报告直接记录检测器使用的后端名称。

--state-tracking 采用 TRACKED_REGIONS，包含十个必需牌区与宝牌指示牌。识别前调用 prepare_frame，若换局或尺寸改变则重置视觉缓存，再传入可复用的牌区。
