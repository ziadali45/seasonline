"""Pure venue sharing: exact placement, conflicts, property."""

import random
from itertools import pairwise

from seasonline.errors import InputError
from seasonline.scheduling_followthrough import (
    BookingWindow,
    DayFixture,
    assess_venue_sharing,
)
from tests.factories import assert_refusals


def test_venue_sharing_places_across_divisions() -> None:
    sharing_plan = assess_venue_sharing(
        pitches=2, turnaround_minutes=30,
        bookings=(BookingWindow(2, "09:00", "11:00", "training"),),
        fixtures=(
            DayFixture(1, 10, "10:00", 90),
            DayFixture(2, 20, "10:00", 90),
            DayFixture(3, 10, "12:30", 90),
            DayFixture(4, 20, "12:30", 90, pitch=1),
        ))
    assert [(row.fixture_id, row.pitch, row.reason)
            for row in sharing_plan.assignments] == [
                (1, 1, "placed"), (2, None, "no_pitch_free"),
                (3, 2, "placed"), (4, 1, "already_assigned")]
    assert sharing_plan.pitch_minutes == ((1, 180), (2, 90))
    assert sharing_plan.divisions_sharing == (10, 20)
    assert sharing_plan.unplaced_fixture_ids == (2,)
    assert sharing_plan.blockers == ("no_pitch_free:2",)


def test_venue_sharing_turnaround_and_conflicts() -> None:
    tight_plan = assess_venue_sharing(
        pitches=1, turnaround_minutes=30, bookings=(),
        fixtures=(DayFixture(1, 10, "10:00", 90, pitch=1),
                  DayFixture(2, 10, "11:45", 90),
                  DayFixture(3, 10, "12:00", 90),
                  DayFixture(4, 10, "12:00", 90, pitch=9),
                  DayFixture(5, 10, "12:30", 90, pitch=1)))
    assert [(row.fixture_id, row.reason) for row in tight_plan.assignments] == [
        (1, "already_assigned"), (2, "no_pitch_free"), (3, "placed"),
        (4, "pitch_out_of_range"), (5, "pitch_conflict")]
    assert tight_plan.unplaced_fixture_ids == (2, 4, 5)


def test_venue_sharing_input_refusals() -> None:
    assert_refusals([
        ("venue_pitches", lambda: assess_venue_sharing(
            pitches=0, fixtures=(), bookings=(), turnaround_minutes=0)),
        ("turnaround_minutes", lambda: assess_venue_sharing(
            pitches=1, fixtures=(), bookings=(), turnaround_minutes=-1)),
        ("booking_pitch", lambda: assess_venue_sharing(
            pitches=1, fixtures=(), turnaround_minutes=0,
            bookings=(BookingWindow(3, "09:00", "10:00", "x"),))),
        ("fixture_duration", lambda: assess_venue_sharing(
            pitches=1, bookings=(), turnaround_minutes=0,
            fixtures=(DayFixture(1, 10, "10:00", 0),))),
    ], InputError)
    empty_plan = assess_venue_sharing(
        pitches=3, fixtures=(), bookings=(), turnaround_minutes=15)
    assert empty_plan.assignments == ()
    assert empty_plan.pitch_minutes == ((1, 0), (2, 0), (3, 0))
    assert empty_plan.ok


def test_venue_sharing_never_double_books_property() -> None:
    rng = random.Random(20260919)
    for _trial in range(200):
        pitch_count = rng.randint(1, 4)
        turnaround = rng.choice((0, 15, 30))
        day_rows = tuple(DayFixture(
            index + 1, rng.choice((10, 20)),
            f"{rng.randint(9, 18):02d}:{rng.choice((0, 30)):02d}",
            rng.choice((60, 90, 120))) for index in range(rng.randint(0, 10)))
        property_plan = assess_venue_sharing(
            pitches=pitch_count, fixtures=day_rows, bookings=(),
            turnaround_minutes=turnaround)
        placed_rows = [row for row in property_plan.assignments if row.pitch is not None]
        assert len(placed_rows) + len(property_plan.unplaced_fixture_ids) == len(day_rows)
        by_pitch: dict[int, list[tuple[int, int]]] = {}
        fixture_by_id = {row.fixture_id: row for row in day_rows}
        for placed in placed_rows:
            source = fixture_by_id[placed.fixture_id]
            start = int(source.kickoff_at[:2]) * 60 + int(source.kickoff_at[3:])
            by_pitch.setdefault(placed.pitch or 0, []).append(
                (start, start + source.duration_minutes))
        for windows in by_pitch.values():
            ordered_windows = sorted(windows)
            for earlier, later in pairwise(ordered_windows):
                assert earlier[1] + turnaround <= later[0]
        assert sum(minutes for _pitch, minutes in property_plan.pitch_minutes) == sum(
            fixture_by_id[row.fixture_id].duration_minutes
            for row in placed_rows)


def test_venue_sharing_plan_domain_conflicts(repo, setup) -> None:
    from seasonline.scheduling_followthrough import venue_sharing_plan
    from tests.factories import ACTOR, AT

    venue_id = int(setup["venue"]["id"])
    repo.update("venue", venue_id, {"pitches": 2}, actor=ACTOR, at=AT)
    for round_number, kickoff, pitch in ((1, "15:00", 1), (2, "16:00", 1),
                                         (3, "15:00", 2)):
        repo.create("fixture", {
            "division_id": int(setup["division"]["id"]),
            "home_team_id": int(setup["teams"][0]["id"]),
            "away_team_id": int(setup["teams"][1]["id"]),
            "venue_id": venue_id, "round_number": round_number,
            "scheduled_on": "2026-09-05", "kickoff_at": kickoff,
            "pitch": pitch}, actor=ACTOR, at=AT, status="scheduled")
    domain_sharing = venue_sharing_plan(repo, venue_id, on="2026-09-05")
    assert domain_sharing["pitches"] == 2
    assert [row["reason"] for row in domain_sharing["assignments"]] == [
        "already_assigned", "already_assigned", "pitch_conflict"]
    assert domain_sharing["pitch_minutes"] == [
        {"pitch": 1, "minutes": 90}, {"pitch": 2, "minutes": 90}]
    assert domain_sharing["divisions_sharing"] == [
        {"division_id": int(setup["division"]["id"]), "division": "Premier"}]
    assert len(domain_sharing["unplaced_fixture_ids"]) == 1


def test_venue_sharing_plan_through_cli(repo, setup, db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json, make_fixture

    make_fixture(repo, setup, scheduled_on="2026-09-05", pitch=1)
    cli_sharing = cli_json(capsys, str(db_path), "venue", "sharing-plan",
                       "--venue-id", str(setup["venue"]["id"]),
                       "--on", "2026-09-05", "--turnaround-minutes", "15")
    assert cli_sharing["turnaround_minutes"] == 15
    assert cli_sharing["assignments"][0]["reason"] == "already_assigned"
    empty_day = cli_json(capsys, str(db_path), "venue", "sharing-plan",
                         "--venue-id", str(setup["venue"]["id"]),
                         "--on", "2026-09-06")
    assert empty_day["assignments"] == []
    missing_err = cli_fails(capsys, str(db_path), 1, "venue", "sharing-plan",
                            "--venue-id", "4242", "--on", "2026-09-05")
    assert "not_found" in missing_err
