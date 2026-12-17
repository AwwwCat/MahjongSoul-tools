# live_game.py

## 职责与依赖

大厅定位直接使用 vision.lobby.LobbyMatcher，窗口目标由 configured_window_title 从 settings.ini 读取。

使用正式 CapturePipeline 做限时友人场测试，区分发送动作与画面确认。依赖 Win32 采集、Qt、OpenCV、NumPy、控制器、分析和视觉模块，不实现另一套打牌策略。

## 输入与执行顺序

1. 命令行要求新输出目录，支持人数、时长、后端、--hand-only、--target 和显式 --execute；默认不操作鼠标。--target 仅本次把指定目标设为 100、其他设零；normal 将全部役满偏好设零，用现有普通向听分支单测和牌。均不写用户设置；默认读取保存的追求率。

`--no-auto-start` 临时关闭自动开局以验证小局仍确认、整局保留；应从已存在的友人牌桌开始。检测到整局阶段且未开自动开局时不点击并结束实测。`--continue-after-win` 让测试越过和牌动画继续观察结算，其余默认行为保持。
2. 初始化 DPI、Qt 和目标窗口。执行模式先只读截取当前画面，必须匹配友人场标记，或由 LobbyMatcher 确认大厅友人入口/友人场/创建/房间页，否则拒绝启用；不会在段位桌测试。
3. 创建记录采集器，仅保留最近三帧。临时设置友人房、指定人数、自动补电脑，创建 FriendlyTestControl 与正式分析引擎。始终识别四家牌河与副露；仅手牌模式只限制分析使用自家牌，管线同步模式与吃碰收益回调。
4. FriendlyTestControl 每次桌面鸣牌和切牌都要求匹配“友人场·四人”前缀，仍必须同时证明友人场与四人人数，允许东风/半庄/一局后缀变化。已经进入牌桌但标记暂时不可见时只等待；实际见过友人牌桌后才允许正式结算匹配器处理确认。
5. 每帧优先检查实际截图的结算标记。发送“和”后再看到结算，记录 confirmed_wins 与 win_result_panel；没有先发和牌动作不计自己和牌。默认进入结算即结束；--continue-after-win 继续观察确认。结算点击记 settlement_clicks，只有重新看到友人四人场标记、严格验证合法自家手牌后才记 confirmed_settlements，终局立绘上两块伪牌不能算返回。
6. 切牌确认：完整模式检查自家牌河新增牌；仅自家模式也允许手牌恰好变成预期剩余牌，标记 own_hand。吃碰发送后另保存预期暗手和副露，只有两者同时与后续完整自家区域一致才记录 confirmed_calls；点击数不作成功数。
7. 在友人四人牌桌标记可见时，首次手牌数量模三为二作为待切牌观测起点；其他识别错误仍计入等待。记录到实际点击的时延、超过五秒未点击的等待、超过五秒才点击的动作；候选等待每周期只计一次。终局等场景不累计牌桌回合时延。点击时间取控制器点击后、移开前的单调时钟。
8. 状态变化写 events.jsonl，每五秒或动作后存截图与识别 JSON，最多 80 组；截图压缩在 Qt 主线程，不拖慢视觉线程。输出只在 tests/output。

实测创建管线时注入 TableEventLog(args.output / "table.log")，与 GUI 共用四家出牌、吃碰杠和读数变化记录，不输出路线与切牌理由。events.jsonl 和帧 JSON 的 observation_status 将已确认建议改成“牌面确认通过”；recorded_action 只保留动作类型、牌名、选择、结算阶段和来牌，过滤评估理由，不再写建议弃牌字段。等待、超时、视觉与实际动作确认仍保留用于诊断。
9. F11、输出目录 STOP、时长、结算、返回大厅/房间或错误结束。finally 禁用控制、停止等待线程、关闭日志、保存 summary.json。不会自动在测试结束后开启下一局。

## 重要对象与调用

实测已进入对局、友人桌标记仍可见时，连续 unknown 单独计时。开启 --stop-on-stall 后，连续五秒无法辨认场景也会保存现场并停止，不要求此时已经有手牌数据。该情况单列为 unknown table scene，不混入切牌耗时。

执行模式在首次截图前通过 activate_window 恢复已最小化的雀魂。进入牌局后仅当状态明确为大厅才按返回大厅退出，短暂遮挡仍继续观察。discard_candidate 使用友人场标记和原始手牌、摸牌张数判定待切牌，避免沿用上一帧的手牌数量。可选 --stop-on-stall 在连续等待超过五秒时先关闭控制，再把同帧截图、确认状态、原始观测及等待原因保存为输出目录中的 stall.png 和 stall.json，并结束测试。

杠的发送后用 _kan_options 保存暗杠/明杠/加杠的预期暗手和四张副露；后续 _self_melds 还原牌背暗杠后核对，允许多一张岭上补牌。只有暗手与副露同时符合才记 confirmed_calls，未知牌不作为成功。

_scene_template 缓存 table_friendly 与 win_result 模板；scene_visible 只在固定校准 ROI 匹配，非 16:9 拒绝。FriendlyTestControl 只追加友人场执行限制，牌义、收益和路径仍由正式控制器决定。帧回调记录动作和确认，不手工填牌。

## 运行与限制

`python -m tools.exam.live_game --execute --players 4 --hand-only --seconds 150 --output tests/output/live-check-new`

测试大三元可另加 `--target daisangen`。目录必须不存在。当前场景验证保留友人场和四人前缀，不固定局制后缀；三人视觉未适配，缺少四人证据仍拒绝。模板证明场景而非完整规则，结算标记确认进入和牌流程但不读取结算番数或证明役满。五秒起点是观测指标，不能替代独立游戏回合提示。按键、焦点、急停与手动移动取消仍生效。

--backend 与检测器共用 CLASSIFIER_BACKENDS，可选 template、hybrid、model 和 yolo。
