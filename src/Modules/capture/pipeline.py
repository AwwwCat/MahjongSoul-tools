from dataclasses import dataclass, replace
from time import perf_counter, perf_counter_ns
from threading import Event, Lock

from PySide6.QtCore import QThread, Signal

from ..analysis import AnalysisEngine, AnalysisResult
from ..analysis.table_log import TableEventLog
from ..control import ControlAdapter, ControlResult, table_read_only_reason
from ..vision import MahjongVision
from ..state import TRACKED_REGIONS, TableTracker, calibration_regions, regions_for_players
from ..vision.scene import SceneObserver, ObservedFrame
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
    table_state: object = None
    raw_vision_result: object = None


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
        self._control = control or ControlAdapter()
        self._bind_analysis(analysis or AnalysisEngine())
        self._stop_event = Event()
        self._strategy_log = strategy_log
        self._analysis_lock = Lock()
        self._pending_analysis = None
        self._calibration_requested = Event()
        self._calibration_regions = None

    def request_calibration(self, regions=None):
        regions = calibration_regions(regions)
        with self._analysis_lock:
            if not self._calibration_requested.is_set():
                self._calibration_regions = regions
            elif regions is None or self._calibration_regions is None:
                self._calibration_regions = None
            else:
                self._calibration_regions = tuple(dict.fromkeys((*self._calibration_regions, *regions)))
            self._calibration_requested.set()

    def set_analysis(self, analysis):
        """Queue a complete immutable-configuration engine for the next frame."""
        with self._analysis_lock:
            self._pending_analysis = analysis

    def _bind_analysis(self, analysis):
        self._analysis = analysis
        bind_mode = getattr(self._control, "set_hand_only", None)
        if callable(bind_mode):
            bind_mode(getattr(analysis, "hand_only", False) is True)
        bind_call = getattr(self._control, "set_call_evaluator", None)
        if callable(bind_call):
            bind_call(getattr(analysis, "evaluate_call", None))

    def _apply_pending_analysis(self):
        with self._analysis_lock:
            pending = self._pending_analysis
            self._pending_analysis = None
        if pending is not None:
            self._bind_analysis(pending)

    def _reset_round_consumers(self):
        reset_target = getattr(self._analysis, "reset_target", self._analysis.reset)
        reset_target()
        reset_control = getattr(self._control, "reset_round", None)
        if callable(reset_control):
            reset_control()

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
            if isinstance(vision, MahjongVision):
                vision.enable_stream_location()
            tracked = getattr(vision, "supports_state_tracking", False) is True
            tracker = TableTracker() if tracked else None
            regions = self._vision_regions
            if tracked:
                regions = tuple(dict.fromkeys((*regions, "dora"))) if regions else TRACKED_REGIONS
            scene_observer = SceneObserver() if tracked else None
            settling = False
            table_state = None
        except Exception as error:
            if trace is not None:
                trace.error(f"采集管线初始化失败：{error}")
            self.stage_error.emit(f"采集管线初始化失败：{error}")
            return

        last_error = None
        while not self._stop_event.is_set():
            started = perf_counter()
            interval = self.interval_ms / 1000
            pipeline_started = perf_counter_ns()
            try:
                self._apply_pending_analysis()
                if tracker is not None and self._calibration_requested.is_set():
                    with self._analysis_lock:
                        requested = self._calibration_regions
                        self._calibration_requested.clear()
                        self._calibration_regions = None
                    tracker.request_calibration(requested)
                    vision.reset_tracking()
                    self._analysis.reset()
                frame = capture.capture()
                height, width = frame.pixels.shape[:2]
                vision_started = perf_counter_ns()
                scene = None
                if scene_observer is not None:
                    friendly_start = getattr(self._control, "friendly_start_active", False) is True
                    scene = scene_observer.observe(frame.pixels, friendly_start=friendly_start)
                raw_vision_result = None
                if scene is not None:
                    frame = ObservedFrame(frame, scene)
                    if (scene.phase == "settlement" and scene.settlement is not None
                            and scene.settlement.bbox is not None and not settling):
                        tracker.reset_round()
                        vision.reset_tracking()
                        self._reset_round_consumers()
                        settling = True
                    elif scene.phase == "playing":
                        settling = False
                    if table_state is not None and scene.phase != "playing":
                        table_state = replace(table_state, ready=False, phase=scene.phase,
                                              metadata={**table_state.metadata, **scene.metadata})
                prepare = getattr(self._control, "process_frame", None)
                control_result = prepare(frame) if callable(prepare) else ControlResult()
                if control_result.handled or (scene is not None and scene.phase != "playing"):
                    vision_result = None
                    vision_ms = (perf_counter_ns()-vision_started)/1_000_000 if scene is not None else 0.0
                    action = control_result.action
                    new_round = isinstance(action, str) or (isinstance(action, dict) and action.get("type") == "settlement")
                    reset = getattr(self._analysis, "reset_target", self._analysis.reset) if new_round else self._analysis.reset
                    reset()
                    analysis_result = AnalysisResult(None, status=control_result.status or (f"牌桌状态待确认：{scene.phase}" if scene else "等待场景确认"))
                else:
                    if tracker is not None:
                        previous_round = tracker.round_id
                        if tracker.prepare_frame((width, height), scene.metadata):
                            vision.reset_tracking()
                            if tracker.round_id != previous_round:
                                self._reset_round_consumers()
                            else:
                                self._analysis.reset()
                        vision.set_confirmed_regions(tracker.confirmed_regions())
                    vision_result = vision.recognize(
                        frame.pixels,
                        regions=regions_for_players(regions, tracker.players, tracker.empty_seat)
                        if tracker is not None else regions,
                        incremental=True,
                    )
                    if tracker is not None:
                        raw_vision_result = vision_result
                        # A drawn hand or a just completed call needs a fresh
                        # confirmation frame, not a second wait at idle cadence.
                        count = sum(len(raw_vision_result.regions.get(n, {}).get("tiles", ()))
                                    for n in ("hand", "draw"))
                        if 2 <= count <= 14 and count % 3 == 2:
                            interval = min(interval, .08)
                        vision_result = tracker.update(vision_result, phase=scene.phase, metadata=scene.metadata)
                        table_state = vision_result
                        if isinstance(vision, MahjongVision):
                            vision.set_confirmed_riichi(table_state.metadata.get("riichi") or {})
                    vision_ms = (perf_counter_ns() - vision_started) / 1_000_000
                    observer = getattr(self._control, "observe_vision", None)
                    if callable(observer):
                        observer(vision_result)
                    react = getattr(self._control, "process_reactions", None)
                    reason = table_read_only_reason(vision_result) if tracker is not None else ""
                    if reason:
                        response = ControlResult(status=reason, handled=True)
                    else:
                        response = react(frame, vision_result) if callable(react) else None
                    if response is not None and response.handled:
                        control_result = response
                        self._analysis.reset()
                        analysis_result = AnalysisResult(vision_result, status=response.status)
                    elif raw_vision_result is not None and isinstance(self._analysis, AnalysisEngine):
                        analysis_result = self._analysis.analyze(vision_result, observation=raw_vision_result)
                    else:
                        analysis_result = self._analysis.analyze(vision_result)
                if (
                    getattr(analysis_result, "decision_ready", False)
                    and (getattr(analysis_result, "decision_updated", False) or getattr(self._control, "retry_decision", False))
                    and analysis_result.discard_tile is not None
                ):
                    control_result = self._control.execute(analysis_result)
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
                    table_state=table_state,
                    raw_vision_result=raw_vision_result,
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

            remaining = interval - (perf_counter() - started)
            if remaining > 0:
                self._stop_event.wait(remaining)
