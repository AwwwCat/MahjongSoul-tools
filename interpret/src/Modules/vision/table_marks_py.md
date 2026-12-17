# table_marks.py

## 职责与输入

为 SceneObserver 提供人数和各座位的立直棒候选，为单牌检测器提供三麻拔北区域。使用 OpenCV、NumPy 和 PROJECT_ROOT，坐标以 1366 × 768 的 BGR 图像为准。

## 执行流程

1. PlayerBanner 读取 resources/templates/table 下的 players_3.png、players_4.png。这两个 45 × 25 的灰度模板来自 tests/asset/match 下三麻、四麻各自的 match_screenshot_1.jpg，取标准画面的左上角人数文字。
2. observe 在左上角一小块范围内滑动匹配，允许一局场标题水平偏移。最佳分数至少 0.86，领先另一候选至少 0.06。连续两次一致才确认人数。暂时看不清文字时沿用已确认值，遇到相反证据先回到未知。缺失或无效模板无法确认人数。reset 清除候选和已确认值。
3. 人数候选为三麻时，vacant_seat 检查 SCORE_AREAS 中三名对手的金色分数。仅当两侧有足够的数字像素和覆盖宽度、另一侧接近空白时才返回该空位。连续两次一致才写入 empty_seat。短时遮挡保留已确认值，reset 时清空。
4. riichi_markers 在 STICK_AREAS 指定的四个区域检查浅色像素比例和沿长轴的覆盖范围。三麻跳过已确认的空位。中心有红点的标为 stick，其他符合轮廓的标为 decorated。场景层只输出候选，多帧确认和横牌辅助判断由 TableTracker 完成。
5. KITA_AREAS 定义四个座位的拔北亮牌区。实机管线确认三麻空位后将三个有效区域交给同一 MahjongVision 实例，随其他牌区一起识别。
6. kita_counts 供离线单图调用，可传入已有的 vision 实例。空位未知时返回 None，否则调用 recognize 并读取 kita_candidates。牌面模板和模型由检测器统一管理。

## 边界

适用于当前中文界面与已校准的 16:9 布局。深色立直棒、遮挡或不同语言可能无法匹配。供托总数和自家立直操作提示不参与座位判断。

自家和左家拔北已用友人场实测，对家双北使用已有三麻截图复核。右家有北牌的实机样本尚缺，右家零读数仍可能漏牌。倒计时遮挡时当帧读数可能降低，由状态层保留已确认数量。
