"""Pytest bootstrap: validate targets before test modules import app sessions."""

import pytest
import os
from sqlalchemy import delete, event
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from app.core.testing_environment import (
    TestEnvironmentError,
    validate_explicit_test_environment,
)


try:
    validate_explicit_test_environment()
except TestEnvironmentError as exc:
    # Do not include environment values, URLs, usernames, or credentials.
    raise pytest.UsageError(f"Unsafe pytest configuration: {exc}") from None

# Override development Project Owner identities with the one synthetic test
# identity before test modules import application settings.
os.environ["PROJECT_OWNER_EMAILS"] = os.environ["TEST_PROJECT_OWNER_EMAIL"]

# Record exact ORM-created primary keys from both sync sessions and the sync
# facade used by AsyncSession. Cleanup never searches by a business attribute.
_created_keys = {}
@event.listens_for(Session, "after_flush")
def _remember_created_primary_keys(session, flush_context):
    from sqlalchemy import inspect

    for instance in session.new:
        state = inspect(instance)
        if state.identity is None:
            raise RuntimeError("Inserted test row has no assigned primary key")
        table = state.mapper.local_table
        _created_keys.setdefault(table, set()).add(tuple(state.identity))


def pytest_sessionfinish(session, exitstatus):
    """Delete only primary keys observed as inserted during this pytest run."""
    if not any(_created_keys.values()):
        return

    from session_lock_plugin import cleanup_with_test_database_lock

    import app.models  # Populate the complete metadata registry before cleanup.
    from app.db.base import Base

    def delete_created_rows(connection, verify_lock_ownership):
        for table in reversed(Base.metadata.sorted_tables):
            primary_keys = tuple(table.primary_key.columns)
            for identity in _created_keys.get(table, ()):
                verify_lock_ownership()
                predicate = [column == value for column, value in zip(primary_keys, identity)]
                connection.execute(delete(table).where(*predicate))

    cleanup_with_test_database_lock(delete_created_rows)


@pytest.fixture(scope="session", autouse=True)
def synthetic_test_baseline():
    """Create only test-owned roles, identities, and academic data."""
    import uuid

    from sqlalchemy import select

    from app.db.session import SyncSessionLocal
    from app.models.academic import Course, CourseEnrollment, StudentTutorialGroupHistory, TutorialGroup
    from app.models.auth import Role, User, UserRole

    suffix = uuid.uuid4().hex
    role_names = ("project_owner", "lecturer", "teaching_assistant", "student")
    owner_email = os.environ["TEST_PROJECT_OWNER_EMAIL"]
    owner_id = None
    student_id = None
    student_email = None
    course_id = None

    with SyncSessionLocal() as db:
        roles = {role.name: role for role in db.execute(select(Role)).scalars()}
        for name in role_names:
            if name not in roles:
                role = Role(
                    name=name,
                    display_name_he=f"{name} בדיקה",
                    description="Synthetic role for isolated tests",
                )
                db.add(role)
                roles[name] = role
        db.flush()

        owner = User(
            email=owner_email,
            full_name="Synthetic Test Project Owner",
            hashed_password="not-a-login-credential",
            university_id=f"TEST-PO-{suffix}",
            is_active=True,
            is_verified=True,
            is_project_owner=True,
            is_synthetic_demo=False,
        )
        student = User(
            email=f"test-student-{suffix}@test.invalid",
            full_name="Synthetic Test Student",
            hashed_password="not-a-login-credential",
            university_id=f"TEST-STUDENT-{suffix}",
            is_active=True,
            is_verified=True,
            is_project_owner=False,
            is_synthetic_demo=False,
        )
        db.add_all([owner, student])
        db.flush()
        owner_id, student_id = owner.id, student.id
        student_email = student.email
        db.add_all(
            [
                UserRole(user_id=owner.id, role_id=roles["project_owner"].id),
                UserRole(user_id=student.id, role_id=roles["student"].id),
            ]
        )

        course = Course(
            code=f"BOOT-{suffix[:12]}",
            name="Synthetic Test Course",
            academic_year="TEST",
            is_active=True,
        )
        db.add(course)
        db.flush()
        group = TutorialGroup(
            course_id=course.id,
            name=f"Test Group {suffix[:8]}",
            max_students=10,
        )
        db.add(group)
        db.flush()
        course_id = course.id
        db.add(
            CourseEnrollment(
                course_id=course.id,
                user_id=student.id,
                current_tutorial_group_id=group.id,
                is_active=True,
            )
        )
        db.add(
            StudentTutorialGroupHistory(
                student_id=student.id,
                course_id=course.id,
                tutorial_group_id=group.id,
                start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            )
        )
        db.commit()

    yield {
        "owner_id": owner_id,
        "student_id": student_id,
        "student_email": student_email,
        "course_id": course_id,
    }

    # Session teardown removes all inserted records by captured primary key.
