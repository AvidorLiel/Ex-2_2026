from app.core.config import settings
from app.schemas.ai import LectureAnalysisInput, LectureSummary, TeachingFeedback
from app.services.ai_provider import AIProvider
from app.services.deterministic_mock_provider import DeterministicMockProvider


class UnsupportedAIProviderError(ValueError):
    """Raised when configuration names an AI provider without an adapter."""


def _build_provider(provider_name: str) -> AIProvider:
    if provider_name == "deterministic_mock":
        return DeterministicMockProvider()
    raise UnsupportedAIProviderError(
        "Unsupported AI provider configuration; available provider: deterministic_mock"
    )


class AIService:
    """Select and delegate to the configured AI provider."""

    def __init__(self, provider_name: str | None = None) -> None:
        selected_name = settings.AI_PROVIDER if provider_name is None else provider_name
        self._provider = _build_provider(selected_name)

    @property
    def provider(self) -> AIProvider:
        return self._provider

    def summarize_lecture(self, request: LectureAnalysisInput) -> LectureSummary:
        return self._provider.summarize_lecture(request)

    def provide_teaching_feedback(
        self, request: LectureAnalysisInput
    ) -> TeachingFeedback:
        return self._provider.provide_teaching_feedback(request)
