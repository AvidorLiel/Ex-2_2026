import enum
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AttendanceSessionStatus(str, enum.Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class VerificationMode(str, enum.Enum):
    DEFAULT = "DEFAULT"  # Location -> Personal QR -> Shared QR -> Manual
    SHARED_QR_FIRST = "SHARED_QR_FIRST"  # Shared QR -> Manual
    QR_ONLY = "QR_ONLY"  # Shared QR only, never requests student GPS


class AttendanceStatus(str, enum.Enum):
    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    LATE = "LATE"
    INCONCLUSIVE = "INCONCLUSIVE"
    EXCUSED = "EXCUSED"


class RoundResultStatus(str, enum.Enum):
    PENDING = "PENDING"
    PRESENT = "PRESENT"
    INCONCLUSIVE = "INCONCLUSIVE"
    FAILED = "FAILED"


class VerificationMethod(str, enum.Enum):
    LOCATION_AND_PERSONAL_QR = "LOCATION_AND_PERSONAL_QR"
    SHARED_QR = "SHARED_QR"
    MANUAL = "MANUAL"


class LocationCheckStatus(str, enum.Enum):
    APPROVED = "APPROVED"
    RETRY_NEEDED = "RETRY_NEEDED"
    FALLBACK_SHARED_QR = "FALLBACK_SHARED_QR"
    REJECTED_DISTANCE = "REJECTED_DISTANCE"
    UNAVAILABLE = "UNAVAILABLE"


class QRTokenType(str, enum.Enum):
    PERSONAL = "PERSONAL"
    SHARED_CHALLENGE = "SHARED_CHALLENGE"


class PresenceCheckStatus(str, enum.Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    INCONCLUSIVE = "INCONCLUSIVE"


class ManualRequestStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class AttendanceSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "attendance_sessions"

    lesson_id = Column(
        UUID(as_uuid=True),
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    opened_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    closed_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    status = Column(
        Enum(AttendanceSessionStatus),
        nullable=False,
        default=AttendanceSessionStatus.OPEN,
        index=True,
    )
    verification_mode = Column(
        Enum(VerificationMode),
        nullable=False,
        default=VerificationMode.DEFAULT,
    )

    # Location parameters (configurable initial values from Master Prompt Section 9)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    allowed_radius_meters = Column(Float, nullable=False, default=30.0)
    accuracy_auto_approve_meters = Column(Float, nullable=False, default=20.0)
    accuracy_retry_max_meters = Column(Float, nullable=False, default=50.0)
    shared_qr_interval_ms = Column(Integer, nullable=False, default=500)
    presence_checks_enabled = Column(Boolean, nullable=False, default=True)
    presence_demo_mode = Column(Boolean, nullable=False, default=False)
    presence_interval_min_seconds = Column(Integer, nullable=False, default=300)
    presence_interval_max_seconds = Column(Integer, nullable=False, default=900)

    opened_at = Column(DateTime(timezone=True), nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    lesson = relationship("Lesson", back_populates="attendance_sessions")
    rounds = relationship(
        "AttendanceRound",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="AttendanceRound.round_number",
    )
    records = relationship(
        "AttendanceRecord",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    presence_checks = relationship(
        "AttendancePresenceCheck",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    manual_requests = relationship(
        "AttendanceManualRequest",
        back_populates="session",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index(
            "ix_one_open_attendance_session_per_lesson",
            "lesson_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
    )


class AttendanceRound(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "attendance_rounds"

    session_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    round_number = Column(Integer, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    verification_mode = Column(
        Enum(VerificationMode),
        nullable=False,
        default=VerificationMode.DEFAULT,
    )
    gps_failure_notified = Column(Boolean, nullable=False, default=False)

    opened_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    closed_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    opened_at = Column(DateTime(timezone=True), nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    session = relationship("AttendanceSession", back_populates="rounds")
    round_results = relationship(
        "AttendanceRoundResult",
        back_populates="round",
        cascade="all, delete-orphan",
    )
    qr_tokens = relationship(
        "AttendanceQRToken",
        back_populates="round",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("session_id", "round_number", name="uq_attendance_round_number"),
        Index(
            "ix_one_active_round_per_session",
            "session_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
    )


class AttendanceRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "attendance_records"

    session_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(
        Enum(AttendanceStatus),
        nullable=False,
        default=AttendanceStatus.ABSENT,
        index=True,
    )

    entry_at = Column(DateTime(timezone=True), nullable=True)
    exit_at = Column(DateTime(timezone=True), nullable=True)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    is_provisional_duration = Column(Boolean, nullable=False, default=False)

    # Audit history for post-closure corrections and manual overrides
    manual_override_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    manual_override_at = Column(DateTime(timezone=True), nullable=True)
    manual_override_reason = Column(Text, nullable=True)
    audit_history = Column(JSONB, nullable=False, default=list)

    # Relationships
    session = relationship("AttendanceSession", back_populates="records")
    student = relationship("User", foreign_keys=[student_id])
    round_results = relationship(
        "AttendanceRoundResult",
        back_populates="record",
        cascade="all, delete-orphan",
    )
    presence_checks = relationship(
        "AttendancePresenceCheck",
        back_populates="record",
        cascade="all, delete-orphan",
    )
    manual_requests = relationship(
        "AttendanceManualRequest",
        back_populates="record",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_attendance_record_session_student"),
    )


class AttendanceRoundResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "attendance_round_results"

    round_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_rounds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    record_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status = Column(
        Enum(RoundResultStatus),
        nullable=False,
        default=RoundResultStatus.PENDING,
    )
    method_used = Column(Enum(VerificationMethod), nullable=True)
    location_status = Column(Enum(LocationCheckStatus), nullable=True)

    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    accuracy_meters = Column(Float, nullable=True)
    distance_meters = Column(Float, nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    round = relationship("AttendanceRound", back_populates="round_results")
    record = relationship("AttendanceRecord", back_populates="round_results")
    student = relationship("User")

    __table_args__ = (
        UniqueConstraint("round_id", "student_id", name="uq_attendance_round_result_student"),
    )


class AttendanceQRToken(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "attendance_qr_tokens"

    round_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_rounds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Required for PERSONAL tokens; NULL for SHARED_CHALLENGE tokens
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    token_type = Column(Enum(QRTokenType), nullable=False, index=True)
    token_value = Column(String(255), nullable=False, unique=True, index=True)

    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    is_used = Column(Boolean, nullable=False, default=False)
    used_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    round = relationship("AttendanceRound", back_populates="qr_tokens")
    student = relationship("User")


class AttendancePresenceCheck(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "attendance_presence_checks"

    record_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    scheduled_for = Column(DateTime(timezone=True), nullable=False)
    checked_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(
        Enum(PresenceCheckStatus),
        nullable=False,
        default=PresenceCheckStatus.PENDING,
        index=True,
    )
    check_method = Column(String(50), nullable=False, default="HEARTBEAT")
    failure_reason = Column(String(255), nullable=True)

    # Relationships
    record = relationship("AttendanceRecord", back_populates="presence_checks")
    session = relationship("AttendanceSession", back_populates="presence_checks")
    student = relationship("User")


class AttendanceManualRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "attendance_manual_requests"

    record_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    round_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance_rounds.id", ondelete="SET NULL"),
        nullable=True,
    )

    reason = Column(Text, nullable=False)
    status = Column(
        Enum(ManualRequestStatus),
        nullable=False,
        default=ManualRequestStatus.PENDING,
        index=True,
    )
    submitted_at = Column(DateTime(timezone=True), nullable=False)
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    review_note = Column(Text, nullable=True)

    # Relationships
    record = relationship("AttendanceRecord", back_populates="manual_requests")
    session = relationship("AttendanceSession", back_populates="manual_requests")
    student = relationship("User", foreign_keys=[student_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by])
