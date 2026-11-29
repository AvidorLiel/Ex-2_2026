# Isolated backend test lifecycle

## One-use identity and supported entry point

Use the host-side Python 3.10+ wrapper; do not invoke Compose directly for the supported workflow. Explicitly request an identity, reserve it, then pass the same value through every stage:

```powershell
$lifecycleId = (python backend/lifecycle_cli.py new).Trim()
if ($LASTEXITCODE -ne 0) { throw "Identity reservation failed" }
python backend/lifecycle_cli.py start $lifecycleId
```

The authoritative registry is in the per-user local state directory: `%LOCALAPPDATA%\ArielTeachingPlatform\test-lifecycle\identity-registry` on Windows, or `$XDG_STATE_HOME/ArielTeachingPlatform/test-lifecycle/identity-registry` (falling back to `$HOME/.local/state/...`) elsewhere. The wrapper rejects a base inside the checkout or recognizable sync roots, and rejects symlinked registry paths. It binds every identity to a SHA-256 hash of the canonical checkout path. A copied checkout at a different path cannot use the original reservation. The registry is outside the checkout, OneDrive project sync, and all Compose volumes; it contains no credentials or machine serial number. `.test-lifecycle/` remains ignored as a legacy local path but is not authoritative.

The `new` action explicitly generates a UUID v4 and reserves it before printing it; it does not invoke Compose. Registry records are versioned JSON with required identity, checkout binding, lifecycle kind/stage/state, UTC timestamp, and a SHA-256 integrity field. The digest detects accidental corruption; it is not a signature against a user who can edit the local registry. Each record is written to a unique temporary file, flushed and `fsync`ed, then atomically published without replacement using a same-directory hard link. Unsupported publication or an unavailable registry fails closed. Directory entries are flushed on platforms that support directory `fsync`.

Every stage validates the full reservation and all published stage records before proceeding. Malformed, truncated, inconsistent, unreadable, unexpected, or wrong-checkout records block operations. Attempt and completion records are immutable; a failed or interrupted stage leaves its attempt marker in place and consumes that UUID. A missing established registry is not recreated automatically. Generate and reserve a new UUID only through `new` after resolving registry availability; never manually delete or edit registry history.

Continue the same lifecycle explicitly:

```powershell
python backend/lifecycle_cli.py migrate $lifecycleId
python backend/lifecycle_cli.py test $lifecycleId
```

The wrapper supplies `TEST_COMPOSE_PROJECT_SUFFIX`, clears inherited `COMPOSE_PROJECT_NAME` and `COMPOSE_PROFILES`, fixes the Compose file to `docker-compose.test.yml`, and passes the private environment file with Compose's `--env-file` option. Do not invoke Compose directly for the supported workflow. Compose derives `teaching-platform-test-{UUID}`. PostgreSQL/MinIO volumes and the internal network include the UUID. The stack has no published host ports or references to normal application services, volumes, or networks. A user with direct Docker access can deliberately bypass the wrapper. Registry protection is local to the per-user state directory: manually copying the registry, redirecting local state to an unknown sync provider, or deleting/editing local history can bypass or invalidate it. A different checkout path is rejected; registry loss is fail-closed for stages.

The private environment file is `Path.home() / ".config" / "ariel-teaching-platform" / "test.env"`. The wrapper rejects symlinked files or directories and requires the resolved file to be outside the project checkout. On non-Windows systems, the file and its directory must be owned by the current user and must not grant group or other permissions (`mode & 0o077 == 0`). The `new` stage only reserves an identity and does not require this file. The `start`, `migrate`, and `test` stages resolve and require it before proceeding. The wrapper validates its location and metadata, does not print its contents, and supplies it to Compose through `--env-file`. Keep it synthetic and test-only. Never use the application `.env` or Demo/Production credentials.

## Advisory lock and Alembic

`test_bootstrap.py migrate` validates the explicit runner environment before importing application settings. `lifecycle_lock.py` validates it again and obtains a sync engine built from the exact canonical test database URL. It acquires the fixed PostgreSQL advisory lock key `(1735289204, 1)`.

For migration, the acquired connection is attached to `Config.attributes["connection"]`. `alembic/env.py` requires this supplied connection whenever `ENVIRONMENT=test`, verifies its SQLAlchemy URL equals the validated sync test URL, and gives that exact connection to Alembic. The test-mode path has no alternate connection or URL fallback. If the connection drops, Alembic’s own migration connection is lost; it cannot continue on a replacement connection. The lock is released in `finally` using that same connection, and uncertain release invalidates/closes it and reports failure. No application startup or seed command is involved.

Obtain separate explicit approval before `migrate`. The wrapper’s `start` stage starts and waits only for `test-postgres`; migration uses Compose `run --no-deps`, so it does not start Redis or MinIO.

## Pytest lock-loss monitoring

`test_bootstrap.py` validates the environment before importing pytest and explicitly loads `session_lock_plugin` with `-p`, before pytest session startup and collection. At session start, the plugin acquires the same lock and verifies that the isolated database revisions match the repository's Alembic migration heads before collection. A dedicated heartbeat checks the lock's presence in `pg_locks` every second without reacquiring it. A server-side statement timeout is set on the lock-owning connection. A supervisor marks the lock lost if no successful heartbeat completes within five seconds, interrupts the pytest main thread, and the collection/test hooks reject further work. Session finish sets a nonzero interrupted exit status if loss was detected.

Cleanup runs before the plugin releases the lock. The watchdog and cleanup serialize access to the lock-owning connection. Cleanup verifies ownership on that PostgreSQL session before it starts, before each exact-primary-key deletion, and before committing all deletions in one transaction. If ownership cannot be confirmed or an operation fails, cleanup stops and the transaction rolls back where possible. Cleanup does not fall back to a separate connection.

This remains fail-fast protection for arbitrary test writes: a test may be in progress during the heartbeat detection window, a network interruption may delay detection, and ordinary test writes use their own database sessions. The coordinated cleanup uses the lock-owning connection and issues no further deletion after an ownership check fails. PostgreSQL advisory locks coordinate cooperating Lifecycle processes; they do not prevent unrelated database clients from writing. Migration is stronger because Alembic uses the lock-owning connection for DDL.

## Test data and external services

The exact-primary-key ORM cleanup tracker in `tests/conftest.py` is preserved. It tracks ORM inserts and deletes only the captured IDs in reverse metadata order. It does not use broad prefixes or course-wide cleanup, and ordinary tests do not call the database-wide Demo reset endpoint. Future Core/bulk SQL inserts must explicitly register their IDs. If lock loss is detected or cannot be confirmed, cleanup stops with a sanitized failure instead of opening another database connection.

Static source inspection found no Redis or MinIO client usage in the current tests or application startup path. Current test execution therefore needs PostgreSQL only. The Compose definitions retain optional Redis and MinIO services, but the supported wrapper does not start them. Reassess this if tests or startup behavior begin using either service.

For a fresh isolated database, the approved order is `new`, `start`, separately approved `migrate`, then separately approved `test`, using the same UUID. No runtime verification, migration, or test has been performed by this documentation.
