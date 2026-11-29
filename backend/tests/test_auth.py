import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)


def test_native_bcrypt_hashing():
    raw_pwd = "SuperSecretAriel2026!"
    hashed = get_password_hash(raw_pwd)

    # Must be valid bcrypt hash string
    assert hashed.startswith("$2b$") or hashed.startswith("$2a$")
    assert hashed != raw_pwd

    # Verification must succeed for correct password and fail for wrong password
    assert verify_password(raw_pwd, hashed) is True
    assert verify_password("WrongSecretPassword!", hashed) is False
    assert verify_password("", hashed) is False


def test_jwt_token_with_role_simulation():
    user_id = "11111111-2222-3333-4444-555555555555"
    claims = {
        "email": "project-owner@test.invalid",
        "is_project_owner": True,
        "roles": ["project_owner", "lecturer"],
        "active_role": "student",  # Simulated perspective
        "simulated_role": "student",
    }
    token = create_access_token(subject=user_id, claims=claims)
    assert isinstance(token, str)

    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == user_id
    assert payload["email"] == "project-owner@test.invalid"
    assert payload["is_project_owner"] is True
    assert payload["active_role"] == "student"
    assert payload["simulated_role"] == "student"


def test_project_owner_server_side_allowlist():
    # Test mode grants Project Owner authority only to the synthetic identity.
    assert settings.is_project_owner("project-owner@test.invalid") is True
    assert settings.is_project_owner("PROJECT-OWNER@TEST.INVALID") is True
    assert settings.is_project_owner("  project-owner@test.invalid  ") is True

    # University and arbitrary identities are not test-mode Project Owners.
    assert settings.is_project_owner("sagi_yos.azuz@msmail.ariel.ac.il") is False
    assert settings.is_project_owner("liel.avidor@msmail.ariel.ac.il") is False
    assert settings.is_project_owner("other.student@msmail.ariel.ac.il") is False
    assert settings.is_project_owner("lecturer.demo@ariel.ac.il") is False
    assert settings.is_project_owner("admin.fake@ariel.ac.il") is False
    assert settings.is_project_owner("") is False
    assert settings.is_project_owner(None) is False


@pytest.mark.asyncio
async def test_synthetic_demo_student_isolation(synthetic_test_baseline):
    """
    - POST /auth/demo-student creates an isolated synthetic student (is_synthetic_demo=True).
    - Synthetic student has standard student RBAC (cannot open attendance sessions -> 403).
    Demo reset is intentionally not called from integration tests because it is
    database-wide; ORM-created synthetic records are cleaned by exact primary key.
    """
    from httpx import ASGITransport, AsyncClient
    from app.db.session import async_engine
    from app.main import app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # 1. Create synthetic demo student
        res = await ac.post(
            "/api/v1/auth/demo-student",
            json={"display_name": "דנה בדיקה"},
        )
        assert res.status_code == 201
        data = res.json()
        demo_token = data["access_token"]
        demo_user = data["user"]
        assert demo_user["is_synthetic_demo"] is True
        assert demo_user["active_role"] == "student"
        assert "[דמו]" in demo_user["full_name"]

        # 2. Synthetic student can read courses, cannot perform staff actions (403)
        courses_res = await ac.get(
            "/api/v1/academic/courses",
            headers={"Authorization": f"Bearer {demo_token}"},
        )
        assert courses_res.status_code == 200
        assert len(courses_res.json()) >= 1

        staff_block = await ac.post(
            "/api/v1/attendance/sessions",
            json={"lesson_id": str(uuid.uuid4())},
            headers={"Authorization": f"Bearer {demo_token}"},
        )
        assert staff_block.status_code in (403, 404)

    await async_engine.dispose()


@pytest.mark.asyncio
async def test_demo_reset_handler_with_mocked_database():
    """Exercise reset authorization/confirmation without invoking its API or DB."""
    from fastapi import HTTPException
    from app.api.v1.auth import reset_synthetic_demo_data
    from app.schemas.auth import DemoResetRequest

    db = SimpleNamespace(execute=AsyncMock(), commit=AsyncMock())
    student = SimpleNamespace(_active_role="student")
    with pytest.raises(HTTPException) as denied:
        await reset_synthetic_demo_data(
            DemoResetRequest(confirm_text="RESET_DEMO_DATA"), student, db
        )
    assert denied.value.status_code == 403
    db.execute.assert_not_awaited()

    owner = SimpleNamespace(_active_role="project_owner")
    with pytest.raises(HTTPException) as bad_confirmation:
        await reset_synthetic_demo_data(DemoResetRequest(confirm_text="wrong"), owner, db)
    assert bad_confirmation.value.status_code == 400
    db.execute.assert_not_awaited()

    result = MagicMock()
    result.scalars.return_value.all.return_value = ["synthetic-user-id"]
    db.execute.return_value = result
    response = await reset_synthetic_demo_data(
        DemoResetRequest(confirm_text="RESET_DEMO_DATA"), owner, db
    )
    assert response == {"deleted_demo_users": 1}
    db.execute.assert_awaited_once()
    db.commit.assert_awaited_once()
