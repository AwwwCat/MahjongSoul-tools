# pipeline.py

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

默认日志改为 analysis.table_log.TableEventLog，输出 logs/table 下的四家出牌、吃碰杠及读数变化，不再默认创建策略日志。既有 strategy_log 注入参数名保留，仍支持显式对象或 False 关闭，避免破坏调用方；外部显式注入旧策略日志时沿用原接口。记录以视觉变化为证据，不把建议或点击当成出牌成功。
