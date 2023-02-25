"""Shared fixtures: an isolated database per test, seeded helpers."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

# Tests never touch a shared /tmp; basetemp is pointed at the work directory
# by the runner, and this keeps any stray temp use inside the repo sandbox.
os.environ.setdefault("SEASONLINE_LOG_LEVEL", "warning")

from seasonline.store import Store  # noqa: E402


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "seasonline.db"


@pytest.fixture()
def store(db_path: Path) -> Iterator[Store]:
    instance = Store.open(db_path)
    try:
        yield instance
    finally:
        instance.close()


@pytest.fixture()
def repo(store: Store):  # type: ignore[no-untyped-def]
    from seasonline.repository import Repository

    return Repository(store)
