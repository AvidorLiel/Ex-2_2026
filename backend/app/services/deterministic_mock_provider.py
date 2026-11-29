import re

from app.schemas.ai import (
    LectureAnalysisInput,
    LectureSummary,
    TeachingFeedback,
)
from app.services.ai_provider import AIProvider


class DeterministicMockProvider(AIProvider):
    """Local deterministic analysis for development and demonstrations."""

    MINIMUM_WORDS = 8
    MAX_KEY_POINTS = 5
    MAX_EXCERPT_LENGTH = 400

    def summarize_lecture(self, request: LectureAnalysisInput) -> LectureSummary:
        sentences = self._sentences(request.transcript)
        sufficient = self._has_sufficient_input(request.transcript)

        if not sufficient:
            summary = self._insufficient_summary(request.language)
            key_points: list[str] = []
            status = "insufficient_input"
        else:
            excerpts = [self._truncate(item) for item in sentences[:3]]
            summary = self._summary_text(request.language, excerpts)
            key_points = [
                self._truncate(item) for item in sentences[: self.MAX_KEY_POINTS]
            ]
            status = "ready"

        return LectureSummary.model_validate(
            {
                "status": status,
                "lecture_title": request.lecture_title,
                "summary": summary,
                "key_points": key_points,
                "notice": self._notice(request.language),
            }
        )

    def provide_teaching_feedback(
        self, request: LectureAnalysisInput
    ) -> TeachingFeedback:
        sufficient = self._has_sufficient_input(request.transcript)

        if not sufficient:
            observations: list[str] = []
            suggestions = [self._more_input_suggestion(request.language)]
            questions: list[str] = []
            status = "insufficient_input"
        else:
            word_count = len(request.transcript.split())
            sentence_count = len(self._sentences(request.transcript))
            observations = [
                self._content_observation(
                    request.language, word_count, sentence_count
                )
            ]
            suggestions = self._general_suggestions(request.language)
            questions = [self._reflection_question(request.language)]
            status = "ready"

        return TeachingFeedback.model_validate(
            {
                "status": status,
                "observations": observations,
                "suggestions": suggestions,
                "reflection_questions": questions,
                "notice": self._notice(request.language),
            }
        )

    @staticmethod
    def _sentences(transcript: str) -> list[str]:
        return [
            part.strip()
            for part in re.split(r"(?<=[.!?。！？])\s+|[\r\n]+", transcript)
            if part.strip()
        ]

    def _has_sufficient_input(self, transcript: str) -> bool:
        return len(transcript.split()) >= self.MINIMUM_WORDS

    def _truncate(self, text: str) -> str:
        if len(text) <= self.MAX_EXCERPT_LENGTH:
            return text
        return text[: self.MAX_EXCERPT_LENGTH].rstrip() + "…"

    @staticmethod
    def _notice(language: str) -> str:
        if language == "he":
            return "ניתוח הדגמה מדומה; אין מדובר בניתוח AI אמיתי."
        return "Simulated mock analysis; this is not genuine AI analysis."

    @staticmethod
    def _insufficient_summary(language: str) -> str:
        if language == "he":
            return "אין מספיק טקסט שסופק כדי ליצור סיכום מהימן."
        return "Not enough supplied text to produce a reliable summary."

    @staticmethod
    def _summary_text(language: str, excerpts: list[str]) -> str:
        joined = " ".join(excerpts)
        if language == "he":
            return f"סיכום הדגמה המבוסס רק על הטקסט שסופק: {joined}"
        return f"Demonstration summary based only on the supplied text: {joined}"

    @staticmethod
    def _content_observation(language: str, words: int, sentences: int) -> str:
        if language == "he":
            return f"הטקסט שסופק כולל {words} מילים ו-{sentences} יחידות טקסט מזוהות."
        return f"The supplied text contains {words} words and {sentences} detected text units."

    @staticmethod
    def _general_suggestions(language: str) -> list[str]:
        if language == "he":
            return [
                "אפשר להציג מטרת למידה מפורשת ולקשר כל רעיון מרכזי לדוגמה.",
                "אפשר לשלב שאלת הבנה קצרה לאחר הצגת המושגים המרכזיים.",
            ]
        return [
            "Consider stating a learning objective and connecting each key idea to an example.",
            "Consider adding a brief comprehension question after the main concepts.",
        ]

    @staticmethod
    def _more_input_suggestion(language: str) -> str:
        if language == "he":
            return "יש לספק תמלול מלא יותר לפני הסקת מסקנות על תוכן ההרצאה."
        return "Provide a fuller transcript before drawing conclusions about the lecture content."

    @staticmethod
    def _reflection_question(language: str) -> str:
        if language == "he":
            return "איזה רעיון מרכזי כדאי לסטודנטים להסביר במילים שלהם?"
        return "Which key idea should students be able to explain in their own words?"
