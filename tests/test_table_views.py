"""Computed table views over stored results: tied groups and friends."""

from __future__ import annotations

from seasonline import domain_scheduling, table_audit, table_views
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, division_id, record_result, refused


def _play(repo: Repository, setup: dict, home: int, away: int,
          home_score: int, away_score: int, on: str, round_number: int) -> None:
    fixture = domain_scheduling.schedule_fixture(
        repo, division_id=division_id(setup),
        home_team_id=int(setup["teams"][home]["id"]),
        away_team_id=int(setup["teams"][away]["id"]),
        round_number=round_number, scheduled_on=on, kickoff_at="15:00",
        actor=ACTOR, at=AT, venue_id=int(setup["venue"]["id"]), pitch=1)
    record_result(repo, fixture, home_score, away_score, recorded_on=on)


def test_tied_groups_three_way_mini_table(repo: Repository, setup4: dict) -> None:
    # Alpha/Beta/Gamma each win once in the mini-league and beat Delta, so
    # all sit on 6 points; mini difference orders Alpha (+1), Gamma (0),
    # Beta (-1) even though Beta's 5-0 over Delta gives it the best
    # overall difference by far.
    _play(repo, setup4, 0, 1, 2, 0, "2026-09-05", 1)
    _play(repo, setup4, 1, 2, 1, 0, "2026-09-12", 2)
    _play(repo, setup4, 2, 0, 1, 0, "2026-09-19", 3)
    _play(repo, setup4, 0, 3, 1, 0, "2026-09-26", 4)
    _play(repo, setup4, 1, 3, 5, 0, "2026-10-03", 5)
    _play(repo, setup4, 2, 3, 1, 0, "2026-10-10", 6)
    view = table_views.division_tied_groups(
        repo, division_id(setup4), as_of="2026-10-31")
    assert view["tied_group_count"] == 1
    group = view["groups"][0]
    assert (group["points"], group["teams"], group["positions"],
            group["matches_between"]) == (6, ["Alpha", "Gamma", "Beta"], [1, 2, 3], 3)
    assert [(line["team"], line["mini_played"], line["mini_won"],
             line["mini_lost"], line["mini_scored"], line["mini_conceded"],
             line["mini_difference"], line["mini_points"],
             line["separated_from_next_by"]) for line in group["mini_table"]] == [
        ("Alpha", 2, 1, 1, 2, 1, 1, 3, "head_to_head_difference"),
        ("Gamma", 2, 1, 1, 1, 1, 0, 3, "head_to_head_difference"),
        ("Beta", 2, 1, 1, 1, 2, -1, 3, None),
    ]
    beta = group["mini_table"][2]
    assert beta["overall_difference"] == 4  # best overall, still third


def test_tied_groups_none_when_points_differ(repo: Repository, setup: dict,
                                             fixture: dict) -> None:
    record_result(repo, fixture, 3, 1)
    view = table_views.division_tied_groups(
        repo, division_id(setup), as_of="2026-09-30")
    assert view == {"division_id": division_id(setup),
                    "division": "Premier", "as_of": "2026-09-30",
                    "tied_group_count": 0, "groups": []}
    with refused("not_found", message="division 999"):
        table_views.division_tied_groups(repo, 999, as_of="2026-09-30")


def test_form_splits_home_away_window_and_streaks(repo: Repository,
                                                  setup4: dict) -> None:
    # Alpha: W home, D away, W home, L away, W home, W away.
    _play(repo, setup4, 0, 1, 2, 0, "2026-09-05", 1)
    _play(repo, setup4, 2, 0, 1, 1, "2026-09-12", 2)
    _play(repo, setup4, 0, 3, 3, 1, "2026-09-19", 3)
    _play(repo, setup4, 1, 0, 1, 0, "2026-09-26", 4)
    _play(repo, setup4, 0, 2, 1, 0, "2026-10-03", 5)
    _play(repo, setup4, 3, 0, 0, 2, "2026-10-10", 6)
    view = table_views.team_form_splits(
        repo, int(setup4["teams"][0]["id"]), as_of="2026-10-31", window=4)
    splits = {row["split"]: row for row in view["splits"]}
    assert (splits["all"]["played"], splits["all"]["won"], splits["all"]["drawn"],
            splits["all"]["lost"], splits["all"]["points"],
            splits["all"]["form"]) == (6, 4, 1, 1, 13, "WDWLWW")
    assert (splits["home"]["form"], splits["home"]["points"],
            splits["home"]["clean_sheets"]) == ("WWW", 9, 2)
    assert (splits["away"]["form"], splits["away"]["points"],
            splits["away"]["failed_to_score"]) == ("DLW", 4, 1)
    assert (splits["last_4"]["form"], splits["last_4"]["points"],
            splits["last_4"]["scored"], splits["last_4"]["conceded"]) == (
        "WLWW", 9, 6, 2)
    assert view["streaks"] == {"current_kind": "winning", "current_length": 2,
                               "current_unbeaten": 2, "current_winless": 0,
                               "longest_winning": 2, "longest_unbeaten": 3,
                               "longest_winless": 1}
    from seasonline.errors import InputError

    with refused("form_window_range", InputError, message="between 1 and 60"):
        table_views.team_form_splits(repo, int(setup4["teams"][0]["id"]),
                                     as_of="2026-10-31", window=0)


def test_table_audit_deductions_forfeit_and_void(repo: Repository,
                                                 setup4: dict) -> None:
    from seasonline import domain_discipline, domain_results

    _play(repo, setup4, 0, 1, 2, 0, "2026-09-05", 1)
    alpha_result = int(repo.store.scalar_int(
        "SELECT id FROM results ORDER BY id LIMIT 1"))
    domain_results.dispute_result(
        repo, alpha_result, actor=ACTOR, at=AT,
        reason="Beta claim the second goal was offside")
    # Beta forfeits away at Gamma: season forfeit score 0-3 flipped.
    forfeit_fixture = domain_scheduling.schedule_fixture(
        repo, division_id=division_id(setup4),
        home_team_id=int(setup4["teams"][2]["id"]),
        away_team_id=int(setup4["teams"][1]["id"]), round_number=2,
        scheduled_on="2026-09-12", kickoff_at="15:00", actor=ACTOR, at=AT,
        venue_id=int(setup4["venue"]["id"]), pitch=1)
    domain_results.forfeit_fixture(
        repo, int(forfeit_fixture["id"]),
        forfeiting_team_id=int(setup4["teams"][1]["id"]),
        recorded_on="2026-09-12", actor=ACTOR, at=AT, reason="no transport")
    # A voided Delta result is excluded and listed.
    void_fixture = domain_scheduling.schedule_fixture(
        repo, division_id=division_id(setup4),
        home_team_id=int(setup4["teams"][3]["id"]),
        away_team_id=int(setup4["teams"][0]["id"]), round_number=3,
        scheduled_on="2026-09-19", kickoff_at="15:00", actor=ACTOR, at=AT,
        venue_id=int(setup4["venue"]["id"]), pitch=1)
    voided = record_result(repo, void_fixture, 1, 0, recorded_on="2026-09-19")
    domain_results.void_result(repo, int(voided["id"]), actor=ACTOR, at=AT,
                               reason="ineligible scorer, replay ordered")
    # Alpha loses 2 points by decided case; Gamma's 3 are under appeal.
    for team_index, points, appeal in ((0, 2, False), (2, 3, True)):
        case = domain_discipline.report_case(
            repo, offence="ineligible-player", reported_on="2026-09-20",
            actor=ACTOR, at=AT, team_id=int(setup4["teams"][team_index]["id"]))
        domain_discipline.decide_case(
            repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-21",
            matches_banned=0, points_deducted=points)
        if appeal:
            domain_discipline.lodge_appeal(
                repo, int(case["id"]), lodged_on="2026-09-22",
                grounds="player was registered", actor=ACTOR, at=AT)
    audit = table_audit.division_table_audit(
        repo, division_id(setup4), as_of="2026-09-30")
    assert [(item["team"], item["points_deducted"], item["status"],
             item["counts_toward_table"]) for item in audit["deductions"]] == [
        ("Alpha", 2, "decided", True), ("Gamma", 3, "appealed", False)]
    assert audit["deductions_applied_total"] == 2
    assert audit["deductions_reconcile_with_table"] is True
    assert [(item["home_team"], item["away_team"], item["home_score"],
             item["away_score"], item["forfeiting_team"],
             item["score_matches_config"], item["home_points"],
             item["away_points"]) for item in audit["forfeits"]] == [
        ("Gamma", "Beta", 3, 0, "Beta", True, 3, 0)]
    assert audit["forfeit_score_mismatches"] == 0
    assert [(item["fixture_id"], item["home_score"], item["away_score"])
            for item in audit["void_results_excluded"]] == [
        (void_fixture["id"], 1, 0)]
    # Recomputation proof: two counted wins award 6 gross points, the
    # disputed Alpha result still counts, the void one does not, and
    # 6 gross minus Alpha's applied 2 leaves 4 net in the table.
    assert (audit["counted_results"], audit["disputed_results_counted"],
            audit["void_results_excluded_count"]) == (2, 1, 1)
    assert (audit["gross_points_from_results"], audit["net_points_in_table"],
            audit["points_reconcile"]) == (6, 4, True)
    # A draw awards both sides the draw points: gross and net each
    # rise by exactly two, so the proof still reconciles.
    _play(repo, setup4, 3, 1, 1, 1, "2026-09-26", 4)
    redrawn = table_audit.division_table_audit(
        repo, division_id(setup4), as_of="2026-09-30")
    assert (redrawn["counted_results"],
            redrawn["gross_points_from_results"],
            redrawn["net_points_in_table"],
            redrawn["points_reconcile"]) == (3, 8, 6, True)


def test_result_impact_correction_and_void_preview(repo: Repository,
                                                   setup4: dict) -> None:
    from seasonline.errors import InputError

    _play(repo, setup4, 0, 1, 1, 0, "2026-09-05", 1)   # Alpha beat Beta
    _play(repo, setup4, 2, 3, 2, 0, "2026-09-12", 2)   # Gamma beat Delta
    result_id = int(repo.store.scalar_int(
        "SELECT id FROM results ORDER BY id LIMIT 1"))
    corrected = table_audit.result_impact(
        repo, result_id, as_of="2026-09-30", home_score=0, away_score=2)
    assert (corrected["action"], corrected["score_before"],
            corrected["score_after"]) == ("correct", [1, 0], [0, 2])
    moves = {row["team"]: row for row in corrected["movements"]}
    # Beta jumps above Gamma on head-to-head-free difference (both 3 pts,
    # Beta +2, Gamma +2, Beta scored 2 = Gamma 2, name decides: Beta).
    assert (moves["Beta"]["position_before"], moves["Beta"]["position_after"],
            moves["Beta"]["movement"], moves["Beta"]["points_after"]) == (3, 1, 2, 3)
    assert (moves["Alpha"]["position_after"], moves["Alpha"]["points_after"],
            moves["Alpha"]["difference_after"]) == (3, 0, -2)
    voided = table_audit.result_impact(repo, result_id, as_of="2026-09-30",
                                       void=True)
    assert voided["score_after"] is None
    void_moves = {row["team"]: row for row in voided["movements"]}
    assert (void_moves["Gamma"]["position_after"],
            void_moves["Alpha"]["points_after"],
            void_moves["Beta"]["points_after"]) == (1, 0, 0)
    # Preview writes nothing: the stored result still reads 1-0 recorded.
    stored = repo.get("result", result_id)
    assert (stored["home_score"], stored["away_score"], stored["status"]) == (
        1, 0, "recorded")
    for kwargs, code in (({}, "impact_no_change"),
                         ({"home_score": 1, "void": True}, "impact_conflict"),
                         ({"home_score": 1}, "impact_score_pair"),
                         ({"home_score": -1, "away_score": 0},
                          "impact_score_negative")):
        with refused(code, InputError):
            table_audit.result_impact(repo, result_id, as_of="2026-09-30",
                                      **kwargs)
    with refused("impact_before_fixture", message="after 2026-09-01"):
        table_audit.result_impact(repo, result_id, as_of="2026-09-01", void=True)
