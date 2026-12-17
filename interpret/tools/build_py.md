# build.py

构建器仅支持 vision.tile_model=yolo，缺省亦为 yolo；只复制 models/yolo 和 OCR。YOLO 缺失时拒绝构建。Ultralytics、PyTorch、Transformers 均显式排除，不进入运行包。清理未重新打包历史 exe。

## 职责与依赖

在 Windows 上用当前解释器、PyInstaller、Pillow 生成独立文件夹运行包。输入为根 config.json 的版本，可选新输出目录和新构建日志路径；不读个人 settings.ini，不提交 Git。

## 执行流程

1. 校验平台与三段数字版本号，读取 application.name 用于 Windows 文件描述、产品名和使用说明，空值回退到“雀魂小工具箱”。输出目录和 exe 继续使用原有英文命名。输出绝对路径必须位于项目 build 下且尚不存在，保留旧构建。
2. 先检查 models/yolo/model.onnx 已存在，缺失即拒绝构建，提示导出训练模型。在 build/_work 下以 UUID 创建独立中间目录，使用正常父目录 ACL 继承，避免 Windows 私有临时目录权限阻止发布或用户运行。根据现有 PNG logo 生成多尺寸 ICO，不修改用户原图。windows_version 生成 Windows 四段文件版本与三段产品版本文本，--version-file 写入 PE 资源；每段不得超过 65535。
3. 以源码入口构建 `onedir` 运行包。`--windowed` 使用 Windows 图形子系统，双击只打开应用界面。出牌记录仍由应用写入 `logs/table/`。构建显式排除 torch、transformers、onnx 导出工具及未使用的 TensorFlow、Matplotlib、IPython、pytest。Windows 打包环境使用 ONNX Runtime GPU 1.23～1.26 提供可选 CUDA 接口，但不安装 CUDA extras。
4. 有 --log 时独占创建日志并重定向构建输出，失败保留诊断并抛出退出错误。
5. 成功后复制 resources、logo、本地 YOLO/OCR 模型和授权说明，以及界面读取的 ANNOUNCEMENT.md、LICENSE。根目录的 README.md、UPDATE.md 和资源、模型中的 README.md 仅在源码保留。依赖随包授权文件保持完整。YOLO 复制时忽略 safetensors/bin/pt/pth 及导出临时文件。strip_cuda_runtimes 从本次生成的应用目录中剔除 CUDA/cuDNN DLL 和未使用的 TensorRT 接口，保留 onnxruntime_providers_cuda.dll；若仍发现 torch 目录则拒绝发布。config.json 写入该版本并将发行包公告设为未读。
6. 不复制开发者 settings.ini、logs、reference、tests 或源码。发布配置副本去掉旧版 window.title，源配置保持不变。生成的 settings.ini 默认自家牌模式、不开运行后最小化，[window] 的 title 为“雀魂麻將”。生成中文使用说明，指出必须保留整个文件夹及已实现和未完善的功能。
7. 全部组装成功后，由 publish_application 将完整应用文件夹移动到最终输出目录，exe 与配置、资源、模型、_internal 直接位于输出根层，再打印 BUILD_RESULT。Windows 可能在链接 exe 后短暂占用文件，PermissionError 每隔 1 秒重试，最多 10 次；每次重试前再次拒绝已有目标，其他错误不吞掉。中间文件保留在 build/_work 便于诊断，不随软件分发；失败时不发布半成品，不覆盖已有输出。

## 调用与边界

从根目录执行 python -m tools.build。默认最终输出为 build/MahjongSoul-tools-v版本-时间；--output 指定最终软件目录，而不是包含 dist 的工作目录。构建依赖在 requirements.txt，生成 spec、工作目录、图标和运行包均在 build 内。发布通过同一磁盘目录重命名完成，最终目标不得存在。打包不代表已验证，需另运行冻结 exe 的 --smoke-test，并将输出放在 tests/output。CUDA/cuDNN 必须由系统提供，缺少时正式模型自动使用 CPU；构建器不会删除用户原成品中的任何文件。

用标准库 json 读取并校验根配置、版本、视觉设置与公告对象。仅在发布副本中将 announcement.read 设为 false，保留其余字段和开发目录中的原始文件。
