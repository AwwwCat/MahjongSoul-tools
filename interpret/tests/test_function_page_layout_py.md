# test_function_page_layout.py

## 职责与输入

使用 offscreen QApplication 检查功能页布局，复现长说明导致两列卡片溢出、滚动条贴住卡片的问题。不更改用户配置、不启动采集或鼠标。

## 执行流程

1. 用临时目录中的 settings.ini 创建 FunctionPage，隔离真实用户配置，应用真实主题；Windows 字体存在时加载用于离屏测试，让中文尺寸与实际布局接近。
2. 在默认/最小页面尺寸间缩放，并多次切换基本功能和自动役满，检查网格不宽于 viewport，卡片右侧至少留 12px。
3. 启用自动役满，检查每个滑条、百分比都位于卡片内部，卡片与竖向滚动条无横向重叠。
4. 检查短页面禁用空滚动条、长页面启用滚动条，两者 viewport 宽度保持一致。
5. 关闭测试控件，清理 Qt 对象。

## 调用与限制

运行 `python -m unittest discover -s tests -p test_function_page_layout.py -v`。输入在内存创建，视觉验证图位于 tests/output/function-layout。几何检查不证明所有系统主题和字体配置都相同；不验证役满策略与真实鼠标操作。
