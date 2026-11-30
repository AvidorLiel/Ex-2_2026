from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_project_owner
from app.core.config import settings
from app.core.security import create_access_token, get_password_hash, verify_password
from app.db.session import get_db
from app.models.academic import Course, CourseEnrollment, StudentTutorialGroupHistory, TutorialGroup
from app.models.auth import Role, User, UserRole
from app.schemas.auth import (
    DemoLoginRequest,
    DemoResetRequest,
    DemoStudentRequest,
    LoginRequest,
    RoleSwitchRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    query = (
        select(User)
        .where(User.email == req.email.lower().strip())
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
    )
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Server-side validation of Project Owner status
    is_owner = user.is_project_owner and settings.is_project_owner(user.email)
    roles = [ur.role.name for ur in user.user_roles]
    active_role = "project_owner" if is_owner else (roles[0] if roles else "student")

    token = create_access_token(
        subject=str(user.id),
        claims={
            "email": user.email,
            "is_project_owner": is_owner,
            "roles": roles,
            "active_role": active_role,
            "simulated_role": None,
        },
    )

    user_out = UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        university_id=user.university_id,
        is_active=user.is_active,
        is_project_owner=is_owner,
        is_simulating=False,
        simulated_role=None,
        roles=roles,
        active_role=active_role,
    )
    return TokenResponse(access_token=token, user=user_out)


@router.post("/demo-login", response_model=TokenResponse)
async def demo_login(req: DemoLoginRequest, db: AsyncSession = Depends(get_db)):
    role_email_map = {
        "project_owner_sagi": "sagi_yos.azuz@msmail.ariel.ac.il",
        "project_owner_liel": "liel.avidor@msmail.ariel.ac.il",
        "lecturer": "lecturer.demo@ariel.ac.il",
        "ta": "ta.demo@ariel.ac.il",
        "student": "student.demo@msmail.ariel.ac.il",
        "admin": "admin.demo@ariel.ac.il",
    }
    target_email = role_email_map.get(req.role_type)
    if not target_email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown demo role: {req.role_type}")

    query = (
        select(User)
        .where(User.email == target_email.lower())
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
    )
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Seed account for {req.role_type} not found. Please ensure database is seeded.",
        )

    is_owner = user.is_project_owner and settings.is_project_owner(user.email)
    roles = [ur.role.name for ur in user.user_roles]
    active_role = "project_owner" if is_owner else (roles[0] if roles else "student")

    token = create_access_token(
        subject=str(user.id),
        claims={
            "email": user.email,
            "is_project_owner": is_owner,
            "roles": roles,
            "active_role": active_role,
            "simulated_role": None,
        },
    )

    user_out = UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        university_id=user.university_id,
        is_active=user.is_active,
        is_project_owner=is_owner,
        is_simulating=False,
        simulated_role=None,
        roles=roles,
        active_role=active_role,
    )
    return TokenResponse(access_token=token, user=user_out)


@router.post("/switch-role", response_model=TokenResponse)
async def switch_role(
    req: RoleSwitchRequest,
    current_user: User = Depends(require_project_owner),
    db: AsyncSession = Depends(get_db),
):
    """
    Project Owner Role Simulation Endpoint:
    Allows verified Project Owners (Sagi Azuz & Liel Avidor) to test
    Student, Lecturer, Teaching Assistant, and Administrator perspectives.
    
    Security Guarantees:
    - Never grants additional privileges to non-owners.
    - Preserves the user's underlying superuser identity in the token.
    - Marks simulation mode explicitly so audits can distinguish testing from real actions.
    """
    valid_roles = ["student", "lecturer", "teaching_assistant", "administrator", "project_owner"]
    if req.target_role not in valid_roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid target role. Must be one of: {valid_roles}",
        )

    roles = getattr(current_user, "_actual_roles", [ur.role.name for ur in current_user.user_roles])
    is_simulating = (req.target_role != "project_owner")
    simulated_role = req.target_role if is_simulating else None

    token = create_access_token(
        subject=str(current_user.id),
        claims={
            "email": current_user.email,
            "is_project_owner": True,
            "roles": roles,
            "active_role": req.target_role,
            "simulated_role": simulated_role,
        },
    )

    user_out = UserOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        university_id=current_user.university_id,
        is_active=current_user.is_active,
        is_project_owner=True,
        is_simulating=is_simulating,
        simulated_role=simulated_role,
        roles=roles,
        active_role=req.target_role,
    )
    return TokenResponse(access_token=token, user=user_out)


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)):
    roles = getattr(current_user, "_actual_roles", [ur.role.name for ur in current_user.user_roles])
    active_role = getattr(current_user, "_active_role", "student")
    is_simulating = getattr(current_user, "_is_simulating", False)
    simulated_role = getattr(current_user, "_simulated_role", None)

    return UserOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        university_id=current_user.university_id,
        is_active=current_user.is_active,
        is_project_owner=current_user.is_project_owner,
        is_synthetic_demo=current_user.is_synthetic_demo,
        is_simulating=is_simulating,
        simulated_role=simulated_role,
        roles=roles,
        active_role=active_role,
    )


@router.post("/demo-student", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def create_synthetic_demo_student(
    req: DemoStudentRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Create an isolated synthetic Demo Student account with a user-provided display name.
    Clearly tagged as synthetic (is_synthetic_demo=True) and enrolled in active courses
    using standard student RBAC — never impersonates or modifies real students.
    """
    clean_name = req.display_name.strip()
    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Display name must be at least 2 characters",
        )

    role_res = await db.execute(select(Role).where(Role.name == "student"))
    student_role = role_res.scalar_one_or_none()
    if not student_role:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Student role not seeded")

    tag = uuid.uuid4().hex[:8]
    demo_user = User(
        email=f"demo_stu_{tag}@demo.synthetic.ariel.local",
        full_name=f"[דמו] {clean_name}",
        hashed_password=get_password_hash(f"SyntheticDemo!{tag}"),
        university_id=f"DEMO_{tag.upper()}",
        is_active=True,
        is_verified=True,
        is_project_owner=False,
        is_synthetic_demo=True,
    )
    db.add(demo_user)
    await db.flush()
    db.add(UserRole(user_id=demo_user.id, role_id=student_role.id))

    # Enroll in active courses with their first tutorial group so student workflows work end-to-end
    courses_res = await db.execute(select(Course).where(Course.is_active == True))
    active_courses = courses_res.scalars().all()
    hist_start = datetime(2020, 1, 1, tzinfo=timezone.utc)
    for course in active_courses:
        grp_res = await db.execute(
            select(TutorialGroup)
            .where(TutorialGroup.course_id == course.id)
            .order_by(TutorialGroup.created_at.asc())
        )
        first_group = grp_res.scalars().first()
        db.add(
            CourseEnrollment(
                course_id=course.id,
                user_id=demo_user.id,
                current_tutorial_group_id=first_group.id if first_group else None,
                is_active=True,
            )
        )
        if first_group:
            db.add(
                StudentTutorialGroupHistory(
                    student_id=demo_user.id,
                    course_id=course.id,
                    tutorial_group_id=first_group.id,
                    start_date=hist_start,
                    end_date=None,
                )
            )

    await db.commit()
    await db.refresh(demo_user)

    roles = ["student"]
    token = create_access_token(
        subject=str(demo_user.id),
        claims={
            "email": demo_user.email,
            "is_project_owner": False,
            "is_synthetic_demo": True,
            "roles": roles,
            "active_role": "student",
            "simulated_role": None,
        },
    )

    return TokenResponse(
        access_token=token,
        user=UserOut(
            id=demo_user.id,
            email=demo_user.email,
            full_name=demo_user.full_name,
            university_id=demo_user.university_id,
            is_active=demo_user.is_active,
            is_project_owner=False,
            is_synthetic_demo=True,
            is_simulating=False,
            simulated_role=None,
            roles=roles,
            active_role="student",
        ),
    )


@router.post("/demo-reset")
async def reset_synthetic_demo_data(
    req: DemoResetRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Safely delete ONLY explicitly marked synthetic demo users (is_synthetic_demo == True)
    and their cascaded synthetic records. Never touches real or seeded accounts.
    """
    active_role = getattr(current_user, "_active_role", "student")
    if active_role not in ["project_owner", "administrator"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Project Owners or Administrators can reset synthetic demo data",
        )

    if req.confirm_text != "RESET_DEMO_DATA":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation text must match RESET_DEMO_DATA",
        )

    del_res = await db.execute(
        delete(User).where(User.is_synthetic_demo == True).returning(User.id)
    )
    deleted_ids = del_res.scalars().all()
    await db.commit()
    return {"deleted_demo_users": len(deleted_ids)}
