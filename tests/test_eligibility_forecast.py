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


def test_division_age_transition_board(repo: Repository) -> None:
    from seasonline.eligibility_forecast import division_age_transition
    from tests.factories import league_setup, make_player, register_for

    setup = league_setup(repo)
    player = make_player(repo, "Transition Ana", date_of_birth="2010-09-02")
    register_for(repo, player, setup["teams"][0])
    board = division_age_transition(
        repo, int(setup["division"]["id"]), as_of="2026-09-01",
        next_on="2027-09-01")
    assert board["players"] == 1 and board["moved"] == 1
    assert board["matrix"] == [{"from_band": "under_16",
                                "to_band": "age_16_17", "players": 1}]


def test_homegrown_quota_board_ranks_shortfalls() -> None:
    from seasonline.eligibility_forecast import HomegrownFact, homegrown_quota_board

    board = homegrown_quota_board((
        HomegrownFact("Alpha", 20, 9), HomegrownFact("Beta", 18, 5),
        HomegrownFact("Gamma", 12, 8), HomegrownFact("Delta", 0, 0)),
        quota_minimum=8)
    assert [line.line_team for line in board.quota_lines] == [
        "Delta", "Beta", "Alpha", "Gamma"]
    assert board.quota_compliant_teams == 2
    assert board.quota_total_shortfall == 11
    assert board.quota_blockers == ("homegrown_shortfall:11",)
    beta = next(line for line in board.quota_lines if line.line_team == "Beta")
    assert beta.line_share_bp == 2777 and beta.line_compliant is False
    assert_refusals((
        ("quota_minimum", lambda: homegrown_quota_board((), quota_minimum=41)),
        ("quota_homegrown", lambda: homegrown_quota_board(
            (HomegrownFact("Alpha", 5, 6),))),
        ("quota_squad", lambda: homegrown_quota_board(
            (HomegrownFact("Alpha", -1, 0),))),
    ), InputError)


def test_season_homegrown_board_counts_history_years(repo: Repository) -> None:
    from seasonline.eligibility_forecast import season_homegrown_board
    from tests.factories import league_setup, make_player, register_for

    setup = league_setup(repo)
    player = make_player(repo, "Homegrown Ana")
    register_for(repo, player, setup["teams"][0])
    board = season_homegrown_board(
        repo, season_id=int(setup["season"]["id"]), as_of="2026-09-01",
        required_years=1, quota_minimum=1)
    assert board["teams"] == 2 and board["compliant_teams"] == 1
    alpha = next(line for line in board["lines"] if line["team"] == "Alpha")
    assert alpha["squad"] == 1 and alpha["homegrown"] == 1
    assert alpha["compliant"] is True
    beta = next(line for line in board["lines"] if line["team"] == "Beta")
    assert beta["squad"] == 0 and beta["shortfall"] == 1


def test_squad_age_profile_exact_values() -> None:
    from seasonline.eligibility_forecast import squad_age_profile

    profile = squad_age_profile([18, 19, 24, 24, 31, 35], min_squad=6)
    assert profile.profile_players == 6
    assert profile.profile_mean_age_bp == 2516
    assert profile.profile_median_age == 24
    assert profile.profile_youth_share_bp == 3333
    assert profile.profile_veteran_share_bp == 3333
    assert profile.profile_age_span == 17
    assert profile.profile_blockers == ()
    thin = squad_age_profile([20, 22])
    assert thin.profile_blockers == ("squad_below_minimum:2/11",)
    assert squad_age_profile([]).profile_median_age is None
    assert_refusals((
        ("profile_age", lambda: squad_age_profile([3])),
        ("profile_age_order", lambda: squad_age_profile(
            [20], youth_max_age=30, veteran_min_age=30)),
    ), InputError)
