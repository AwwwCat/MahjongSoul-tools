from dataclasses import dataclass


@dataclass(frozen=True)
class ControlResult:
    performed: bool = False
    action: object | None = None


class ControlAdapter:
    """Control stage interface; input injection stays disabled until implemented."""

    def execute(self, analysis_result) -> ControlResult:
        return ControlResult()
