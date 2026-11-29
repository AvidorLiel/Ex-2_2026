"""Explicit pytest plugin for the isolated PostgreSQL session lock."""

from __future__ import annotations

import pytest
from sqlalchemy.engine import Connection
import threading

from lifecycle_lock import TestDatabaseLockWatchdog, TestLifecycleCleanupError


_watchdog: TestDatabaseLockWatchdog | None = None
_session = None
_lock_lost = threading.Event()


class _AlembicHeadValidationError(RuntimeError):
    """A sanitized failure while validating the isolated database revision."""


def _validate_alembic_heads() -> None:
    """Require the isolated database to match the repository's Alembic heads."""
    from pathlib import Path

    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        alembic_config = Config(str(Path(__file__).resolve().parent / "alembic.ini"))
        expected_heads = set(ScriptDirectory.from_config(alembic_config).get_heads())
    except Exception:
        raise _AlembicHeadValidationError(
            "Could not inspect the Alembic migration graph; test run stopped"
        ) from None

    if not expected_heads:
        raise _AlembicHeadValidationError(
            "Alembic migration graph has no heads; test run stopped"
        )

    try:
        from alembic.runtime.migration import MigrationContext
        from sqlalchemy import inspect

        from app.db.session import sync_engine

        with sync_engine.connect() as connection:
            if not inspect(connection).has_table("alembic_version"):
                raise _AlembicHeadValidationError(
                    "Alembic revision table is missing; test run stopped"
                )
            current_heads = set(MigrationContext.configure(connection).get_current_heads())
    except _AlembicHeadValidationError:
        raise
    except Exception:
        raise _AlembicHeadValidationError(
            "Could not read the isolated database Alembic revision; test run stopped"
        ) from None

    if not current_heads:
        raise _AlembicHeadValidationError(
            "Isolated database has no recorded Alembic revision; test run stopped"
        )
    if current_heads != expected_heads:
        raise _AlembicHeadValidationError(
            "Isolated database Alembic revisions do not match the repository heads; "
            "test run stopped"
        )


def lock_loss_detected() -> bool:
    if _watchdog is not None and _watchdog.lost.is_set():
        _lock_lost.set()
    return _lock_lost.is_set()


def cleanup_with_test_database_lock(cleanup) -> None:
    """Run cleanup only through the connection that owns the lifecycle lock."""
    watchdog = _watchdog
    if watchdog is None:
        raise pytest.UsageError(
            "Isolated test lock is unavailable; test cleanup stopped"
        )
    try:
        watchdog.run_cleanup(cleanup)
    except TestLifecycleCleanupError as exc:
        if watchdog.lost.is_set():
            _lock_lost.set()
        raise pytest.UsageError(str(exc)) from None
    except Exception:
        raise pytest.UsageError(
            "Test cleanup failed; remaining cleanup stopped"
        ) from None


def _assert_healthy() -> None:
    if lock_loss_detected():
        raise pytest.Exit("Isolated PostgreSQL lock was lost; aborting pytest", returncode=2)


def pytest_sessionstart(session) -> None:
    global _watchdog, _session
    _session = session
    from lifecycle_lock import acquire_test_database_lock

    connection: Connection | None = None
    watchdog: TestDatabaseLockWatchdog | None = None
    try:
        connection = acquire_test_database_lock()
        watchdog = TestDatabaseLockWatchdog(connection)
        _watchdog = watchdog
        watchdog.start()
        _validate_alembic_heads()
        watchdog.assert_healthy()
    except _AlembicHeadValidationError as exc:
        if watchdog is not None:
            try:
                released = watchdog.stop_and_release()
                if not released or watchdog.lost.is_set():
                    _lock_lost.set()
            except Exception:
                _lock_lost.set()
            _watchdog = None
        elif connection is not None:
            try:
                connection.invalidate()
            except Exception:
                pass
            try:
                connection.close()
            except Exception:
                pass
        raise pytest.UsageError(str(exc)) from None
    except Exception:
        if watchdog is not None:
            try:
                released = watchdog.stop_and_release()
                if not released or watchdog.lost.is_set():
                    _lock_lost.set()
            except Exception:
                _lock_lost.set()
            _watchdog = None
        elif connection is not None:
            try:
                connection.invalidate()
            except Exception:
                pass
            try:
                connection.close()
            except Exception:
                pass
        raise pytest.UsageError(
            "Could not verify/acquire/monitor the isolated test database lock"
        ) from None


def pytest_collectstart(collector) -> None:
    _assert_healthy()


def pytest_collection_finish(session) -> None:
    _assert_healthy()


def pytest_runtest_setup(item) -> None:
    _assert_healthy()


def pytest_runtest_call(item) -> None:
    _assert_healthy()


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus) -> None:
    global _watchdog
    if _watchdog is None:
        return
    watchdog = _watchdog
    _watchdog = None
    released = watchdog.stop_and_release()
    if not released or watchdog.lost.is_set():
        _lock_lost.set()
        # Session hooks cannot change their exitstatus argument, but pytest
        # returns this Session field after the hook call.
        session.exitstatus = pytest.ExitCode.INTERRUPTED


def pytest_unconfigure(config) -> None:
    global _watchdog
    if _watchdog is None:
        return
    watchdog = _watchdog
    _watchdog = None
    if not watchdog.stop_and_release() or watchdog.lost.is_set():
        _lock_lost.set()
