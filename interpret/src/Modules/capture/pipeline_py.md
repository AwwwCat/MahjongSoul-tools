# pipeline.py

## v0.2.040 待切牌时的采样

每轮从配置间隔开始。原始手牌加摸牌数量为 2、5、8、11 或 14 时，把本轮间隔上限改为 80 毫秒。数量仅决定下一次采集时机，不能直接触发切牌。处理已超过间隔时直接拉取最新截图。正常分析引擎同时接收原始观测和状态快照，其他自定义引擎保留单参数调用。暂停、结算和鸣牌照常优先处理。

tracker.update 后把 metadata.riichi 回传给正式视觉实例，用于下一帧筛选立直牌河样本。

启动采集线程时，在创建正式 MahjongVision 后调用 enable_stream_location，沿用现有按阶段过滤和区域选择。仅传给视觉的区域参与定位与样本采集，未进入牌桌的帧不采样。自定义非 MahjongVision 工厂不需要实现此接口。

## 1. 职责

实现固定节拍的 Qt 后台采集线程，把截图、视觉识别、役满分析和控制适配串成一条流水线。

## 2. 依赖与输入

依赖 PySide6 `QThread`/`Signal`、时间函数、线程事件，以及视觉、分析和控制模块。输入为窗口句柄、间隔、可注入的采集/视觉工厂和可选区域。

## 3. 执行流程

1. `__init__()` 保存依赖并创建停止事件；控制器提供 set_hand_only 时，按分析引擎的 hand_only 同步鸣牌校验模式，避免 GUI 与实测入口的控制策略不一致。提供 set_call_evaluator 时注入分析引擎 evaluate_call，让真实鸣牌沿用同一配置和鸣牌前后评分。旧注入控制器没有这些接口时仍可使用。
2. `run()` 在线程内初始化窗口截图器和视觉识别器。
3. 每帧先给控制器 process_frame 处理结算或开局。handled 时清空分析确认，vision_result 为 None、vision_ms 为零；有明确大厅动作或 settlement 动作时额外调用可选 reset_target，防止跨局沿用目标，普通场景等待不清空目标。其他帧正常识别、observe_vision 后分析。
4. 识别后调用可选 process_reactions：碰提示稳定时先响应，重置切牌分析并返回响应状态，不在鸣牌提示上点击手牌。无提示时走正常分析。已确认且有切牌才执行；普通注入控制器只收新决策，真实鼠标控制器允许在冷却期后重试确认结果，并自行去重。
5. 无论是否确认都发送 PipelineUpdate。切场黑帧 CapturePending 只重置分析并发 capture_waiting，恢复后继续，不永久关闭鼠标；无新画面时不分析、不动作。其他异常仍禁用控制、清除分析并发 stage_error。stop 设置停止事件并立即取消鼠标，防止等待线程时旧动作继续。
6. 使用停止事件等待剩余间隔，退出循环。

每帧构建 PipelineUpdate 后、发信号前调用 StrategyLog.record，把已计算建议、真实控制结果和可选 strategy_state 快照写入中文文件及终端摘要。默认新建 logs/strategy 的会话文件；strategy_log 可注入对象，传 False 可禁用日志用于隔离测试。初始化或处理异常在原有 stage_error 去重分支记录 error。日志通道的文件错误通过 capture_waiting 报告，不改变控制策略或启停。

## 4. 重要接口与变量

`set_analysis` 用锁排队完整新分析器，多次更新保留最新快照；run 每帧截图前原子取出并替换，同时把 hand_only 和鸣牌回调绑定到新引擎。GUI 线程不直接修改工作线程的分析状态，更新不重新加载视觉模型。

`PipelineUpdate` 是不可变帧结果；`CapturePipeline` 管线程生命周期、错误去重和节拍。`vision_regions` 控制识别区域；仅自家牌分析模式的调用方同时选中自家三牌区和四家牌河，后者只供鸣牌来牌跟踪，不进入切牌完整性校验。

## 5. 调用关系

`Pages.main_page` 创建并连接本线程；线程内部调用 `WindowCapture`、`MahjongVision`、`AnalysisEngine` 和 `ControlAdapter`。

## 6. 约束与边界

同一阶段的连续相同错误只发送一次；停止依靠 `Event`，GUI 调用前应等待线程结束。默认每 200 ms 处理一次；当处理超过间隔时直接进入下一轮，不积压历史截图。模型初始化和首次 CUDA 推理可能较慢。重新启动管线会重建视觉历史。

## v0.2.004 读牌日志

默认日志为 analysis.table_log.TableEventLog，在 logs/table 下记录人数、立直、出牌、吃碰杠及读数变化。既有 strategy_log 注入参数名保留，仍支持显式对象或 False 关闭。

场景确认后，管线调用 tracker.prepare_frame 更新人数，再按 regions_for_players 选择本帧牌区。三麻向 regions_for_players 传入 tracker.empty_seat，只排除实际空位。场景短时不可见时保留上一快照的立直状态并标记不可操作。三麻或人数待确认时仍可观察和记录，但跳过鸣牌反应、切牌分析与执行。四麻按原流程处理。


## v0.2.011 职责与接口更新

正式执行顺序调整为截图 → SceneObserver 场景观测 → TableTracker 牌局状态 → 分析 → 控制。中央观测及结算识别与鼠标开关无关；未知、设置或暂停场景保留旧 table_state，但 ready=False，不执行分析。PipelineUpdate 新增 table_state 和 raw_vision_result，原 vision_result 在牌桌上为确认后的兼容快照。中途接入两帧建立整桌基准，正式采集增加 dora。已确认小局结算仅一次清状态；request_calibration 通过线程事件发起显式校准，不直接跨线程改数据。旧测试替身未声明 supports_state_tracking 时沿用兼容流程。

明确结算时同时重置TableTracker与视觉时序缓存（reset_tracking），释放上一小局的冻结历史和来牌跟踪；已加载模型继续复用。

request_calibration可传非空区域列表：在线程锁保护下合并重复局部请求，全桌请求优先；由工作线程消费后调用状态校准、清理视觉时序缓存与分析确认，避免GUI线程直接更改牌局内存。

## 采集与状态同步

_bind_analysis 同时用于初始化和帧间切换，同步仅手牌模式和鸣牌评估回调。追踪模式在进入帧循环前确定区域，默认使用 TRACKED_REGIONS，自定义列表补齐宝牌并去重。

识别前先调用 TableTracker.prepare_frame，再把仍可使用的历史传给视觉。分辨率变化清理视觉时序与分析确认进度。明确结算或确认换局时，_reset_round_consumers 还会重置上局分析目标和控制器的来牌、切牌记录，保留鼠标许可。

## v0.2.021 友人场自动开局

每帧读取控制器 friendly_start_active，仅为 True 时给 SceneObserver.observe 传入友人场快速识别标志。未提供该属性的控制器默认关闭。管线不自行选择按钮，也不更改牌桌采集频率。
