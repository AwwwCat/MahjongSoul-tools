from dataclasses import dataclass
from time import perf_counter, perf_counter_ns
from threading import Event, Lock

from PySide6.QtCore import QThread, Signal

from ..analysis import AnalysisEngine, AnalysisResult
from ..analysis.table_log import TableEventLog
from ..control import ControlAdapter, ControlResult
from ..vision import MahjongVision
from .window import CapturePending, WindowCapture


@dataclass(frozen=True)
class PipelineUpdate:
    captured_at: str
    hwnd: int
    title: str
    image_size: tuple[int, int]
    vision_result: object
    analysis_result: object
    control_result: object
    capture_ms: float
    vision_ms: float
    pipeline_ms: float


class CapturePipeline(QThread):
    """Capture at a fixed cadence and pass every frame through all stages."""

    frame_processed = Signal(object)
    stage_error = Signal(str)
    capture_waiting = Signal(str)

    def __init__(
        self,
        hwnd: int,
        interval_ms: int = 200,
        *,
        capture_factory=WindowCapture,
        vision_factory=MahjongVision,
        vision_regions=None,
        analysis=None,
        control=None,
        strategy_log=None,
    ):
        super().__init__()
        self.hwnd = int(hwnd)
        self.interval_ms = max(20, int(interval_ms))
        self._capture_factory = capture_factory
        self._vision_factory = vision_factory
        self._vision_regions = None if vision_regions is None else tuple(vision_regions)
        self._analysis = analysis or AnalysisEngine()
        self._control = control or ControlAdapter()
        set_hand_only = getattr(self._control, "set_hand_only", None)
        if callable(set_hand_only):
            set_hand_only(getattr(self._analysis, "hand_only", False) is True)
        set_call_evaluator = getattr(self._control, "set_call_evaluator", None)
        if callable(set_call_evaluator):
            set_call_evaluator(getattr(self._analysis, "evaluate_call", None))
        self._stop_event = Event()
        self._strategy_log = strategy_log
        self._analysis_lock = Lock()
        self._pending_analysis = None

    def set_analysis(self, analysis):
        """Queue a complete immutable-configuration engine for the next frame."""
        with self._analysis_lock:
            self._pending_analysis = analysis

    def _apply_pending_analysis(self):
        with self._analysis_lock:
            pending = self._pending_analysis
            self._pending_analysis = None
        if pending is not None:
            self._analysis = pending
            bind_mode = getattr(self._control, "set_hand_only", None)
            if callable(bind_mode):
                bind_mode(pending.hand_only)
            bind_call = getattr(self._control, "set_call_evaluator", None)
            if callable(bind_call):
                bind_call(pending.evaluate_call)

    def stop(self):
        self._stop_event.set()
        disable = getattr(self._control, "disable", None)
        if callable(disable):
            disable()

    def run(self):
        trace = None if self._strategy_log is False else self._strategy_log
        if trace is None and self._strategy_log is not False:
            trace = TableEventLog(warning=self.capture_waiting.emit)
        try:
            capture = self._capture_factory(self.hwnd)
            vision = self._vision_factory()
        except Exception as error:
            if trace is not None:
                trace.error(f"采集管线初始化失败：{error}")
            self.stage_error.emit(f"采集管线初始化失败：{error}")
            return

        last_error = None
        while not self._stop_event.is_set():
            started = perf_counter()
            pipeline_started = perf_counter_ns()
            try:
                self._apply_pending_analysis()
                frame = capture.capture()
                vision_started = perf_counter_ns()
                prepare = getattr(self._control, "process_frame", None)
                control_result = prepare(frame) if callable(prepare) else ControlResult()
                if control_result.handled:
                    vision_result = None
                    vision_ms = 0.0
                    action = control_result.action
                    new_round = isinstance(action, str) or (isinstance(action, dict) and action.get("type") == "settlement")
                    reset = getattr(self._analysis, "reset_target", self._analysis.reset) if new_round else self._analysis.reset
                    reset()
                    analysis_result = AnalysisResult(None, status=control_result.status)
                else:
                    vision_result = vision.recognize(
                        frame.pixels,
                        regions=self._vision_regions,
                        incremental=True,
                    )
                    vision_ms = (perf_counter_ns() - vision_started) / 1_000_000
                    observer = getattr(self._control, "observe_vision", None)
                    if callable(observer):
                        observer(vision_result)
                    react = getattr(self._control, "process_reactions", None)
                    response = react(frame, vision_result) if callable(react) else None
                    if response is not None and response.handled:
                        control_result = response
                        self._analysis.reset()
                        analysis_result = AnalysisResult(vision_result, status=response.status)
                    else:
                        analysis_result = self._analysis.analyze(vision_result)
                if (
                    getattr(analysis_result, "decision_ready", False)
                    and (getattr(analysis_result, "decision_updated", False) or getattr(self._control, "retry_decision", False))
                    and analysis_result.discard_tile is not None
                ):
                    control_result = self._control.execute(analysis_result)
                height, width = frame.pixels.shape[:2]
                update = PipelineUpdate(
                    captured_at=frame.captured_at,
                    hwnd=frame.hwnd,
                    title=frame.title,
                    image_size=(width, height),
                    vision_result=vision_result,
                    analysis_result=analysis_result,
                    control_result=control_result,
                    capture_ms=frame.capture_ms,
                    vision_ms=vision_ms,
                    pipeline_ms=(perf_counter_ns() - pipeline_started) / 1_000_000,
                )
                if trace is not None:
                    state = getattr(self._analysis, "strategy_state", None)
                    trace.record(update, state=state if isinstance(state, dict) else None)
                self.frame_processed.emit(update)
                if last_error is not None:
                    last_error = None
            except CapturePending as error:
                self._analysis.reset()
                message = str(error)
                if message != last_error:
                    self.capture_waiting.emit(message)
                    last_error = message
            except Exception as error:
                disable = getattr(self._control, "disable", None)
                if callable(disable):
                    disable()
                reset = getattr(self._analysis, "reset", None)
                if callable(reset):
                    reset()
                message = str(error)
                if message != last_error:
                    if trace is not None:
                        trace.error(message)
                    self.stage_error.emit(message)
                    last_error = message

            remaining = self.interval_ms / 1000 - (perf_counter() - started)
            if remaining > 0:
                self._stop_event.wait(remaining)
