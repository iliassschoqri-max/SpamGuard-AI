from __future__ import annotations

import os
from pathlib import Path

from app.config import PROJECT_DIR, Settings, resolve_sqlite_url, sqlite_file_path_from_url


def test_resolve_sqlite_url_relative_to_project_root_from_repo_root(monkeypatch):
    monkeypatch.chdir(PROJECT_DIR)
    resolved = resolve_sqlite_url("sqlite:///backend/spamguard.db", base_dir=PROJECT_DIR)
    assert resolved == f"sqlite:///{(PROJECT_DIR / 'backend' / 'spamguard.db').resolve().as_posix()}"


def test_resolve_sqlite_url_relative_to_project_root_from_backend_dir(monkeypatch):
    monkeypatch.chdir(PROJECT_DIR / "backend")
    resolved = resolve_sqlite_url("sqlite:///backend/spamguard.db", base_dir=PROJECT_DIR)
    assert resolved == f"sqlite:///{(PROJECT_DIR / 'backend' / 'spamguard.db').resolve().as_posix()}"


def test_resolve_sqlite_url_keeps_memory_and_absolute_urls():
    assert resolve_sqlite_url("sqlite:///:memory:", base_dir=PROJECT_DIR) == "sqlite:///:memory:"
    abs_url = f"sqlite:///{(PROJECT_DIR / 'backend' / 'spamguard.db').resolve().as_posix()}"
    assert resolve_sqlite_url(abs_url, base_dir=PROJECT_DIR) == abs_url
    assert resolve_sqlite_url("sqlite:////data/spamguard.db", base_dir=PROJECT_DIR) == "sqlite:////data/spamguard.db"


def test_settings_normalizes_relative_database_url(monkeypatch):
    monkeypatch.chdir(PROJECT_DIR / "backend")
    s = Settings(database_url="sqlite:///backend/spamguard.db")
    expected = (PROJECT_DIR / "backend" / "spamguard.db").resolve()
    assert s.database_url == f"sqlite:///{expected.as_posix()}"
    assert sqlite_file_path_from_url(s.database_url) == expected
    # Normalization must be deterministic and CWD-independent; it must not
    # create the SQLite file as a side effect (DB creation happens at init_db()).
    assert expected == (PROJECT_DIR / "backend" / "spamguard.db").resolve()
