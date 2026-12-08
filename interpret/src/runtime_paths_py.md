# runtime_paths.py

## 职责与依赖

用标准库 Path、sys 为源码和 Windows 运行包提供统一数据根目录，不创建目录、不改工作目录。

## 执行流程

`project_root()` 检查 sys.frozen：冻结程序返回 sys.executable 的父目录；源码返回本文件上两级的项目根。模块导入时生成 PROJECT_ROOT 快照。配置、素材、模型和日志全部通过该根解析，避免 PyInstaller 的内部代码目录或当前工作目录影响读写。

## 调用与边界

Pages.config 及 Modules 的采集、视觉、控制、役满配置引用本模块；原有 PROJECT_ROOT 导出仍保留。兼容 python src/main.py 的顶层导入和 python -m src.main 的包导入。运行包采用文件夹版，外部 config.json、resources、models 必须跟随 exe，不将可写配置放进临时解包目录。
