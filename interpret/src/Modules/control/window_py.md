# window.py

## 职责与依赖

WindowTarget 使用 ctypes 和 Win32 user32，把捕获图的客户区坐标转换成屏幕坐标，支持鼠标动作期间的窗口检查。

## 执行流程

1. 构造时检查 Windows，绑定所有 HWND、POINT、RECT 接口签名，避免 64 位句柄截断。
2. `bounds()` 验证窗口存在、可见、未最小化、前台根窗口一致，随后读取客户区尺寸和屏幕原点。
3. `check_point()` 在点击前用 WindowFromPoint 检查目标位置的根窗口，拒绝被其他窗口遮挡的位置。

## 调用与限制

MouseController 构造并在轨迹每步调用；不抢焦点、不自动移动窗口。相同游戏窗口内部的弹窗不能仅靠 WindowFromPoint 排除，还需要自动开局的页面模板和上游视觉状态。失败抛 OSError，由鼠标控制器停止动作。
