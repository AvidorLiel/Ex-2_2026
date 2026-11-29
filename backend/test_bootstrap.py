"""Validate the isolated-test target before importing pytest or any plugin."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import sys


def _load_validator():
    validator_path = Path(__file__).parent / "app" / "core" / "testing_environment.py"
    spec = importlib.util.spec_from_file_location("_isolated_test_environment", validator_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the isolated test environment validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    # Load only the standard-library validator, then validate before pytest is
    # imported. Prevent environment options from injecting unreviewed plugins.
    validator = _load_validator()
    try:
        validator.validate_explicit_test_environment(os.environ)
    except validator.TestEnvironmentError as exc:
        print(f"Unsafe isolated pytest configuration: {exc}", file=sys.stderr)
        return 2

    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments == ["migrate"]:
        # The same lock helper is used by the explicitly loaded pytest plugin.
        # Settings construction validates the SQLAlchemy target before Alembic
        # creates its engine, and the lock remains held through upgrade head.
        try:
            from lifecycle_lock import migrate_with_test_database_lock

            migrate_with_test_database_lock()
        except Exception as exc:
            # Exception text/tracebacks may contain SQL, URLs, or configuration
            # values. Report only the class name to retain a useful safe signal.
            print(
                "Isolated migration failed or its safety checks could not be "
                f"verified ({type(exc).__name__})",
                file=sys.stderr,
            )
            return 2
        return 0
    if arguments:
        print("Usage: python test_bootstrap.py [migrate]", file=sys.stderr)
        return 2

    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    os.environ.pop("PYTEST_PLUGINS", None)
    os.environ.pop("PYTEST_ADDOPTS", None)

    # asyncio markers are the only third-party pytest plugin required by this
    # suite. It is imported explicitly by pytest only after validation passes.
    import pytest

    result = int(
        pytest.main(
            [
                "-q",
                "-o",
                "cache_dir=/tmp/pytest-cache",
                "--basetemp=/tmp/pytest-tmp",
                "-p",
                "session_lock_plugin",
                "-p",
                "pytest_asyncio.plugin",
            ]
        )
    )
    # Keep the lock-loss signal available after pytest_sessionfinish has
    # released and cleared the watchdog. Do not report success if the lock was
    # lost during teardown or immediately before the final session hook.
    from session_lock_plugin import lock_loss_detected

    return 2 if lock_loss_detected() else result


if __name__ == "__main__":
    raise SystemExit(main())
