"""Eligibility reporting views: exact horizons, refusals, properties."""

import random
from datetime import date, timedelta

from seasonline.eligibility_reporting import ExpiryFacts, assess_expiry_horizon
from tests.factories import refusal_batch

AS_OF = date(2026, 10, 1)


def test_expiry_horizon_exact_states() -> None:
    horizon = assess_expiry_horizon(as_of=AS_OF, warn_days=30, expiries=(
        ExpiryFacts(2, "Beth", "clearance", date(2026, 10, 20)),
        ExpiryFacts(1, "Alex", "registration", date(2026, 9, 30)),
        ExpiryFacts(3, "Cara", "registration", date(2027, 5, 29)),
        ExpiryFacts(4, "Dan", "clearance", date(2026, 10, 1))))
    assert [(expiry_line.expiry_player_id, expiry_line.expiry_state, expiry_line.days_remaining)
            for expiry_line in horizon.expiry_lines] == [(1, "expired", -1), (4, "expiring", 0),
                (2, "expiring", 19), (3, "current", 240)]
    assert (horizon.expired_count, horizon.expiring_count) == (1, 2)
    assert horizon.current_count == 1
    assert horizon.next_expiry_on == date(2026, 10, 1)
    assert horizon.blockers == ("eligibility_expired:registration:1",)


def test_expiry_horizon_refusals_and_property() -> None:
    with refusal_batch("expiry_horizon_refusals_and_property_expiry_cases") as case:
        case('expiry_warn_days',
             lambda: assess_expiry_horizon(as_of=AS_OF, expiries=(), warn_days=-1))
        case('expiry_kind',
             lambda: assess_expiry_horizon(
                 as_of=AS_OF,
                 expiries=(ExpiryFacts(1, 'Alex', 'passport', AS_OF),),
             ))
    expiry_rng = random.Random(20270103)
    for _expiry_trial in range(150):
        expiry_rows = tuple(ExpiryFacts(index + 1, f"Player {index + 1}",
            expiry_rng.choice(("registration", "clearance")),
            AS_OF + timedelta(days=expiry_rng.randint(-90, 300)))
            for index in range(expiry_rng.randint(0, 10)))
        judged = assess_expiry_horizon(as_of=AS_OF, expiries=expiry_rows)
        assert (judged.expired_count + judged.expiring_count
                + judged.current_count) == len(expiry_rows)
        assert len(judged.blockers) == judged.expired_count
        expiry_dates = [expiry_line.expires_on for expiry_line in judged.expiry_lines]
        assert expiry_dates == sorted(expiry_dates)


def test_season_expiry_horizon_domain(repo, setup) -> None:
    from seasonline.eligibility_reporting import season_expiry_horizon
    from tests.factories import make_player, record_clearance, register_for

    player_row = make_player(repo, "Alex Star")
    season_registration = register_for(repo, player_row, setup["teams"][0])
    from tests.factories import ACTOR, AT
    repo.update("registration", int(season_registration["id"]),
                {"eligible_until": "2027-05-29"}, actor=ACTOR, at=AT)
    record_clearance(repo, player_row, expires_on="2026-10-15")
    season_board = season_expiry_horizon(repo, int(setup["season"]["id"]), as_of="2026-10-01")
    assert season_board["season"] == setup["season"]["name"]  # expiry board
    assert season_board["expiring_count"] == 1
    assert season_board["current_count"] == 1
    assert season_board["next_expiry_on"] == "2026-10-15"
    assert season_board["blockers"] == []  # nothing expired yet
    late_board = season_expiry_horizon(repo, int(setup["season"]["id"]), as_of="2026-11-01")
    assert late_board["expired_count"] == 1
    assert len(late_board["blockers"]) == 1


def test_division_census_exact_bands() -> None:
    from seasonline.eligibility_reporting import assess_division_census

    census = assess_division_census(ages=(14, 16, 17, 19, 22, 22, 30), min_age=16, max_age=24)
    assert [(division_line.age_band, division_line.player_count, division_line.share_basis_points)
            for division_line in census.census_lines] == [
                ("under_16", 1, 1428), ("age_16_17", 2, 2857),
                ("age_18_20", 1, 1428), ("age_21_24", 2, 2857), ("age_25_plus", 1, 1428)]
    assert census.player_total == 7
    assert (census.youngest_age, census.oldest_age) == (14, 30)
    assert census.outside_band_count == 2
    assert census.blockers == ("census_outside_age_band",)


def test_division_census_refusals_and_property() -> None:
    from seasonline.eligibility_reporting import assess_division_census

    with refusal_batch("division_census_refusals_and_property_census_cases") as case:
        case('census_min_age', lambda: assess_division_census(ages=(), min_age=-1))
        case('census_max_age', lambda: assess_division_census(ages=(), max_age=-1))
        case('census_age_band', lambda: assess_division_census(ages=(), min_age=20, max_age=18))
        case('census_age', lambda: assess_division_census(ages=(-3,)))
    census_rng = random.Random(20270104)
    for _census_trial in range(150):
        ages = tuple(census_rng.randint(10, 40)
                     for _ in range(census_rng.randint(0, 30)))
        judged = assess_division_census(ages=ages, min_age=16, max_age=24)
        assert sum(division_line.player_count for division_line in judged.census_lines) == len(ages)
        assert judged.outside_band_count == sum(1 for age in ages if age < 16 or age > 24)
        assert sum(division_line.share_basis_points
                   for division_line in judged.census_lines) <= 10000


def test_division_census_domain(repo, setup) -> None:
    from seasonline.eligibility_reporting import division_census
    from tests.factories import make_registered_player

    make_registered_player(repo, "Alex Star", setup["teams"][0])
    make_registered_player(repo, "Beth Ray", setup["teams"][1], date_of_birth="2010-06-15")
    division_board = division_census(repo, int(setup["division"]["id"]),
                            as_of="2026-10-01")  # census reading date
    assert division_board["division"] == setup["division"]["name"]  # census board
    assert division_board["player_total"] == 2
    assert (division_board["youngest_age"], division_board["oldest_age"]) == (16, 22)
    bands = {division_row["band"]: division_row["player_count"]
             for division_row in division_board["bands"]}
    assert bands["age_16_17"] == 1 and bands["age_21_24"] == 1
    assert division_board["blockers"] == []  # ages inside the band
