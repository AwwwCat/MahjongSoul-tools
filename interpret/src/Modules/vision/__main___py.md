# __main__.py

## 1. File Responsibility

提供截图牌面识别的命令行入口，执行单张图片识别、JSONL 日志记录和可选标注输出。

## 2. Dependencies and Inputs

依赖 argparse、JSON、datetime、Path，以及视觉识别器和模板配置。输入包括图片路径、牌肤、模板目录、日志文件和调试图片路径。

## 3. Execution and Processing Flow

1. 解析命令行参数。
2. 读取图片并创建 `MahjongVision`。
3. 识别所有默认区域，组装带时间戳和图片路径的 JSON 对象。
4. 创建日志目录并追加一行 JSONL。
5. 统计检测和成功命名的牌张数并打印摘要。
6. 指定调试路径时写入标注图。

## 4. Important Classes, Functions, and Variables

`main()` 是唯一入口；`arguments.skin` 选择模板牌肤，`arguments.templates` 可覆盖模板目录。

## 5. Call Relationships

调用 `detector.MahjongVision`、`read_image`、`write_image`、`annotate` 和 `templates.TILE_SKINS`。

## 6. Notes and Constraints

缺少模板或图片无法解码时会抛出异常并以非零状态退出。日志目录是运行时输出，不应提交到版本控制。
