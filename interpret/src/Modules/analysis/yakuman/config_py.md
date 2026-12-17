# config.py

v0.2.0 默认 selection_mode=multi_route，可选 focused 仅保留旧策略作回归对照；非法值拒绝。structural_decay 默认 0.55，必须是严格在 0～1 内的非布尔有限数，供预算内综合值全零时的多路线距离回退。根路径由 runtime_paths 提供，冻结后仍从 exe 旁读取 JSON。

`analysis.yakuman.target_switch_ratio` 默认 1.5，合法 1～10 的数值，控制已有主目标的换线门槛；`target_distance_slack` 默认 1，合法 0～10 的整数，限制初选路线与最近目标的距离差。加载时拒绝布尔、NaN 和超范围值；旧配置缺键沿用默认。

换线另有 `target_min_hold_turns=3`（当前目标至少持有的自己回合，1～20）、`target_switch_confirm_turns=2`（候选连续更优的自己回合，1～10）和 `target_switch_distance_gain=2`（新路线至少少补几张，1～10）。均校验正整数并拒绝布尔、浮点与越界，缺键沿用默认，不迁移 settings.ini。

## 1. 文件职责

本文件读取并校验役满追求配置。用户可在项目根目录 `config.json` 的 `analysis.yakuman` 节点中，为每个牌型役满设置 0-100 的需求百分比，并设置估算使用的最多剩余自摸次数。

## 2. 依赖与输入

输入来自 `config.json`。配置结构为：

```json
{
  "analysis": {
    "yakuman": {
      "draws_remaining": 18,
      "call_opportunity_weight": 0.35,
      "preferences_percent": {
        "kokushi_musou": 100
      }
    }
  }
}
```

百分比允许 0-100 的整数或小数；布尔值不受支持。未在用户配置中出现的已支持目标沿用默认 100%，因此一份只写部分目标的配置仍然有效。未知目标会直接报错，避免拼写错误悄悄失效。天和与地和会返回明确的配置错误，因为这两个目标依赖开局局况，不参与当前手牌概率分析。`call_opportunity_weight` 为 0-1，表示一次可碰或可吃机会相当于多少次自摸机会，默认 0.35。

## 3. 执行流程

1. `load_yakuman_config()` 确定配置路径；应用运行时默认使用项目根目录的 `config.json`。
2. 读取 JSON，并逐层校验 `analysis` 与 `analysis.yakuman` 都是对象。
3. 从全部支持目标的全 100% 默认值出发，覆盖用户填写的百分比。
4. 校验目标 ID、数值类型、0-100 范围、`draws_remaining` 的 1-70 范围以及吃碰机会权重范围。
5. 返回不可变的 `YakumanConfig`，供每条分析帧复用。

## 4. 重要类、函数与变量

`YakumanConfig.preference()` 返回指定目标的百分比，`enabled_targets()` 按稳定目标顺序返回百分比大于零的目标。`DEFAULT_DRAWS_REMAINING` 是未来分析所用自摸机会的默认估计值；它不表示当前巡目，而是用户希望模型考虑的剩余推进窗口。`DEFAULT_CALL_OPPORTUNITY_WEIGHT` 控制吃碰进张的折算强度。

`MappingProxyType` 防止配置在分析线程中被意外修改。`EXCLUDED_YAKUMAN` 记录明确排除的天和、地和。

## 5. 调用关系

`AnalysisEngine` 初始化时调用 `load_yakuman_config()`，之后每帧调用 `YakumanAdvisor.recommend()` 复用同一配置对象。测试可直接向 `load_yakuman_config()` 传入临时配置文件。

## 6. 约束与边界

GUI 启动采集时，由功能页把 settings.ini 中追求率覆盖到默认快照；保存滑条权重或切换普通/役满功能时会排队新引擎，下一帧生效。手动修改根 JSON 仍需重启软件。命令行直接调用加载器只读 JSON；默认所有标准目标为 100%，不参与的目标应显式设为 0。

load_analysis_config 使用标准库 json 解析 UTF-8 配置，校验根对象与 analysis 分组。文件或分组缺失时返回空字典。役满配置和 analysis.validation 通过同一入口读取分析参数。
