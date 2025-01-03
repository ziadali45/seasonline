"""Registration expiry forecast: buckets, risk teams, blockers."""

from seasonline.eligibility_forecast import (
    ExpiryFact,
    age_band_of,
    registration_expiry_forecast,
)
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import assert_refusals

FACTS = (
    ExpiryFact("Ana", "Alpha", "2026-08-15"),
    ExpiryFact("Ben", "Alpha", "2026-09-20"),
    ExpiryFact("Cid", "Beta", "2026-11-15"),
    ExpiryFact("Dee", "Beta", "2027-02-15"),
    ExpiryFact("Eli", "Gamma", "2027-09-01"),
    ExpiryFact("Fay", "Gamma", None),
)


def test_expiry_forecast_buckets_and_risk() -> None:
    forecast = registration_expiry_forecast(FACTS, as_of="2026-09-01")
    assert dict(forecast.forecast_buckets) == {
        "already_expired": 1, "within_30_days": 1, "within_90_days": 1,
        "within_180_days": 1, "later": 1, "no_expiry_recorded": 1}
    assert forecast.forecast_total == 6
    assert forecast.forecast_expiring_90 == 3
    assert forecast.forecast_share_90_bp == 5000
    assert forecast.forecast_earliest == "2026-08-15"
    assert forecast.forecast_teams_at_risk == (("Alpha", 2), ("Beta", 1))
    assert forecast.forecast_blockers == (
        "approved_but_expired:1", "expiry_not_recorded:1")


def test_expiry_forecast_empty_and_clean() -> None:
    empty = registration_expiry_forecast((), as_of="2026-09-01")
    assert empty.forecast_total == 0 and empty.forecast_share_90_bp == 0
    assert empty.forecast_earliest is None and empty.forecast_blockers == ()
    clean = registration_expiry_forecast(
        (ExpiryFact("Ana", "Alpha", "2027-09-01"),), as_of="2026-09-01")
    assert clean.forecast_blockers == () and clean.forecast_expiring_90 == 0


def test_age_band_of_matches_census_bands() -> None:
    assert [age_band_of(age) for age in (15, 16, 18, 21, 25)] == [
        "under_16", "age_16_17", "age_18_20", "age_21_24", "age_25_plus"]


def test_expiry_forecast_refusals() -> None:
    assert_refusals((
        ("expiry_player", lambda: registration_expiry_forecast(
            (ExpiryFact(" ", "Alpha", None),), as_of="2026-09-01")),
        ("expiry_team", lambda: registration_expiry_forecast(
            (ExpiryFact("Ana", "", None),), as_of="2026-09-01")),
        ("forecast_age", lambda: age_band_of(-1)),
    ), InputError)


def test_season_registration_expiry_board(repo: Repository) -> None:
    from seasonline.eligibility_forecast import season_registration_expiry
    from tests.factories import league_setup, make_player, register_for

    setup = league_setup(repo)
    player = make_player(repo, "Expiry Ana")
    registration = register_for(repo, player, setup["teams"][0])
    repo.update("registration", int(registration["id"]),
                {"eligible_until": "2026-09-20"}, actor="secretary",
                at="2026-08-01T09:00:00Z")
    board = season_registration_expiry(
        repo, season_id=int(setup["season"]["id"]), as_of="2026-09-01")
    assert board["total"] == 1
    assert board["buckets"]["within_30_days"] == 1
    assert board["season"] == setup["season"]["name"]
    assert sum(board["buckets"].values()) == board["total"]


def test_age_band_transitions_project_next_season() -> None:
    from seasonline.eligibility_forecast import TransitionFact, age_band_transitions

    facts = (
        TransitionFact("Ana", "Alpha", "2010-09-02"),
        TransitionFact("Ben", "Alpha", "2008-09-02"),
        TransitionFact("Cid", "Beta", "2001-09-02"),
        TransitionFact("Dee", "Beta", "2005-12-01"),
    )
    verdict = age_band_transitions(facts, as_of="2026-09-01",
                                   next_on="2027-09-01", max_age=20)
    assert verdict.transition_moved == 4
    assert verdict.transition_ageing_out == ("Cid", "Dee")
    assert verdict.transition_entering_senior == 1
    assert verdict.transition_blockers == ("ageing_out:2",)
    assert ("under_16", "age_16_17", 1) in verdict.transition_matrix
    assert ("age_21_24", "age_25_plus", 1) in verdict.transition_matrix


def test_age_band_transition_refusals() -> None:
    from seasonline.eligibility_forecast import TransitionFact, age_band_transitions

    assert_refusals((
        ("transition_order", lambda: age_band_transitions(
            (), as_of="2027-09-01", next_on="2026-09-01")),
        ("transition_max_age", lambda: age_band_transitions(
            (), as_of="2026-09-01", next_on="2027-09-01", max_age=3)),
        ("transition_born", lambda: age_band_transitions(
            (TransitionFact("Ana", "Alpha", "2027-01-01"),),
            as_of="2026-09-01", next_on="2027-09-01")),
    ), InputError)
