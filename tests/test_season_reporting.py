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


def test_division_forecast_exact_states() -> None:
    from seasonline.season_reporting import assess_division_forecast

    fits = assess_division_forecast(
        as_of=date(2026, 9, 5), season_ends_on=date(2026, 12, 12),
        remaining_fixtures=20, remaining_rounds=5,
        last_scheduled_on=date(2026, 10, 3), round_gap_days=7)
    # Four rounds beyond the calendar, spaced weekly from 2026-10-03.
    assert fits.projected_finish_on == date(2026, 10, 31)
    assert (fits.slack_days, fits.state, fits.ok) == (42, "fits", True)
    tight = assess_division_forecast(
        as_of=date(2026, 12, 1), season_ends_on=date(2026, 12, 12),
        remaining_fixtures=4, remaining_rounds=2, last_scheduled_on=None)
    assert tight.projected_finish_on == date(2026, 12, 15)
    assert (tight.slack_days, tight.state) == (-3, "overruns")
    assert tight.blockers == ("division_overruns_season",)
    one_round = assess_division_forecast(
        season_ends_on=date(2026, 12, 12), as_of=date(2026, 12, 1),
        remaining_fixtures=2, remaining_rounds=1,
        last_scheduled_on=date(2026, 12, 10))
    assert (one_round.projected_finish_on, one_round.state) == (
        date(2026, 12, 10), "tight")
    complete = assess_division_forecast(
        as_of=date(2026, 12, 1), season_ends_on=date(2026, 12, 12),  # complete case
        remaining_fixtures=0, remaining_rounds=0, last_scheduled_on=None)
    assert (complete.state, complete.projected_finish_on) == ("complete", None)


def test_division_forecast_refusals_and_property() -> None:
    from seasonline.season_reporting import assess_division_forecast

    base = {"as_of": date(2026, 9, 5), "season_ends_on": date(2026, 12, 12),
            "remaining_fixtures": 6, "remaining_rounds": 3,
            "last_scheduled_on": None}
    forecast_refusal_cases = (
        ("forecast_fixtures", lambda: assess_division_forecast(
            **{**base, "remaining_fixtures": -1})),
        ("forecast_rounds", lambda: assess_division_forecast(
            **{**base, "remaining_rounds": -1})),
        ("forecast_gap", lambda: assess_division_forecast(
            **{**base, "round_gap_days": 0})),
        ("forecast_tight_slack", lambda: assess_division_forecast(
            **{**base, "tight_slack_days": -1})),
        ("forecast_round_fixtures", lambda: assess_division_forecast(
            **{**base, "remaining_fixtures": 2, "remaining_rounds": 3})),
    )
    assert_refusals(forecast_refusal_cases, InputError)
    forecast_rng = random.Random(20261227)
    for _forecast_trial in range(150):
        rounds = forecast_rng.randint(0, 12)
        fixtures = rounds + forecast_rng.randint(0, 20) if rounds else 0
        projected = assess_division_forecast(
            as_of=date(2026, 9, 5), season_ends_on=date(2027, 5, 29),
            remaining_fixtures=fixtures, remaining_rounds=rounds,
            last_scheduled_on=None,
            round_gap_days=forecast_rng.choice((3, 7, 14)))
        if fixtures == 0:
            assert projected.state == "complete"
        if fixtures > 0:
            assert projected.projected_finish_on is not None
            assert projected.projected_finish_on >= date(2026, 9, 5)
            assert (projected.state == "overruns") == (
                (projected.slack_days or 0) < 0)


def test_division_forecast_domain_board(repo, setup) -> None:
    from seasonline.season_reporting import division_forecast
    from tests.factories import make_fixture

    make_fixture(repo, setup)  # round one on the calendar
    make_fixture(repo, setup, round_number=2, scheduled_on="2026-09-12")  # round two
    board = division_forecast(repo, int(setup["division"]["id"]),
                              as_of="2026-09-01")
    assert board["division"] == setup["division"]["name"]
    assert (board["remaining_fixtures"], board["remaining_rounds"]) == (2, 2)
    assert board["last_scheduled_on"] == "2026-09-12"
    assert board["projected_finish_on"] == "2026-09-19"
    assert board["state"] == "fits"
    assert board["blockers"] == []  # forecast fits the season


def test_season_milestones_exact_states() -> None:
    from seasonline.season_milestones import SeasonMilestone, assess_season_milestones

    board = assess_season_milestones(
        as_of=date(2026, 9, 20), warn_days=14, milestones=(
            SeasonMilestone("registration_close", date(2026, 9, 30), 18, 20),
            SeasonMilestone("fixtures_complete", date(2026, 12, 12), 40, 100),
            SeasonMilestone("playoffs_seeded", date(2026, 9, 10), 1, 2),
            SeasonMilestone("honours_held", None, 0, 1),
            SeasonMilestone("awards_open", date(2026, 9, 1), 3, 3)))
    assert [(line.milestone_name, line.milestone_state, line.days_until_due)
            for line in board.milestone_lines] == [
                ("registration_close", "due_soon", 10),
                ("fixtures_complete", "upcoming", 83),
                ("playoffs_seeded", "overdue", -10),
                ("honours_held", "unscheduled", None),
                ("awards_open", "done", -19)]
    assert board.milestone_lines[0].completion_basis_points == 9000
    assert board.overdue_names == ("playoffs_seeded",)
    assert board.due_soon_names == ("registration_close",)
    assert board.done_names == ("awards_open",)
    assert board.blockers == ("milestone_overdue:playoffs_seeded",)


def test_season_milestones_refusals_and_property() -> None:
    from seasonline.season_milestones import SeasonMilestone, assess_season_milestones

    milestone_cases = (
        ("milestone_warn_days", lambda: assess_season_milestones(
            as_of=date(2026, 9, 20), milestones=(), warn_days=-1)),
        ("milestone_duplicate", lambda: assess_season_milestones(
            as_of = date(2026, 9, 20), milestones=(
                SeasonMilestone("a", None, 0, 1),
                SeasonMilestone("a", None, 0, 1)))),
        ("milestone_counts", lambda: assess_season_milestones(
            as_of=date(2026, 9, 20), milestones=(
                SeasonMilestone("b", None, 2, 1),))),
    )
    assert_refusals(milestone_cases, InputError)
    milestone_rng = random.Random(20261228)
    for _milestone_trial in range(150):
        total = milestone_rng.randint(0, 30)
        done_count = milestone_rng.randint(0, total) if total else 0
        due = date(2026, 9, 20) + timedelta(days=milestone_rng.randint(-30, 60))
        judged = assess_season_milestones(
            as_of=date(2026, 9, 20), warn_days=14,
            milestones=(SeasonMilestone("probe", due, done_count, total),))
        line = judged.milestone_lines[0]
        assert 0 <= line.completion_basis_points <= 10000  # milestone share
        assert (line.milestone_state == "done") == (done_count >= total)
        assert (line.milestone_state == "overdue") == (
            done_count < total and due < date(2026, 9, 20))


def test_season_milestones_domain_board(repo, setup) -> None:
    from seasonline.season_milestones import season_milestones
    from tests.factories import make_fixture

    make_fixture(repo, setup)  # one fixture for the milestone board
    board = season_milestones(repo, int(setup["season"]["id"]),
                              as_of="2026-09-01")  # before the first fixture
    assert board["season"] == setup["season"]["name"]  # milestone board
    assert board["first_fixture_on"] == "2026-09-05"
    states = {row["name"]: row["state"] for row in board["milestones"]}
    assert states["fixtures_complete"] == "due_soon"
    assert states["playoffs_seeded"] == "done"  # no brackets to seed yet
    assert states["honours_held"] == "done"  # no ceremonies scheduled yet
    assert board["overdue"] == []
