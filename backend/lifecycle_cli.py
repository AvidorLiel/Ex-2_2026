"""Host preflight for one-use, checkout-bound isolated-test lifecycles."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import errno
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import stat
import sys
import uuid


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SUFFIX_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
REGISTRY_COMPONENTS = ("ArielTeachingPlatform", "test-lifecycle", "identity-registry")
STAGES = ("start", "migrate", "test")


class LifecycleError(RuntimeError):
    pass


def _registry_dir(*, create: bool = False) -> tuple[Path, bool]:
    """Resolve a per-user local state location that is not in the checkout/sync tree."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        if not base:
            raise LifecycleError("LOCALAPPDATA is unavailable; lifecycle registry cannot be secured")
    else:
        base = os.environ.get("XDG_STATE_HOME")
        if not base:
            home = os.environ.get("HOME")
            if not home:
                raise LifecycleError("No local per-user state directory is available")
            base = str(Path(home) / ".local" / "state")

    base_path = Path(base).expanduser().resolve()
    checkout = PROJECT_ROOT.resolve()
    try:
        base_path.relative_to(checkout)
    except ValueError:
        pass
    else:
        raise LifecycleError("Local registry base resolves inside the project checkout")

    # A redirected LOCALAPPDATA/XDG state directory under common sync roots is
    # not an authoritative local registry. Fail closed instead of guessing.
    normalized_parts = {part.casefold() for part in base_path.parts}
    sync_markers = ("onedrive", "dropbox", "google drive", "googledrive", "icloud")
    if any(marker in part for marker in sync_markers for part in normalized_parts):
        raise LifecycleError("Registry base appears to be synchronized; refusing lifecycle operations")
    if os.name == "nt":
        for variable in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
            sync_root = os.environ.get(variable)
            if not sync_root:
                continue
            try:
                base_path.relative_to(Path(sync_root).expanduser().resolve())
            except ValueError:
                continue
            raise LifecycleError("Local registry resolves inside a OneDrive root")

    application_root = base_path / REGISTRY_COMPONENTS[0]
    result = application_root.joinpath(*REGISTRY_COMPONENTS[1:])
    if any(path.is_symlink() for path in (application_root, application_root / REGISTRY_COMPONENTS[1], result)):
        raise LifecycleError("Lifecycle registry path contains a symbolic link")
    initialized_now = False
    if create:
        if result.exists():
            if not result.is_dir():
                raise LifecycleError("Lifecycle registry path is not a directory")
        elif application_root.exists():
            raise LifecycleError("Lifecycle registry is missing; refusing to recreate reservation history")
        else:
            try:
                result.mkdir(parents=True, exist_ok=False)
            except OSError:
                raise LifecycleError("Could not initialize the local lifecycle registry") from None
            initialized_now = True
            anchor = {
                "format": 2,
                "kind": "registry",
                "registry_id": uuid.uuid4().hex,
                "state": "initialized",
                "created_utc": _timestamp(),
            }
            _atomic_publish(result, result / "registry.json", _sealed_record(anchor))
    elif not result.is_dir():
        raise LifecycleError("Authoritative lifecycle registry is missing")
    if not (result / "registry.json").is_file():
        raise LifecycleError("Lifecycle registry anchor is missing; refusing to recreate history")
    try:
        result.resolve().relative_to(base_path)
    except ValueError:
        raise LifecycleError("Lifecycle registry resolves outside local per-user state") from None
    return result, initialized_now


def _checkout_identity() -> str:
    canonical_path = os.path.normcase(str(PROJECT_ROOT.resolve()))
    return hashlib.sha256(canonical_path.encode("utf-8")).hexdigest()


def _record_path(registry: Path, suffix: str, marker: str) -> Path:
    return registry / f"{suffix}.{marker}.json"


def _canonical_json(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _sealed_record(fields: dict) -> bytes:
    digest = hashlib.sha256(_canonical_json(fields)).hexdigest()
    record = dict(fields)
    record["integrity_sha256"] = digest
    return _canonical_json(record) + b"\n"


def _fsync_directory(directory: Path) -> None:
    """Flush the directory entry where the host OS supports directory fsync."""
    if os.name == "nt":
        # Python does not expose a portable directory-handle flush on Windows.
        return
    try:
        descriptor = os.open(directory, os.O_RDONLY)
    except OSError as exc:
        if exc.errno in (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP):
            return
        raise
    try:
        os.fsync(descriptor)
    except OSError as exc:
        if exc.errno not in (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP):
            raise
    finally:
        os.close(descriptor)


def _atomic_publish(registry: Path, path: Path, contents: bytes) -> None:
    """Write/flush a temp file and publish it atomically without replacement."""
    temporary = registry / f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    descriptor = -1
    try:
        descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        # Same-directory hard-link publication is atomic and fails if path exists.
        os.link(temporary, path)
        _fsync_directory(registry)
    except FileExistsError:
        raise LifecycleError("Lifecycle record already exists; refusing reuse or overwrite") from None
    except OSError:
        raise LifecycleError("Could not atomically persist lifecycle state; failing closed") from None
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            # A leftover dot-prefixed temp file is never treated as a marker.
            pass


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _publish_reservation(registry: Path, suffix: str) -> None:
    fields = {
        "format": 2,
        "kind": "reservation",
        "identity": suffix,
        "checkout_sha256": _checkout_identity(),
        "state": "reserved",
        "created_utc": _timestamp(),
    }
    _atomic_publish(registry, _record_path(registry, suffix, "reserved"), _sealed_record(fields))


def _read_valid_record(registry: Path, suffix: str, marker: str, expected: dict) -> dict | None:
    path = _record_path(registry, suffix, marker)
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file():
        raise LifecycleError(f"Invalid lifecycle record: {marker}")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise LifecycleError(f"Unreadable or malformed lifecycle record: {marker}") from None
    if not isinstance(record, dict) or set(record) != set(expected) | {"created_utc", "integrity_sha256"}:
        raise LifecycleError(f"Unexpected lifecycle record structure: {marker}")
    digest = record.pop("integrity_sha256")
    if not isinstance(digest, str) or not hmac.compare_digest(
        digest, hashlib.sha256(_canonical_json(record)).hexdigest()
    ):
        raise LifecycleError(f"Lifecycle record integrity check failed: {marker}")
    if any(record.get(key) != value for key, value in expected.items()):
        raise LifecycleError(f"Lifecycle record does not match this checkout/stage: {marker}")
    created = record.get("created_utc")
    try:
        datetime.fromisoformat(created)
    except (TypeError, ValueError):
        raise LifecycleError(f"Lifecycle record timestamp is invalid: {marker}") from None
    return record


def _stage_fields(suffix: str, stage: str, state: str, created_utc: str | None = None) -> dict:
    fields = {
        "format": 2,
        "kind": "stage",
        "identity": suffix,
        "checkout_sha256": _checkout_identity(),
        "stage": stage,
        "state": state,
    }
    if created_utc is not None:
        fields["created_utc"] = created_utc
    return fields


def _validate_registry(registry: Path, *, allow_empty: bool = False) -> None:
    """Validate all published history before issuing or operating an identity."""
    grouped: dict[str, dict[str, dict[str, dict]]] = {}
    registry_id = None
    try:
        entries = list(registry.iterdir())
    except OSError:
        raise LifecycleError("Lifecycle registry cannot be read") from None

    for path in entries:
        if path.name.startswith(".") and path.name.endswith(".tmp"):
            # Interrupted temp writes are never published markers. Their stage
            # remains blocked by its already-published attempt record.
            continue
        if path.is_symlink() or not path.is_file() or not path.name.endswith(".json"):
            raise LifecycleError("Unexpected entry in lifecycle registry")
        if path.name == "registry.json":
            try:
                anchor = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                raise LifecycleError("Lifecycle registry anchor is unreadable or malformed") from None
            if not isinstance(anchor, dict):
                raise LifecycleError("Lifecycle registry anchor is malformed")
            anchor_digest = anchor.pop("integrity_sha256", None)
            if not isinstance(anchor_digest, str) or not hmac.compare_digest(
                anchor_digest, hashlib.sha256(_canonical_json(anchor)).hexdigest()
            ):
                raise LifecycleError("Lifecycle registry anchor integrity check failed")
            if set(anchor) != {"format", "kind", "registry_id", "state", "created_utc"}:
                raise LifecycleError("Lifecycle registry anchor structure is inconsistent")
            registry_id = anchor["registry_id"]
            if (
                anchor["format"] != 2
                or anchor["kind"] != "registry"
                or anchor["state"] != "initialized"
                or not isinstance(registry_id, str)
                or not SUFFIX_PATTERN.fullmatch(registry_id)
                or uuid.UUID(hex=registry_id).version != 4
            ):
                raise LifecycleError("Lifecycle registry anchor metadata is invalid")
            try:
                anchor_time = datetime.fromisoformat(anchor["created_utc"])
            except (TypeError, ValueError):
                raise LifecycleError("Lifecycle registry anchor timestamp is invalid") from None
            if anchor_time.tzinfo is None or anchor_time.utcoffset() != timezone.utc.utcoffset(anchor_time):
                raise LifecycleError("Lifecycle registry anchor timestamp must be UTC")
            continue
        parts = path.name.split(".")
        if len(parts) < 3:
            raise LifecycleError("Malformed lifecycle registry filename")
        suffix = parts[0]
        if not SUFFIX_PATTERN.fullmatch(suffix) or uuid.UUID(hex=suffix).version != 4:
            raise LifecycleError("Invalid identity in lifecycle registry filename")
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise LifecycleError("Lifecycle registry contains an unreadable record") from None
        if not isinstance(record, dict):
            raise LifecycleError("Lifecycle registry contains a malformed record")
        digest = record.pop("integrity_sha256", None)
        if not isinstance(digest, str) or not hmac.compare_digest(
            digest, hashlib.sha256(_canonical_json(record)).hexdigest()
        ):
            raise LifecycleError("Lifecycle registry record integrity check failed")
        if record.get("format") != 2 or record.get("identity") != suffix:
            raise LifecycleError("Lifecycle registry record version or identity is inconsistent")
        checkout = record.get("checkout_sha256")
        if not isinstance(checkout, str) or not re.fullmatch(r"[0-9a-f]{64}", checkout):
            raise LifecycleError("Lifecycle registry checkout binding is invalid")
        try:
            stamp = datetime.fromisoformat(record.get("created_utc"))
        except (TypeError, ValueError):
            raise LifecycleError("Lifecycle registry timestamp is invalid") from None
        if stamp.tzinfo is None or stamp.utcoffset() != timezone.utc.utcoffset(stamp):
            raise LifecycleError("Lifecycle registry timestamp must be UTC")

        if record.get("kind") == "reservation":
            if set(record) != {"format", "kind", "identity", "checkout_sha256", "state", "created_utc"} or record.get("state") != "reserved":
                raise LifecycleError("Lifecycle reservation record is inconsistent")
            if parts != [suffix, "reserved", "json"]:
                raise LifecycleError("Lifecycle reservation filename is inconsistent")
            phase, stage, marker_state = "reserved", "", "reserved"
        elif record.get("kind") == "stage":
            stage = record.get("stage")
            marker_state = record.get("state")
            if stage not in STAGES or marker_state not in ("attempted", "complete"):
                raise LifecycleError("Lifecycle stage record is inconsistent")
            if set(record) != {"format", "kind", "identity", "checkout_sha256", "stage", "state", "created_utc"}:
                raise LifecycleError("Lifecycle stage record has unexpected metadata")
            if parts != [suffix, stage, marker_state, "json"]:
                raise LifecycleError("Lifecycle stage filename is inconsistent")
            phase = f"{stage}.{marker_state}"
        else:
            raise LifecycleError("Unknown lifecycle record kind")
        identity_records = grouped.setdefault(suffix, {"checkout": checkout, "phases": {}})
        if identity_records["checkout"] != checkout or phase in identity_records["phases"]:
            raise LifecycleError("Duplicate or conflicting lifecycle record")
        identity_records["phases"][phase] = record

    if registry_id is None:
        raise LifecycleError("Lifecycle registry anchor is missing")

    for suffix, identity_records in grouped.items():
        phases = identity_records["phases"]
        if "reserved" not in phases:
            raise LifecycleError(f"Lifecycle records have no reservation: {suffix}")
        prior_complete = True
        for stage in STAGES:
            attempted = f"{stage}.attempted" in phases
            complete = f"{stage}.complete" in phases
            if complete and not attempted:
                raise LifecycleError(f"Completed stage has no attempt record: {stage}")
            if attempted and not prior_complete:
                raise LifecycleError(f"Lifecycle stages are out of order: {stage}")
            prior_complete = complete
    if not grouped and not allow_empty:
        raise LifecycleError("Lifecycle registry history is unexpectedly empty")


def _load_lifecycle(registry: Path, suffix: str) -> dict[str, bool]:
    _validate_registry(registry)
    reserved_expected = {
        "format": 2,
        "kind": "reservation",
        "identity": suffix,
        "checkout_sha256": _checkout_identity(),
        "state": "reserved",
    }
    reserved_path = _record_path(registry, suffix, "reserved")
    if not reserved_path.exists():
        raise LifecycleError("Identity has no reservation in this checkout's local registry")
    # Timestamp is required and checked separately from the immutable digest.
    reservation = _read_valid_record(registry, suffix, "reserved", reserved_expected)
    if not reservation:
        raise LifecycleError("Lifecycle reservation is invalid")

    state: dict[str, bool] = {}
    prior_complete = True
    for stage in STAGES:
        attempted_expected = _stage_fields(suffix, stage, "attempted")
        complete_expected = _stage_fields(suffix, stage, "complete")
        attempted = _read_valid_record(registry, suffix, f"{stage}.attempted", attempted_expected)
        complete = _read_valid_record(registry, suffix, f"{stage}.complete", complete_expected)
        if complete and not attempted:
            raise LifecycleError(f"Completed stage lacks its attempt record: {stage}")
        if attempted and not prior_complete:
            raise LifecycleError(f"Out-of-order stage record: {stage}")
        state[stage] = bool(complete)
        prior_complete = bool(complete)

    known = {f"{suffix}.reserved.json"}
    known.update(f"{suffix}.{stage}.{phase}.json" for stage in STAGES for phase in ("attempted", "complete"))
    try:
        unexpected = [p.name for p in registry.iterdir() if p.name.startswith(f"{suffix}.") and p.name not in known]
    except OSError:
        raise LifecycleError("Could not inspect lifecycle registry; failing closed") from None
    if unexpected:
        raise LifecycleError("Unexpected records exist for this lifecycle identity")
    return state


def _reserve_new_identity() -> str:
    registry, initialized_now = _registry_dir(create=True)
    _validate_registry(registry, allow_empty=initialized_now)
    suffix = uuid.uuid4().hex
    _publish_reservation(registry, suffix)
    return suffix


def _begin_stage(registry: Path, suffix: str, stage: str) -> None:
    state = _load_lifecycle(registry, suffix)
    stage_index = STAGES.index(stage)
    if stage_index and not state[STAGES[stage_index - 1]]:
        raise LifecycleError(f"Lifecycle prerequisite is incomplete: {STAGES[stage_index - 1]}")
    attempted_marker = f"{stage}.attempted"
    attempted_path = _record_path(registry, suffix, attempted_marker)
    complete_path = _record_path(registry, suffix, f"{stage}.complete")
    if attempted_path.exists() or complete_path.exists():
        raise LifecycleError(f"Lifecycle stage {stage} was already attempted; use a new identity")
    fields = _stage_fields(suffix, stage, "attempted", _timestamp())
    _atomic_publish(registry, attempted_path, _sealed_record(fields))


def _complete_stage(registry: Path, suffix: str, stage: str) -> None:
    fields = _stage_fields(suffix, stage, "complete", _timestamp())
    _atomic_publish(registry, _record_path(registry, suffix, f"{stage}.complete"), _sealed_record(fields))


def _test_env_file() -> Path:
    directory = Path.home() / ".config" / "ariel-teaching-platform"
    env_file = directory / "test.env"

    if directory.is_symlink() or env_file.is_symlink():
        raise LifecycleError("Private test environment path contains a symbolic link")

    try:
        resolved = env_file.resolve(strict=True)
        directory_resolved = directory.resolve(strict=True)
        file_info = resolved.stat()
        directory_info = directory_resolved.stat()
    except OSError:
        raise LifecycleError("Private test environment file is missing or inaccessible") from None

    if not resolved.is_file() or resolved.parent != directory_resolved:
        raise LifecycleError("Private test environment path is invalid")

    try:
        resolved.relative_to(PROJECT_ROOT.resolve())
    except ValueError:
        pass
    else:
        raise LifecycleError("Test environment file must be outside the project checkout")

    if os.name != "nt":
        if file_info.st_uid != os.getuid() or stat.S_IMODE(file_info.st_mode) & 0o077:
            raise LifecycleError("Test environment file ownership or permissions are unsafe")
        if directory_info.st_uid != os.getuid() or stat.S_IMODE(directory_info.st_mode) & 0o077:
            raise LifecycleError("Test environment directory ownership or permissions are unsafe")

    return resolved


def _compose(suffix: str, stage: str, env_file: Path) -> int:
    command = [
        "docker", "compose",
        "--project-directory", str(PROJECT_ROOT),
        "--file", "docker-compose.test.yml",
        "--env-file", str(env_file),
        "--profile", "isolated-test",
    ]
    if stage == "start":
        command += ["up", "--detach", "--wait", "--wait-timeout", "90", "test-postgres"]
    elif stage == "migrate":
        command += ["run", "--no-deps", "--rm", "test-runner", "python", "test_bootstrap.py", "migrate"]
    else:
        command += ["run", "--no-deps", "--rm", "test-runner"]

    child_environment = os.environ.copy()
    child_environment.pop("COMPOSE_PROJECT_NAME", None)
    child_environment.pop("COMPOSE_PROFILES", None)
    child_environment["TEST_COMPOSE_PROJECT_SUFFIX"] = suffix
    try:
        return subprocess.run(command, cwd=PROJECT_ROOT, env=child_environment, check=False).returncode
    except OSError:
        raise LifecycleError("Could not invoke Compose; lifecycle stage remains consumed") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-use isolated test lifecycle preflight")
    parser.add_argument("stage", choices=("new", "start", "migrate", "test"))
    parser.add_argument("uuid_hex", nargs="?", help="reserved UUID v4 returned by the new stage")
    args = parser.parse_args(argv)

    if args.stage == "new":
        if args.uuid_hex is not None:
            parser.error("new generates and reserves its identity; do not supply one")
        try:
            print(_reserve_new_identity())
            return 0
        except LifecycleError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    suffix = args.uuid_hex
    if suffix is None or not SUFFIX_PATTERN.fullmatch(suffix) or uuid.UUID(hex=suffix).version != 4:
        print("Supply the reserved 32-character lowercase UUID v4 identity", file=sys.stderr)
        return 2
    try:
        env_file = _test_env_file()
        registry, _ = _registry_dir()
        _begin_stage(registry, suffix, args.stage)
        result = _compose(suffix, args.stage, env_file)
        if result != 0:
            print("Lifecycle stage failed; its UUID is consumed and must not be retried", file=sys.stderr)
            return result or 2
        _complete_stage(registry, suffix, args.stage)
    except LifecycleError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
