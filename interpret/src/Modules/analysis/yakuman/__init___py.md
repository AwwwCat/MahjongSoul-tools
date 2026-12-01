# __init__.py

## 1. File Responsibility

本文件是 `analysis.yakuman` 包的公开入口，集中导出配置、推荐引擎、结果模型和役满识别函数。上层代码只需从 `Modules.analysis.yakuman` 导入，不需要了解子模块路径。

## 2. Dependencies and Inputs

该文件依赖同包的 `config.py`、`evaluator.py` 和 `models.py`。它不读取外部文件，也不直接接收用户输入。

## 3. Execution and Processing Flow

1. Python 首次导入本包时执行三个相对导入。
2. `evaluator.py` 维护自己的导入，并通过包入口暴露 `YakumanAdvisor` 与 `detect_yakuman`。
3. `__all__` 明确公开 API，避免上层依赖内部实现细节。

## 4. Important Classes, Functions, and Variables

`YakumanAdvisor` 是实际分析入口；`YakumanRecommendation` 的 `discard_tile` 是最终切牌；`detect_yakuman()` 用于判断完整和牌包含哪些已实现的牌型役满；`load_yakuman_config()` 从项目配置读取百分比。

## 5. Call Relationships

`analysis/__init__.py` 调用本包公开 API。外部测试或工具也可以独立调用 `YakumanAdvisor.recommend()`，无需启动截图管线。

## 6. Notes and Constraints

导入本包会间接加载 PyPI 安装的 `mahjong.shanten`，运行环境必须先安装 `mahjong==2.3.0`。天和、地和等依赖局况的役满不在公开目标列表中。
