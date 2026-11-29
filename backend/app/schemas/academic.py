from datetime import datetime
from typing import List, Optional
import uuid
from pydantic import BaseModel
from app.models.academic import LessonStatus, LessonType


class TutorialGroupBase(BaseModel):
    name: str
    room: Optional[str] = None
    max_students: int = 40


class TutorialGroupCreate(TutorialGroupBase):
    pass


class TutorialGroupOut(TutorialGroupBase):
    id: uuid.UUID
    course_id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


class CourseBase(BaseModel):
    code: str
    name: str
    academic_year: str = "2026-A"
    description: Optional[str] = None
    is_active: bool = True


class CourseCreate(CourseBase):
    pass


class CourseOut(CourseBase):
    id: uuid.UUID
    created_at: datetime
    tutorial_groups: List[TutorialGroupOut] = []

    class Config:
        from_attributes = True


class LessonBase(BaseModel):
    title: str
    lesson_type: LessonType = LessonType.LECTURE
    tutorial_group_id: Optional[uuid.UUID] = None
    scheduled_start_time: datetime
    scheduled_end_time: datetime
    room: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    allowed_radius_meters: float = 30.0
    attendance_enabled: bool = True
    polls_enabled: bool = True
    comments_enabled: bool = True
    ai_summary_enabled: bool = True


class LessonCreate(LessonBase):
    pass


class LessonOut(LessonBase):
    id: uuid.UUID
    course_id: uuid.UUID
    status: LessonStatus
    actual_start_time: Optional[datetime] = None
    actual_end_time: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class GroupTransferRequest(BaseModel):
    student_id: uuid.UUID
    course_id: uuid.UUID
    new_tutorial_group_id: uuid.UUID


class CourseUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


class LessonUpdate(BaseModel):
    title: Optional[str] = None
    status: Optional[LessonStatus] = None
    room: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    allowed_radius_meters: Optional[float] = None
    attendance_enabled: Optional[bool] = None
    polls_enabled: Optional[bool] = None
    comments_enabled: Optional[bool] = None
    ai_summary_enabled: Optional[bool] = None


class MyCourseEnrollmentOut(BaseModel):
    course_id: uuid.UUID
    current_tutorial_group_id: Optional[uuid.UUID] = None
    current_tutorial_group_name: Optional[str] = None
    is_active: bool


class CourseStaffMemberOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    role: str
    scope: str  # "course" | "tutorial_group"
    tutorial_group_id: Optional[uuid.UUID] = None
    tutorial_group_name: Optional[str] = None


class CourseStudentOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    university_id: Optional[str] = None
    current_tutorial_group_id: Optional[uuid.UUID] = None
    current_tutorial_group_name: Optional[str] = None
    is_active: bool

