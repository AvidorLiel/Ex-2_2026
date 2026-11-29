from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


AnalysisLanguage = Literal["he", "en"]
AnalysisStatus = Literal["ready", "insufficient_input"]
AnalysisKind = Literal["simulated_mock", "provider_generated"]


class LectureAnalysisInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    lecture_title: str = Field(min_length=1, max_length=200)
    transcript: str = Field(default="", max_length=100_000)
    language: AnalysisLanguage = "he"

    @field_validator("lecture_title", "transcript", mode="before")
    @classmethod
    def strip_text(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value


class LectureSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: AnalysisStatus
    lecture_title: str
    summary: str
    key_points: list[str]
    notice: str
    # provider_generated is reserved for future adapters; none is implemented yet.
    analysis_kind: AnalysisKind = "simulated_mock"


class TeachingFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: AnalysisStatus
    observations: list[str]
    suggestions: list[str]
    reflection_questions: list[str]
    notice: str
    # provider_generated is reserved for future adapters; none is implemented yet.
    analysis_kind: AnalysisKind = "simulated_mock"
