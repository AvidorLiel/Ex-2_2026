import enum
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CommentCategory(str, enum.Enum):
    QUESTION = "QUESTION"
    THOUGHT = "THOUGHT"
    REFLECTION = "REFLECTION"
    SUGGESTION = "SUGGESTION"


class ReplyVisibility(str, enum.Enum):
    PUBLIC = "PUBLIC"
    PRIVATE = "PRIVATE"


class PollType(str, enum.Enum):
    MULTIPLE_CHOICE = "MULTIPLE_CHOICE"
    CHECKBOXES = "CHECKBOXES"
    TRUE_FALSE = "TRUE_FALSE"
    SHORT_ANSWER = "SHORT_ANSWER"
    RATING_SCALE = "RATING_SCALE"


class PollVisibility(str, enum.Enum):
    LECTURER_ONLY = "LECTURER_ONLY"
    EVERYONE = "EVERYONE"


class PollStatus(str, enum.Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class Comment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "comments"

    lesson_id = Column(UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    tutorial_group_id = Column(UUID(as_uuid=True), ForeignKey("tutorial_groups.id", ondelete="SET NULL"), nullable=True, index=True)
    author_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    category = Column(Enum(CommentCategory), nullable=False, default=CommentCategory.QUESTION)
    content = Column(Text, nullable=False)

    # Relationships
    author = relationship("User", foreign_keys=[author_id])
    lesson = relationship("Lesson")
    replies = relationship(
        "CommentReply",
        back_populates="comment",
        cascade="all, delete-orphan",
        order_by="CommentReply.created_at.asc()",
    )


class CommentReply(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "comment_replies"

    comment_id = Column(UUID(as_uuid=True), ForeignKey("comments.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    visibility = Column(Enum(ReplyVisibility), nullable=False, default=ReplyVisibility.PUBLIC)
    content = Column(Text, nullable=False)

    # Relationships
    comment = relationship("Comment", back_populates="replies")
    author = relationship("User", foreign_keys=[author_id])


class Poll(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "polls"

    lesson_id = Column(UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    tutorial_group_id = Column(UUID(as_uuid=True), ForeignKey("tutorial_groups.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    closed_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    question = Column(Text, nullable=False)
    poll_type = Column(Enum(PollType), nullable=False, default=PollType.MULTIPLE_CHOICE)
    visibility = Column(Enum(PollVisibility), nullable=False, default=PollVisibility.LECTURER_ONLY)
    status = Column(Enum(PollStatus), nullable=False, default=PollStatus.OPEN, index=True)

    rating_min = Column(Integer, nullable=False, default=1)
    rating_max = Column(Integer, nullable=False, default=5)

    opened_at = Column(DateTime(timezone=True), nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    auto_closed = Column(Boolean, nullable=False, default=False)

    # Relationships
    options = relationship(
        "PollOption",
        back_populates="poll",
        cascade="all, delete-orphan",
        order_by="PollOption.display_order.asc()",
    )
    participants = relationship(
        "PollParticipant",
        back_populates="poll",
        cascade="all, delete-orphan",
    )
    responses = relationship(
        "PollResponse",
        back_populates="poll",
        cascade="all, delete-orphan",
    )


class PollOption(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "poll_options"

    poll_id = Column(UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), nullable=False, index=True)
    option_text = Column(String(500), nullable=False)
    display_order = Column(Integer, nullable=False, default=0)

    poll = relationship("Poll", back_populates="options")


class PollParticipant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "poll_participants"

    poll_id = Column(UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    has_responded = Column(Boolean, nullable=False, default=False)
    responded_at = Column(DateTime(timezone=True), nullable=True)

    poll = relationship("Poll", back_populates="participants")
    student = relationship("User")

    __table_args__ = (
        UniqueConstraint("poll_id", "student_id", name="uq_poll_participant_student"),
    )


class PollResponse(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "poll_responses"

    poll_id = Column(UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    submitted_at = Column(DateTime(timezone=True), nullable=False)

    poll = relationship("Poll", back_populates="responses")
    student = relationship("User")
    answers = relationship(
        "PollAnswer",
        back_populates="response",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("poll_id", "student_id", name="uq_poll_response_student"),
    )


class PollAnswer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "poll_answers"

    response_id = Column(UUID(as_uuid=True), ForeignKey("poll_responses.id", ondelete="CASCADE"), nullable=False, index=True)
    poll_id = Column(UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), nullable=False, index=True)
    option_id = Column(UUID(as_uuid=True), ForeignKey("poll_options.id", ondelete="CASCADE"), nullable=True, index=True)
    text_answer = Column(Text, nullable=True)
    rating_value = Column(Integer, nullable=True)

    response = relationship("PollResponse", back_populates="answers")


class Notification(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "notifications"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(50), nullable=False, index=True)
    reference_id = Column(UUID(as_uuid=True), nullable=True)
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
