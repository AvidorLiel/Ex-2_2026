import enum
import uuid
from sqlalchemy import Boolean, Column, DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class LessonType(str, enum.Enum):
    LECTURE = "LECTURE"
    TUTORIAL = "TUTORIAL"


class LessonStatus(str, enum.Enum):
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class Course(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "courses"

    code = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    academic_year = Column(String(50), nullable=False, default="2026-A")
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    # Relationships
    tutorial_groups = relationship("TutorialGroup", back_populates="course", cascade="all, delete-orphan")
    enrollments = relationship("CourseEnrollment", back_populates="course", cascade="all, delete-orphan")
    staff = relationship("CourseStaff", back_populates="course", cascade="all, delete-orphan")
    lessons = relationship("Lesson", back_populates="course", cascade="all, delete-orphan")


class TutorialGroup(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tutorial_groups"

    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    room = Column(String(100), nullable=True)
    max_students = Column(Integer, default=40, nullable=False)

    # Relationships
    course = relationship("Course", back_populates="tutorial_groups")
    staff = relationship("TutorialGroupStaff", back_populates="tutorial_group", cascade="all, delete-orphan")
    lessons = relationship("Lesson", back_populates="tutorial_group")
    history_records = relationship("StudentTutorialGroupHistory", back_populates="tutorial_group")

    __table_args__ = (
        UniqueConstraint("course_id", "name", name="uq_course_tutorial_group_name"),
    )


class CourseEnrollment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "course_enrollments"

    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    current_tutorial_group_id = Column(UUID(as_uuid=True), ForeignKey("tutorial_groups.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    course = relationship("Course", back_populates="enrollments")
    user = relationship("User", back_populates="course_enrollments")
    current_tutorial_group = relationship("TutorialGroup")

    __table_args__ = (
        UniqueConstraint("course_id", "user_id", name="uq_course_student_enrollment"),
    )


class CourseStaff(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "course_staff"

    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_in_course = Column(String(50), nullable=False, default="lecturer")

    course = relationship("Course", back_populates="staff")
    user = relationship("User", back_populates="course_staff")

    __table_args__ = (
        UniqueConstraint("course_id", "user_id", "role_in_course", name="uq_course_staff"),
    )


class TutorialGroupStaff(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tutorial_group_staff"

    tutorial_group_id = Column(UUID(as_uuid=True), ForeignKey("tutorial_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_in_group = Column(String(50), nullable=False, default="teaching_assistant")

    tutorial_group = relationship("TutorialGroup", back_populates="staff")
    user = relationship("User", back_populates="tutorial_group_staff")

    __table_args__ = (
        UniqueConstraint("tutorial_group_id", "user_id", name="uq_tutorial_group_staff"),
    )


class StudentTutorialGroupHistory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "student_tutorial_group_history"

    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    tutorial_group_id = Column(UUID(as_uuid=True), ForeignKey("tutorial_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    start_date = Column(DateTime(timezone=True), nullable=False)
    end_date = Column(DateTime(timezone=True), nullable=True)  # NULL indicates active group

    student = relationship("User", back_populates="tutorial_group_history")
    tutorial_group = relationship("TutorialGroup", back_populates="history_records")


class Lesson(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "lessons"

    course_id = Column(UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    # Lecture has tutorial_group_id = None; Tutorial has tutorial_group_id assigned
    tutorial_group_id = Column(UUID(as_uuid=True), ForeignKey("tutorial_groups.id", ondelete="SET NULL"), nullable=True, index=True)
    
    lesson_type = Column(Enum(LessonType), nullable=False, default=LessonType.LECTURE)
    title = Column(String(255), nullable=False)
    scheduled_start_time = Column(DateTime(timezone=True), nullable=False, index=True)
    scheduled_end_time = Column(DateTime(timezone=True), nullable=False)
    actual_start_time = Column(DateTime(timezone=True), nullable=True)
    actual_end_time = Column(DateTime(timezone=True), nullable=True)
    status = Column(Enum(LessonStatus), nullable=False, default=LessonStatus.SCHEDULED, index=True)
    
    room = Column(String(100), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    allowed_radius_meters = Column(Float, default=30.0, nullable=False)

    # Feature Flags
    attendance_enabled = Column(Boolean, default=True, nullable=False)
    polls_enabled = Column(Boolean, default=True, nullable=False)
    comments_enabled = Column(Boolean, default=True, nullable=False)
    ai_summary_enabled = Column(Boolean, default=True, nullable=False)

    # Relationships
    course = relationship("Course", back_populates="lessons")
    tutorial_group = relationship("TutorialGroup", back_populates="lessons")
    attendance_sessions = relationship(
        "AttendanceSession",
        back_populates="lesson",
        cascade="all, delete-orphan",
        order_by="AttendanceSession.opened_at.desc()",
    )

    def __init__(self, **kwargs):
        kwargs.setdefault("attendance_enabled", True)
        kwargs.setdefault("polls_enabled", True)
        kwargs.setdefault("comments_enabled", True)
        kwargs.setdefault("ai_summary_enabled", True)
        kwargs.setdefault("allowed_radius_meters", 30.0)
        super().__init__(**kwargs)
