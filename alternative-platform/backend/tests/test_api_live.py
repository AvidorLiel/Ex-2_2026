import pytest
from httpx import AsyncClient, ASGITransport
from app.core.security import create_access_token
from app.main import app


@pytest.mark.asyncio
async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["ai_provider"] == "deterministic_mock"


@pytest.mark.asyncio
async def test_synthetic_owner_and_student_role_switching_flow(synthetic_test_baseline):
    transport = ASGITransport(app=app)
    owner_token = create_access_token(
        subject=str(synthetic_test_baseline["owner_id"]),
        claims={
            "email": "project-owner@test.invalid",
            "is_project_owner": True,
            "roles": ["project_owner"],
            "active_role": "project_owner",
        },
    )
    student_token = create_access_token(
        subject=str(synthetic_test_baseline["student_id"]),
        claims={
            "email": synthetic_test_baseline["student_email"],
            "is_project_owner": False,
            "roles": ["student"],
            "active_role": "student",
        },
    )
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # 2. Simulate Student perspective
        switch_res = await ac.post(
            "/api/v1/auth/switch-role",
            json={"target_role": "student"},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert switch_res.status_code == 200
        switch_data = switch_res.json()
        assert switch_data["user"]["active_role"] == "student"
        assert switch_data["user"]["is_simulating"] is True
        assert switch_data["user"]["simulated_role"] == "student"
        assert switch_data["user"]["is_project_owner"] is True  # Preserved!

        # 3. Simulate Lecturer perspective
        switch_lec = await ac.post(
            "/api/v1/auth/switch-role",
            json={"target_role": "lecturer"},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert switch_lec.status_code == 200
        assert switch_lec.json()["user"]["active_role"] == "lecturer"

        # 4. Login as ordinary student and attempt to switch role -> MUST FAIL (403)
        unauth_switch = await ac.post(
            "/api/v1/auth/switch-role",
            json={"target_role": "administrator"},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert unauth_switch.status_code == 403

        # 5. Verify tutorial group transfer API error handling (404 on nonexistent enrollment)
        transfer_res = await ac.post(
            "/api/v1/academic/tutorial-groups/transfer",
            json={
                "student_id": "00000000-0000-0000-0000-000000000099",
                "course_id": "00000000-0000-0000-0000-000000000001",
                "new_tutorial_group_id": "00000000-0000-0000-0000-000000000002",
            },
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert transfer_res.status_code == 404
        assert "Student enrollment not found" in transfer_res.json()["detail"]
