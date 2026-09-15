from seasonline import fixture_planning
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    assign_official,
    calendar_preview,
    cancel_fixture,
    confirm_booking,
    fixture_conflicts,
    league_setup,
    make_fixture,
    make_venue,
    postpone_fixture,
    refused,
    request_booking,
    reschedule_fixture,
    reschedule_plan,
    round_robin,
    setup_ids,
    team_ids,
)


def test_round_robin_four_teams() -> None:
    test_rounds = fixture_planning.round_robin_rounds([1, 2, 3, 4])
    assert len(test_rounds) == 3
    test_pairs = [test_pair for test_round_ in test_rounds for test_pair in test_round_]
    assert len(test_pairs) == 6
    assert len({frozenset(test_pair) for test_pair in test_pairs}) == 6
    for test_round_ in test_rounds:
        test_playing = [test_team for test_pair in test_round_ for test_team in test_pair]
        assert sorted(test_playing) == [1, 2, 3, 4]


def test_round_robin_odd_teams_bye_and_double() -> None:
    test_rounds = fixture_planning.round_robin_rounds([1, 2, 3, 4, 5])
    assert len(test_rounds) == 5
    assert all(len(test_round_) == 2 for test_round_ in test_rounds)
    test_double = fixture_planning.round_robin_rounds([1, 2, 3, 4], double=True)
    assert len(test_double) == 6
    assert test_double[3] == [(test_away, test_home) for test_home, test_away in test_double[0]]


def test_round_robin_refuses_bad_input() -> None:
    with refused("round_robin_teams", InputError):
        fixture_planning.round_robin_rounds([1])
    with refused("round_robin_teams", InputError):
        fixture_planning.round_robin_rounds([1, 1, 2])


def test_schedule_fixture_happy_path(repo: Repository, setup: dict, fixture: dict) -> None:
    assert fixture["status"] == "scheduled"
    assert fixture["pitch"] == 1


def test_venue_and_team_overlap_conflicts(repo: Repository, setup4: dict) -> None:
    make_fixture(repo, setup4)
    gamma, test_delta = setup4["teams"][2], setup4["teams"][3]
    venue_and_conflicts = fixture_conflicts(repo, setup4, gamma, test_delta, kickoff_at="15:30")
    assert any("venue_pitch_booked:" in test_conflict for test_conflict in venue_and_conflicts)
    # Same time, other pitch: clear.
    assert fixture_conflicts(repo, setup4, gamma, test_delta, pitch=2, kickoff_at="15:30") == []
    # Alpha again at an overlapping time on a free pitch: team clash.
    venue_and_conflicts = fixture_conflicts(
        repo, setup4, setup4["teams"][0], gamma, pitch=2, kickoff_at="16:00")
    assert any("team_already_plays:" in test_conflict for test_conflict in venue_and_conflicts)


def test_rest_days_rule(repo: Repository, setup3: dict) -> None:
    make_fixture(repo, setup3)  # 2026-09-05, rest_days=2
    with refused("fixture_conflict", message="rest_days_shortfall:"):
        make_fixture(repo, setup3, away_team_id=int(setup3["teams"][2]["id"]),
            round_number=2, scheduled_on="2026-09-07",)
    test_ok = make_fixture(repo, setup3, away_team_id=int(setup3["teams"][2]["id"]),
        round_number=2, scheduled_on="2026-09-08",)
    assert test_ok["scheduled_on"] == "2026-09-08"


def test_generate_round_robin_creates_calendar(repo: Repository, setup4: dict) -> None:
    test_fixtures = round_robin(repo, setup4)
    assert len(test_fixtures) == 6
    assert {f["round_number"] for f in test_fixtures} == {1, 2, 3}
    assert {f["scheduled_on"] for f in test_fixtures} == {"2026-09-05", "2026-09-12", "2026-09-19",
    }
    assert {f["pitch"] for f in test_fixtures} == {1, 2}


def test_generate_round_robin_rolls_back_on_conflict(repo: Repository, setup4: dict) -> None:
    # Block pitch 1 at the first round kickoff with an unrelated booking
    # fixture in another division sharing the venue.
    test_other = league_setup(repo, ("Echo", "Foxtrot"))
    make_fixture(repo, test_other, venue_id=int(setup4["venue"]["id"]))
    with refused("fixture_conflict"):
        round_robin(repo, setup4)
    remaining = repo.list_rows("fixture", filters={"division_id": int(setup4["division"]["id"])}
    )
    assert remaining == []


def test_postpone_and_reschedule(repo: Repository, setup: dict, fixture: dict) -> None:
    test_postponed = postpone_fixture(repo, fixture, "waterlogged pitch")
    assert test_postponed["status"] == "postponed"
    assert test_postponed["originally_on"] == "2026-09-05"
    test_moved = reschedule_fixture(repo, fixture, scheduled_on="2026-09-19", kickoff_at="17:30")
    assert test_moved["status"] == "scheduled"
    assert test_moved["scheduled_on"] == "2026-09-19"
    assert test_moved["kickoff_at"] == "17:30"


def test_cancel_fixture_requires_reason_and_state(repo: Repository, setup: dict,
        fixture: dict) -> None:
    test_cancelled = cancel_fixture(repo, fixture, "team withdrew")
    assert test_cancelled["status"] == "cancelled"
    with refused("fixture_not_cancellable"):
        cancel_fixture(repo, fixture, "again")


def test_self_play_and_cross_division_conflicts(repo: Repository, setup: dict, alpha: dict) -> None:
    test_self_play_conflicts = fixture_conflicts(repo, setup, alpha, alpha, venue_id=None)
    assert "team_plays_itself" in test_self_play_conflicts


def test_generate_double_round_robin(repo: Repository, setup4: dict) -> None:
    test_fixtures = round_robin(repo, setup4, double=True)
    assert len(test_fixtures) == 12
    assert {test_f["round_number"] for test_f in test_fixtures} == {1, 2, 3, 4, 5, 6}
    test_meetings: dict[frozenset, int] = {}
    for scheduled_fixture in test_fixtures:
        pair = frozenset((scheduled_fixture["home_team_id"], scheduled_fixture["away_team_id"]))
        test_meetings[pair] = test_meetings.get(pair, 0) + 1
    assert set(test_meetings.values()) == {2}
    homes = {(test_f["home_team_id"], test_f["away_team_id"]) for test_f in test_fixtures}
    assert all((test_away, test_home) in homes for test_home, test_away in homes)


def test_reschedule_into_conflict_refused(repo: Repository, setup: dict) -> None:
    test_first = make_fixture(repo, setup)
    test_second = make_fixture(repo, setup, round_number=2, scheduled_on="2026-09-12",
        home_team_id=int(setup["teams"][1]["id"]), away_team_id=int(setup["teams"][0]["id"]),)
    postpone_fixture(repo, test_second, "cup tie")
    with refused("fixture_conflict"):
        reschedule_fixture(repo, test_second, scheduled_on="2026-09-05")
    assert repo.get("fixture", int(test_second["id"]))["status"] == "postponed"
    assert repo.get("fixture", int(test_first["id"]))["status"] == "scheduled"


def test_venue_blackout_and_opening_window_block_fixture(
        repo: Repository, setup: dict, alpha: dict, beta: dict) -> None:
    venue_blackout_ids = setup_ids(setup)
    test_booking = request_booking(repo, setup, booked_on="2026-09-12", starts_at="14:00",
        ends_at="18:00", purpose="school fair")
    confirm_booking(repo, test_booking)
    test_venue_blackout_conflicts = fixture_conflicts(
        repo, setup, alpha, beta, scheduled_on="2026-09-12")
    assert test_venue_blackout_conflicts == ["venue_blackout:school fair:840-1080"]
    repo.update("venue", venue_blackout_ids["venue"], {"opens_at": "16:00", "closes_at": "16:30"},
                actor=ACTOR, at=AT)
    early = fixture_conflicts(repo, setup, alpha, beta, pitch=2, scheduled_on="2026-09-19")
    assert early == ["kickoff_before_open:16:00", "window_after_close:16:30"]


def test_double_header_and_rest_hours_gate(repo: Repository, setup: dict, fixture: dict) -> None:
    test_alpha_id, beta_id = team_ids(setup)
    same_day = fixture_conflicts(repo, setup, beta_id, test_alpha_id, pitch=2, kickoff_at="20:00")
    assert any("double_header" in test_conflict for test_conflict in same_day)
    test_allowed = fixture_conflicts(repo, setup, beta_id, test_alpha_id, pitch=2,
                                kickoff_at="20:00", allow_double_header=True)
    assert test_allowed == []
    test_rested = fixture_conflicts(repo, setup, beta_id, test_alpha_id,
                               scheduled_on="2026-09-08", min_rest_hours=96)
    assert any("rest_shortfall_hours" in test_conflict for test_conflict in test_rested)


def test_mirrored_generation_swaps_venues(repo: Repository, setup4: dict) -> None:
    test_mirrored_ids = setup_ids(setup4)
    test_other = make_venue(repo, "North Ground", pitches=2)
    for test_team in setup4["teams"][:2]:
        repo.update("team", int(test_team["id"]),
                    {"home_venue_id": test_mirrored_ids["venue"]}, actor=ACTOR, at=AT)
    for test_team in setup4["teams"][2:]:
        repo.update("team", int(test_team["id"]),
                    {"home_venue_id": int(test_other["id"])}, actor=ACTOR, at=AT)
    test_preview = calendar_preview(repo, setup4)
    assert test_preview["fixtures"] == 12
    assert test_preview["meetings_per_pairing"] == [2]
    assert test_preview["mirror_errors"] == []
    assert set(test_preview["home_counts"].values()) == {3}
    assert repo.list_rows("fixture") == []
    test_created = round_robin(repo, setup4, mirror_venues=True)
    assert len(test_created) == 12
    test_first_leg = [test_row for test_row in test_created if test_row["round_number"] <= 3]
    test_second_leg = [test_row for test_row in test_created if test_row["round_number"] > 3]
    test_home_venue = {int(test_team["id"]): (test_mirrored_ids["venue"] if test_index < 2
                                    else int(test_other["id"]))
                  for test_index, test_team in enumerate(setup4["teams"])}
    for test_original, test_mirror in zip(test_first_leg, test_second_leg, strict=True):
        assert test_mirror["home_team_id"] == test_original["away_team_id"]
        assert test_mirror["venue_id"] == test_home_venue[int(test_mirror["home_team_id"])]


def test_reschedule_plan_and_official_recheck(repo: Repository, setup4: dict) -> None:

    test_recheck_ids = setup_ids(setup4)
    fixtures = round_robin(repo, setup4)
    test_official = repo.create(
        "official", {"full_name": "Busy Ref", "qualification_level": 8}, actor=ACTOR, at=AT)
    assign_official(repo, fixtures[0], test_official)
    test_plan = reschedule_plan(repo, fixtures[0], scheduled_on="2026-09-26")
    assert test_plan["feasible"] is True
    assert test_plan["notify_official_ids"] == [int(test_official["id"])]
    assert test_recheck_ids["venue"] in test_plan["notify_venue_ids"]
    assert test_plan["affected"]
    # Moving onto the official's other fixture that day refuses.
    assign_official(repo, fixtures[2], test_official)
    test_clash = reschedule_plan(repo, fixtures[0], scheduled_on=str(fixtures[2]["scheduled_on"]),
        kickoff_at=str(fixtures[2]["kickoff_at"]), pitch=2)
    assert test_clash["feasible"] is False
    assert any("official_covers_fixture:" in test_blocker
               for test_blocker in test_clash["blockers"])
    with refused("fixture_conflict", message="official_covers_fixture:"):
        reschedule_fixture(repo, fixtures[0],
            scheduled_on=str(fixtures[2]["scheduled_on"]),
            kickoff_at=str(fixtures[2]["kickoff_at"]), pitch=2, allow_double_header=True)


def test_calendar_plan_flags_blacked_out_rows(repo: Repository, setup4: dict) -> None:
    test_blackout_ids = setup_ids(setup4)
    for test_team in setup4["teams"]:
        repo.update("team", int(test_team["id"]),
                    {"home_venue_id": test_blackout_ids["venue"]}, actor=ACTOR, at=AT)
    def plan() -> dict:
        return calendar_preview(repo, setup4)

    test_clean = plan()
    assert test_clean["conflicted_rows"] == 0
    assert all(test_row["conflicts"] == [] for test_row in test_clean["rows"])
    test_booking = repo.create("venue-booking", {
        "venue_id": test_blackout_ids["venue"], "pitch": 1, "booked_on": "2026-09-05",
        "starts_at": "14:00", "ends_at": "18:00", "purpose": "County fair"},
        actor=ACTOR, at=AT, status="confirmed")
    test_blocked = plan()
    assert test_blocked["conflicted_rows"] == 1
    test_flagged = [test_row for test_row in test_blocked["rows"] if test_row["conflicts"]]
    assert test_flagged[0]["scheduled_on"] == "2026-09-05"
    assert test_flagged[0]["pitch"] == 1
    assert any("County fair" in test_text for test_text in test_flagged[0]["conflicts"])
    assert repo.list_rows("fixture") == []
    repo.domain_transition("venue-booking", int(test_booking["id"]), "cancelled",
                           ACTOR, AT, reason="fair moved")
    test_cleared = plan()
    assert test_cleared["conflicted_rows"] == 0


def test_generation_rest_rule_refuses_whole_calendar(repo: Repository, setup4: dict) -> None:
    with refused("fixture_conflict", message="rest_shortfall_hours"):
        round_robin(repo, setup4, round_gap_days=2, min_rest_hours=72)
    assert repo.list_rows("fixture") == []
    test_created = round_robin(repo, setup4, round_gap_days=4, min_rest_hours=72)
    assert len(test_created) == 6
    assert {test_row["round_number"] for test_row in test_created} == {1, 2, 3}


def test_calendar_plan_odd_teams_byes(repo: Repository, setup3: dict) -> None:
    test_preview = calendar_preview(repo, setup3)
    assert test_preview["fixtures"] == 6
    assert test_preview["rounds"] == 6
    assert test_preview["pairings"] == 3
    assert test_preview["meetings_per_pairing"] == [2]
    assert test_preview["mirror_errors"] == []
    assert set(test_preview["home_counts"].values()) == {2}
    test_legs = [test_row["leg"] for test_row in test_preview["rows"]]
    assert test_legs.count(1) == 3 and test_legs.count(2) == 3
    test_dates = sorted({test_row["scheduled_on"] for test_row in test_preview["rows"]})
    assert test_dates[0] == "2026-09-05"
    assert test_dates[-1] == "2026-10-10"


def test_fixture_conflicts_factory_defaults_mirror_make_fixture(
        repo: Repository, setup: dict, alpha: dict, beta: dict) -> None:
    # No fixture yet: the default proposal is clear.
    assert fixture_conflicts(repo, setup, alpha, beta) == []
    make_fixture(repo, setup)
    # The identical proposal now clashes with the fixture just made.
    test_clashes = fixture_conflicts(repo, setup, alpha, beta)
    assert any("venue_pitch_booked:" in test_clash for test_clash in test_clashes)
    assert any("team_already_plays:" in test_clash for test_clash in test_clashes)
    # Ids and rows are interchangeable for the two team arguments.
    test_by_id = fixture_conflicts(repo, setup, int(alpha["id"]), int(beta["id"]))
    assert test_by_id == test_clashes
    # A week later on the same pitch the proposal is clear again.
    assert fixture_conflicts(repo, setup, alpha, beta, scheduled_on="2026-09-12") == []


def test_round_robin_refuses_unknown_division_atomically(repo: Repository, setup4: dict) -> None:
    from seasonline.domain_calendar import generate_round_robin
    from tests.factories import ACTOR, AT, refused

    test_before_fixtures = repo.count("fixture")
    with refused("not_found"):
        generate_round_robin(repo, division_id=4242, first_round_on="2026-09-05",
            kickoff_at="15:00", actor=ACTOR, at=AT)
    assert repo.count("fixture") == test_before_fixtures
    with refused("round_gap", InputError):
        generate_round_robin(repo, division_id=int(setup4["division"]["id"]),
            first_round_on="2026-09-05", kickoff_at="15:00", actor=ACTOR, at=AT, round_gap_days=0)
    assert repo.count("fixture") == test_before_fixtures


def test_cross_midnight_occupancy_clashes(repo: Repository, setup4: dict) -> None:
    make_fixture(repo, setup4, kickoff_at="23:30")
    gamma, delta = setup4["teams"][2], setup4["teams"][3]
    conflicts = fixture_conflicts(repo, setup4, gamma, delta,
                                  scheduled_on="2026-09-06", kickoff_at="00:30")
    assert any("venue_pitch_booked:" in item for item in conflicts)
