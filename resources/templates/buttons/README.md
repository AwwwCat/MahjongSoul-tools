# 按钮模板

`call_pon.png`、`call_chi.png`、`call_cancel.png` 来自实机提示，分别匹配“碰”“吃”“跳过”文字，仅在碰或吃提示出现时启用。实际点击使用文字下方的按钮底座，避免点到上方装饰字。此类响应由 control/reactions.py 处理，不混入大厅模板。

自动开局统一读取本目录的 PNG。牌面模板仍在各牌肤目录中。

先把完整客户区截图缩放到 **1366 × 768**，再裁剪按钮文字与固定边框。不要包含用户名、头像、余额、在线人数、房间号、鼠标指针或动画。每张图至少 8×8 像素，保留原色；不要用纯白占位图。新增或替换模板后重启工具。

## 已从现有大厅截图裁好的模板

| 文件名 | 内容 |
| --- | --- |
| `lobby_ranked.png` | 大厅段位场入口 |
| `lobby_friendly.png` | 大厅友人场入口 |
| `rooms_header.png` | 段位场列表标题 |
| `room_bronze.png` / `room_silver.png` / `room_gold.png` | 铜、银、金之间的列表按钮 |
| `selected_bronze.png` / `selected_silver.png` | 已进入铜/银之间的页面标题 |
| `mode_four_east.png` / `mode_three_east.png` | 四人东、三人东按钮 |

这些模板已用 tests/asset/hall 的原图验证匹配，但没有进行真实鼠标点击或匹配入场测试。段位限制、皮肤、布局变化仍可能导致无法匹配。

## 已根据新增截图补齐的友人场模板

| 文件名 | 内容 |
| --- | --- |
| `friendly_header.png` | 友人场入口页标题 |
| `friendly_create.png` | 创建房间按钮 |
| `friendly_create_header.png` | 创建房间设置页标题 |
| `friendly_players_3.png` / `friendly_players_4.png` | 可点击的三人/四人选项 |
| `friendly_selected_3.png` / `friendly_selected_4.png` | 已选中相应人数的标识，必须与未选中状态不同 |
| `friendly_confirm.png` | 确认创建按钮 |
| `friendly_room_header.png` | 房内标题，不含房间号 |
| `friendly_room_3.png` / `friendly_room_4.png` | 房内右侧的实际人数模式 |
| `friendly_invite.png` | 空座位的邀请好友按钮，用于排除空席 |
| `friendly_add_computer.png` | 从第 8 张截图裁取的添加电脑按钮，在每个空位内匹配 |
| `friendly_ready_stamp.png` | 房主卡片的绿色准备印章，用颜色掩码检查每个座位 |
| `friendly_start_label.png` | 开始按钮文字，用于确认按钮用途 |

友人房使用人数模式、各座位是否为空、各座位准备印章、开始按钮文字和可用颜色的组合判断，不依赖一张“全员准备”大图。开启自动添加电脑后，空席必须同时检测到邀请和添加电脑按钮才派生相应座位的动作；点击后等该席按钮消失，再处理下一个。只有每个座位都有准备标识、没有空席，并且“开始”按钮可用才输出开局动作；按钮和人数状态仍须连续稳定。大厅取消操作间隔不取消这些视觉确认。

目前已从第 5～9 张截图补齐创建、人数切换、补电脑和空房间等待所需资源，已验证空房间仅房主准备时不会开局。四人房创建与满员准备后开局已有实机验证；新增补电脑规划通过三/四人原图及合成状态测试，完整自动补位链路本次未再次实机操作。玉、王座暂不提供。`selected_gold.png` 尚未提供：从大厅连续选金之间可沿用已确认选择，在已打开金场人数页面中途启动时需先返回列表，或补充对应标题模板。
