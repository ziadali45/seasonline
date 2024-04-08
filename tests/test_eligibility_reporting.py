"""Eligibility reporting views: exact horizons, refusals, properties."""

import random
from datetime import date, timedelta

from seasonline.eligibility_reporting import ExpiryFacts, assess_expiry_horizon
from seasonline.errors import InputError
from tests.factories import assert_refusals

AS_OF = date(2026, 10, 1)


def test_expiry_horizon_exact_states() -> None:
    horizon = assess_expiry_horizon(as_of=AS_OF, warn_days=30, expiries=(
        ExpiryFacts(2, "Beth", "clearance", date(2026, 10, 20)),
        ExpiryFacts(1, "Alex", "registration", date(2026, 9, 30)),
        ExpiryFacts(3, "Cara", "registration", date(2027, 5, 29)),
        ExpiryFacts(4, "Dan", "clearance", date(2026, 10, 1))))
    assert [(line.expiry_player_id, line.expiry_state, line.days_remaining)
            for line in horizon.expiry_lines] == [
                (1, "expired", -1), (4, "expiring", 0),
                (2, "expiring", 19), (3, "current", 240)]
    assert (horizon.expired_count, horizon.expiring_count) == (1, 2)
    assert horizon.current_count == 1
    assert horizon.next_expiry_on == date(2026, 10, 1)
    assert horizon.blockers == ("eligibility_expired:registration:1",)


def test_expiry_horizon_refusals_and_property() -> None:
    expiry_cases = (
        ("expiry_warn_days", lambda: assess_expiry_horizon(
            as_of=AS_OF, expiries=(), warn_days=-1)),
        ("expiry_kind", lambda: assess_expiry_horizon(
            as_of=AS_OF, expiries=(
                ExpiryFacts(1, "Alex", "passport", AS_OF),))),
    )
    assert_refusals(expiry_cases, InputError)
    expiry_rng = random.Random(20270103)
    for _expiry_trial in range(150):
        rows = tuple(ExpiryFacts(
            index + 1, f"Player {index + 1}",
            expiry_rng.choice(("registration", "clearance")),
            AS_OF + timedelta(days=expiry_rng.randint(-90, 300)))
            for index in range(expiry_rng.randint(0, 10)))
        judged = assess_expiry_horizon(as_of=AS_OF, expiries=rows)
        assert (judged.expired_count + judged.expiring_count
                + judged.current_count) == len(rows)
        assert len(judged.blockers) == judged.expired_count
        expiry_dates = [line.expires_on for line in judged.expiry_lines]
        assert expiry_dates == sorted(expiry_dates)


def test_season_expiry_horizon_domain(repo, setup) -> None:
    from seasonline.eligibility_reporting import season_expiry_horizon
    from tests.factories import make_player, record_clearance, register_for

    player_row = make_player(repo, "Alex Star")
    registration = register_for(repo, player_row, setup["teams"][0])
    from tests.factories import ACTOR, AT
    repo.update("registration", int(registration["id"]),
                {"eligible_until": "2027-05-29"}, actor=ACTOR, at=AT)
    record_clearance(repo, player_row, expires_on="2026-10-15")
    board = season_expiry_horizon(repo, int(setup["season"]["id"]),
                                  as_of="2026-10-01")
    assert board["season"] == setup["season"]["name"]  # expiry board
    assert board["expiring_count"] == 1
    assert board["current_count"] == 1
    assert board["next_expiry_on"] == "2026-10-15"
    assert board["blockers"] == []  # nothing expired yet
    late_board = season_expiry_horizon(repo, int(setup["season"]["id"]),
                                       as_of="2026-11-01")
    assert late_board["expired_count"] == 1
    assert len(late_board["blockers"]) == 1
