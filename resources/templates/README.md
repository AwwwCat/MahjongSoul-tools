# 牌面模板

每个牌肤的模板单独存放，不要把不同牌肤的图混在一起。识别器每次只加载所选牌肤的目录。

| 命令参数 | 牌肤 | 模板目录 |
| --- | --- | --- |
| `default` | 默认牌面 | `resources/templates/default` |
| `lucky-cat` | 猫咪雀圣 | `resources/templates/lucky-cat` |
| `birds-and-fish` | 飞鸟与鱼 | `resources/templates/birds-and-fish` |

每个牌肤目录中都要准备完整的 37 张牌面模板。每张 PNG 只包含一张牌，保留完整牌面和牌框，不带相邻牌、桌面背景、文字或鼠标指针。数牌须正向摆放。不同牌肤即使牌名相同，也要分别截图、分别裁切。

模板文件名为 `1m.png` 至 `9m.png`、`1p.png` 至 `9p.png`、`1s.png` 至 `9s.png`、`east.png`、`south.png`、`west.png`、`north.png`、`white.png`、`green.png`、`red.png`、`0m.png`、`0p.png` 和 `0s.png`。赤五按你习惯的 `0m`、`0p`、`0s` 命名，识别结果也会使用这组名称。

截图应使用目标牌肤，并保持清晰、无遮挡和原始颜色。不需要自行缩放或锐化，匹配器会统一图像尺寸。
