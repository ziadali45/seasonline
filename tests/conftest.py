"""Shared fixtures: an isolated database per test, seeded helpers."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

# Tests never touch a shared /tmp; basetemp is pointed at the work directory
# by the runner, and this keeps any stray temp use inside the repo sandbox.
os.environ.setdefault("SEASONLINE_LOG_LEVEL", "warning")

from seasonline import seed
from seasonline.repository import Repository
from seasonline.store import Store
from tests.factories import (
    ACTOR,
    AT,
    cli_run,
    league_setup,
    make_fixture,
    make_league,
    make_official,
    make_player,
    played_division,
    register_for,
)


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "seasonline.db"


@pytest.fixture()
def store(db_path: Path) -> Iterator[Store]:
    with Store.open(db_path) as instance:
        yield instance


@pytest.fixture()
def repo(store: Store) -> Repository:
    return Repository(store)


@pytest.fixture()
def setup(repo: Repository) -> dict:
    """Default Alpha/Beta league setup; tests needing other teams build
    their own via factories.league_setup with explicit names."""
    return league_setup(repo)


@pytest.fixture()
def season_id(setup: dict) -> int:
    """Seeded season id, instead of unpacking it per test."""
    return int(setup["season"]["id"])


@pytest.fixture()
def setup3(repo: Repository) -> dict:
    """Three-team league (Alpha/Beta/Gamma) for odd-count calendars."""
    return league_setup(repo, ("Alpha", "Beta", "Gamma"))


@pytest.fixture()
def setup4(repo: Repository) -> dict:
    """Four-team league (Alpha..Delta) for full round-robin calendars."""
    return league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))


@pytest.fixture()
def alpha(setup: dict) -> dict:
    """First setup team (Alpha), shared instead of re-unpacked per test."""
    return setup["teams"][0]


@pytest.fixture()
def beta(setup: dict) -> dict:
    """Second setup team (Beta) from the same league_setup."""
    return setup["teams"][1]


@pytest.fixture()
def player(repo: Repository) -> dict:
    """One unregistered player (Alex Star) for eligibility-style tests."""
    return make_player(repo, "Alex Star")


@pytest.fixture()
def fixture(repo: Repository, setup: dict) -> dict:
    """Alpha v Beta at the setup venue, 2026-09-05 15:00 (factories shape)."""
    return make_fixture(repo, setup)


@pytest.fixture()
def demo(repo: Repository) -> dict:
    """The deterministic demo seed, applied once per test."""
    return seed.seed_demo(repo, actor=ACTOR, at=AT)


@pytest.fixture()
def alpha_registration(repo: Repository, player: dict, alpha: dict) -> dict:
    """The default player approved for Alpha; ``player`` is the same row."""
    return register_for(repo, player, alpha)


@pytest.fixture()
def league(repo: Repository) -> dict:
    """One fresh league row for repository-level tests."""
    return make_league(repo)


@pytest.fixture()
def official(repo: Repository) -> dict:
    """The default active level-6 official (Ref One)."""
    return make_official(repo)


@pytest.fixture()
def played(repo: Repository) -> dict:
    """Four-team division with a completed round-robin (Alpha top)."""
    return played_division(repo)


@pytest.fixture()
def demo_db(tmp_path: Path) -> str:
    """A demo-seeded database file, for CLI-surface suites."""
    path = str(tmp_path / "demo.db")
    for verb in ("init", "seed-demo"):
        assert cli_run(path, verb) == 0
    return path
