"""Rebooking cascade: displaced league fixtures find clean dates."""

from datetime import date, timedelta

from seasonline.cup_planning import CupFixtureSlot
from seasonline.cup_rebooking import LeagueFixture, rebooking_plan
from seasonline.errors import InputError
from tests.factories import assert_refusals

SAT = date(2026, 9, 5)


def _slot(team: int, competition: str, offset: int) -> CupFixtureSlot:
    return CupFixtureSlot(team, competition, SAT + timedelta(days=offset))


def test_displaced_fixture_rebooks_after_buffer() -> None:
    fixtures = [LeagueFixture(1, 10, 20, SAT)]
    slots = [_slot(10, "league", 0), _slot(20, "league", 0),
             _slot(10, "cup", 2)]
    lines = rebooking_plan(fixtures, slots, min_gap_days=3)
    assert lines[0].rebook_status == "rebooked"
    # Cup on +2 blocks candidates within 3 days: earliest clean is +6.
    assert lines[0].rebook_proposed_on == SAT + timedelta(days=6)
    assert lines[0].rebook_delay_days == 6
    assert lines[0].rebook_cup_on == SAT + timedelta(days=2)


def test_stands_and_no_slot() -> None:
    fixtures = [LeagueFixture(1, 10, 20, SAT),
                LeagueFixture(2, 30, 40, SAT)]
    slots = [_slot(10, "league", 0), _slot(30, "cup", 0),
             *[_slot(30, "league", offset) for offset in range(0, 30, 2)]]
    lines = rebooking_plan(fixtures, slots, min_gap_days=3,
                           horizon_days=14)
    by_id = {line.rebook_fixture_id: line for line in lines}
    assert by_id[1].rebook_status == "stands"
    assert by_id[1].rebook_proposed_on is None
    assert by_id[2].rebook_status == "no_slot"
    assert by_id[2].rebook_delay_days == 0


def test_cascade_reservations_do_not_collide() -> None:
    fixtures = [LeagueFixture(1, 10, 20, SAT),
                LeagueFixture(2, 10, 30, SAT + timedelta(days=1))]
    slots = [_slot(10, "cup", 0)]
    lines = rebooking_plan(fixtures, slots, min_gap_days=2)
    proposed = [line.rebook_proposed_on for line in lines]
    assert proposed[0] == SAT + timedelta(days=3)
    # Second fixture cannot land within 2 days of the reservation.
    assert proposed[1] == SAT + timedelta(days=6)


def test_rebooking_refusals() -> None:
    fixture = LeagueFixture(1, 10, 20, SAT)
    cases = (
        ("rebook_fixtures_empty", lambda: rebooking_plan([], [])),
        ("rebook_fixture_self",
         lambda: rebooking_plan([LeagueFixture(1, 10, 10, SAT)], [])),
        ("rebook_fixture_duplicate",
         lambda: rebooking_plan([fixture, fixture], [])),
        ("rebook_gap", lambda: rebooking_plan([fixture], [],
                                              min_gap_days=15)),
        ("rebook_horizon", lambda: rebooking_plan([fixture], [],
                                                  horizon_days=0)),
    )
    assert_refusals(cases, InputError)


def test_season_cup_displacement_board(repo, setup) -> None:
    from seasonline.competition_adapters import season_cup_displacement
    from tests.factories import make_division, make_fixture, make_team

    league_fixture = make_fixture(repo, setup)
    cup_division = make_division(repo, int(setup["season"]["id"]),
                                 name="Cup", tier=1)
    cup_alpha = make_team(repo, int(cup_division["id"]), "Alpha Cup",
                          club_name="Alpha")
    cup_beta = make_team(repo, int(cup_division["id"]), "Beta Cup",
                         club_name="Beta")
    make_fixture(repo, setup, division_id=int(cup_division["id"]),
                 home_team_id=int(cup_alpha["id"]),
                 away_team_id=int(cup_beta["id"]),
                 scheduled_on="2026-09-07", round_number=1)
    board = season_cup_displacement(
        repo, int(setup["season"]["id"]), as_of="2026-09-01")
    assert board["league_fixtures"] == 1
    assert board["displaced"] == 1
    assert board["rebooked"] == 1
    line = board["fixtures"][0]
    assert line["fixture_id"] == int(league_fixture["id"])
    assert line["home_club"] == "Alpha"
    assert line["cup_on"] == "2026-09-07"
    assert line["proposed_on"] == "2026-09-11"
    assert line["delay_days"] == 6


def test_cup_displacement_cli_verb(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    payload = cli_json(capsys, demo_db, "season", "cup-displacement",
                       "--season-id", "1", "--as-of", "2026-09-01")
    assert payload["league_fixtures"] >= 1
    assert payload["displaced"] == payload["rebooked"] + payload["no_slot"]


def test_displacement_summary_by_division() -> None:
    from seasonline.competition_adapters import _displacement_summary

    lines = [
        {"division": "Premier", "status": "rebooked", "delay_days": 6},
        {"division": "Premier", "status": "stands", "delay_days": 0},
        {"division": "Championship", "status": "no_slot",
         "delay_days": 0},
        {"division": "Championship", "status": "rebooked",
         "delay_days": 13},
    ]
    summary = _displacement_summary(lines)
    assert summary["league_fixtures"] == 4
    assert summary["displaced"] == 3
    assert summary["worst_delay_days"] == 13
    by_division = {row["division"]: row for row in summary["divisions"]}
    assert by_division["Premier"]["displaced"] == 1
    assert by_division["Championship"]["no_slot"] == 1
    assert by_division["Championship"]["worst_delay_days"] == 13


def test_displacement_buffer_boundary_is_inclusive() -> None:
    boundary_fixture = LeagueFixture(11, 110, 120, SAT)
    edge_slots = [_slot(110, "league", 0), _slot(120, "league", 0),
                  _slot(120, "cup", 3)]
    edge_lines = rebooking_plan([boundary_fixture], edge_slots, min_gap_days=3)
    assert edge_lines[0].rebook_status == "rebooked"
    assert edge_lines[0].rebook_cup_on == SAT + timedelta(days=3)
    assert edge_lines[0].rebook_proposed_on == SAT + timedelta(days=7)
    clear_slots = [_slot(110, "league", 0), _slot(120, "league", 0),
                   _slot(120, "cup", 4)]
    clear_lines = rebooking_plan([boundary_fixture], clear_slots, min_gap_days=3)
    assert clear_lines[0].rebook_status == "stands"
    assert clear_lines[0].rebook_cup_on is None
    assert clear_lines[0].rebook_delay_days == 0


def test_same_day_cup_tie_displaces_home_fixture() -> None:
    clash_fixture = LeagueFixture(12, 130, 140, SAT)
    clash_slots = [_slot(130, "league", 0), _slot(140, "league", 0),
                   _slot(130, "cup", 0)]
    clash_lines = rebooking_plan([clash_fixture], clash_slots,
                                 min_gap_days=2)
    assert clash_lines[0].rebook_status == "rebooked"
    assert clash_lines[0].rebook_cup_on == SAT
    assert clash_lines[0].rebook_proposed_on == SAT + timedelta(days=3)
    assert clash_lines[0].rebook_delay_days == 3
    zero_gap_lines = rebooking_plan([clash_fixture], clash_slots,
                                    min_gap_days=0)
    assert zero_gap_lines[0].rebook_status == "rebooked"
    assert zero_gap_lines[0].rebook_proposed_on == SAT + timedelta(days=1)


def test_rebooking_horizon_boundary() -> None:
    horizon_fixture = LeagueFixture(13, 150, 160, SAT)
    packed_slots = [_slot(150, "league", 0), _slot(150, "cup", 1),
                    *[_slot(150, "league", offset)
                      for offset in range(4, 40, 4)]]
    wide_lines = rebooking_plan([horizon_fixture], packed_slots,
                                min_gap_days=1, horizon_days=42)
    assert wide_lines[0].rebook_status == "rebooked"
    narrow_lines = rebooking_plan([horizon_fixture], packed_slots,
                                  min_gap_days=1, horizon_days=2)
    assert narrow_lines[0].rebook_status == "no_slot"
    assert narrow_lines[0].rebook_proposed_on is None
    assert narrow_lines[0].rebook_cup_on == SAT + timedelta(days=1)


def test_rebooking_competition_name_refusals() -> None:
    named_fixture = LeagueFixture(14, 170, 180, SAT)
    name_cases = (
        ("rebook_competition_names", lambda: rebooking_plan([named_fixture], [],
                                cup_competition="league")),
        ("rebook_competition_names", lambda: rebooking_plan([named_fixture], [],
                                cup_competition="  ")),
        ("rebook_competition_names", lambda: rebooking_plan([named_fixture], [],
                                league_competition="")),
        ("rebook_gap",
         lambda: rebooking_plan([named_fixture], [], min_gap_days=-1)),
        ("rebook_horizon",
         lambda: rebooking_plan([named_fixture], [], horizon_days=121)),
    )
    assert_refusals(name_cases, InputError)
    trophy_slots = [_slot(170, "Trophy", 1), _slot(170, "league", 0)]
    trophy_lines = rebooking_plan([named_fixture], trophy_slots,
                                   cup_competition="Trophy", min_gap_days=3)
    assert trophy_lines[0].rebook_status == "rebooked"
    assert trophy_lines[0].rebook_proposed_on == SAT + timedelta(days=5)


def test_displacement_board_second_division_stands(repo, setup) -> None:
    from seasonline.competition_adapters import season_cup_displacement
    from tests.factories import make_division, make_fixture, make_team

    make_fixture(repo, setup)  # Premier opener
    reserve_division = make_division(repo, int(setup["season"]["id"]),
                                     name="Reserve", tier=2)  # second league division
    reserve_home = make_team(repo, int(reserve_division["id"]),
                             "Gamma Reserves", club_name="Gamma")
    reserve_away = make_team(repo, int(reserve_division["id"]),
                             "Delta Reserves", club_name="Delta")
    reserve_fixture = make_fixture(
        repo, setup, division_id=int(reserve_division["id"]),
        home_team_id=int(reserve_home["id"]),
        away_team_id=int(reserve_away["id"]),
        scheduled_on="2026-09-06", round_number=1)
    multi_board = season_cup_displacement(
        repo, int(setup["season"]["id"]), as_of="2026-09-01", min_gap_days=3)
    assert multi_board["league_fixtures"] == 2
    assert multi_board["displaced"] == 0
    assert multi_board["rebooked"] == 0
    assert multi_board["no_slot"] == 0
    reserve_line = next(line for line in multi_board["fixtures"]
                        if line["fixture_id"] == int(reserve_fixture["id"]))
    assert reserve_line["division"] == "Reserve"
    assert reserve_line["status"] == "stands"
    assert reserve_line["home_club"] == "Gamma"
    assert reserve_line["away_club"] == "Delta"
    assert reserve_line["proposed_on"] is None
    division_names = {row["division"] for row in multi_board["divisions"]}
    assert division_names == {"Premier", "Reserve"}
