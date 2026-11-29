from abc import ABC, abstractmethod

from app.schemas.ai import LectureAnalysisInput, LectureSummary, TeachingFeedback


class AIProvider(ABC):
    """Typed contract implemented by lecture-analysis providers."""

    @abstractmethod
    def summarize_lecture(self, request: LectureAnalysisInput) -> LectureSummary:
        """Return a validated structured summary of the supplied lecture text."""

    @abstractmethod
    def provide_teaching_feedback(
        self, request: LectureAnalysisInput
    ) -> TeachingFeedback:
        """Return structured feedback grounded only in supplied lecture text."""
