# config.py

## 1. File Responsibility

本文件读取并校验役满追求配置。用户可在项目根目录 `config.json` 的 `analysis.yakuman` 节点中，为每个牌型役满设置 0-100 的需求百分比，并设置估算使用的最多剩余自摸次数。

## 2. Dependencies and Inputs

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

## 3. Execution and Processing Flow

1. `load_yakuman_config()` 确定配置路径；应用运行时默认使用项目根目录的 `config.json`。
2. 读取 JSON，并逐层校验 `analysis` 与 `analysis.yakuman` 都是对象。
3. 从全部支持目标的全 100% 默认值出发，覆盖用户填写的百分比。
4. 校验目标 ID、数值类型、0-100 范围、`draws_remaining` 的 1-70 范围以及吃碰机会权重范围。
5. 返回不可变的 `YakumanConfig`，供每条分析帧复用。

## 4. Important Classes, Functions, and Variables

`YakumanConfig.preference()` 返回指定目标的百分比，`enabled_targets()` 按稳定目标顺序返回百分比大于零的目标。`DEFAULT_DRAWS_REMAINING` 是未来分析所用自摸机会的默认估计值；它不表示当前巡目，而是用户希望模型考虑的剩余推进窗口。`DEFAULT_CALL_OPPORTUNITY_WEIGHT` 控制吃碰进张的折算强度。

`MappingProxyType` 防止配置在分析线程中被意外修改。`EXCLUDED_YAKUMAN` 记录明确排除的天和、地和。

## 5. Call Relationships

`AnalysisEngine` 初始化时调用 `load_yakuman_config()`，之后每帧调用 `YakumanAdvisor.recommend()` 复用同一配置对象。测试可直接向 `load_yakuman_config()` 传入临时配置文件。

## 6. Notes and Constraints

配置修改需要重新创建分析引擎，应用内尚未提供热重载。默认配置会把全部已实现的标准牌型役满视为 100% 需求，用户若只想追求部分目标，应把其他目标显式设为 0。
