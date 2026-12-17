# validation.py

副露明确标记 is_back=True 的未知牌允许进入分组，parse_melds 仅凭两张同名正面和两张牌背还原四张闭门暗杠；物理计数按四张而非忽略牌背，未知正面仍拒绝。稳定键包含 label 和 is_back，翻牌不会复用旧状态。其他手牌、摸牌、牌河未知牌规则保持严格。

`validate_position(..., waiting_for_draw=True)` 专用于鸣牌响应：要求暗手为 13 减去每副露组 3 张且摸牌区为空，其他完整牌区、全局四张上限与副露合法性校验不变。普通切牌默认仍严格要求 14 减去每组副露 3 张。ControlAdapter 用此模式确认可碰来牌，不用于放宽切牌条件。

## 职责、依赖与输入

提供视觉结果进入切牌分析前的结构校验。依赖标准库数据类、已有分析配置读取器、牌标签与副露解析函数，不加载视觉模型。输入是具有 `regions` 和可选 `image_size` 的视觉结果。

## 执行流程

1. `load_stable_frames()` 读取根配置 `analysis.validation_stable_frames`，默认 3，拒绝非正整数与布尔值。
2. validate_position 默认要求十个牌区；显式 hand_only=True 仅要求 hand/draw/meld_self，visible 返回空元组，旁家未知信息不进入建议。两种模式均要求所选区域 tiles 为列表或元组、全部已知完整、张数及自家副露合法；不手工补牌。
3. 对 `complete=False`、未识别牌、非法标签立即报错，不静默忽略未知可见牌。兼容没有 `complete` 字段的旧快照时仅做其余结构检查。
4. 将牌面转换为 34 格式，检查牌河不超过当前 24 格，并校验有槽位信息时不存在重复、跳格和越界。
5. 摸牌区最多一张。所选每个副露区只调用一次 state.tiles.parse_melds，复用结果校验实体数量和生成自家副露。拒绝不完整、非法或存在多种分组的结果。
6. 己方暗手加摸牌必须正好为 `14 - 3 × 自家副露组数`。将己方牌、四家牌河和其他副露合并校验，同种牌总数不得超过四张，赤五与普通五合并计数。
7. 返回不可变 `ValidatedPosition`，保存暗手、己方副露、其他可见牌和用于连续帧确认的 `key`。

## 重要接口与调用关系

牌区顺序与签名来自 state 的 OWN_REGIONS、REQUIRED 和 signature，保留 REQUIRED_REGIONS 作为完整区域的导入名；`REGION_NAMES` 用于中文等待原因。`key` 包含图像尺寸、固定区域顺序与各牌原标签顺序，保留赤五区别，不把坐标微小抖动当成新牌局。`AnalysisEngine` 用 key 做连续帧确认；`YakumanAdvisor.recommend_from_vision()` 复用结构校验。

## 约束与边界

规则通过不代表视觉真值或真实回合提示。当前使用完整待切牌形态作为候选；实体漏检、稳定误认、未识别暗杠等仍需视频真值验证。仅自家牌模式的建议明确缺少旁家与牌河信息，不能用于宣称完整场面判断。完整模式保持原十区要求；这里不补牌、不猜未知牌、不沿用过时建议。

分析器构造还调用 load_max_pending_frames，读取 analysis.validation_max_pending_frames，缺省 2，只接受 0～5 整数且拒绝布尔值；0 禁用短暂等待保留。此参数仅影响确认计数，不改变 validate_position 的完整性、未知牌、副露或全局四张限制。
