# build.py

## 职责与依赖

在 Windows 上用当前解释器、PyInstaller、Pillow 生成独立文件夹运行包。输入为根 config.json 的版本，可选新输出目录和新构建日志路径；不读个人 settings.ini，不提交 Git。

## 执行流程

1. 校验平台与三段数字版本号，解析输出绝对路径，必须位于项目 build 下且尚不存在；保留旧构建。
2. 模型缺少 model.onnx 时先调用 tools.export_sight 从本地模型导出并验证。在 build/_work 下以 UUID 创建独立中间目录，使用正常父目录 ACL 继承，避免 Windows 私有临时目录权限阻止发布或用户运行。根据现有 PNG logo 生成多尺寸 ICO，不修改用户原图。windows_version 生成 Windows 四段文件版本与三段产品版本文本，--version-file 写入 PE 资源；每段不得超过 65535。
3. 以源码入口构建 onedir/console 运行包，显式排除 torch、transformers、onnx 导出工具及未使用的 TensorFlow、Matplotlib、IPython、pytest。Windows 打包环境使用 ONNX Runtime GPU 1.23～1.26 提供可选 CUDA 接口，但不安装 CUDA extras。
4. 有 --log 时独占创建日志并重定向构建输出，失败保留诊断并抛出退出错误。
5. 成功后复制 resources、logo、本地 sight/OCR 模型和授权说明、公告与根说明文件；sight 仅复制 ONNX 和元数据，忽略 safetensors/bin/pt/pth 及导出临时文件。strip_cuda_runtimes 从本次生成的应用目录中剔除 CUDA/cuDNN DLL 和未使用的 TensorRT 接口，保留 onnxruntime_providers_cuda.dll；若仍发现 torch 目录则拒绝发布。config.json 写入该版本并将发行包公告设为未读。
6. 不复制开发者 settings.ini、logs、reference、tests 或源码。生成仅含 General 分组的干净 ini，默认自家牌模式、不开运行后最小化，其余功能/控制按应用安全默认值初始化。生成中文使用说明，指出必须保留整个文件夹及已实现/未完善边界。
7. 全部组装成功后，由 publish_application 将完整应用文件夹移动到最终输出目录，exe 与配置、资源、模型、_internal 直接位于输出根层，再打印 BUILD_RESULT。Windows 可能在链接 exe 后短暂占用文件，PermissionError 每隔 1 秒重试，最多 10 次；每次重试前再次拒绝已有目标，其他错误不吞掉。中间文件保留在 build/_work 便于诊断，不随软件分发；失败时不发布半成品，不覆盖已有输出。

## 调用与边界

从根目录执行 python -m tools.build。默认最终输出为 build/MahjongSoul-tools-v版本-时间；--output 指定最终软件目录，而不是包含 dist 的工作目录。构建依赖在 requirements.txt，生成 spec、工作目录、图标和运行包均在 build 内。发布通过同一磁盘目录重命名完成，最终目标不得存在。打包不代表已验证，需另运行冻结 exe 的 --smoke-test，并将输出放在 tests/output。CUDA/cuDNN 必须由系统提供，缺少时正式模型自动使用 CPU；构建器不会删除用户原成品中的任何文件。
