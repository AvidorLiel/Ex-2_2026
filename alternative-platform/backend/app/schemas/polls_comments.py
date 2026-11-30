"""
Pydantic schemas for Stage 3: Polls, Comments, and Notifications.
"""
from datetime import datetime
from typing import List, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field

from app.models.polls_comments import (
    CommentCategory,
    PollStatus,
    PollType,
    PollVisibility,
    ReplyVisibility,
)


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------

class CommentCreate(BaseModel):
    category: CommentCategory = CommentCategory.QUESTION
    content: str = Field(..., min_length=1, max_length=5000)


class CommentReplyCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)
    visibility: ReplyVisibility = ReplyVisibility.PUBLIC


class CommentReplyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    comment_id: uuid.UUID
    author_id: uuid.UUID
    author_name: str
    visibility: ReplyVisibility
    content: str
    created_at: datetime


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    course_id: uuid.UUID
    tutorial_group_id: Optional[uuid.UUID] = None
    author_id: uuid.UUID
    author_name: str
    category: CommentCategory
    content: str
    created_at: datetime
    replies: List[CommentReplyOut] = []


# ---------------------------------------------------------------------------
# Polls
# ---------------------------------------------------------------------------

class PollCreate(BaseModel):
    lesson_id: uuid.UUID
    question: str = Field(..., min_length=1, max_length=2000)
    poll_type: PollType = PollType.MULTIPLE_CHOICE
    visibility: PollVisibility = PollVisibility.LECTURER_ONLY
    options: List[str] = Field(default_factory=list)
    rating_min: int = Field(default=1, ge=1, le=10)
    rating_max: int = Field(default=5, ge=1, le=10)


class PollOptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    option_text: str
    display_order: int


class PollResultItem(BaseModel):
    option_id: Optional[uuid.UUID] = None
    option_text: str
    count: int
    percentage: float


class PollParticipantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: uuid.UUID
    has_responded: bool
    responded_at: Optional[datetime] = None


class PollOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    course_id: uuid.UUID
    tutorial_group_id: Optional[uuid.UUID] = None
    created_by: Optional[uuid.UUID] = None
    question: str
    poll_type: PollType
    visibility: PollVisibility
    status: PollStatus
    rating_min: int
    rating_max: int
    opened_at: datetime
    closed_at: Optional[datetime] = None
    auto_closed: bool
    options: List[PollOptionOut] = []
    participant_count: int = 0
    response_count: int = 0
    # results only shown to staff, or students if EVERYONE+CLOSED
    results: Optional[List[PollResultItem]] = None
    # short-answer responses (staff only)
    text_responses: Optional[List[str]] = None
    # rating average (staff only or if EVERYONE+CLOSED)
    rating_average: Optional[float] = None


class PollAnswerInput(BaseModel):
    option_id: Optional[uuid.UUID] = None
    text_answer: Optional[str] = Field(default=None, max_length=5000)
    rating_value: Optional[int] = None


class PollSubmitRequest(BaseModel):
    answers: List[PollAnswerInput] = Field(..., min_length=1)


class PollResponseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    poll_id: uuid.UUID
    student_id: uuid.UUID
    submitted_at: datetime


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    message: str
    notification_type: str
    reference_id: Optional[uuid.UUID] = None
    is_read: bool
    read_at: Optional[datetime] = None
    created_at: datetime


class NotificationMarkRead(BaseModel):
    notification_ids: List[uuid.UUID]


class UnreadCountOut(BaseModel):
    unread_count: int
