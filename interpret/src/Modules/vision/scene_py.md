# scene.py

## 职责、依赖与输入

独立观察场景阶段、中央信息及操作提示。输入当前 BGR 截图及可选时钟；依赖风位模板、文字识别、按钮/结算/大厅识别器。鼠标未开启时仍执行，不调用策略或鼠标。

## 执行流程

1. 校验16:9画面，缩放至1366×768，逐帧比较中央区域指纹。
2. 每 0.5 秒最多检查一次中央数据。场风与局数优先匹配模板，必要时回退 OCR。标题通过后，_read_remaining 去掉余牌文本内的空白，限定为可选余或餘加一至两位数字，取值 0 至 70。首读置信度低于 0.90 时单独裁出数字复核，要求文本与首读数字一致且置信度至少 0.90。失败则继续等待，禁止使用上次余牌数猜测当前场景。连续两次局标识一致且余牌有效才确认 playing。
3. 可选读取自风、本场和供托。自风模板优先；数字用OCR。各字段两次一致才接受，失败为None。已确认且二值指纹未变的辅助字段跳过重复OCR。
4. 中央读数有效时调用 PlayerBanner.observe，连续确认的三麻或四麻人数写入 metadata 的 players，未知时为 None。三麻同步写入 empty_seat，取值为 left、top、right 或未确认时的 None。场风或局号变化、分辨率改变、进入大厅或结算均清空人数缓存。
5. 对局中读取鸣牌提示，并逐帧将各座位立直棒候选写入 riichi_markers。riichi_sticks 仅代表供托总数。call_prompt.kita 提供拔北按钮坐标。管线根据三麻人数和空位选择亮牌区，交给 MahjongVision 识别已拔北牌。中央不可确认时低频复核结算，结算复核间隔内只保留阶段，不沿用可点击坐标。
6. 非结算遮挡可识别设置和暂停标题。仍不明确时检查大厅锚点，其余输出 unknown，不能据此清空历史或宣布结束。
7. `ObservedFrame` 将原始捕获帧和 `SceneObservation` 交给控制模块，控制无需在正式路径重复识别这些提示。

## 重要接口、约束与边界

SceneObservation包含phase、metadata、settlement、call_prompt、lobby_matches。元数据含round_wind、round_wind_source、hand_number、remaining_tiles、self_wind、honba、riichi_sticks、confirmed、observed_at。风模板目前覆盖四种自风及东场1至4局，其他场风回退OCR。

只确认所见信息；场景不明时暂停牌面处理并保留已确认状态。设置页已经实机验证，暂停标题分支尚未实机验证。固定参考坐标需要对应布局；三人及其他界面布局仍需单独标定。构造器允许注入reader和wind_templates以测试回退与节流，不影响默认调用方。

## v0.2.012 房间状态传递修复

SceneObservation新增末尾可选字段lobby_status，包含同一次大厅匹配得到的players、ready。观察器复制并随lobby_matches一起缓存，输出再次复制，避免后续匹配或外部修改改变旧观测。非大厅输出空状态。结算复核间隔仅在确有上一结算阶段时保留等待状态；没有结算时返回空SettlementPlan，避免控制器因空结算等待提前返回，阻塞大厅操作。

## 画面有效性与缓存

valid_scene_image 先检查尺寸、通道和画面比例。异常输入返回 unknown，settlement 为 None，控制层跳过操作。尺寸变化时 _reset_geometry 清空中央读数、辅助指纹、结算确认进度和大厅坐标。大厅结果和房间状态各自复制后输出。

首次需要结算检查时才构造 SettlementMatcher，与中央文字共用一个 OCR 读取器。恢复对局时重置结算连续帧，防止跨场景沿用确认。

## v0.2.021 友人场自动开局

observe 增加关键字参数 friendly_start，默认关闭。开关为真时先在本帧查友人场页面，命中后直接返回 lobby、空结算计划、本帧按钮和人数，不做牌桌 OCR 或结算识别。未命中仍走牌桌、遮挡和结算判断，不套用旧的大厅坐标。正常对局及段位开局沿用原场景流程。
