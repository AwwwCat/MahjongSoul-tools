from math import hypot
from random import Random
from threading import Event, Lock
from time import monotonic

from .config import ControlSettings
from .window import WindowTarget


class MouseCancelled(RuntimeError):
    pass


class FrameExpired(MouseCancelled):
    """The input was not sent. Re-evaluate the next captured frame."""


class FrameGuard:
    """Check both immediate freshness and the time left for a planned movement."""

    def __init__(self, fresh, frame):
        self.fresh = fresh
        self.frame = frame

    def __call__(self, reserve=0.0):
        return self.fresh(self.frame, reserve=reserve)


def trajectory(start, end, curvature, steps, rng):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = max(1, hypot(dx, dy))
    bend = min(120, length * curvature) * rng.choice((-1, 1))
    nx, ny = -dy / length * bend, dx / length * bend
    first = (start[0] + dx * 0.30 + nx, start[1] + dy * 0.30 + ny)
    second = (start[0] + dx * 0.72 + nx * .55, start[1] + dy * 0.72 + ny * .55)
    points = []
    for index in range(1, steps + 1):
        t = index / steps
        t = t * t * t * (10 + t * (-15 + t * 6))
        u = 1 - t
        points.append(tuple(round(u**3 * start[axis] + 3*u*u*t*first[axis] + 3*u*t*t*second[axis] + t**3*end[axis]) for axis in (0, 1)))
    points[-1] = tuple(end)
    return points


class MouseController:
    def __init__(self, settings=None, *, backend=None, target_factory=WindowTarget, rng=None):
        self.settings = (settings or ControlSettings()).validate()
        self._backend = backend
        self._target_factory = target_factory
        self._rng = rng or Random()
        self._state_lock = Lock()
        self._action_lock = Lock()
        self._cancel = Event()
        self._cancel.set()

    @property
    def enabled(self):
        return not self._cancel.is_set()

    def enable(self):
        with self._state_lock:
            if self._cancel.is_set():
                self._cancel = Event()

    def disable(self):
        with self._state_lock:
            self._cancel.set()

    def configure(self, settings):
        settings.validate()
        self.disable()
        self.settings = settings

    def click_client(self, hwnd, bbox, image_size, *, guard=None, reuse_position=False, skip_reaction=False):
        if not isinstance(reuse_position, bool):
            raise ValueError("复用鼠标落点开关必须为布尔值。")
        if not isinstance(skip_reaction, bool):
            raise ValueError("跳过反应等待开关必须为布尔值。")
        return self._perform(hwnd, bbox, image_size, guard=guard, reuse_position=reuse_position,
                             skip_reaction=skip_reaction)

    def move_client(self, hwnd, bbox, image_size, *, guard=None):
        return self._perform(hwnd, bbox, image_size, guard=guard, move_only=True)

    def scroll_client(self, hwnd, bbox, image_size, steps, *, guard=None):
        if isinstance(steps, bool) or not isinstance(steps, int) or not -6 <= steps <= 6 or steps == 0:
            raise ValueError("滚动幅度必须是 -6～6 的非零整数。")
        return self._perform(hwnd, bbox, image_size, scroll=steps, guard=guard)

    def _perform(self, hwnd, bbox, image_size, scroll=None, guard=None, move_only=False, reuse_position=False,
                 skip_reaction=False):
        if not self._action_lock.acquire(blocking=False):
            return False
        cancel, settings = self._cancel, self.settings
        pressed = False
        backend = None
        try:
            if cancel.is_set():
                return False
            if self._backend is None:
                import pyautogui
                self._backend = pyautogui
            backend = self._backend
            target = self._target_factory(hwnd)
            initial = target.bounds()
            left, top, width, height = initial
            if tuple(image_size) != (width, height):
                raise MouseCancelled("窗口尺寸已变化，等待新的截图。")
            x, y, w, h = bbox
            if w <= 0 or h <= 0 or x < 0 or y < 0 or x+w > width or y+h > height:
                raise MouseCancelled("点击区域超出雀魂客户区。")
            jitter = min(settings.jitter, w / 5, h / 5)
            end = (round(left+x+w*.5+self._rng.uniform(-jitter,jitter)), round(top+y+h*.55+self._rng.uniform(-jitter,jitter)))
            start = tuple(backend.position())
            keep_position = (reuse_position and left+x+2 <= start[0] < left+x+w-2
                             and top+y+2 <= start[1] < top+y+h-2)
            if keep_position:
                end = start
            if not backend.onScreen(*end):
                raise MouseCancelled("目标超出主显示器可控制范围。")
            if not backend.onScreen(*start):
                raise MouseCancelled("请先把鼠标移到主显示器。")
            duration = 0 if keep_position else self._rng.uniform(settings.move_min, settings.move_max)
            points = [] if keep_position else trajectory(start, end, settings.curvature, max(2, round(duration*settings.sample_hz)), self._rng)
            if any(not backend.onScreen(*point) for point in points):
                points = trajectory(start, end, 0, len(points), self._rng)

            def check(expected=None, tolerance=20):
                if cancel.is_set():
                    raise MouseCancelled("鼠标控制已关闭。")
                if target.bounds() != initial:
                    raise MouseCancelled("窗口移动或失去焦点，动作已停止。")
                backend.failSafeCheck()
                if expected is not None:
                    actual = backend.position()
                    if hypot(actual[0]-expected[0], actual[1]-expected[1]) > tolerance:
                        raise MouseCancelled("检测到手动移动鼠标，动作已停止。")
                if guard is not None and not guard():
                    raise FrameExpired("截图已过期，已取消本次动作，等待新截图。")

            check()
            reaction = 0 if skip_reaction else self._rng.uniform(settings.reaction_min, settings.reaction_max)
            if isinstance(guard, FrameGuard) and not guard(reaction + duration + .05):
                raise FrameExpired("截图剩余时间不足以完成移动，等待新截图。")
            if reaction and cancel.wait(reaction):
                raise MouseCancelled("鼠标控制已关闭。")
            if isinstance(guard, FrameGuard) and not guard(duration + .05):
                raise FrameExpired("反应等待后截图剩余时间不足，等待新截图。")
            previous = start
            began = monotonic()
            for index, point in enumerate(points, 1):
                check(previous)
                if not backend.onScreen(*point):
                    raise MouseCancelled("轨迹超出主显示器范围。")
                backend.moveTo(*point, duration=0, _pause=False)
                previous = point
                if cancel.wait(max(0, began+index*duration/len(points)-monotonic())):
                    raise MouseCancelled("鼠标控制已关闭。")
            target.check_point(end)
            check(end, tolerance=2)
            if move_only:
                return True
            if scroll is not None:
                backend.scroll(scroll, _pause=False)
                return True
            pressed = True
            backend.mouseDown(button="left", _pause=False)
            if cancel.wait(settings.click_hold):
                raise MouseCancelled("鼠标控制已关闭。")
            return True
        except FrameExpired:
            # Expiry precedes mouseDown/scroll. Keep the user's current permission.
            raise
        except Exception:
            self.disable()
            raise
        finally:
            try:
                if pressed and backend is not None:
                    try:
                        backend.mouseUp(button="left", _pause=False)
                    except Exception:
                        self.disable()
                        # Emergency release must also work when the cursor reached a failsafe corner.
                        backend.platformModule._mouseUp(*backend.position(), "left")
                        raise
            finally:
                self._action_lock.release()
