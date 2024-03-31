"""Season reporting views: exact pace, refusals and properties."""

import random
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.season_reporting import DivisionFixtureCounts, assess_season_pace
from tests.factories import assert_refusals

START = date(2026, 9, 5)
END = date(2026, 12, 12)  # 99-day season window


def _counts(division_id: int, total: int, completed: int,
            postponed: int = 0) -> DivisionFixtureCounts:
    return DivisionFixtureCounts(division_id, f"Division {division_id}",
                                 total, completed, postponed)


def test_season_pace_exact_states_and_blockers() -> None:
    pace = assess_season_pace(
        starts_on=START, ends_on=END, as_of=date(2026, 10, 24),
        divisions=(_counts(2, 20, 4, postponed=3), _counts(1, 20, 10),
                   _counts(3, 12, 12), _counts(4, 20, 14)))
    assert (pace.season_days, pace.elapsed_days) == (99, 50)
    assert pace.elapsed_basis_points == 5050
    assert [(line.division_id, line.expected_completed, line.delta_fixtures,
             line.state) for line in pace.lines] == [
                 (1, 10, 0, "on_pace"), (2, 10, -6, "behind"),
                 (3, 6, 6, "complete"), (4, 10, 4, "ahead")]
    assert pace.lines[0].completion_basis_points == 5000
    assert (pace.total_fixtures, pace.completed_fixtures) == (72, 40)
    assert pace.behind_division_ids == (2,)
    assert pace.blockers == ("division_behind_pace:2",)
    assert not pace.ok


def test_season_pace_before_start_and_after_end() -> None:
    early = assess_season_pace(starts_on=START, ends_on=END,
                               as_of=date(2026, 9, 1),
                               divisions=(_counts(1, 10, 0), _counts(2, 0, 0)))
    assert (early.elapsed_days, early.elapsed_basis_points) == (0, 0)
    assert [line.state for line in early.lines] == ["not_started", "not_started"]
    late = assess_season_pace(starts_on=START, ends_on=END,
                              as_of=date(2027, 1, 31),
                              divisions=(_counts(1, 10, 7),), tolerance_fixtures=3)
    assert late.elapsed_days == late.season_days == 99
    assert late.lines[0].state == "on_pace"  # delta -3 within tolerance 3
    strict = assess_season_pace(starts_on=START, ends_on=END, as_of=END,
                                divisions=(_counts(1, 10, 7),))
    assert strict.lines[0].state == "behind"
    assert strict.lines[0].remaining_fixtures == 3


def test_season_pace_input_refusals() -> None:
    assert_refusals(cases=(
        ("season_pace_window", lambda: assess_season_pace(
            starts_on=END, ends_on=START, as_of=START, divisions=())),
        ("season_pace_tolerance", lambda: assess_season_pace(
            starts_on=START, ends_on=END, as_of=START, divisions=(),
            tolerance_fixtures=-1)),
        ("season_pace_total", lambda: assess_season_pace(
            ends_on=END, starts_on=START, as_of=START,
            divisions=(_counts(1, -1, 0),))),
        ("season_pace_completed", lambda: assess_season_pace(
            as_of=START, starts_on=START, ends_on=END,
            divisions=(_counts(1, 4, 5),))),
        ("season_pace_postponed", lambda: assess_season_pace(
            starts_on=START, ends_on=END, as_of=START,
            divisions=(_counts(1, 4, 2, postponed=-1),))),
    ), exc=InputError)
    empty = assess_season_pace(starts_on=START, ends_on=START, as_of=START,
                               divisions=())
    assert empty.ok and empty.lines == () and empty.elapsed_basis_points == 10000


def test_season_pace_monotone_in_completion_property() -> None:
    pace_rng = random.Random(20261226)
    for _pace_trial in range(200):
        total = pace_rng.randint(0, 60)
        completed = pace_rng.randint(0, total) if total else 0
        as_of = START + timedelta(days=pace_rng.randint(-10, 120))
        base = assess_season_pace(starts_on=START, ends_on=END, as_of=as_of,
                                  divisions=(_counts(1, total, completed),))
        line = base.lines[0]
        assert line.completed_fixtures + line.remaining_fixtures == total
        assert 0 <= line.completion_basis_points <= 10000
        assert (line.state == "behind") == (1 in base.behind_division_ids)
        if completed < total:
            more = assess_season_pace(
                starts_on=START, ends_on=END, as_of=as_of,
                divisions=(_counts(1, total, completed + 1),))
            assert more.lines[0].delta_fixtures == line.delta_fixtures + 1
            assert more.lines[0].completion_basis_points >= (
                line.completion_basis_points)


def test_season_pace_domain_board_counts_live_fixtures(repo, setup) -> None:
    from seasonline.season_reporting import season_pace
    from tests.factories import cancel_fixture, make_fixture, postpone_fixture, record_result

    played_fixture = make_fixture(repo, setup)
    record_result(repo, played_fixture, 2, 1)
    make_fixture(repo, setup, round_number=2, scheduled_on="2026-09-12")
    postponed = make_fixture(repo, setup, round_number=3, scheduled_on="2026-09-19")
    postpone_fixture(repo, postponed, "waterlogged pitch")
    cancelled = make_fixture(repo, setup, round_number=4,
                             scheduled_on="2026-09-26")
    cancel_fixture(repo, cancelled, "venue withdrawn")  # leaves pace total
    board = season_pace(repo, int(setup["season"]["id"]), as_of="2026-09-05")
    assert board["season"] == setup["season"]["name"]
    assert board["as_of"] == "2026-09-05"
    assert (board["total_fixtures"], board["completed_fixtures"]) == (3, 1)
    division_line = board["divisions"][0]
    assert division_line["division_id"] == int(setup["division"]["id"])
    assert division_line["postponed_fixtures"] == 1
    assert division_line["remaining_fixtures"] == 2
    assert division_line["state"] == "on_pace"  # delta 1 within tolerance
    assert board["behind_division_ids"] == []
    assert board["blockers"] == []


def test_season_pace_domain_refuses_unknown_season(repo) -> None:
    from seasonline.errors import RefusalError
    from seasonline.season_reporting import season_pace
    from tests.factories import refused

    with refused("not_found", RefusalError):
        season_pace(repo, 999999, as_of="2026-09-05")
