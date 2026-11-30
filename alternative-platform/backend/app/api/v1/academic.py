from datetime import datetime, timezone
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.academic import (
    Course,
    CourseEnrollment,
    CourseStaff,
    Lesson,
    LessonType,
    StudentTutorialGroupHistory,
    TutorialGroup,
    TutorialGroupStaff,
)
from app.models.auth import User
from app.models.polls_comments import Notification
from app.schemas.academic import (
    CourseCreate,
    CourseOut,
    CourseStaffMemberOut,
    CourseStudentOut,
    CourseUpdate,
    GroupTransferRequest,
    LessonCreate,
    LessonOut,
    LessonUpdate,
    MyCourseEnrollmentOut,
    TutorialGroupCreate,
    TutorialGroupOut,
)
from app.services.attendance_service import get_effective_tutorial_group_id

router = APIRouter(prefix="/academic", tags=["Academic Structure"])


async def _get_course_or_404(db: AsyncSession, course_id: uuid.UUID) -> Course:
    res = await db.execute(
        select(Course)
        .where(Course.id == course_id)
        .options(selectinload(Course.tutorial_groups))
    )
    course = res.scalar_one_or_none()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    return course


async def _get_ta_assigned_group_ids(
    db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID
) -> List[uuid.UUID]:
    res = await db.execute(
        select(TutorialGroupStaff.tutorial_group_id)
        .join(TutorialGroup, TutorialGroup.id == TutorialGroupStaff.tutorial_group_id)
        .where(
            TutorialGroupStaff.user_id == user_id,
            TutorialGroup.course_id == course_id,
        )
    )
    return [row[0] for row in res.fetchall()]


async def _has_course_staff_entry(
    db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID
) -> bool:
    res = await db.execute(
        select(CourseStaff).where(
            CourseStaff.course_id == course_id,
            CourseStaff.user_id == user_id,
        )
    )
    return res.scalar_one_or_none() is not None


async def _verify_course_access(db: AsyncSession, user: User, course_id: uuid.UUID) -> str:
    """Verify the caller is authorized to access this course and return their active role."""
    active_role = getattr(user, "_active_role", "student")
    if active_role in ["project_owner", "administrator"]:
        return active_role

    if active_role == "lecturer":
        if not await _has_course_staff_entry(db, user.id, course_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Lecturer is not assigned to this course",
            )
        return active_role

    if active_role == "teaching_assistant":
        has_course_perm = await _has_course_staff_entry(db, user.id, course_id)
        ta_groups = await _get_ta_assigned_group_ids(db, user.id, course_id)
        if not has_course_perm and not ta_groups:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teaching Assistant is not assigned to any tutorial group in this course",
            )
        return active_role

    # student
    enr_res = await db.execute(
        select(CourseEnrollment).where(
            CourseEnrollment.course_id == course_id,
            CourseEnrollment.user_id == user.id,
            CourseEnrollment.is_active == True,
        )
    )
    if not enr_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student is not enrolled in this course",
        )
    return active_role


async def _verify_course_manager(db: AsyncSession, user: User, course_id: uuid.UUID) -> str:
    """Verify caller can manage course-level settings, groups, and transfers (PO, Admin, assigned Lecturer)."""
    active_role = getattr(user, "_active_role", "student")
    if active_role in ["project_owner", "administrator"]:
        return active_role
    if active_role == "lecturer":
        if await _has_course_staff_entry(db, user.id, course_id):
            return active_role
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Insufficient permissions for course management",
    )


@router.get("/courses", response_model=List[CourseOut])
async def list_courses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    active_role = getattr(current_user, "_active_role", "student")

    # 1. Project Owner (standard view) or Administrator: Global visibility
    if active_role in ["project_owner", "administrator"]:
        stmt = select(Course).options(selectinload(Course.tutorial_groups))
        result = await db.execute(stmt)
        return result.scalars().all()

    # 2. Lecturer Perspective: Courses taught by user
    if active_role == "lecturer":
        stmt = (
            select(Course)
            .join(CourseStaff, CourseStaff.course_id == Course.id)
            .where(CourseStaff.user_id == current_user.id)
            .options(selectinload(Course.tutorial_groups))
        )
        result = await db.execute(stmt)
        courses = result.scalars().all()
        if not courses and current_user.is_project_owner:
            stmt = select(Course).options(selectinload(Course.tutorial_groups)).limit(2)
            res = await db.execute(stmt)
            return res.scalars().all()
        return courses

    # 3. Teaching Assistant Perspective: Courses where assigned to tutorial groups
    if active_role == "teaching_assistant":
        stmt = (
            select(Course)
            .outerjoin(CourseStaff, CourseStaff.course_id == Course.id)
            .outerjoin(TutorialGroup, TutorialGroup.course_id == Course.id)
            .outerjoin(TutorialGroupStaff, TutorialGroupStaff.tutorial_group_id == TutorialGroup.id)
            .where(
                or_(
                    CourseStaff.user_id == current_user.id,
                    TutorialGroupStaff.user_id == current_user.id,
                )
            )
            .options(selectinload(Course.tutorial_groups))
            .distinct()
        )
        result = await db.execute(stmt)
        courses = result.scalars().all()
        if not courses and current_user.is_project_owner:
            stmt = select(Course).options(selectinload(Course.tutorial_groups)).limit(1)
            res = await db.execute(stmt)
            return res.scalars().all()
        return courses

    # 4. Student Perspective: Only enrolled courses
    stmt = (
        select(Course)
        .join(CourseEnrollment, CourseEnrollment.course_id == Course.id)
        .where(CourseEnrollment.user_id == current_user.id, CourseEnrollment.is_active == True)
        .options(selectinload(Course.tutorial_groups))
    )
    result = await db.execute(stmt)
    courses = result.scalars().all()
    if not courses and current_user.is_project_owner:
        stmt = select(Course).options(selectinload(Course.tutorial_groups)).limit(1)
        res = await db.execute(stmt)
        return res.scalars().all()
    return courses


@router.post("/courses", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
async def create_course(
    req: CourseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    active_role = getattr(current_user, "_active_role", "student")
    if active_role in ["student", "teaching_assistant"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{active_role}' is not authorized to create courses",
        )

    existing = await db.execute(select(Course).where(Course.code == req.code))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Course with code {req.code} already exists")

    new_course = Course(
        code=req.code,
        name=req.name,
        academic_year=req.academic_year,
        description=req.description,
        is_active=req.is_active,
    )
    db.add(new_course)
    await db.flush()

    staff_record = CourseStaff(
        course_id=new_course.id,
        user_id=current_user.id,
        role_in_course="coordinator" if active_role == "project_owner" else "lecturer",
    )
    db.add(staff_record)
    await db.commit()
    await db.refresh(new_course)

    stmt = select(Course).where(Course.id == new_course.id).options(selectinload(Course.tutorial_groups))
    res = await db.execute(stmt)
    return res.scalar_one()


@router.patch("/courses/{course_id}", response_model=CourseOut)
async def update_course(
    course_id: uuid.UUID,
    req: CourseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    course = await _get_course_or_404(db, course_id)
    await _verify_course_manager(db, current_user, course_id)

    if req.name is not None:
        course.name = req.name
    if req.description is not None:
        course.description = req.description
    if req.is_active is not None:
        course.is_active = req.is_active

    db.add(course)
    await db.commit()
    return await _get_course_or_404(db, course_id)


@router.post("/courses/{course_id}/tutorial-groups", response_model=TutorialGroupOut, status_code=status.HTTP_201_CREATED)
async def create_tutorial_group(
    course_id: uuid.UUID,
    req: TutorialGroupCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_course_or_404(db, course_id)
    await _verify_course_manager(db, current_user, course_id)

    new_group = TutorialGroup(
        course_id=course_id,
        name=req.name,
        room=req.room,
        max_students=req.max_students,
    )
    db.add(new_group)
    await db.commit()
    await db.refresh(new_group)
    return new_group


@router.get("/courses/{course_id}/lessons", response_model=List[LessonOut])
async def list_lessons(
    course_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_course_or_404(db, course_id)
    active_role = await _verify_course_access(db, current_user, course_id)

    stmt = select(Lesson).where(Lesson.course_id == course_id).order_by(Lesson.scheduled_start_time.asc())
    result = await db.execute(stmt)
    lessons = result.scalars().all()

    if active_role == "teaching_assistant":
        # TAs only access their explicitly assigned tutorial groups unless granted CourseStaff permission.
        if await _has_course_staff_entry(db, current_user.id, course_id):
            return lessons
        assigned_groups = set(await _get_ta_assigned_group_ids(db, current_user.id, course_id))
        return [
            l for l in lessons
            if l.lesson_type == LessonType.TUTORIAL and l.tutorial_group_id in assigned_groups
        ]

    if active_role == "student":
        enr_res = await db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.course_id == course_id,
                CourseEnrollment.user_id == current_user.id,
                CourseEnrollment.is_active == True,
            )
        )
        enrollment = enr_res.scalar_one()
        visible: List[Lesson] = []
        for lesson in lessons:
            if lesson.lesson_type == LessonType.LECTURE:
                visible.append(lesson)
            else:
                eff_group = await get_effective_tutorial_group_id(
                    db,
                    student_id=current_user.id,
                    course_id=course_id,
                    lesson_time=lesson.scheduled_start_time,
                    fallback_group_id=enrollment.current_tutorial_group_id,
                )
                if eff_group == lesson.tutorial_group_id:
                    visible.append(lesson)
        return visible

    return lessons


@router.get("/courses/{course_id}/lessons/{lesson_id}", response_model=LessonOut)
async def get_lesson_detail(
    course_id: uuid.UUID,
    lesson_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_course_or_404(db, course_id)
    active_role = await _verify_course_access(db, current_user, course_id)

    res = await db.execute(
        select(Lesson).where(Lesson.id == lesson_id, Lesson.course_id == course_id)
    )
    lesson = res.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found in this course")

    if active_role == "teaching_assistant" and not await _has_course_staff_entry(db, current_user.id, course_id):
        assigned_groups = set(await _get_ta_assigned_group_ids(db, current_user.id, course_id))
        if lesson.lesson_type != LessonType.TUTORIAL or lesson.tutorial_group_id not in assigned_groups:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teaching Assistant is not assigned to this lesson's tutorial group",
            )

    if active_role == "student" and lesson.lesson_type == LessonType.TUTORIAL:
        enr_res = await db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.course_id == course_id,
                CourseEnrollment.user_id == current_user.id,
                CourseEnrollment.is_active == True,
            )
        )
        enrollment = enr_res.scalar_one()
        eff_group = await get_effective_tutorial_group_id(
            db,
            student_id=current_user.id,
            course_id=course_id,
            lesson_time=lesson.scheduled_start_time,
            fallback_group_id=enrollment.current_tutorial_group_id,
        )
        if eff_group != lesson.tutorial_group_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Student is not assigned to this tutorial group",
            )

    return lesson


@router.post("/courses/{course_id}/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def create_lesson(
    course_id: uuid.UUID,
    req: LessonCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_course_or_404(db, course_id)
    active_role = getattr(current_user, "_active_role", "student")
    if active_role == "student":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Students cannot schedule lessons")

    if req.lesson_type == LessonType.TUTORIAL and not req.tutorial_group_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tutorial lessons must specify a valid tutorial_group_id belonging to this course",
        )

    if req.tutorial_group_id is not None:
        tg_res = await db.execute(
            select(TutorialGroup).where(
                TutorialGroup.id == req.tutorial_group_id,
                TutorialGroup.course_id == course_id,
            )
        )
        if not tg_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="tutorial_group_id does not belong to this course",
            )

    if active_role == "teaching_assistant":
        if not await _has_course_staff_entry(db, current_user.id, course_id):
            assigned = set(await _get_ta_assigned_group_ids(db, current_user.id, course_id))
            if req.lesson_type != LessonType.TUTORIAL or req.tutorial_group_id not in assigned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Teaching Assistants can only create lessons for their assigned tutorial groups",
                )
    elif active_role == "lecturer":
        await _verify_course_manager(db, current_user, course_id)

    new_lesson = Lesson(
        course_id=course_id,
        tutorial_group_id=req.tutorial_group_id,
        lesson_type=req.lesson_type,
        title=req.title,
        scheduled_start_time=req.scheduled_start_time,
        scheduled_end_time=req.scheduled_end_time,
        room=req.room,
        latitude=req.latitude,
        longitude=req.longitude,
        allowed_radius_meters=req.allowed_radius_meters,
        attendance_enabled=req.attendance_enabled,
        polls_enabled=req.polls_enabled,
        comments_enabled=req.comments_enabled,
        ai_summary_enabled=req.ai_summary_enabled,
    )
    db.add(new_lesson)
    await db.commit()
    await db.refresh(new_lesson)
    return new_lesson


@router.patch("/courses/{course_id}/lessons/{lesson_id}", response_model=LessonOut)
async def update_lesson(
    course_id: uuid.UUID,
    lesson_id: uuid.UUID,
    req: LessonUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_course_or_404(db, course_id)
    await _verify_course_manager(db, current_user, course_id)

    res = await db.execute(
        select(Lesson).where(Lesson.id == lesson_id, Lesson.course_id == course_id)
    )
    lesson = res.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found in this course")

    if req.allowed_radius_meters is not None and (req.allowed_radius_meters <= 0 or req.allowed_radius_meters > 500):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="allowed_radius_meters must be between 1 and 500 meters",
        )

    for field in [
        "title",
        "status",
        "room",
        "latitude",
        "longitude",
        "allowed_radius_meters",
        "attendance_enabled",
        "polls_enabled",
        "comments_enabled",
        "ai_summary_enabled",
    ]:
        val = getattr(req, field)
        if val is not None:
            setattr(lesson, field, val)

    db.add(lesson)
    await db.commit()
    await db.refresh(lesson)
    return lesson


@router.get("/courses/{course_id}/staff", response_model=List[CourseStaffMemberOut])
async def list_course_staff(
    course_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_course_or_404(db, course_id)
    await _verify_course_access(db, current_user, course_id)

    members: List[CourseStaffMemberOut] = []

    cs_res = await db.execute(
        select(CourseStaff)
        .where(CourseStaff.course_id == course_id)
        .options(selectinload(CourseStaff.user))
    )
    for cs in cs_res.scalars().all():
        if cs.user:
            members.append(
                CourseStaffMemberOut(
                    user_id=cs.user_id,
                    full_name=cs.user.full_name,
                    email=cs.user.email,
                    role=cs.role_in_course,
                    scope="course",
                )
            )

    tgs_res = await db.execute(
        select(TutorialGroupStaff)
        .join(TutorialGroup, TutorialGroup.id == TutorialGroupStaff.tutorial_group_id)
        .where(TutorialGroup.course_id == course_id)
        .options(
            selectinload(TutorialGroupStaff.user),
            selectinload(TutorialGroupStaff.tutorial_group),
        )
    )
    for tgs in tgs_res.scalars().all():
        if tgs.user:
            members.append(
                CourseStaffMemberOut(
                    user_id=tgs.user_id,
                    full_name=tgs.user.full_name,
                    email=tgs.user.email,
                    role=tgs.role_in_group,
                    scope="tutorial_group",
                    tutorial_group_id=tgs.tutorial_group_id,
                    tutorial_group_name=tgs.tutorial_group.name if tgs.tutorial_group else None,
                )
            )

    return members


@router.get("/courses/{course_id}/students", response_model=List[CourseStudentOut])
async def list_course_students(
    course_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_course_or_404(db, course_id)
    active_role = getattr(current_user, "_active_role", "student")
    if active_role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students are not authorized to access course rosters",
        )

    await _verify_course_access(db, current_user, course_id)

    stmt = (
        select(CourseEnrollment)
        .where(CourseEnrollment.course_id == course_id, CourseEnrollment.is_active == True)
        .options(
            selectinload(CourseEnrollment.user),
            selectinload(CourseEnrollment.current_tutorial_group),
        )
    )
    if active_role == "teaching_assistant" and not await _has_course_staff_entry(db, current_user.id, course_id):
        assigned_groups = await _get_ta_assigned_group_ids(db, current_user.id, course_id)
        stmt = stmt.where(CourseEnrollment.current_tutorial_group_id.in_(assigned_groups))

    res = await db.execute(stmt)
    enrollments = res.scalars().all()
    return [
        CourseStudentOut(
            user_id=enr.user_id,
            full_name=enr.user.full_name,
            email=enr.user.email,
            university_id=enr.user.university_id,
            current_tutorial_group_id=enr.current_tutorial_group_id,
            current_tutorial_group_name=enr.current_tutorial_group.name if enr.current_tutorial_group else None,
            is_active=enr.is_active,
        )
        for enr in enrollments
        if enr.user
    ]


@router.get("/courses/{course_id}/my-enrollment", response_model=MyCourseEnrollmentOut)
async def get_my_course_enrollment(
    course_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the authenticated user's own enrollment and current tutorial group in this course."""
    await _get_course_or_404(db, course_id)
    enr_res = await db.execute(
        select(CourseEnrollment)
        .where(
            CourseEnrollment.course_id == course_id,
            CourseEnrollment.user_id == current_user.id,
            CourseEnrollment.is_active == True,
        )
        .options(selectinload(CourseEnrollment.current_tutorial_group))
    )
    enrollment = enr_res.scalar_one_or_none()
    if not enrollment:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not actively enrolled in this course",
        )
    return MyCourseEnrollmentOut(
        course_id=course_id,
        current_tutorial_group_id=enrollment.current_tutorial_group_id,
        current_tutorial_group_name=enrollment.current_tutorial_group.name if enrollment.current_tutorial_group else None,
        is_active=enrollment.is_active,
    )


@router.post("/tutorial-groups/transfer")
async def transfer_tutorial_group(
    req: GroupTransferRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Executes a student tutorial group transfer with exact half-open interval semantics:
    start_date <= lesson_time AND (end_date IS NULL OR lesson_time < end_date).
    Guarantees historical records are never mutated.
    Only Project Owner, Administrator, and authorized course Lecturer may transfer.
    """
    await _verify_course_manager(db, current_user, req.course_id)

    now = datetime.now(timezone.utc)

    stmt = select(CourseEnrollment).where(
        CourseEnrollment.course_id == req.course_id,
        CourseEnrollment.user_id == req.student_id,
        CourseEnrollment.is_active == True,
    )
    res = await db.execute(stmt)
    enrollment = res.scalar_one_or_none()
    if not enrollment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student enrollment not found in this course")

    # Validate target tutorial group belongs to req.course_id
    tg_res = await db.execute(
        select(TutorialGroup).where(
            TutorialGroup.id == req.new_tutorial_group_id,
            TutorialGroup.course_id == req.course_id,
        )
    )
    target_group = tg_res.scalar_one_or_none()
    if not target_group:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target tutorial group does not belong to this course",
        )

    old_group_id = enrollment.current_tutorial_group_id

    if old_group_id:
        hist_stmt = select(StudentTutorialGroupHistory).where(
            StudentTutorialGroupHistory.student_id == req.student_id,
            StudentTutorialGroupHistory.course_id == req.course_id,
            StudentTutorialGroupHistory.end_date.is_(None),
        )
        hist_res = await db.execute(hist_stmt)
        active_hist = hist_res.scalar_one_or_none()
        if active_hist:
            active_hist.end_date = now

    new_hist = StudentTutorialGroupHistory(
        student_id=req.student_id,
        course_id=req.course_id,
        tutorial_group_id=req.new_tutorial_group_id,
        start_date=now,
        end_date=None,
    )
    db.add(new_hist)

    enrollment.current_tutorial_group_id = req.new_tutorial_group_id

    # Record audit notification for the student
    db.add(
        Notification(
            user_id=req.student_id,
            title="עדכון שיוך לקבוצת תרגול",
            message=f"שיוכך בקורס עודכן לקבוצה {target_group.name} על ידי {current_user.full_name}.",
            notification_type="academic_transfer",
            reference_id=target_group.id,
        )
    )
    await db.commit()

    return {
        "status": "success",
        "student_id": str(req.student_id),
        "previous_group_id": str(old_group_id) if old_group_id else None,
        "new_group_id": str(req.new_tutorial_group_id),
        "performed_by": str(current_user.id),
        "performed_by_name": current_user.full_name,
        "transfer_timestamp": now.isoformat(),
    }


@router.get("/students/{student_id}/group-at-time")
async def get_student_group_at_time(
    student_id: uuid.UUID,
    course_id: uuid.UUID = Query(...),
    lesson_time: datetime = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Applies the exact half-open interval semantics:
    start_date <= lesson_time AND (end_date IS NULL OR lesson_time < end_date)
    """
    active_role = getattr(current_user, "_active_role", "student")
    if active_role == "student" and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot query another student's group history")
    if active_role in ["lecturer", "teaching_assistant"]:
        await _verify_course_access(db, current_user, course_id)

    stmt = (
        select(StudentTutorialGroupHistory)
        .where(
            StudentTutorialGroupHistory.student_id == student_id,
            StudentTutorialGroupHistory.course_id == course_id,
            StudentTutorialGroupHistory.start_date <= lesson_time,
            or_(
                StudentTutorialGroupHistory.end_date.is_(None),
                lesson_time < StudentTutorialGroupHistory.end_date,
            ),
        )
        .options(selectinload(StudentTutorialGroupHistory.tutorial_group))
    )
    result = await db.execute(stmt)
    record = result.scalar_one_or_none()

    if not record:
        return {"student_id": str(student_id), "group": None, "lesson_time": lesson_time.isoformat()}

    return {
        "student_id": str(student_id),
        "group_id": str(record.tutorial_group_id),
        "group_name": record.tutorial_group.name,
        "lesson_time": lesson_time.isoformat(),
        "start_date": record.start_date.isoformat(),
        "end_date": record.end_date.isoformat() if record.end_date else None,
    }
