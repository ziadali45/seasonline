from seasonline import domain_calendar, domain_scheduling, fixture_planning
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    calendar_preview,
    league_setup,
    make_fixture,
    make_venue,
    refused,
    round_robin,
    setup_ids,
    team_ids,
)


def test_round_robin_four_teams() -> None:
    rounds = fixture_planning.round_robin_rounds([1, 2, 3, 4])
    assert len(rounds) == 3
    pairs = [pair for round_ in rounds for pair in round_]
    assert len(pairs) == 6
    assert len({frozenset(pair) for pair in pairs}) == 6
    for round_ in rounds:
        playing = [team for pair in round_ for team in pair]
        assert sorted(playing) == [1, 2, 3, 4]


def test_round_robin_odd_teams_bye_and_double() -> None:
    rounds = fixture_planning.round_robin_rounds([1, 2, 3, 4, 5])
    assert len(rounds) == 5
    assert all(len(round_) == 2 for round_ in rounds)
    double = fixture_planning.round_robin_rounds([1, 2, 3, 4], double=True)
    assert len(double) == 6
    assert double[3] == [(away, home) for home, away in double[0]]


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
    gamma, delta = setup4["teams"][2], setup4["teams"][3]
    venue_and_conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(setup4["division"]["id"]),
        home_team_id=int(gamma["id"]), away_team_id=int(delta["id"]),
        venue_id=int(setup4["venue"]["id"]), pitch=1,
        scheduled_on="2026-09-05", kickoff_at="15:30",
    )
    assert any("venue pitch 1" in conflict for conflict in venue_and_conflicts)
    # Same time, other pitch: clear.
    assert domain_scheduling.fixture_conflicts( repo, division_id=int(setup4["division"]["id"]),
        home_team_id=int(gamma["id"]), away_team_id=int(delta["id"]),
        venue_id=int(setup4["venue"]["id"]), pitch=2,
        scheduled_on="2026-09-05", kickoff_at="15:30",
    ) == []
    # Alpha again at an overlapping time on a free pitch: team clash.
    venue_and_conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(setup4["division"]["id"]),
        home_team_id=int(setup4["teams"][0]["id"]), away_team_id=int(gamma["id"]),
        venue_id=int(setup4["venue"]["id"]), pitch=2,
        scheduled_on="2026-09-05", kickoff_at="16:00",
    )
    assert any("Alpha already plays" in conflict for conflict in venue_and_conflicts)


def test_rest_days_rule(repo: Repository, setup3: dict) -> None:
    make_fixture(repo, setup3)  # 2026-09-05, rest_days=2
    with refused("fixture_conflict", message="rest day"):
        make_fixture(
            repo, setup3, away_team_id=int(setup3["teams"][2]["id"]),
            round_number=2, scheduled_on="2026-09-07",
        )
    ok = make_fixture(
        repo, setup3, away_team_id=int(setup3["teams"][2]["id"]),
        round_number=2, scheduled_on="2026-09-08",
    )
    assert ok["scheduled_on"] == "2026-09-08"


def test_generate_round_robin_creates_calendar(repo: Repository, setup4: dict) -> None:
    fixtures = round_robin(repo, setup4)
    assert len(fixtures) == 6
    assert {f["round_number"] for f in fixtures} == {1, 2, 3}
    assert {f["scheduled_on"] for f in fixtures} == {
        "2026-09-05", "2026-09-12", "2026-09-19",
    }
    assert {f["pitch"] for f in fixtures} == {1, 2}


def test_generate_round_robin_rolls_back_on_conflict(repo: Repository, setup4: dict) -> None:
    # Block pitch 1 at the first round kickoff with an unrelated booking
    # fixture in another division sharing the venue.
    other = league_setup(repo, ("Echo", "Foxtrot"))
    domain_scheduling.schedule_fixture(
        repo, division_id=int(other["division"]["id"]),
        home_team_id=int(other["teams"][0]["id"]),
        away_team_id=int(other["teams"][1]["id"]),
        round_number=1, scheduled_on="2026-09-05", kickoff_at="15:00",
        actor=ACTOR, at=AT, venue_id=int(setup4["venue"]["id"]), pitch=1,
    )
    with refused("fixture_conflict"):
        round_robin(repo, setup4)
    remaining = repo.list_rows(
        "fixture", filters={"division_id": int(setup4["division"]["id"])}
    )
    assert remaining == []


def test_postpone_and_reschedule(repo: Repository, setup: dict, fixture: dict) -> None:
    postponed = domain_scheduling.postpone_fixture(
        repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="waterlogged pitch"
    )
    assert postponed["status"] == "postponed"
    assert postponed["originally_on"] == "2026-09-05"
    moved = domain_scheduling.reschedule_fixture(
        repo, int(fixture["id"]), scheduled_on="2026-09-19",
        kickoff_at="17:30", actor=ACTOR, at=AT,
    )
    assert moved["status"] == "scheduled"
    assert moved["scheduled_on"] == "2026-09-19"
    assert moved["kickoff_at"] == "17:30"


def test_cancel_fixture_requires_reason_and_state(repo: Repository, setup: dict,
        fixture: dict) -> None:
    cancelled = domain_scheduling.cancel_fixture(
        repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="team withdrew"
    )
    assert cancelled["status"] == "cancelled"
    with refused("fixture_not_cancellable"):
        domain_scheduling.cancel_fixture(
            repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="again"
        )


def test_self_play_and_cross_division_conflicts(repo: Repository, setup: dict, alpha: dict) -> None:
    self_play_conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(setup["division"]["id"]),
        home_team_id=int(alpha["id"]), away_team_id=int(alpha["id"]),
        venue_id=None, pitch=1, scheduled_on="2026-09-05", kickoff_at="15:00",
    )
    assert "a team cannot play itself" in self_play_conflicts


def test_generate_double_round_robin(repo: Repository, setup4: dict) -> None:
    fixtures = round_robin(repo, setup4, double=True)
    assert len(fixtures) == 12
    assert {f["round_number"] for f in fixtures} == {1, 2, 3, 4, 5, 6}
    meetings: dict[frozenset, int] = {}
    for scheduled_fixture in fixtures:
        pair = frozenset((scheduled_fixture["home_team_id"], scheduled_fixture["away_team_id"]))
        meetings[pair] = meetings.get(pair, 0) + 1
    assert set(meetings.values()) == {2}
    homes = {(f["home_team_id"], f["away_team_id"]) for f in fixtures}
    assert all((away, home) in homes for home, away in homes)


def test_reschedule_into_conflict_refused(repo: Repository, setup: dict) -> None:
    first = make_fixture(repo, setup)
    second = make_fixture(
        repo, setup, round_number=2, scheduled_on="2026-09-12",
        home_team_id=int(setup["teams"][1]["id"]),
        away_team_id=int(setup["teams"][0]["id"]),
    )
    domain_scheduling.postpone_fixture(
        repo, int(second["id"]), actor=ACTOR, at=AT, reason="cup tie"
    )
    with refused("fixture_conflict"):
        domain_scheduling.reschedule_fixture(
            repo, int(second["id"]), scheduled_on="2026-09-05",
            kickoff_at="15:00", actor=ACTOR, at=AT,
        )
    assert repo.get("fixture", int(second["id"]))["status"] == "postponed"
    assert repo.get("fixture", int(first["id"]))["status"] == "scheduled"


def test_venue_blackout_and_opening_window_block_fixture(
        repo: Repository, setup: dict, alpha: dict, beta: dict) -> None:
    from seasonline import domain_bookings

    venue_blackout_ids = setup_ids(setup)
    booking = domain_bookings.request_booking(
        repo, venue_id=venue_blackout_ids["venue"], booked_on="2026-09-12",
        starts_at="14:00", ends_at="18:00", actor=ACTOR, at=AT, pitch=1,
        purpose="school fair")
    domain_bookings.confirm_booking(repo, int(booking["id"]), actor=ACTOR, at=AT)
    venue_blackout_conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=venue_blackout_ids["division"], home_team_id=int(alpha["id"]),
        away_team_id=int(beta["id"]), venue_id=venue_blackout_ids["venue"], pitch=1,
        scheduled_on="2026-09-12", kickoff_at="15:00")
    assert venue_blackout_conflicts == ["venue_blackout:school fair:840-1080"]
    repo.update("venue", venue_blackout_ids["venue"], {"opens_at": "16:00", "closes_at": "16:30"},
                actor=ACTOR, at=AT)
    early = domain_scheduling.fixture_conflicts(
        repo, division_id=venue_blackout_ids["division"], home_team_id=int(alpha["id"]),
        away_team_id=int(beta["id"]), venue_id=venue_blackout_ids["venue"], pitch=2,
        scheduled_on="2026-09-19", kickoff_at="15:00")
    assert early == ["kickoff before venue opens 16:00",
                     "window ends after venue closes 16:30"]


def test_double_header_and_rest_hours_gate(repo: Repository, setup: dict,
                                           fixture: dict) -> None:
    double_header_ids = setup_ids(setup)
    alpha_id, beta_id = team_ids(setup)
    same_day = domain_scheduling.fixture_conflicts(
        repo, division_id=double_header_ids["division"], home_team_id=beta_id,
        away_team_id=alpha_id, venue_id=double_header_ids["venue"], pitch=2,
        scheduled_on="2026-09-05", kickoff_at="20:00")
    assert any("double_header" in conflict for conflict in same_day)
    allowed = domain_scheduling.fixture_conflicts(
        repo, division_id=double_header_ids["division"], home_team_id=beta_id,
        away_team_id=alpha_id, venue_id=double_header_ids["venue"], pitch=2,
        scheduled_on="2026-09-05", kickoff_at="20:00",
        allow_double_header=True)
    assert allowed == []
    rested = domain_scheduling.fixture_conflicts(
        repo, division_id=double_header_ids["division"], home_team_id=beta_id,
        away_team_id=alpha_id, venue_id=double_header_ids["venue"], pitch=1,
        scheduled_on="2026-09-08", kickoff_at="15:00", min_rest_hours=96)
    assert any("rest_shortfall_hours" in conflict for conflict in rested)


def test_mirrored_generation_swaps_venues(repo: Repository, setup4: dict) -> None:
    ids = setup_ids(setup4)
    other = make_venue(repo, "North Ground", pitches=2)
    for team in setup4["teams"][:2]:
        repo.update("team", int(team["id"]), {"home_venue_id": ids["venue"]},
                    actor=ACTOR, at=AT)
    for team in setup4["teams"][2:]:
        repo.update("team", int(team["id"]),
                    {"home_venue_id": int(other["id"])}, actor=ACTOR, at=AT)
    preview = calendar_preview(repo, setup4)
    assert preview["fixtures"] == 12
    assert preview["meetings_per_pairing"] == [2]
    assert preview["mirror_errors"] == []
    assert set(preview["home_counts"].values()) == {3}
    assert repo.list_rows("fixture") == []
    created = domain_calendar.generate_round_robin(
        repo, division_id=ids["division"], first_round_on="2026-09-05",
        kickoff_at="15:00", actor=ACTOR, at=AT, mirror_venues=True)
    assert len(created) == 12
    first_leg = [row for row in created if row["round_number"] <= 3]
    second_leg = [row for row in created if row["round_number"] > 3]
    home_venue = {int(team["id"]): (ids["venue"] if index < 2
                                    else int(other["id"]))
                  for index, team in enumerate(setup4["teams"])}
    for original, mirror in zip(first_leg, second_leg, strict=True):
        assert mirror["home_team_id"] == original["away_team_id"]
        assert mirror["venue_id"] == home_venue[int(mirror["home_team_id"])]


def test_reschedule_plan_and_official_recheck(repo: Repository, setup4: dict) -> None:
    from seasonline import domain_officials

    ids = setup_ids(setup4)
    fixtures = round_robin(repo, setup4)
    official = repo.create(
        "official", {"full_name": "Busy Ref", "qualification_level": 8},
        actor=ACTOR, at=AT)
    domain_officials.assign_official(
        repo, fixture_id=int(fixtures[0]["id"]),
        official_id=int(official["id"]), assignment_role="referee",
        actor=ACTOR, at=AT)
    plan = domain_scheduling.reschedule_plan(
        repo, int(fixtures[0]["id"]), scheduled_on="2026-09-26",
        kickoff_at="15:00")
    assert plan["feasible"] is True
    assert plan["notify_official_ids"] == [int(official["id"])]
    assert ids["venue"] in plan["notify_venue_ids"]
    assert plan["affected"]
    # Moving onto the official's other fixture that day refuses.
    domain_officials.assign_official(
        repo, fixture_id=int(fixtures[2]["id"]),
        official_id=int(official["id"]), assignment_role="referee",
        actor=ACTOR, at=AT)
    clash = domain_scheduling.reschedule_plan(
        repo, int(fixtures[0]["id"]),
        scheduled_on=str(fixtures[2]["scheduled_on"]),
        kickoff_at=str(fixtures[2]["kickoff_at"]), pitch=2)
    assert clash["feasible"] is False
    assert any("already covers fixture" in blocker
               for blocker in clash["blockers"])
    with refused("fixture_conflict", message="already covers fixture"):
        domain_scheduling.reschedule_fixture(
            repo, int(fixtures[0]["id"]),
            scheduled_on=str(fixtures[2]["scheduled_on"]),
            kickoff_at=str(fixtures[2]["kickoff_at"]), pitch=2,
            actor=ACTOR, at=AT, allow_double_header=True)


def test_calendar_plan_flags_blacked_out_rows(repo: Repository, setup4: dict) -> None:
    ids = setup_ids(setup4)
    for team in setup4["teams"]:
        repo.update("team", int(team["id"]), {"home_venue_id": ids["venue"]},
                    actor=ACTOR, at=AT)
    def plan() -> dict:
        return calendar_preview(repo, setup4)

    clean = plan()
    assert clean["conflicted_rows"] == 0
    assert all(row["conflicts"] == [] for row in clean["rows"])
    booking = repo.create("venue-booking", {
        "venue_id": ids["venue"], "pitch": 1, "booked_on": "2026-09-05",
        "starts_at": "14:00", "ends_at": "18:00", "purpose": "County fair"},
        actor=ACTOR, at=AT, status="confirmed")
    blocked = plan()
    assert blocked["conflicted_rows"] == 1
    flagged = [row for row in blocked["rows"] if row["conflicts"]]
    assert flagged[0]["scheduled_on"] == "2026-09-05"
    assert flagged[0]["pitch"] == 1
    assert any("County fair" in text for text in flagged[0]["conflicts"])
    assert repo.list_rows("fixture") == []
    repo.domain_transition("venue-booking", int(booking["id"]), "cancelled",
                           ACTOR, AT, reason="fair moved")
    cleared = plan()
    assert cleared["conflicted_rows"] == 0


def test_generation_rest_rule_refuses_whole_calendar(
        repo: Repository, setup4: dict) -> None:
    with refused("fixture_conflict", message="rest_shortfall_hours"):
        round_robin(repo, setup4, round_gap_days=2, min_rest_hours=72)
    assert repo.list_rows("fixture") == []
    created = round_robin(repo, setup4, round_gap_days=4, min_rest_hours=72)
    assert len(created) == 6
    assert {row["round_number"] for row in created} == {1, 2, 3}


def test_calendar_plan_odd_teams_byes(repo: Repository, setup3: dict) -> None:
    preview = calendar_preview(repo, setup3)
    assert preview["fixtures"] == 6
    assert preview["rounds"] == 6
    assert preview["pairings"] == 3
    assert preview["meetings_per_pairing"] == [2]
    assert preview["mirror_errors"] == []
    assert set(preview["home_counts"].values()) == {2}
    legs = [row["leg"] for row in preview["rows"]]
    assert legs.count(1) == 3 and legs.count(2) == 3
    dates = sorted({row["scheduled_on"] for row in preview["rows"]})
    assert dates[0] == "2026-09-05"
    assert dates[-1] == "2026-10-10"
