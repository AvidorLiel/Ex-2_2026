from app.core.config import Settings


def _test_environment(monkeypatch):
    password = "synthetic-postgres-password-0123456789"
    minio_password = "synthetic-minio-password-0123456789"
    secret_key = "synthetic-test-secret-key-0123456789"
    project_suffix = "a" * 32
    project_name = f"teaching-platform-test-{project_suffix}"
    values = {
        "ENVIRONMENT": "test",
        "TEST_STACK_MARKER": "I_UNDERSTAND_ISOLATED_TEST_STACK",
        "TEST_COMPOSE_PROJECT_SUFFIX": project_suffix,
        "TEST_EFFECTIVE_COMPOSE_PROJECT_NAME": project_name,
        "TEST_POSTGRES_PASSWORD": password,
        "TEST_MINIO_ROOT_PASSWORD": minio_password,
        "TEST_SECRET_KEY": secret_key,
        "TEST_PROJECT_OWNER_EMAIL": "project-owner@test.invalid",
        "POSTGRES_SERVER": "test-postgres",
        "POSTGRES_PORT": "5432",
        "POSTGRES_USER": "test_runner",
        "POSTGRES_PASSWORD": password,
        "POSTGRES_DB": "teaching_platform_test",
        "DATABASE_URL": f"postgresql+asyncpg://test_runner:{password}@test-postgres:5432/teaching_platform_test",
        "DATABASE_SYNC_URL": f"postgresql://test_runner:{password}@test-postgres:5432/teaching_platform_test",
        "REDIS_HOST": "test-redis",
        "REDIS_PORT": "6379",
        "REDIS_URL": "redis://test-redis:6379/15",
        "MINIO_ENDPOINT": "test-minio:9000",
        "MINIO_ROOT_USER": "test_minio_user",
        "MINIO_ROOT_PASSWORD": minio_password,
        "MINIO_BUCKET": "teaching-platform-test",
        "SECRET_KEY": secret_key,
        "PROJECT_OWNER_EMAILS": "project-owner@test.invalid",
        "PROJECT_OWNER_EMAILS_STR": "project-owner@test.invalid",
        "PROJECT_NAME": "explicit-process-test-name",
        "DEBUG": "false",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_test_settings_ignore_dotenv_and_honor_process_environment(tmp_path, monkeypatch):
    _test_environment(monkeypatch)
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text(
        "PROJECT_NAME=dotenv-only-name\n"
        "AI_PROVIDER=dotenv-only-provider\n"
        "DEBUG=true\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=dotenv_file)

    assert settings.PROJECT_NAME == "explicit-process-test-name"
    assert settings.AI_PROVIDER == "deterministic_mock"
    assert settings.DEBUG is False
    assert settings.DATABASE_SYNC_URL.endswith("@test-postgres:5432/teaching_platform_test")


def test_constructor_selected_test_mode_ignores_supplied_dotenv(tmp_path, monkeypatch):
    _test_environment(monkeypatch)
    monkeypatch.delenv("ENVIRONMENT")
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text(
        "PROJECT_NAME=dotenv-only-name\n"
        "AI_PROVIDER=dotenv-only-provider\n",
        encoding="utf-8",
    )

    settings = Settings(ENVIRONMENT="test", _env_file=dotenv_file)

    assert settings.ENVIRONMENT == "test"
    assert settings.PROJECT_NAME == "explicit-process-test-name"
    assert settings.AI_PROVIDER == "deterministic_mock"


def test_development_settings_still_load_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("PROJECT_NAME", raising=False)
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text("PROJECT_NAME=development-dotenv-name\n", encoding="utf-8")

    settings = Settings(_env_file=dotenv_file)

    assert settings.PROJECT_NAME == "development-dotenv-name"
