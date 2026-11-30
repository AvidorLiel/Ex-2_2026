"""PostgreSQL advisory lock shared by pytest and isolated Alembic migrations."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.engine import Connection


# PostgreSQL advisory locks are scoped to a database. This fixed two-int key is
# therefore shared by every process targeting the validated test database.
_LOCK_KEY = (1735289204, 1)


class TestLifecycleLockError(RuntimeError):
    """The isolated PostgreSQL lifecycle lock could not be verified."""


class TestLifecycleCleanupError(RuntimeError):
    """Cleanup could not safely complete under the isolated database lock."""


def acquire_test_database_lock() -> Connection:
    """Acquire and retain a connection-bound lock on the validated test DB."""
    from app.core.config import settings
    from app.core.testing_environment import validate_explicit_test_environment
    from app.db.session import sync_engine

    validate_explicit_test_environment()
    if settings.ENVIRONMENT != "test":
        raise TestLifecycleLockError("Refusing to lock a non-test database")

    connection = sync_engine.connect()
    try:
        acquired = connection.execute(
            text("SELECT pg_try_advisory_lock(:key1, :key2)"),
            {"key1": _LOCK_KEY[0], "key2": _LOCK_KEY[1]},
        ).scalar_one()
        if acquired is not True:
            raise TestLifecycleLockError("Isolated test database is already locked")
        # End SQLAlchemy's autobegun transaction before Alembic configures its
        # own transaction boundary. PostgreSQL session-level advisory locks
        # survive COMMIT and remain held on this connection until unlocked.
        connection.commit()
    except Exception:
        connection.invalidate()
        connection.close()
        raise TestLifecycleLockError(
            "Could not acquire and verify the isolated test database lock"
        ) from None
    return connection


def release_test_database_lock(connection: Connection) -> None:
    """Release the lock; invalidate the connection if release is uncertain."""
    try:
        released = connection.execute(
            text("SELECT pg_advisory_unlock(:key1, :key2)"),
            {"key1": _LOCK_KEY[0], "key2": _LOCK_KEY[1]},
        ).scalar_one()
        if released is not True:
            raise TestLifecycleLockError("Isolated test database lock was not held")
    except Exception:
        try:
            connection.invalidate()
        finally:
            connection.close()
        raise TestLifecycleLockError(
            "Could not verify release of the isolated test database lock"
        ) from None
    connection.close()


class TestDatabaseLockWatchdog:
    """Monitor the pytest lock session and interrupt pytest after lock loss.

    Checks occur every second. A server-side statement timeout bounds a slow
    heartbeat when PostgreSQL is responsive; a separate watchdog detects a
    heartbeat that has not completed within the configured silence window.
    Network partitions can still delay server-side lock release, so this is a
    fail-fast detector, not an atomic guarantee against work in the detection
    interval.
    """

    def __init__(self, connection: Connection, *, interval: float = 1.0, silence_limit: float = 5.0):
        self.connection = connection
        self.interval = interval
        self.silence_limit = silence_limit
        self.lost = threading.Event()
        self.stop = threading.Event()
        self._connection_lock = threading.RLock()
        self._state_lock = threading.RLock()
        self._cleanup_active = False
        self._last_success = time.monotonic()
        self._released = threading.Event()
        self._heartbeat = threading.Thread(target=self._heartbeat_loop, name="test-db-lock-heartbeat", daemon=True)
        self._supervisor = threading.Thread(target=self._supervisor_loop, name="test-db-lock-supervisor", daemon=True)

    def start(self) -> None:
        # Serialize connection access with any future lock-owning operation.
        try:
            with self._connection_lock:
                self.connection.execute(text("SET statement_timeout = '3000ms'"))
                self.connection.commit()
            self._heartbeat.start()
            self._supervisor.start()
        except Exception:
            self.stop.set()
            if self._heartbeat.ident is not None:
                self._heartbeat.join(timeout=2.0)
            else:
                try:
                    self.connection.invalidate()
                finally:
                    self.connection.close()
            raise

    def _mark_lost(self) -> None:
        with self._state_lock:
            first = not self.lost.is_set()
            self.lost.set()
            interrupt_main = first and not self.stop.is_set() and not self._cleanup_active
            self.stop.set()
        if interrupt_main:
            # Interrupt the pytest main thread; hooks below are a second guard
            # if a test catches KeyboardInterrupt.
            threading.interrupt_main()

    def _verify_lock_ownership(self) -> None:
        self.assert_healthy()
        try:
            present = self.connection.execute(
                _LOCK_PRESENT_QUERY,
                {"key1": _LOCK_KEY[0], "key2": _LOCK_KEY[1]},
            ).scalar_one()
        except Exception:
            self._mark_lost()
            raise TestLifecycleLockError(
                "Could not verify isolated PostgreSQL lock ownership"
            ) from None
        if present is not True:
            self._mark_lost()
            raise TestLifecycleLockError(
                "Isolated PostgreSQL lock ownership was lost"
            )
        with self._state_lock:
            self._last_success = time.monotonic()

    def run_cleanup(
        self,
        cleanup: Callable[[Connection, Callable[[], None]], None],
    ) -> None:
        """Run exact-key cleanup on the lock-owning connection and transaction."""
        with self._state_lock:
            if self.lost.is_set():
                raise TestLifecycleCleanupError(
                    "Isolated lock is not healthy; test cleanup stopped"
                )
            if self._cleanup_active:
                raise TestLifecycleCleanupError(
                    "Test cleanup is already active; duplicate cleanup stopped"
                )
            self._cleanup_active = True

        try:
            with self._connection_lock:
                self.assert_healthy()
                # This check is on the owning PostgreSQL session. Roll back its
                # read transaction; the session-level advisory lock survives it.
                self._verify_lock_ownership()
                self.connection.rollback()

                try:
                    with self.connection.begin():
                        self._verify_lock_ownership()
                        cleanup(self.connection, self._verify_lock_ownership)
                        self._verify_lock_ownership()
                except TestLifecycleLockError:
                    raise
                except Exception:
                    raise TestLifecycleCleanupError(
                        "Test cleanup failed; remaining cleanup stopped"
                    ) from None
        except TestLifecycleLockError:
            raise TestLifecycleCleanupError(
                "Could not confirm isolated lock ownership; test cleanup stopped"
            ) from None
        finally:
            with self._state_lock:
                if not self.lost.is_set():
                    self._last_success = time.monotonic()
                self._cleanup_active = False

    def _heartbeat_loop(self) -> None:
        try:
            while not self.stop.wait(self.interval):
                with self._connection_lock:
                    if self.stop.is_set():
                        break
                    present = self.connection.execute(
                        _LOCK_PRESENT_QUERY,
                        {"key1": _LOCK_KEY[0], "key2": _LOCK_KEY[1]},
                    ).scalar_one()
                    self.connection.commit()
                if present is not True or self.lost.is_set():
                    self._mark_lost()
                    break
                with self._state_lock:
                    self._last_success = time.monotonic()
        except Exception:
            self._mark_lost()
        finally:
            with self._connection_lock:
                if self.lost.is_set():
                    try:
                        self.connection.invalidate()
                    except Exception:
                        pass
                    try:
                        self.connection.close()
                    except Exception:
                        pass
                    self._released.set()
                elif self.stop.is_set():
                    try:
                        release_test_database_lock(self.connection)
                    except Exception:
                        self.lost.set()
                    finally:
                        self._released.set()

    def _supervisor_loop(self) -> None:
        while not self.stop.wait(0.2):
            with self._state_lock:
                if self.lost.is_set():
                    return
                if self._cleanup_active:
                    continue
                if time.monotonic() - self._last_success > self.silence_limit:
                    self._mark_lost()
                    return

    def assert_healthy(self) -> None:
        if self.lost.is_set():
            raise RuntimeError("Isolated PostgreSQL advisory lock was lost")

    def stop_and_release(self) -> bool:
        self.stop.set()
        self._heartbeat.join(timeout=self.silence_limit + 1.0)
        self._supervisor.join(timeout=1.0)
        if self._heartbeat.is_alive():
            self.lost.set()
            return False
        return not self.lost.is_set() and self._released.is_set()


_LOCK_PRESENT_QUERY = text(
    "SELECT EXISTS (SELECT 1 FROM pg_locks "
    "WHERE locktype = 'advisory' AND granted "
    "AND pid = pg_backend_pid() "
    "AND classid = CAST(:key1 AS oid) "
    "AND objid = CAST(:key2 AS oid) AND objsubid = 2)"
)


def migrate_with_test_database_lock() -> None:
    """Run Alembic over the same live connection that owns the advisory lock."""
    connection = acquire_test_database_lock()
    try:
        from alembic import command
        from alembic.config import Config
        from pathlib import Path

        config = Config(str(Path(__file__).resolve().parent / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    finally:
        release_test_database_lock(connection)
