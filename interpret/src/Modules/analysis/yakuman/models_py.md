# models.py

## 1. File Responsibility

本文件定义役满分析模块的数据模型，包括固定副露、单个役满的完成概率、每个候选切牌的评分，以及分析阶段最终返回的切牌推荐。它只保存结果和提供序列化，不负责概率计算。

## 2. Dependencies and Inputs

文件只依赖 Python 标准库 `dataclasses`。牌编号使用 34 格式：万、筒、索各 0-8，字牌东、南、西、北、白、发、中依次为 27-33。`MeldGroup` 接收已经固定的三张或四张副露牌，并通过 `opened` 表示是否鸣牌。

## 3. Execution and Processing Flow

1. 调用方构造 `MeldGroup` 时执行牌数和牌索引校验，并拒绝未知副露类型。
2. 每个候选切牌构造一个 `DiscardOption`，其中保存总评分、普通向听数和全部役满目标估算。
3. 每个 `YakumanEstimate` 保存原始完成概率、用户需求百分比、乘算后的追求概率、尚需进张数，以及分别来自摸牌、碰和吃的有效进张。
4. `YakumanRecommendation` 汇总最终切牌、原因和候选列表；`as_dict()` 将结果转为可记录或测试的普通字典。

## 4. Important Classes, Functions, and Variables

`YAKUMAN_NAMES` 是模块支持的役满稳定标识与中文名称映射。`tile_label()` 输出 `1m`、`5z` 这类紧凑记法，`tile_display()` 输出用于提示的中文名称。`MeldGroup.normalized_tiles` 在向听计算时把杠压缩为三张，避免固定组多出的一张破坏普通手牌结构判断。

`YakumanEstimate.pursuit_probability` 是“可能完成概率 × 用户需求比例”的结果。其中完成概率已按配置权重计入可碰、可吃进张。`draw_acceptance_tiles`、`pon_acceptance_tiles` 和 `chi_acceptance_tiles` 分别保存三种获取方式，`acceptance_tiles` 是它们的并集，便于统一展示。`DiscardOption.total_score` 是该切牌下所有启用目标的追求概率之和，用于排序；它不是互斥事件并集的严格概率。

## 5. Call Relationships

`evaluator.py` 创建这些对象并填充计算结果。`analysis/__init__.py` 将最终的 `YakumanRecommendation` 放入 `AnalysisResult.recommendation`。上层采集管线只读取推荐对象，不需要理解役满内部细节。

## 6. Notes and Constraints

数据类均为不可变对象，便于在线程或信号中安全传递。概率字段使用 0-1 小数，而需求百分比字段保留 0-100 的配置含义。评分可能超过 1，因为它表示多个目标的累计追求价值，不应直接当作单一牌型的真实完成概率展示。
