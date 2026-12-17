# offers.py

## 职责、依赖与输入

当前来牌跟踪。源码：src/Modules/state/offers.py。

## 执行流程与重要接口

RiverOfferTracker 从四家牌河槽位末端变化确认当前来牌，连续两帧相同牌名才接受，三秒过期。牌名索引由状态层提供。

## 调用关系、约束与边界

控制入口直接从 state.offers 导入 RiverOfferTracker。该类只跟踪来牌，不检测按钮、不选择吃碰、不控制鼠标。
