# __init__.py

## 1. File Responsibility

视觉模块公开入口，导出识别器、结果对象、模板分类器、图像读写和标注函数。

## 2. Dependencies and Inputs

从 `.detector` 和 `.templates` 导入公开对象；不直接读取配置或图像。

## 3. Execution and Processing Flow

导入视觉包时加载识别与模板子模块，建立 `__all__` 后供上层使用。

## 4. Important Classes, Functions, and Variables

公开 `MahjongVision`、`VisionResult`、`TileTemplateBank`、`TemplateMatch`、`read_image`、`write_image` 和 `annotate`。

## 5. Call Relationships

`CapturePipeline` 和 `Pages.main_page` 通过本入口创建视觉识别器；命令行 `vision.__main__` 也使用这些对象。

## 6. Notes and Constraints

导入本包会加载 OpenCV、NumPy 和配置；YOLO 只在 hybrid/model 后端延迟加载，旧 sight 后端名称仅为 model 的兼容别名。
