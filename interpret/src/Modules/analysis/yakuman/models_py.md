# models.py

v0.2.0：YakumanEstimate 新增 core_draws_needed、core_probability、route_value、core_details，分别表示核心缺额、核心补齐估算、实际综合贡献和可读条件。route_value 可以超过一，不是和牌率；focused 模式和旧构造可为 None。DiscardOption.total_score 是同族去重的综合贡献；multi_route 推荐 score 与所选 total_score 相等。YakumanRecommendation.selection_mode 标识解释方式，target_id 在该模式下仅为主要机会显示，不限制其他路线参与实际排序。新增字段均位于末尾，旧位置参数仍可用。

## 1. 文件职责

本文件定义役满分析模块的数据模型，包括固定副露、单个役满的完成概率、每个候选切牌的评分，以及分析阶段最终返回的切牌推荐。它只保存结果和提供序列化，不负责概率计算。

## 2. 依赖与输入

依赖标准库 dataclasses，从 state.tiles 导入并重新导出 MeldGroup。牌编号使用 34 格式：万、筒、索各 0-8，字牌东、南、西、北、白、发、中依次为 27-33。`MeldGroup` 接收已经固定的三张或四张副露牌，并通过 `opened` 表示是否鸣牌。

## 3. 执行流程

1. 调用方构造 `MeldGroup` 时执行牌数和牌索引校验，并拒绝未知副露类型。
2. 每个候选切牌构造一个 `DiscardOption`，其中保存总评分、普通向听数和全部役满目标估算。
3. 每个 `YakumanEstimate` 保存原始完成概率、用户需求百分比、乘算后的追求概率、尚需进张数，以及分别来自摸牌、碰和吃的有效进张。
4. `YakumanRecommendation` 汇总最终切牌、原因和候选列表；末尾可选 `target_id` 是本次主目标，score 为该目标评分，无可推进目标时为零。`as_dict()` 包含 target_id，旧位置参数仍可使用。候选 total_score 保留同族去重后的综合分供诊断，不再直接决定最终切牌。

## 4. 重要类、函数与变量

`YAKUMAN_NAMES` 是模块支持的役满稳定标识与中文名称映射。`tile_label()` 输出 `1m`、`5z` 这类紧凑记法，`tile_display()` 输出用于提示的中文名称。`MeldGroup.normalized_tiles` 在向听计算时把杠压缩为三张，避免固定组多出的一张破坏普通手牌结构判断。

`YakumanEstimate.pursuit_probability` 是“路线估算 × 用户需求比例”的结果；为兼容旧调用，completion_probability 等字段名保留。`draw_acceptance_tiles`、`pon_acceptance_tiles` 和 `chi_acceptance_tiles` 分别保存三种获取方式，`acceptance_tiles` 是并集。`DiscardOption.total_score` 对国士/十三面、四暗刻/单骑、九莲/纯正各取同族最高追求分，再与其他路线累加；逐目标结果仍全部保留。它不是互斥事件并集的严格概率。

## 5. 调用关系

`evaluator.py` 创建这些对象并填充计算结果。`analysis/__init__.py` 将最终的 `YakumanRecommendation` 放入 `AnalysisResult.recommendation`。上层采集管线只读取推荐对象，不需要理解役满内部细节。

## 6. 约束与边界

数据类均为不可变对象，便于在线程或信号中安全传递。概率字段使用 0-1 小数，而需求百分比字段保留 0-100 的配置含义。评分可能超过 1，因为它表示多个目标的累计追求价值，不应直接当作单一牌型的真实完成概率展示。


## v0.2.011 职责与接口更新

MeldGroup 已迁至 state.tiles，本文件保留同一类型的导入别名，原调用方类型一致。推荐及概率模型未迁移。

## v0.2.032 追求评分字段

`YakumanEstimate` 末尾新增 `pursuit_score`、`feature_match`、`remaining_health`、`naki_bonus`、`pivot_safety`、`turn_penalty`、`pursuit_mode`、`fused`、`strong_opportunity`，分别表示五维加权后的 0-100 排序分、最大特征满足度、关键牌剩余健康度、副露加速、退路兼容、巡目惩罚、稳健/平衡/狂热分档、是否已熔断以及是否存在高把握机会。字段均有默认值，旧位置参数构造保持可用；`as_dict()` 同步输出。

`DiscardOption` 末尾新增 `pursuit_score`（默认 0），表示该切牌下各同族路线的组合追求评分，已在 `as_dict()` 中输出。`total_score` 与 `score` 仍保留原概率组合语义，供兼容、日志诊断与次级比较使用。
