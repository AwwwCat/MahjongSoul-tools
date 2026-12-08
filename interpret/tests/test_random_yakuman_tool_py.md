# test_random_yakuman_tool.py

## 1. File Responsibility

本文件回归测试 `tools/exam/random_yakuman.py` 控制台程序，确认固定随机种子时可以完整输出发牌、模拟摸牌、最终切牌、所有役满概率，以及输入 `y` 后保留十三张手牌继续摸牌。

## 2. Dependencies and Inputs

测试只使用标准库 `subprocess`、`unittest`、`os`、`sys` 和 `pathlib`。输入是固定参数 `--seed 20261128`，子进程工作目录为项目根目录，输出编码显式设为 UTF-8。

## 3. Execution and Processing Flow

1. 以当前 Python 解释器启动控制台脚本，并传入固定种子与 `n` 输入。
2. 验证输出包含十三张手牌、模拟摸牌、推荐切牌、各役满概率表、摸牌/碰/吃三类进张栏，以及国士无双、大三元和纯正九莲宝灯的条目。
3. 再次启动程序并依次输入 `y`、`n`，验证输出同时包含第一巡和第二巡，且第二轮不会出现“需要 3n+2 张暗手牌”错误，证明摸入与切牌后手牌张数正确。

## 4. Important Classes, Functions, and Variables

`PROJECT_ROOT` 定位项目目录，`SCRIPT` 指向待测控制台入口。测试类只验证用户可见输出契约，不重复测试内部概率算法。

## 5. Call Relationships

测试调用控制台脚本；控制台脚本调用现有 `YakumanAdvisor`。概率细节由 `test_yakuman_advisor.py` 覆盖。

## 6. Notes and Constraints

固定种子保证发牌和输出目标稳定。该测试不启动截图、视觉模型或游戏窗口。
