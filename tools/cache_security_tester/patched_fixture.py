from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import patch
from uuid import uuid4

from .core import CaseResult, RejectionObservation, evaluate_rejection

if TYPE_CHECKING:
    from sqlite3 import Connection


SOURCE = "patched_flask_test_client"
_BASE_REVISION = "3379d4a7b36680764a34e7dc817cc3c94c244764"
_SOURCE_PATH = "2025/web/cache-it-to-win-it/app.py"
_SOURCE_SHA256 = "6f6f35e29bbbe3cae76761d55e4bd2cc5eecbe7421f037036de2316acffc5084"
_PATCH = Path(__file__).resolve().parents[2] / "patched" / "account-input-validation.patch"


class _FixtureUnavailable(Exception):
    """The fixture could not collect the observations needed by the check."""


def _prepare_patched_source(directory: Path, revision: str) -> tuple[Path, str]:
    if revision != _BASE_REVISION:
        raise _FixtureUnavailable("unsupported_patch_base")
    upstream = Path(os.environ.get("CTF_UPSTREAM_REPO", "~/ctf-upstream/lactf-archive")).expanduser()
    if not upstream.is_dir():
        raise _FixtureUnavailable("missing_upstream")
    if not _PATCH.is_file():
        raise _FixtureUnavailable("missing_patch")

    app_path = directory / "app.py"
    git_environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    git_environment.update({"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""})
    try:
        source = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(upstream), "cat-file", "blob", f"{revision}:{_SOURCE_PATH}"],
            check=True, capture_output=True, timeout=10, env=git_environment,
        ).stdout
        if hashlib.sha256(source).hexdigest() != _SOURCE_SHA256:
            raise _FixtureUnavailable("source_digest_mismatch")
        app_path.write_bytes(source)
        patch_bytes = _PATCH.read_bytes()
        subprocess.run(
            ["git", "apply", "--include=app.py", "-"], cwd=directory,
            input=patch_bytes, check=True, capture_output=True, timeout=10, env=git_environment,
        )
        if app_path.read_bytes() == source:
            raise _FixtureUnavailable("patch_not_applied")
    except (OSError, subprocess.SubprocessError):
        raise _FixtureUnavailable("patch_setup_error") from None
    return app_path, hashlib.sha256(patch_bytes).hexdigest()


def _load_patched_app(path: Path) -> ModuleType:
    try:
        import flask_caching
    except ImportError:
        raise _FixtureUnavailable("missing_test_dependencies") from None

    cache_factory = flask_caching.Cache

    def memory_cache(app):
        app.config["CACHE_TYPE"] = "SimpleCache"
        return cache_factory(app)

    def reject_connection(*args, **kwargs):
        raise _FixtureUnavailable("unexpected_database_connection")

    mariadb = ModuleType("mariadb")
    mariadb.connect = reject_connection
    mariadb.Error = type("Error", (Exception,), {})
    spec = importlib.util.spec_from_file_location("_cache_tester_patched_app", path)
    module = importlib.util.module_from_spec(spec)
    previous = {name: sys.modules.get(name) for name in ("mariadb", spec.name)}
    sys.modules.update({"mariadb": mariadb, spec.name: module})
    try:
        with patch.object(flask_caching, "Cache", new=memory_cache):
            spec.loader.exec_module(module)
    except ImportError:
        raise _FixtureUnavailable("missing_test_dependencies") from None
    except SyntaxError:
        raise _FixtureUnavailable("invalid_patched_source") from None
    finally:
        for name, original in previous.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    module.app.config["TESTING"] = True
    return module


def _wins(database: Connection, account: str) -> int | None:
    row = database.execute("SELECT value FROM users WHERE id = ?", (account,)).fetchone()
    return row["value"] if row is not None else None


@contextmanager
def open_input_fixture(app_path: Path):
    try:
        import sqlite3
    except ImportError:
        raise _FixtureUnavailable("missing_test_dependencies") from None

    module = _load_patched_app(app_path)
    if hasattr(module, "record_play"):
        def reject_cache_access(*args, **kwargs):
            raise _FixtureUnavailable("unexpected_cache_connection")

        module.cache = SimpleNamespace(get=reject_cache_access, setex=reject_cache_access)
    try:
        with closing(sqlite3.connect(":memory:")) as database:
            database.row_factory = sqlite3.Row  # SQLite results retain the application's column names.
            database.execute("CREATE TABLE users (id TEXT PRIMARY KEY, value INTEGER NOT NULL)")
            account = str(uuid4())
            database.execute("INSERT INTO users VALUES (?, 0)", (account,))
            database.commit()

            def run_query(statement, params=None):
                cursor = database.execute(statement.replace("%s", "?"), params or ())
                rows = [dict(row) for row in cursor.fetchall()]
                database.commit()
                return {
                    "success": True,
                    "affected_rows": len(rows) if cursor.description else cursor.rowcount,
                    "result": rows,
                }

            module.run_query = run_query
            yield module, database, account
    except sqlite3.Error:
        raise _FixtureUnavailable("fixture_database_error") from None


def _observe_rejection(app_path: Path, query: dict[str, str]) -> RejectionObservation:
    with open_input_fixture(app_path) as (module, database, account):
        import sqlite3

        def read_counter():
            try:
                return _wins(database, account)
            except sqlite3.Error:
                return None

        before = read_counter()
        response = module.app.test_client().get("/check", query_string=query)
        after = read_counter()
        error_reported = response.get_json(silent=True) == {"error": "A single valid account ID is required"}
        return RejectionObservation(response.status_code, error_reported, before, after)


def check_input_rejection(revision: str) -> tuple[CaseResult, str | None]:
    return _check_input_rejection(revision, _prepare_patched_source)


def check_backend_rejection(revision: str) -> tuple[CaseResult, str | None]:
    from patched.prepare_backend import BASE_REVISION, PATCH, prepare

    def prepare_backend(directory, target_revision):
        if target_revision != BASE_REVISION:
            raise _FixtureUnavailable("unsupported_patch_base")
        try:
            return prepare(directory) / "app.py", hashlib.sha256(PATCH.read_bytes()).hexdigest()
        except (OSError, subprocess.SubprocessError, ValueError):
            raise _FixtureUnavailable("patch_setup_error") from None

    return _check_input_rejection(revision, prepare_backend)


def _check_input_rejection(revision, prepare) -> tuple[CaseResult, str | None]:
    observations = {}
    patch_digest = None
    unavailable = None
    try:
        with TemporaryDirectory(prefix="cache-tester-patched-") as work_dir:
            app_path, patch_digest = prepare(Path(work_dir), revision)
            for case, query in (("missing", {}), ("malformed", {"uuid": "invalid-account"})):
                try:
                    observations[case] = _observe_rejection(app_path, query)
                except _FixtureUnavailable as error:
                    unavailable = str(error)
                    observations[case] = RejectionObservation(None, None, None, None)
    except _FixtureUnavailable as error:
        unavailable = str(error)

    result = evaluate_rejection(observations)
    if unavailable and result.status == "NOT_EVALUATED":
        result = replace(result, reason=unavailable)
    return result, patch_digest
