# test_river_presence.py

## 职责、依赖与输入

使用标准库 unittest、OpenCV、NumPy 和现有模板，验证牌河实体检测、空格恢复和白板防误识别。不调用神经网络，不需要下载模型。合成画面在内存创建，真实模板读取 `resources/templates/lucky-cat`。

## 执行流程

1. `RiverPresenceTests.setUp()` 创建深蓝色桌布和每行 6 格的双行网格，临时启用牌河补漏。
2. 验证远处孤立牌体不补出空白前缀；真实漏轮廓可恢复；实际空格停止并标记 incomplete。
3. 验证同槽去重、6 张换行、大轮廓不会拆成牌，并标记 obstructed 供完整性校验。
4. 验证深色或蓝色桌布在预处理前就被拒绝，非法表面阈值明确报错。
5. `TemplateSurfaceTests` 加载现有模板，确认真实白板仍识别为 white，全部 37 张模板保持可加载并能匹配自身；构造 white 排名最高但有墨迹的特征，验证仍以 `nonblank_white_candidate` 拒绝。
6. 测试结束恢复配置。

## 调用关系与约束

运行 `python -m unittest discover -s tests -p test_river_presence.py -v`。测试调用检测器内部网格恢复、轮廓路径、配置合并和模板分类；实际视频回放负责集成验证。这些测试不证明所有桌布、遮挡或光照条件均准确，也不会通过删除 unknown 或限制 white 数量来隐藏识别失败。
