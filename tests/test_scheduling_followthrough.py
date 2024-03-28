"""Pure venue sharing: exact placement, conflicts, property."""

import random
from itertools import pairwise

from seasonline.errors import InputError
from seasonline.scheduling_cascade import KnockOnFixture
from seasonline.scheduling_followthrough import (
    BookingWindow,
    DayFixture,
    OfficialAppointment,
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
    assert_refusals((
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
    ), InputError)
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


APPOINTMENTS = (
    OfficialAppointment(1, "2026-09-05", "10:00", 90, 30),
    OfficialAppointment(2, "2026-09-05", "13:00", 90, 61),
    OfficialAppointment(3, "2026-09-05", "16:00", 90, 10),
    OfficialAppointment(4, "2026-09-06", "09:00", 90, 120),
)


def test_official_travel_rest_exact_blockers() -> None:
    from seasonline.scheduling_followthrough import assess_official_travel_rest

    travel_verdict = assess_official_travel_rest(
        APPOINTMENTS, max_travel_km=100, speed_kmh=60,
        min_rest_hours=12, daily_cap=2)
    assert [leg.travel_minutes for leg in travel_verdict.legs] == [30, 61, 10, 120]
    assert [leg.gap_minutes for leg in travel_verdict.legs] == [None, 90, 90, 930]
    assert travel_verdict.legs[2].blockers == ("daily_cap:3>2",)
    assert travel_verdict.legs[3].blockers == ("travel_exceeds_max:120>100",)
    assert travel_verdict.total_travel_km == 221
    assert travel_verdict.total_travel_minutes == 221
    assert (travel_verdict.busiest_day, travel_verdict.busiest_day_matches) == (
        "2026-09-05", 3)
    assert travel_verdict.ok is False


def test_official_travel_gap_and_rest_boundaries() -> None:
    from seasonline.scheduling_followthrough import assess_official_travel_rest

    gap_verdict = assess_official_travel_rest((
        OfficialAppointment(1, "2026-09-05", "10:00", 90, 0),
        OfficialAppointment(2, "2026-09-05", "12:00", 90, 61),
    ), max_travel_km=100)
    assert gap_verdict.legs[1].blockers == ("insufficient_gap:30<61",)
    rest_verdict = assess_official_travel_rest((
        OfficialAppointment(1, "2026-09-05", "20:00", 90, 0),
        OfficialAppointment(2, "2026-09-06", "08:00", 90, 0),
    ), max_travel_km=100, min_rest_hours=12)
    assert rest_verdict.legs[1].blockers == ("rest_shortfall:630<720",)
    exact_rest_verdict = assess_official_travel_rest((
        OfficialAppointment(1, "2026-09-05", "20:00", 90, 0),
        OfficialAppointment(2, "2026-09-06", "09:30", 90, 0),
    ), max_travel_km=100, min_rest_hours=12)
    assert exact_rest_verdict.ok
    assert exact_rest_verdict.legs[1].gap_minutes == 720


def test_official_travel_rest_refusals_and_empty() -> None:
    from seasonline.scheduling_followthrough import assess_official_travel_rest

    assert_refusals((
        ("travel_speed", lambda: assess_official_travel_rest(
            (), max_travel_km=10, speed_kmh=0)),
        ("daily_cap", lambda: assess_official_travel_rest(
            (), max_travel_km=10, daily_cap=0)),
        ("travel_km", lambda: assess_official_travel_rest(
            (OfficialAppointment(1, "2026-09-05", "10:00", 90, -1),),
            max_travel_km=10)),
    ), InputError)
    no_appointments = assess_official_travel_rest((), max_travel_km=50)
    assert no_appointments.ok
    assert no_appointments.busiest_day is None
    assert no_appointments.total_travel_minutes == 0


def test_official_travel_rest_domain_window(repo, setup) -> None:
    from seasonline.scheduling_followthrough import official_travel_rest
    from tests.factories import assign_official, make_fixture, make_official

    travelling_ref = make_official(repo, "Travelling Ref", max_travel_km=50,
                                   home_city="Northgate")
    first_fixture = make_fixture(repo, setup, scheduled_on="2026-09-05",
                                 kickoff_at="15:00")
    assign_official(repo, first_fixture, travelling_ref, travel_km=80)
    second_fixture = make_fixture(repo, setup, scheduled_on="2026-09-12",
                                  kickoff_at="10:00", round_number=2)
    assign_official(repo, second_fixture, travelling_ref, travel_km=20)
    travel_view = official_travel_rest(repo, int(travelling_ref["id"]),
                                       on="2026-09-05")
    assert travel_view["official"] == "Travelling Ref"
    assert travel_view["home_city"] == "Northgate"
    assert travel_view["max_travel_km"] == 50
    assert travel_view["total_travel_km"] == 100
    assert travel_view["blockers"] == [
        f"travel_exceeds_max:80>50:fixture{first_fixture['id']}"]
    assert travel_view["ok"] is False
    assert len(travel_view["legs"]) == 2


def test_official_travel_rest_through_cli(repo, setup, db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json, make_official

    local_ref = make_official(repo, "Local Ref")
    travel_view = cli_json(capsys, str(db_path), "official", "travel-rest",
                           "--official-id", str(local_ref["id"]),
                           "--on", "2026-09-05")
    assert travel_view["ok"] is True
    assert travel_view["legs"] == []
    assert travel_view["max_travel_km"] is None
    missing_err = cli_fails(capsys, str(db_path), 1, "official", "travel-rest",
                            "--official-id", "4242", "--on", "2026-09-05")
    assert "not_found" in missing_err



POSTPONED = KnockOnFixture(1, 10, 100, 200, 7, 1, "2026-09-05", (11, 12))


def test_postponement_knockons_reasons_and_notify() -> None:
    from seasonline.scheduling_cascade import assess_postponement_knockons

    verdict = assess_postponement_knockons(POSTPONED, (
        KnockOnFixture(2, 10, 100, 300, 8, 1, "2026-09-06", (13,)),
        KnockOnFixture(3, 20, 400, 500, 7, 1, "2026-09-05", (14,)),
        KnockOnFixture(4, 20, 400, 500, 9, 2, "2026-09-12", (11,)),
        KnockOnFixture(5, 20, 400, 500, 9, 2, "2026-09-20", (15,)),
        POSTPONED,
    ), rest_days=2)
    assert [(row.fixture_id, row.reasons, row.days_apart)
            for row in verdict.knock_ons] == [
                (2, ("same_team_rest",), 1),
                (3, ("same_venue_pitch",), 0),
                (4, ("same_official",), 7)]
    assert verdict.notify_team_ids == (100, 200, 300, 400, 500)
    assert verdict.notify_official_ids == (11, 12, 13, 14)
    assert verdict.notify_venue_ids == (7, 8, 9)


def test_rebook_candidates_rank_feasible_least_shift() -> None:
    from seasonline.scheduling_cascade import RebookCandidate, rank_rebook_candidates

    ranking = rank_rebook_candidates(POSTPONED, (
        RebookCandidate("2026-09-06", "15:00", 7, 1, ("venue pitch booked",)),
        RebookCandidate("2026-09-12", "15:00", 7, 1),
        RebookCandidate("2026-09-06", "19:00", 7, 2),
        RebookCandidate("2026-09-06", "15:00", 8, 1),
    ))
    assert [(row.scheduled_on, row.kickoff_at, row.venue_id)
            for row in ranking.ranked] == [
                ("2026-09-06", "15:00", 8), ("2026-09-06", "19:00", 7),
                ("2026-09-12", "15:00", 7), ("2026-09-06", "15:00", 7)]
    assert ranking.feasible_count == 3
    assert ranking.best is not None
    assert ranking.best.scheduled_on == "2026-09-06"
    assert ranking.ok
    hopeless = rank_rebook_candidates(POSTPONED, (
        RebookCandidate("2026-09-06", "15:00", 7, 1, ("rest",)),))
    assert hopeless.best is None
    assert hopeless.blockers == ("no_feasible_slot",)


def test_cascade_rebook_preview_and_apply(repo, setup, db_path, capsys) -> None:
    from tests.factories import cli_json, make_fixture

    postponed_fixture = make_fixture(repo, setup, scheduled_on="2026-09-05",
                                     kickoff_at="15:00", pitch=1)
    make_fixture(repo, setup, scheduled_on="2026-09-12", kickoff_at="15:00",
                 pitch=1, round_number=2)
    cascade_args = ("fixture", "cascade-rebook", "--fixture-id",
                    str(postponed_fixture["id"]), "--horizon-days", "14")
    preview = cli_json(capsys, str(db_path), *cascade_args)
    assert preview["applied"] is False
    assert preview["feasible_count"] >= 1
    assert preview["best"]["scheduled_on"] == "2026-09-06"
    assert preview["notify_team_ids"] == sorted(
        int(team["id"]) for team in setup["teams"])
    applied = cli_json(capsys, str(db_path), *cascade_args, "--apply")
    assert applied["applied"] is True
    assert applied["applied_fixture"]["scheduled_on"] == "2026-09-06"
    stored_fixture = repo.get("fixture", int(postponed_fixture["id"]))
    assert stored_fixture["scheduled_on"] == "2026-09-06"
