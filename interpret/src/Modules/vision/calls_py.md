# calls.py

## 职责、依赖与输入

鸣牌按钮观测。源码：src/Modules/vision/calls.py。

## 执行流程与重要接口

CallMatcher 在局部牌桌按钮区匹配模板，返回 CallPrompt 中吃、碰、杠、和、立直、跳过及拔北坐标。kita 字段默认为 None。call_kita.png 匹配到拔北字样时，单独的拔北提示还需同时匹配跳过按钮。与其他操作并列时保留各自的坐标。

## 调用关系、约束与边界

只输出图像证据，不判断策略，不发送鼠标。检测到拔北按钮只说明当前可以选择拔北，不能据此增加亮出的北牌数量。

匹配前用 geometry.valid_scene_image 校验完整画面。无效时返回 None，不执行裁剪或模板匹配。
