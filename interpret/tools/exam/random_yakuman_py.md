# random_yakuman.py

## 1. File Responsibility

本文件是 `tools/exam` 下的独立控制台实验程序。它随机生成一副十三张暗手牌，从剩余牌墙随机摸入一张，然后调用现有役满分析模块，输出当前建议切牌以及该切牌后所有已启用役满目标的完成概率。输出后可以输入 `y`，保留切牌后的十三张手牌继续从同一副牌墙摸牌。

## 2. Dependencies and Inputs

程序只使用 Python 标准库的 `argparse`、`random`、`secrets`、`sys` 和 `pathlib`，并调用 `Modules.analysis.yakuman`。默认读取项目根目录 `config.json` 中的需求百分比和未来摸牌次数。

命令行参数：

- `--seed`：指定整数种子，便于复现同一副随机手牌。
- `--draws-remaining`：本次运行临时覆盖配置中的未来摸牌次数，范围 1-70。

## 3. Execution and Processing Flow

1. 解析命令行参数；未指定种子时生成一个 63 位随机种子并打印。
2. `SimulatedRound` 把 136 张实体牌洗牌，取前十三张作为暗手牌。每次摸牌先加入实体手牌，使内部手牌从十三张变为十四张；选择继续后，切牌再把十四张减回十三张。
3. 将实体牌转换为 34 格式，把摸牌加入手牌，得到用于决策的十四张牌。
4. 调用 `YakumanAdvisor.recommend(..., turn=turn)`，把模拟巡目传入追求评分，得到最终切牌。
5. 输出随机种子、当前十三张、模拟摸牌、摸牌后手牌、推荐切牌、综合路线估算和追求评分。
6. 使用东亚字符宽度补齐表头和数据单元格，按追求评分排序输出评分、路线估算、需求率、追求率、尚需进张以及摸牌、碰、吃三类有效进张；已熔断目标显示“熔断”。
7. 询问 `[y/n]`。输入 `y` 时移除推荐切牌，保留剩余十三张，从同一牌墙继续摸牌并重复分析；输入 `n` 结束。

## 4. Important Classes, Functions, and Variables

`SimulatedRound` 保存实体牌墙、当前手牌和摸牌位置，确保连续验证时不会重新洗牌或重复生成最初手牌。`text_width()` 与 `pad_display()` 根据中文宽字符计算真实终端宽度。`compact_tiles()` 防止过长进张列表破坏表格。`print_probabilities()` 是“列出全部役满概率”的输出位置，`ask_continue()` 负责 `y/n` 交互。

## 5. Call Relationships

程序从 `src/Modules/analysis/yakuman` 获取配置、推荐器和牌面显示函数。分析模块再把最终切牌放入 `YakumanRecommendation.discard_tile`，本程序只负责随机发牌和终端展示。

## 6. Notes and Constraints

十三张手牌在日麻中不能直接切牌，因此程序额外模拟摸入一张。连续选择 `y` 时继续使用同一牌墙和上次切牌后的手牌。seed 可复现；算法或配置修改会改变结果。输出沿用配额抽样和吃碰机会权重的路线估算，同族变体不重复计分，不是实战和牌率；追求评分是五维启发式排序分，熔断只表示所需实体牌已无法凑齐。本工具自身不模拟鸣牌，也不依据真实牌墙缩减剩余摸牌次数，但会把模拟巡目传给推荐器用于巡目惩罚。
