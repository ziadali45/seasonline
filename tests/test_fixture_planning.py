"""Mirrored calendar planning: exact pairings, venues, pitches, refusals."""

from datetime import date

import pytest

from seasonline import fixture_constraints as rules
from seasonline import fixture_planning as plan
from tests.factories import refusal_batch

TEAMS = (11, 22, 33, 44)
VENUES = {11: 101, 22: 102, 33: 101, 44: None}


def _calendar() -> tuple[plan.PlannedFixture, ...]:
    return plan.mirrored_calendar(TEAMS, VENUES, first_round_on=date(2026, 9, 5),
                                  kickoff_minutes=900)


def test_mirrored_calendar_shape_and_dates() -> None:
    mirrored_rows = _calendar()
    assert len(mirrored_rows) == 12
    assert [row.round_number for row in mirrored_rows] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6]
    assert [row.leg for row in mirrored_rows] == [1] * 6 + [2] * 6
    assert mirrored_rows[0].scheduled_on == date(2026, 9, 5)
    assert mirrored_rows[-1].scheduled_on == date(2026, 10, 10)
    assert {row.kickoff_minutes for row in mirrored_rows} == {900}


def test_every_pairing_meets_twice_home_and_away() -> None:
    pairing_rows = _calendar()
    assert set(plan.pairing_counts(pairing_rows).values()) == {2}
    assert len(plan.pairing_counts(pairing_rows)) == 6
    assert plan.home_counts(pairing_rows) == {11: 3, 22: 3, 33: 3, 44: 3}
    assert plan.mirror_errors(pairing_rows) == ()


def test_venue_swap_and_pitch_numbering() -> None:
    swapped_rows = _calendar()
    for original, mirror in zip(swapped_rows[:6], swapped_rows[6:], strict=True):
        assert mirror.venue_id == VENUES[mirror.home_team_id]
        assert (mirror.home_team_id, mirror.away_team_id) == (
            original.away_team_id, original.home_team_id)
    shared = [row for row in swapped_rows if row.venue_id == 101]
    assert shared and max(row.pitch for row in shared) == 2
    assert all(row.pitch == 1 for row in swapped_rows if row.venue_id is None)


def test_odd_team_count_mirrors_with_byes() -> None:
    odd_rows = plan.mirrored_calendar((1, 2, 3, 4, 5), {}, first_round_on=date(2027, 1, 2),
                                  kickoff_minutes=600, round_gap_days=14)
    assert len(odd_rows) == 20
    assert set(plan.pairing_counts(odd_rows).values()) == {2}
    assert odd_rows[-1].scheduled_on == date(2027, 5, 8)


def test_calendar_input_refusals() -> None:
    with refusal_batch("calendar_input_refusals") as case:
        case('calendar_gap',
             lambda: plan.mirrored_calendar(TEAMS, VENUES, first_round_on=date(2026, 9, 5),
             kickoff_minutes=900, round_gap_days=0))
        case("calendar_kickoff", lambda: plan.mirrored_calendar(
            TEAMS, VENUES, first_round_on=date(2026, 9, 5), kickoff_minutes=1440))
        case("calendar_venue_team", lambda: plan.mirrored_calendar(
            TEAMS, {99: 101}, first_round_on=date(2026, 9, 5), kickoff_minutes=900))
        case('round_robin_teams',
             lambda: plan.mirrored_calendar((11,), {}, first_round_on=date(2026, 9, 5),
             kickoff_minutes=900))


@pytest.mark.parametrize("broken", ["leg", "swap", "date"])
def test_mirror_errors_name_the_defect(broken: str) -> None:
    mirror_rows = list(_calendar())
    if broken == "leg":
        mirror_rows = mirror_rows[:-1]
    elif broken == "swap":
        mirror_rows[6] = plan.PlannedFixture(4, 2, mirror_rows[6].away_team_id,
                                      mirror_rows[6].home_team_id, None, 1,
                                      mirror_rows[6].scheduled_on, 900)
    else:
        mirror_rows[6] = plan.PlannedFixture(4, 2, mirror_rows[6].home_team_id,
                                      mirror_rows[6].away_team_id, mirror_rows[6].venue_id, 1,
                                      mirror_rows[0].scheduled_on, 900)
    assert plan.mirror_errors(mirror_rows)


BLACKOUTS = (rules.Blackout(101, date(2026, 9, 5), reason="reseeding"),
             rules.Blackout(102, date(2026, 9, 5), 720, 1080, "school fair"),
             rules.Blackout(101, date(2026, 9, 6), 0, 720, "morning works"))


@pytest.mark.parametrize(("venue", "day", "kickoff", "expected"), [
    (101, date(2026, 9, 5), 900, ("venue_blackout:reseeding:0-1440",)),
    (102, date(2026, 9, 5), 900, ("venue_blackout:school fair:720-1080",)),
    (102, date(2026, 9, 5), 1080, ()), (101, date(2026, 9, 6), 900, ()),
    (103, date(2026, 9, 5), 900, ()), (None, date(2026, 9, 5), 900, ()),])
def test_blackout_blockers_table(venue: int | None, day: date, kickoff: int,
                                 expected: tuple[str, ...]) -> None:
    assert rules.blackout_blockers(venue, day, kickoff, 120, BLACKOUTS) == expected


def _moment(fixture_id: int, team: int, day: date, kickoff: int) -> rules.TeamFixture:
    start = rules.absolute_minutes(day, kickoff)
    return rules.TeamFixture(fixture_id, team, start, start + 120)


def test_rest_hours_and_double_header_rules() -> None:
    saturday = _moment(1, 11, date(2026, 9, 5), 900)
    evening = _moment(2, 11, date(2026, 9, 5), 1200)
    assert rules.rest_blockers(evening, [saturday], min_rest_hours=2) == ("double_header:1",)
    assert rules.rest_blockers(evening, [saturday], min_rest_hours=2,
                              allow_double_header=True) == ()
    monday = _moment(3, 11, date(2026, 9, 7), 900)
    assert rules.rest_blockers(monday, [saturday], min_rest_hours=48) == (
        "rest_shortfall_hours:1:2",)
    assert rules.rest_blockers(monday, [saturday], min_rest_hours=46) == ()
    other_team = _moment(4, 22, date(2026, 9, 5), 900)
    assert rules.rest_blockers(evening, [other_team], min_rest_hours=99) == ()


def test_blackout_and_rest_input_refusals() -> None:
    with refusal_batch("blackout_and_rest_input_refusals") as case:
        case('blackout_window', lambda: rules.Blackout(1, date(2026, 9, 5), 900, 900))
        case("blackout_duration", lambda: rules.blackout_blockers(
            101, date(2026, 9, 5), 900, 0, BLACKOUTS))
        case('rest_hours_negative',
             lambda: rules.rest_blockers(_moment(9, 11, date(2026, 9, 5), 900), [],
             min_rest_hours=-1))


@pytest.mark.parametrize(("tier", "role", "level"), [
    (1, "referee", 5), (1, "assistant-1", 4), (1, "fourth-official", 3),
    (2, "referee", 4), (3, "assistant-2", 2), (5, "referee", 1),
    (6, "assessor", 1), (20, "referee", 1),])
def test_required_official_level_table(tier: int, role: str, level: int) -> None:
    assert rules.required_official_level(tier, role) == level


def test_official_blockers_accumulate_every_rule() -> None:
    official_facts = rules.OfficialFacts(7, "suspended", 2, 11, 3)
    official_found = rules.official_blockers(official_facts, division_tier=1,
                                   assignment_role="referee", home_team_id=11, away_team_id=22)
    assert official_found == ("official_not_active:suspended", "official_grade:2<5",
                     "official_affiliated:11", "official_daily_cap:3>=2")
    clear = rules.OfficialFacts(8, "active", 5, 33, 1)
    assert rules.official_blockers(clear, division_tier=1, assignment_role="referee",
                                  home_team_id=11, away_team_id=22) == ()
    capped = rules.OfficialFacts(9, "active", 9, None, 1)
    assert rules.official_blockers(capped, division_tier=4,
                                  assignment_role="assistant-1",
                                  home_team_id=11, away_team_id=22,
                                  max_matches_per_day=1) == (
        "official_daily_cap:1>=1",)


def test_official_constraint_input_refusals() -> None:
    with refusal_batch("official_constraint_input_refusals") as case:
        case('official_tier', lambda: rules.required_official_level(0, 'referee'))
        case("official_role", lambda: rules.required_official_level(1, "linesman"))
        case('official_daily_cap',
             lambda: rules.official_blockers(
                 rules.OfficialFacts(1, 'active', 5, None, 0),
                 division_tier=1,
                 assignment_role='referee',
                 home_team_id=11,
                 away_team_id=22,
                 max_matches_per_day=0,
             ))


def _cascade_calendar() -> tuple[rules.CascadeFixture, ...]:
    return (rules.CascadeFixture(1, 11, 22, 101, 1, date(2026, 9, 5), 900, (7,)),
        rules.CascadeFixture(2, 11, 33, 102, 1, date(2026, 9, 12), 900, (8,)),
        rules.CascadeFixture(3, 44, 55, 101, 1, date(2026, 9, 19), 900, (7,)),
        rules.CascadeFixture(4, 66, 77, 103, 1, date(2026, 11, 1), 900, (9,)),
    )


def test_cascade_lists_downstream_and_audience() -> None:
    calendar = _cascade_calendar()
    moved = rules.reschedule_cascade(
        calendar[0], new_day=date(2026, 9, 19), new_kickoff_minutes=1200,
        new_venue_id=101, new_pitch=1, calendar=calendar, duration_minutes=120, min_rest_hours=48)
    assert moved.blockers == ()
    assert moved.affected == ((2, ("shared_team:11",)),
                              (3, ("shared_official:7", "same_venue_day")))
    assert moved.notify_team_ids == (11, 22, 33, 44, 55)
    assert moved.notify_official_ids == (7, 8)
    assert moved.notify_venue_ids == (101,)


def test_cascade_blockers_blackout_pitch_and_rest() -> None:
    cascade_calendar = _cascade_calendar()
    cascade_moved = rules.reschedule_cascade(
        cascade_calendar[0], new_day=date(2026, 9, 12), new_kickoff_minutes=930,
        new_venue_id=102, new_pitch=1, calendar=cascade_calendar,
        duration_minutes=120, min_rest_hours=48,
        blackouts=(rules.Blackout(102, date(2026, 9, 12), reason="closed"),))
    assert "venue_blackout:closed:0-1440" in cascade_moved.blockers
    assert "venue_pitch_booked:2" in cascade_moved.blockers
    assert any(blocker.startswith("team11:double_header")
               for blocker in cascade_moved.blockers)


def test_cascade_input_refusals() -> None:
    planning_calendar = _cascade_calendar()
    with refusal_batch("cascade_input_refusals") as case:
        case('cascade_window',
             lambda: rules.reschedule_cascade(planning_calendar[0], new_day=date(2026, 9, 19),
             new_kickoff_minutes=900, new_venue_id=101, new_pitch=1, calendar=planning_calendar,
             duration_minutes=120, min_rest_hours=0, cascade_days=-1))
        case('cascade_pitch',
             lambda: rules.reschedule_cascade(planning_calendar[0], new_day=date(2026, 9, 19),
             new_kickoff_minutes=900, new_venue_id=101, new_pitch=0, calendar=planning_calendar,
             duration_minutes=120, min_rest_hours=0))
