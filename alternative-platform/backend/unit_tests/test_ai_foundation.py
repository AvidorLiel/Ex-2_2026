import pytest
from pydantic import ValidationError

from app.schemas.ai import LectureAnalysisInput, LectureSummary, TeachingFeedback
from app.services.ai_provider import AIProvider
from app.services.ai_service import AIService, UnsupportedAIProviderError
from app.services.deterministic_mock_provider import DeterministicMockProvider


HEBREW_LECTURE_TEXT = (
    "למידה פעילה מעודדת את הסטודנטים להשתתף בתהליך הלמידה. "
    "שאלות מנחות עוזרות לקשר בין רעיונות חדשים לידע קודם. "
    "דוגמה מעשית מאפשרת לבחון את ההבנה וליישם את העקרונות."
)

SUMMARY_SCHEMA_PAYLOAD = {
    "status": "ready",
    "lecture_title": "Lecture",
    "summary": "A summary.",
    "key_points": ["A key point."],
    "notice": "Analysis notice.",
}

FEEDBACK_SCHEMA_PAYLOAD = {
    "status": "ready",
    "observations": ["An observation."],
    "suggestions": ["A suggestion."],
    "reflection_questions": ["A question?"],
    "notice": "Analysis notice.",
}


def _request(transcript=HEBREW_LECTURE_TEXT, language="he"):
    return LectureAnalysisInput(
        lecture_title="למידה פעילה",
        transcript=transcript,
        language=language,
    )


def test_mock_provider_implements_typed_contract():
    provider = DeterministicMockProvider()
    request = _request()

    assert isinstance(provider, AIProvider)
    assert isinstance(provider.summarize_lecture(request), LectureSummary)
    assert isinstance(provider.provide_teaching_feedback(request), TeachingFeedback)


def test_mock_outputs_are_deterministic_for_identical_input():
    provider = DeterministicMockProvider()
    request = _request()

    assert provider.summarize_lecture(request) == provider.summarize_lecture(request)
    assert provider.provide_teaching_feedback(request) == provider.provide_teaching_feedback(request)


def test_mock_supports_hebrew_and_marks_analysis_as_simulated():
    provider = DeterministicMockProvider()

    summary = provider.summarize_lecture(_request())
    feedback = provider.provide_teaching_feedback(_request())

    assert "סיכום הדגמה" in summary.summary
    assert "מדומה" in summary.notice
    assert "מדומה" in feedback.notice
    assert summary.analysis_kind == "simulated_mock"
    assert feedback.analysis_kind == "simulated_mock"


@pytest.mark.parametrize("transcript", ["", "למידה פעילה בכיתה"])
def test_empty_and_insufficient_input_are_reported_honestly(transcript):
    provider = DeterministicMockProvider()
    request = _request(transcript)

    summary = provider.summarize_lecture(request)
    feedback = provider.provide_teaching_feedback(request)

    assert summary.status == "insufficient_input"
    assert summary.key_points == []
    assert feedback.status == "insufficient_input"
    assert feedback.observations == []


def test_provider_outputs_validate_against_pydantic_schemas():
    provider = DeterministicMockProvider()
    request = _request(language="en")

    summary = provider.summarize_lecture(request)
    feedback = provider.provide_teaching_feedback(request)

    assert LectureSummary.model_validate(summary.model_dump()) == summary
    assert TeachingFeedback.model_validate(feedback.model_dump()) == feedback
    with pytest.raises(ValidationError):
        LectureSummary.model_validate({"status": "unknown"})


@pytest.mark.parametrize(
    ("schema", "payload"),
    [
        (LectureSummary, SUMMARY_SCHEMA_PAYLOAD),
        (TeachingFeedback, FEEDBACK_SCHEMA_PAYLOAD),
    ],
)
@pytest.mark.parametrize("analysis_kind", ["simulated_mock", "provider_generated"])
def test_output_schemas_accept_supported_analysis_kinds(schema, payload, analysis_kind):
    result = schema.model_validate({**payload, "analysis_kind": analysis_kind})

    assert result.analysis_kind == analysis_kind


@pytest.mark.parametrize(
    ("schema", "payload"),
    [
        (LectureSummary, SUMMARY_SCHEMA_PAYLOAD),
        (TeachingFeedback, FEEDBACK_SCHEMA_PAYLOAD),
    ],
)
def test_output_schemas_reject_unsupported_analysis_kind(schema, payload):
    with pytest.raises(ValidationError):
        schema.model_validate({**payload, "analysis_kind": "unrecognized_provider"})


def test_ai_service_selects_provider_from_settings(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AI_PROVIDER", "deterministic_mock")

    assert isinstance(AIService().provider, DeterministicMockProvider)


def test_ai_service_rejects_unsupported_provider_without_fallback(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AI_PROVIDER", "unimplemented_external_provider")

    with pytest.raises(UnsupportedAIProviderError, match="Unsupported AI provider"):
        AIService()
