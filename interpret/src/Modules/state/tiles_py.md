# tiles.py

## 职责、依赖与输入

共享牌实体及副露规则。源码：src/Modules/state/tiles.py。

## 执行流程与重要接口

从原分析器迁移 MeldGroup、牌名解析、四张上限校验和副露分组，保持原接口语义。parse_melds 按牌框位置解析顺子、刻子、明杠、两正面两牌背的暗杠，拒绝未知、残缺和歧义。

## 调用关系、约束与边界

无视觉、鼠标或策略依赖。analysis.yakuman.models 保留 MeldGroup 导入兼容，evaluator 保留旧私有函数别名；状态统计及视觉开门布局改用共享解析器。
