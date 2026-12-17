# __init__.py

## v0.2.041 副露确认顺序

TableTracker.update 在可读性检查后立即调用 parse_melds 校验，只有能唯一分组的副露才能累计稳定帧、进入确认历史和产生弃牌转移证据。异常读数清空该区候选，保留上次合法副露，暂停决策。首次接入同样等待合法分组。统计可见张数时，已提交的区域复用本帧解析结果，待确认区域使用旧记录。

## 职责、依赖与输入

牌局状态维护。源码：src/Modules/state/__init__.py。

## 执行流程与重要接口

输入逐帧区域观测，TableTracker 先等待全部必需区域同时稳定，再一次性建立中途接入基准，初始牌不计为新出牌。后续输出 discard、claim、meld 和 update 事件，移除牌河末尾必须有副露增量作为证据，短暂跨帧允许配对。遮挡保留旧区域但 ready=False。未经复核的历史矛盾拒绝覆盖，request_calibration 显式重新确认整桌；校准期间不向视觉提供历史冻结项。明确的场风、局数或已确认本场数改变，或 reset_round 才清理小局；首次本场从未知变已知不算换局。

## 调用关系、约束与边界

TableSnapshot 与内部区域分离；ready、pending、round_id、revision、known_counts、unseen_counts、counts_complete、phase、metadata 均对外可读。四家副露经共享规则解析，合法暗杠按四张实体牌计数；赤五合并普通五，指示牌只计翻开的牌。数据不全时未见数为 None，绝不当零。自家摸牌及手牌仍需新观测。

宝牌新增但未确认、区域不可读或数量不合理时，保留旧指示牌供显示，但counts_complete=False，未见数保持None。reset_round也退出正在进行的显式校准状态。

request_calibration(regions=[...])支持局部校准，仅解锁指定区域，稳定后发出calibration事件，不误记为出牌或吃碰；其他历史保持冻结。不传区域则整桌原子重建。无效区域在更改状态前拒绝。

## 识别前的状态检查

OWN_REGIONS 表示自家三牌区，REQUIRED 包括四家牌河及副露，TRACKED_REGIONS 再加宝牌。calibration_regions 为管线与状态层统一检查区域并去重。

## 人数与立直

1. prepare_frame 在识别前检查已确认人数。切换人数或确认不同空位时清除旧牌区和本局状态。三麻空位未知时暂缓建立快照。确认后 regions_for_players 排除 empty_seat 对应的牌河及副露，加入三个有玩家座位的拔北区域。立直状态也排除此空位。拔北区域独立确认，不阻塞常规牌区的就绪判断。
2. _observe_riichi 在整桌确认前就能逐座位处理立直棒候选。普通棒至少需要连续两帧。装饰棒有对应牌河横牌时同样处理，缺少横牌则多等一帧，兼容宣言牌被鸣走。单独出现横牌或供托不能触发立直。确认时产生一次 riichi 事件，metadata 的 riichi 字典保存到 reset_round。
3. 空位确认后 update 从 VisionResult.kita_candidates 读取各座位北牌数，也兼容直接传入的同名元数据。_observe_kita 检查座位和整数范围。每家数量在局内只增不减，防止倒计时挡住已亮出的北牌。总计超过四张或输入无效会中断连续确认。候选连续稳定 stable_frames 帧后，metadata.kita 给出各家的累计数，增加时输出 kita 事件，换局清零。
4. 已确认的拔北独立加入 known_counts 的 north 项，不改变副露组数。北牌总数超过四张会报告实体牌矛盾。三麻中二至八万的未见数固定为零，出现这些牌也会标记数量矛盾。右家拔北仍待实机校准，因此三麻 counts_complete 为假，其余未见数暂时未知。ready 仅代表所选牌区稳定，自动操作另有人数限制。

prepare_frame 在视觉使用已确认牌区前检查局标识和截图尺寸。确认换局则清空历史，单纯改变尺寸则保留局号并重新校准。update 也执行相同检查，支持独立调用。整桌校准未完成时旧坐标不可用于操作。宝牌数量不在 1 到 5 之间会中断连续确认，旧牌仍供显示，未见牌数暂不可用。

_verified_river_correction 在累计稳定帧之前检查牌河历史变更。只有原先由模板识别、槽位相同、牌框各坐标偏差不超过 6 像素、conflict_checked 为真且 verified_from 与旧牌名相同的牌可以纠正。缺失证据会中断连续确认。等长纠正产生 calibration 事件，尾部同时新增仍按 discard 处理。缩短仍需副露证据，实体牌超四张仍会阻止决策。
