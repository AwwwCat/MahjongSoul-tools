# __init__.py

## 1. File Responsibility

本文件是分析阶段的公开入口，把视觉识别结果转换为役满倾向的当前切牌。`AnalysisResult.recommendation` 保存一个 `YakumanRecommendation`，其中 `discard_tile` 是最终要打的牌。

## 2. Dependencies and Inputs

文件直接使用 `requirements.txt` 安装的 `mahjong==2.3.0` 依赖，不再注册本地 `include` 路径。随后初始化 `YakumanAdvisor`，配置从根目录 `config.json` 的 `analysis.yakuman` 读取。`analyze()` 接收当前视觉模块的 `VisionResult` 或结构兼容对象。

## 3. Execution and Processing Flow

1. 导入分析模块时加载已安装的役满推荐包。
2. `AnalysisEngine` 初始化时加载一次役满配置并创建推荐器。
3. 采集管线每帧调用 `analyze(vision_result)`。
4. 推荐器读取己方手牌、摸牌、副露和可见牌，估算各切牌下的役满追求分。
5. 返回 `AnalysisResult`，原视觉结果保持不修改，最终切牌位于 `recommendation.discard_tile`。

## 4. Important Classes, Functions, and Variables

`AnalysisResult` 是不可变结果容器，并提供 `discard_tile` 与 `discard_label` 便捷属性，直接返回最终切牌。`AnalysisEngine._advisor` 复用同一个配置对象，避免每帧重新读取 JSON。

## 5. Call Relationships

`capture/pipeline.py` 调用 `AnalysisEngine.analyze()`，并把结果作为 `PipelineUpdate.analysis_result` 发送给上层。`control` 阶段仍可按现有接口读取该结果；界面若需显示建议，应读取 `analysis_result.recommendation.discard_display` 或 `discard_label`。

## 6. Notes and Constraints

配置错误会在分析引擎创建时暴露，而单帧视觉缺牌会返回无推荐的 `AnalysisResult`，避免持续中断采集。分析需要摸牌后的 `3n+2` 张暗手牌；仅采集十三张手牌时不会猜测切牌。运行环境必须安装 `mahjong==2.3.0`，否则模块导入失败。
