"""Live eligibility views: exact boundary dates and verdicts."""

from __future__ import annotations

import pytest

from seasonline import eligibility_views
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, make_player, refused

# Season starts 2026-09-05 in factories; division band set per test.
BOUNDARY_CASES = [
    # (date_of_birth, age, category, eligible, turns_min, last_in_band)
    ("2012-09-05", 14, "in_band", True, "2026-09-05", "2028-09-04"),
    ("2012-09-06", 13, "too_young", False, "2026-09-06", "2028-09-05"),
    ("2010-09-06", 15, "in_band", True, "2024-09-06", "2026-09-05"),
    ("2010-09-05", 16, "too_old", False, "2024-09-05", "2026-09-04"),
    ("2012-02-29", 14, "in_band", True, "2026-03-01", "2028-02-28"),
]


@pytest.mark.parametrize(
    ("born", "age", "category", "eligible", "turns_min", "last_day"),
    BOUNDARY_CASES)
def test_age_band_exact_birthday_edges(repo: Repository, setup: dict,
                                       alpha: dict, born: str, age: int,
                                       category: str, eligible: bool,
                                       turns_min: str, last_day: str) -> None:
    repo.update("division", int(setup["division"]["id"]),
                {"min_age": 14, "max_age": 15}, actor=ACTOR, at=AT)
    player = make_player(repo, f"Edge {born}", date_of_birth=born)
    view = eligibility_views.player_age_band(
        repo, int(player["id"]), team_id=int(alpha["id"]))
    assert (view["age_at_season_start"], view["category"],
            view["eligible"]) == (age, category, eligible)
    assert view["turns_min_age_on"] == turns_min
    assert view["last_in_band_day"] == last_day
    assert view["season_starts_on"] == "2026-09-05"


def test_age_band_playing_up_and_unbanded(repo: Repository, setup: dict,
                                          alpha: dict) -> None:
    young = make_player(repo, "Nearly Fourteen", date_of_birth="2012-09-06")
    unbanded = eligibility_views.player_age_band(
        repo, int(young["id"]), team_id=int(alpha["id"]))
    assert (unbanded["category"], unbanded["eligible"],
            unbanded["turns_min_age_on"]) == ("unbanded", True, None)
    repo.update("division", int(setup["division"]["id"]),
                {"min_age": 14, "max_age": 15}, actor=ACTOR, at=AT)
    playing_up = eligibility_views.player_age_band(
        repo, int(young["id"]), team_id=int(alpha["id"]), playing_up_years=1)
    assert (playing_up["category"], playing_up["eligible"],
            playing_up["shortfall_years"]) == ("playing_up", True, 1)
    with refused("invalid_playing_up", InputError):
        eligibility_views.player_age_band(
            repo, int(young["id"]), team_id=int(alpha["id"]),
            playing_up_years=4)


@pytest.mark.parametrize(("on", "phase", "fee", "until_open", "late"), [
    ("2026-06-30", "before", 10000, 1, 0),
    ("2026-07-01", "open", 10000, 0, 0),
    ("2026-09-30", "open", 10000, 0, 0),
    ("2026-10-03", "grace", 12500, 0, 3),
    ("2026-10-07", "grace", 15000, 0, 7),
    ("2026-10-08", "grace", 20000, 0, 8),
    ("2026-10-15", "closed", None, 0, 15),
])
def test_registration_window_phases_and_fees(repo: Repository, setup: dict,
                                             on: str, phase: str,
                                             fee: int | None, until_open: int,
                                             late: int) -> None:
    view = eligibility_views.season_registration_window(
        repo, int(setup["season"]["id"]), on=on, grace_days=14,
        base_fee_cents=10000)
    assert (view["phase"], view["fee_cents"], view["days_until_open"],
            view["days_late"]) == (phase, fee, until_open, late)
    assert (view["opens_on"], view["closes_on"]) == ("2026-07-01", "2026-09-30")


def test_registration_window_counts_live_rows(repo: Repository, setup: dict,
                                              alpha: dict, player: dict) -> None:
    from tests.factories import register_pending

    register_pending(repo, player, alpha)
    view = eligibility_views.season_registration_window(
        repo, int(setup["season"]["id"]), on="2026-08-15")
    assert (view["phase"], view["deadline_status"],
            view["registrations_pending"],
            view["registrations_approved"]) == ("open", "open", 1, 0)
    closing = eligibility_views.season_registration_window(
        repo, int(setup["season"]["id"]), on="2026-09-25")
    assert closing["deadline_status"] == "closing_soon"
    assert closing["days_until_close"] == 5
