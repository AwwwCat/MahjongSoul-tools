from dataclasses import dataclass

from .yakuman import YakumanAdvisor, YakumanRecommendation


@dataclass(frozen=True)
class AnalysisResult:
    vision_result: object
    recommendation: YakumanRecommendation | None = None

    @property
    def discard_tile(self) -> int | None:
        if self.recommendation is None:
            return None
        return self.recommendation.discard_tile

    @property
    def discard_label(self) -> str | None:
        if self.recommendation is None:
            return None
        return self.recommendation.discard_label


class AnalysisEngine:
    """Convert recognized tiles into the current yakuman-oriented discard."""

    def __init__(self, advisor: YakumanAdvisor | None = None):
        self._advisor = advisor or YakumanAdvisor()

    def analyze(self, vision_result) -> AnalysisResult:
        recommendation = self._advisor.recommend_from_vision(vision_result)
        return AnalysisResult(
            vision_result=vision_result,
            recommendation=recommendation,
        )
