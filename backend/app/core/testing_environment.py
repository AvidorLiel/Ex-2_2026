"""Fail-closed validation for the isolated pytest environment.

This module uses only the standard library so it can be imported by pytest's
early conftest hook before application session factories are imported.
"""

import re
from collections.abc import Mapping
from urllib.parse import unquote, urlsplit


TEST_DATABASE_HOST = "test-postgres"
TEST_DATABASE_NAME = "teaching_platform_test"
TEST_DATABASE_USER = "test_runner"
TEST_REDIS_HOST = "test-redis"
TEST_MINIO_ENDPOINT = "test-minio:9000"
TEST_MINIO_USER = "test_minio_user"
TEST_MINIO_BUCKET = "teaching-platform-test"
TEST_PROJECT_OWNER_EMAIL = "project-owner@test.invalid"
TEST_STACK_MARKER = "I_UNDERSTAND_ISOLATED_TEST_STACK"
TEST_COMPOSE_PREFIX = "teaching-platform-test-"


class TestEnvironmentError(ValueError):
    """Raised when test settings could reach a non-test resource."""


def _required(values: Mapping[str, object], name: str) -> str:
    value = values.get(name)
    if not isinstance(value, str) or not value.strip():
        raise TestEnvironmentError(f"Required test setting is missing: {name}")
    return value.strip()


def _validate_postgres_url(
    value: str,
    *,
    expected_scheme: str,
    expected_password: str,
) -> None:
    expected_url = (
        f"{expected_scheme}://{TEST_DATABASE_USER}:{expected_password}"
        f"@{TEST_DATABASE_HOST}:5432/{TEST_DATABASE_NAME}"
    )
    if value != expected_url or any(ord(char) < 0x21 or ord(char) == 0x7F for char in value):
        raise TestEnvironmentError(
            "PostgreSQL test URLs must use the exact canonical isolated-test form"
        )

    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise TestEnvironmentError("A PostgreSQL test URL is malformed") from None

    if (
        parsed.scheme != expected_scheme
        or parsed.hostname != TEST_DATABASE_HOST
        or port != 5432
        or unquote(parsed.username or "") != TEST_DATABASE_USER
        or unquote(parsed.password or "") != expected_password
        or parsed.path != f"/{TEST_DATABASE_NAME}"
        or parsed.query
        or parsed.fragment
    ):
        raise TestEnvironmentError(
            "PostgreSQL test URLs must target only the dedicated test service, "
            "database, and test role"
        )


def validate_test_settings(values: Mapping[str, object]) -> None:
    """Validate resolved settings, including both SQLAlchemy URL variants."""
    if values.get("ENVIRONMENT") != "test":
        raise TestEnvironmentError("ENVIRONMENT must be explicitly set to test")
    if values.get("PROJECT_OWNER_EMAILS_STR") != TEST_PROJECT_OWNER_EMAIL:
        raise TestEnvironmentError("Test Project Owner allowlist must use the synthetic test identity")

    if values.get("POSTGRES_SERVER") != TEST_DATABASE_HOST:
        raise TestEnvironmentError("POSTGRES_SERVER must name the isolated test service")
    if str(values.get("POSTGRES_PORT")) != "5432":
        raise TestEnvironmentError("POSTGRES_PORT must be 5432 for the isolated test service")
    if values.get("POSTGRES_DB") != TEST_DATABASE_NAME:
        raise TestEnvironmentError("POSTGRES_DB must be the designated test database")
    if values.get("POSTGRES_USER") != TEST_DATABASE_USER:
        raise TestEnvironmentError("POSTGRES_USER must be the dedicated test role")

    postgres_password = _required(values, "POSTGRES_PASSWORD")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,}", postgres_password):
        raise TestEnvironmentError(
            "POSTGRES_PASSWORD must be a 32-character-or-longer URL-safe test secret"
        )

    async_url = _required(values, "DATABASE_URL")
    sync_url = _required(values, "DATABASE_SYNC_URL")
    _validate_postgres_url(
        async_url,
        expected_scheme="postgresql+asyncpg",
        expected_password=postgres_password,
    )
    _validate_postgres_url(
        sync_url,
        expected_scheme="postgresql",
        expected_password=postgres_password,
    )

    if values.get("REDIS_HOST") != TEST_REDIS_HOST:
        raise TestEnvironmentError("REDIS_HOST must name the isolated test target")
    if str(values.get("REDIS_PORT")) != "6379":
        raise TestEnvironmentError("REDIS_PORT must target the isolated test Redis service")
    redis_url = _required(values, "REDIS_URL")
    try:
        parsed_redis = urlsplit(redis_url)
        redis_port = parsed_redis.port
    except ValueError:
        raise TestEnvironmentError("REDIS_URL is malformed") from None
    if (
        parsed_redis.scheme != "redis"
        or parsed_redis.hostname != TEST_REDIS_HOST
        or redis_port != 6379
        or parsed_redis.path != "/15"
        or parsed_redis.username
        or parsed_redis.password
        or parsed_redis.query
        or parsed_redis.fragment
    ):
        raise TestEnvironmentError("REDIS_URL must target only the isolated test Redis service")

    if values.get("MINIO_ENDPOINT") != TEST_MINIO_ENDPOINT:
        raise TestEnvironmentError("MINIO_ENDPOINT must name the isolated test target")
    if values.get("MINIO_BUCKET") != TEST_MINIO_BUCKET:
        raise TestEnvironmentError("MINIO_BUCKET must be the dedicated test bucket")
    if values.get("MINIO_ROOT_USER") != TEST_MINIO_USER:
        raise TestEnvironmentError("MINIO_ROOT_USER must be the dedicated test identity")
    minio_password = _required(values, "MINIO_ROOT_PASSWORD")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,}", minio_password):
        raise TestEnvironmentError(
            "MINIO_ROOT_PASSWORD must be a 32-character-or-longer test secret"
        )
    if minio_password == postgres_password:
        raise TestEnvironmentError("PostgreSQL and MinIO must use different test secrets")

    secret_key = _required(values, "SECRET_KEY")
    if len(secret_key) < 32:
        raise TestEnvironmentError("SECRET_KEY must be an explicit test-only secret")
    if secret_key in (postgres_password, minio_password):
        raise TestEnvironmentError("SECRET_KEY must be unique to the test environment")


def validate_explicit_test_environment(
    environ: Mapping[str, str] | None = None,
) -> None:
    """Validate raw process environment before pytest imports test modules.

    This intentionally does not read .env files. Every required variable must
    be present in the process environment supplied by the isolated test runner.
    """
    if environ is None:
        import os

        environ = os.environ

    required_names = (
        "ENVIRONMENT",
        "TEST_STACK_MARKER",
        "TEST_COMPOSE_PROJECT_SUFFIX",
        "TEST_EFFECTIVE_COMPOSE_PROJECT_NAME",
        "TEST_POSTGRES_PASSWORD",
        "TEST_MINIO_ROOT_PASSWORD",
        "TEST_SECRET_KEY",
        "TEST_PROJECT_OWNER_EMAIL",
        "POSTGRES_SERVER",
        "POSTGRES_PORT",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
        "DATABASE_URL",
        "DATABASE_SYNC_URL",
        "REDIS_HOST",
        "REDIS_PORT",
        "REDIS_URL",
        "MINIO_ENDPOINT",
        "MINIO_ROOT_USER",
        "MINIO_ROOT_PASSWORD",
        "MINIO_BUCKET",
        "SECRET_KEY",
        "PROJECT_OWNER_EMAILS",
        "PROJECT_OWNER_EMAILS_STR",
    )
    missing = [name for name in required_names if not environ.get(name, "").strip()]
    if missing:
        raise TestEnvironmentError(
            "Explicit isolated test environment variables are missing: "
            + ", ".join(missing)
        )

    if environ.get("TEST_STACK_MARKER") != TEST_STACK_MARKER:
        raise TestEnvironmentError("TEST_STACK_MARKER does not confirm the isolated test stack")
    project_suffix = environ.get("TEST_COMPOSE_PROJECT_SUFFIX", "")
    if not re.fullmatch(r"[0-9a-f]{32}", project_suffix):
        raise TestEnvironmentError(
            "TEST_COMPOSE_PROJECT_SUFFIX must be a 32-character lowercase UUID hex suffix"
        )
    expected_project_name = f"{TEST_COMPOSE_PREFIX}{project_suffix}"
    effective_project_name = environ.get("TEST_EFFECTIVE_COMPOSE_PROJECT_NAME", "")
    if effective_project_name != expected_project_name:
        raise TestEnvironmentError(
            "Effective Compose project name must match the canonical isolated-test identity"
        )
    if effective_project_name == "teaching-platform" or not effective_project_name.startswith(TEST_COMPOSE_PREFIX):
        raise TestEnvironmentError("Compose project name must use the dedicated test-only prefix")
    if (
        environ.get("TEST_PROJECT_OWNER_EMAIL") != TEST_PROJECT_OWNER_EMAIL
        or environ.get("PROJECT_OWNER_EMAILS") != TEST_PROJECT_OWNER_EMAIL
        or environ.get("PROJECT_OWNER_EMAILS_STR") != TEST_PROJECT_OWNER_EMAIL
    ):
        raise TestEnvironmentError("Project Owner configuration must use the synthetic test identity")
    if environ.get("TEST_POSTGRES_PASSWORD") != environ.get("POSTGRES_PASSWORD"):
        raise TestEnvironmentError("PostgreSQL test credentials do not match the test-only secret")
    if environ.get("TEST_MINIO_ROOT_PASSWORD") != environ.get("MINIO_ROOT_PASSWORD"):
        raise TestEnvironmentError("MinIO test credentials do not match the test-only secret")
    if environ.get("TEST_SECRET_KEY") != environ.get("SECRET_KEY"):
        raise TestEnvironmentError("SECRET_KEY is not the explicit test-only secret")

    validate_test_settings(environ)
