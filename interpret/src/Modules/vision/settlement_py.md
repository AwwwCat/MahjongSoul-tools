# settlement.py

## 职责、依赖与输入

结算页面观测。源码：src/Modules/vision/settlement.py。

## 执行流程与重要接口

定位右下确认按钮，按 OCR、和牌及流局模板判断小局或整局结算；按钮连续两次稳定才返回操作框。

## 调用关系、约束与边界

自身不点击、不决定是否开下一局。视觉场景服务直接读取结算信息。控制入口仅在没有场景观测的原始帧路径直接导入 SettlementMatcher。

先用 geometry.valid_scene_image 检查画面。图像无效、候选消失或场景恢复对局时调用 reset，清空稳定键和帧数。可复用场景观察器传入的 OCR 实例。
