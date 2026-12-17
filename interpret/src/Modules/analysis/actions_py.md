# actions.py

## 职责、依赖与输入

鸣牌建议与上下文校验。源码：src/Modules/analysis/actions.py。

## 执行流程与重要接口

confirmed_call_context 校验待摸手牌、当前来牌及已发送切牌后的预期手牌。choose_call 优先和牌、跳过立直提示，再通过注入的分析回调判断吃碰杠收益。

## 调用关系、约束与边界

只接收已确认状态与按钮坐标，不截图、不识图、不点击。策略收益算法本版本保持不变。

confirmed_call_context 直接使用 validation.validate_position 和 state.tiles.validate_tiles 验证局面及来牌数量，不依赖役满评分器的私有函数。
