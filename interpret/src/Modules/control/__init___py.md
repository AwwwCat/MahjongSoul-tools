# __init__.py

## 1. File Responsibility

控制阶段接口，定义控制结果并预留后续输入注入能力。

## 2. Dependencies and Inputs

仅依赖 `dataclasses`；`ControlAdapter.execute()` 接收分析结果但当前不读取。

## 3. Execution and Processing Flow

采集管线调用 `execute()`，适配器立即返回 `ControlResult(performed=False, action=None)`，不产生外部输入。

## 4. Important Classes, Functions, and Variables

`ControlResult` 表示是否执行及动作；`ControlAdapter` 是控制阶段边界。

## 5. Call Relationships

`CapturePipeline` 调用本模块；未来实现可从 `analysis_result.recommendation.discard_tile` 获取建议。

## 6. Notes and Constraints

当前控制注入被明确禁用，避免自动操作真实游戏窗口。接入前需增加用户授权、平台适配和失败回滚。
