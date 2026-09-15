"""Registration expiry forecast: buckets, risk teams, blockers."""

from seasonline.eligibility_forecast import (
    ExpiryFact,
    age_band_of,
    registration_expiry_forecast,
)
from seasonline.repository import Repository
from tests.factories import refusal_batch

FACTS = (
    ExpiryFact("Ana", "Alpha", "2026-08-15"),
    ExpiryFact("Ben", "Alpha", "2026-09-20"),
    ExpiryFact("Cid", "Beta", "2026-11-15"),
    ExpiryFact("Dee", "Beta", "2027-02-15"),
    ExpiryFact("Eli", "Gamma", "2027-09-01"),
    ExpiryFact("Fay", "Gamma", None),
)


def test_expiry_forecast_buckets_and_risk() -> None:
    expiry_forecast = registration_expiry_forecast(FACTS, as_of="2026-09-01")
    assert dict(expiry_forecast.forecast_buckets) == {
        "already_expired": 1, "within_30_days": 1, "within_90_days": 1,
        "within_180_days": 1, "later": 1, "no_expiry_recorded": 1}
    assert expiry_forecast.forecast_total == 6
    assert expiry_forecast.forecast_expiring_90 == 3
    assert expiry_forecast.forecast_share_90_bp == 5000
    assert expiry_forecast.forecast_earliest == "2026-08-15"
    assert expiry_forecast.forecast_teams_at_risk == (("Alpha", 2), ("Beta", 1))
    assert expiry_forecast.forecast_blockers == (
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
    with refusal_batch("expiry_forecast_refusals") as case:
        case('expiry_player',
             lambda: registration_expiry_forecast(
                 (ExpiryFact(' ', 'Alpha', None),),
                 as_of='2026-09-01',
             ))
        case("expiry_team", lambda: registration_expiry_forecast(
            (ExpiryFact("Ana", "", None),), as_of="2026-09-01"))
        case('forecast_age', lambda: age_band_of(-1))


def test_season_registration_expiry_board(repo: Repository) -> None:
    from seasonline.eligibility_forecast import season_registration_expiry
    from tests.factories import league_setup, make_player, register_for

    season_setup = league_setup(repo)
    season_player = make_player(repo, "Expiry Ana")
    season_registration = register_for(repo, season_player, season_setup["teams"][0])
    repo.update("registration", int(season_registration["id"]),
                {"eligible_until": "2026-09-20"}, actor="secretary",
                at="2026-08-01T09:00:00Z")
    season_board = season_registration_expiry(
        repo, season_id=int(season_setup["season"]["id"]), as_of="2026-09-01")
    assert season_board["total"] == 1
    assert season_board["buckets"]["within_30_days"] == 1
    assert season_board["season"] == season_setup["season"]["name"]
    assert sum(season_board["buckets"].values()) == season_board["total"]


def test_age_band_transitions_project_next_season() -> None:
    from seasonline.eligibility_forecast import TransitionFact, age_band_transitions

    age_facts = (
        TransitionFact("Ana", "Alpha", "2010-09-02"),
        TransitionFact("Ben", "Alpha", "2008-09-02"),
        TransitionFact("Cid", "Beta", "2001-09-02"),
        TransitionFact("Dee", "Beta", "2005-12-01"),
    )
    age_verdict = age_band_transitions(age_facts, as_of="2026-09-01",
                                   next_on="2027-09-01", max_age=20)
    assert age_verdict.transition_moved == 4
    assert age_verdict.transition_ageing_out == ("Cid", "Dee")
    assert age_verdict.transition_entering_senior == 1
    assert age_verdict.transition_blockers == ("ageing_out:2",)
    assert ("under_16", "age_16_17", 1) in age_verdict.transition_matrix
    assert ("age_21_24", "age_25_plus", 1) in age_verdict.transition_matrix


def test_age_band_transition_refusals() -> None:
    from seasonline.eligibility_forecast import TransitionFact, age_band_transitions

    with refusal_batch("age_band_transition_refusals") as case:
        case('transition_order',
             lambda: age_band_transitions(
                 (),
                 as_of='2027-09-01',
                 next_on='2026-09-01',
             ))
        case("transition_max_age", lambda: age_band_transitions(
            (), as_of="2026-09-01", next_on="2027-09-01", max_age=3))
        case('transition_born',
             lambda: age_band_transitions(
                 (TransitionFact('Ana', 'Alpha', '2027-01-01'),),
                 as_of='2026-09-01',
                 next_on='2027-09-01',
             ))


def test_division_age_transition_board(repo: Repository) -> None:
    from seasonline.eligibility_forecast import division_age_transition
    from tests.factories import league_setup, make_player, register_for

    division_setup = league_setup(repo)
    division_player = make_player(repo, "Transition Ana", date_of_birth="2010-09-02")
    register_for(repo, division_player, division_setup["teams"][0])
    division_board = division_age_transition(
        repo, int(division_setup["division"]["id"]), as_of="2026-09-01", next_on="2027-09-01")
    assert division_board["players"] == 1 and division_board["moved"] == 1
    assert division_board["matrix"] == [{"from_band": "under_16",
                                "to_band": "age_16_17", "players": 1}]


def test_homegrown_quota_board_ranks_shortfalls() -> None:
    from seasonline.eligibility_homegrown import HomegrownFact, homegrown_quota_board

    homegrown_board = homegrown_quota_board((
        HomegrownFact("Alpha", 20, 9), HomegrownFact("Beta", 18, 5),
        HomegrownFact("Gamma", 12, 8), HomegrownFact("Delta", 0, 0)),
        quota_minimum=8)
    assert [homegrown_line.line_team for homegrown_line in homegrown_board.quota_lines] == [
        "Delta", "Beta", "Alpha", "Gamma"]
    assert homegrown_board.quota_compliant_teams == 2
    assert homegrown_board.quota_total_shortfall == 11
    assert homegrown_board.quota_blockers == ("homegrown_shortfall:11",)
    beta = next(homegrown_line for homegrown_line in homegrown_board.quota_lines
                if homegrown_line.line_team == "Beta")
    assert beta.line_share_bp == 2777 and beta.line_compliant is False
    with refusal_batch("homegrown_quota_board_ranks_shortfalls") as case:
        case('quota_minimum', lambda: homegrown_quota_board((), quota_minimum=41))
        case("quota_homegrown", lambda: homegrown_quota_board(
            (HomegrownFact("Alpha", 5, 6),)))
        case('quota_squad', lambda: homegrown_quota_board((HomegrownFact('Alpha', -1, 0),)))


def test_season_homegrown_board_counts_history_years(repo: Repository) -> None:
    from seasonline.eligibility_homegrown import season_homegrown_board
    from tests.factories import league_setup, make_player, register_for

    season_setup = league_setup(repo)
    season_player = make_player(repo, "Homegrown Ana")
    register_for(repo, season_player, season_setup["teams"][0])
    season_board = season_homegrown_board(
        repo, season_id=int(season_setup["season"]["id"]), as_of="2026-09-01",
        required_years=1, quota_minimum=1)
    assert season_board["teams"] == 2 and season_board["compliant_teams"] == 1
    alpha = next(season_line for season_line in season_board["lines"]
                 if season_line["team"] == "Alpha")
    assert alpha["squad"] == 1 and alpha["homegrown"] == 1
    assert alpha["compliant"] is True
    beta = next(season_line for season_line in season_board["lines"]
                if season_line["team"] == "Beta")
    assert beta["squad"] == 0 and beta["shortfall"] == 1


def test_squad_age_profile_exact_values() -> None:
    from seasonline.eligibility_homegrown import squad_age_profile

    squad_profile = squad_age_profile([18, 19, 24, 24, 31, 35], min_squad=6)
    assert squad_profile.profile_players == 6
    assert squad_profile.profile_mean_age_bp == 2516
    assert squad_profile.profile_median_age == 24
    assert squad_profile.profile_youth_share_bp == 3333
    assert squad_profile.profile_veteran_share_bp == 3333
    assert squad_profile.profile_age_span == 17
    assert squad_profile.profile_blockers == ()
    thin = squad_age_profile([20, 22])
    assert thin.profile_blockers == ("squad_below_minimum:2/11",)
    assert squad_age_profile([]).profile_median_age is None
    with refusal_batch("squad_age_profile_exact_values") as case:
        case('profile_age', lambda: squad_age_profile([3]))
        case('profile_age_order',
             lambda: squad_age_profile([20], youth_max_age=30, veteran_min_age=30))


def test_division_census_followthrough_board(repo: Repository) -> None:
    from seasonline.eligibility_forecast import division_census_followthrough
    from tests.factories import league_setup, make_player, register_for

    follow_setup = league_setup(repo)
    follow_player = make_player(repo, "Follow Ana", date_of_birth="2010-09-02")
    register_for(repo, follow_player, follow_setup["teams"][0])
    follow_board = division_census_followthrough(
        repo, int(follow_setup["division"]["id"]), as_of="2026-09-01", next_on="2027-09-01")
    assert follow_board["players"] == 1
    assert follow_board["transition"]["moved"] == 1
    assert follow_board["profile"]["median_age"] == 15
    assert any(blocker.startswith("expiry:")
               for blocker in follow_board["blockers"])


def test_squad_age_profile_summary_row() -> None:
    from seasonline.eligibility_summaries import squad_age_profile_summary

    profile_row = squad_age_profile_summary(
        (18, 20, 24, 26, 31), min_squad=5)
    assert profile_row["players"] == 5
    assert profile_row["median_age"] == 24
    assert profile_row["age_span"] == 13
    assert profile_row["blockers"] == []


def test_expiry_and_homegrown_summaries() -> None:
    from seasonline.eligibility_homegrown import HomegrownFact
    from seasonline.eligibility_summaries import (
        expiry_forecast_summary,
        homegrown_board_summary,
    )

    expiry_row = expiry_forecast_summary(FACTS, as_of="2026-09-01")
    assert expiry_row["registrations"] == len(FACTS)
    assert expiry_row["earliest_expiry"] == "2026-08-15"
    quota_row = homegrown_board_summary(
        (HomegrownFact("Alpha", 20, 9), HomegrownFact("Beta", 18, 5)))
    assert quota_row["compliant_teams"] == 1
    assert quota_row["total_shortfall"] == 3
    assert quota_row["worst_team"] == "Beta"


def test_age_transition_summary_row() -> None:
    from seasonline.eligibility_forecast import TransitionFact
    from seasonline.eligibility_summaries import age_transition_summary

    transition_row = age_transition_summary(
        (TransitionFact("Ana", "Alpha", "2010-09-02"),
         TransitionFact("Ben", "Alpha", "2008-09-02")),
        as_of="2026-09-01", next_on="2027-09-01")
    assert transition_row["players"] == 2
    assert transition_row["moved"] >= 1


def test_census_followthrough_summary_row(repo: Repository) -> None:
    from seasonline.eligibility_summaries import census_followthrough_summary
    from tests.factories import league_setup, make_player, register_for

    census_setup = league_setup(repo)
    census_player = make_player(repo, "Census Ana", date_of_birth="2010-09-02")
    register_for(repo, census_player, census_setup["teams"][0])
    census_row = census_followthrough_summary(
        repo, int(census_setup["division"]["id"]), as_of="2026-09-01", next_on="2027-09-01")
    assert census_row["players"] == 1
    assert census_row["median_age"] == 15


def test_season_expiry_and_homegrown_summaries(repo: Repository) -> None:
    from seasonline.eligibility_summaries import (
        season_expiry_summary,
        season_homegrown_summary,
    )
    from tests.factories import league_setup, make_player, register_for

    season_setup = league_setup(repo)
    season_player = make_player(repo, "Season Ana",
                                date_of_birth="2002-01-01")
    register_for(repo, season_player, season_setup["teams"][0])
    season_id = int(season_setup["season"]["id"])
    expiry_row = season_expiry_summary(
        repo, season_id=season_id, as_of="2026-09-01")
    assert expiry_row["total"] == 1
    homegrown_row = season_homegrown_summary(
        repo, season_id=season_id, as_of="2026-09-01", quota_minimum=1)
    assert homegrown_row["quota_minimum"] == 1
    assert isinstance(homegrown_row["total_shortfall"], int)


def test_division_and_season_eligibility_summaries(repo: Repository) -> None:
    from seasonline.eligibility_summaries import (
        division_eligibility_summary,
        season_eligibility_summary,
    )
    from tests.factories import league_setup, make_player, register_for

    eligibility_setup = league_setup(repo)
    eligibility_player = make_player(repo, "Eligibility Ana", date_of_birth="2010-09-02")
    register_for(repo, eligibility_player, eligibility_setup["teams"][0])
    division_row = division_eligibility_summary(
        repo, int(eligibility_setup["division"]["id"]),
        as_of="2026-09-01", next_on="2027-09-01")
    assert division_row["players"] == 1
    season_row = season_eligibility_summary(
        repo, season_id=int(eligibility_setup["season"]["id"]),
        as_of="2026-09-01", quota_minimum=1)
    assert season_row["registrations"] == 1
    assert isinstance(season_row["blockers"], list)
