# test_live_game_tool.py

## 职责与依赖

使用用户视频中的真实和牌提示及结算帧，验证限时实测只能在友人场操作。依赖 OpenCV、NumPy、unittest、假鼠标和 live_game 的正式场景限制，不开真实房间。

## 执行流程

1. 读取 tests/asset/live-table 的 call-win、win-result，分别确认友人标记和结算标记，普通牌桌不能误判为结算；遮去友人标记后不得确认场次。
2. 用缺少友人标记的同一按钮画面调用 FriendlyTestControl，验证准备、鸣牌、切牌都不移动或点击。
3. 实际友人和牌提示连续两帧后只点击一次，后续重复帧不再点；结算画面只作为 handled，不发送点击。

4. 新增 friendly-one-hand.png，验证“友人场·四人一局”允许实测，遮掉“四人”证据后仍拒绝。场景前缀保留场次与人数，只有局制后缀不再固定为“东”。结算确认本身由正式匹配器和其他真实结算夹具测试覆盖。

## 约束

运行 `python -m unittest discover -s tests -p test_live_game_tool.py -v`。这些断言验证模板和限制，不证明实机和牌成功，真实发送与确认记录在 tests/output 的单独实测日志中。
