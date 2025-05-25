"""Live integrity boards over a seeded season."""

from seasonline.integrity_adapters import season_result_patterns
from seasonline.repository import Repository
from tests.factories import board_lines, make_fixture, record_event, record_result, refused


def test_result_patterns_over_seeded_season(repo: Repository, setup: dict) -> None:
    watch_fixture = make_fixture(repo, setup)
    record_result(repo, watch_fixture, 6, 0, home_half_score=2, away_half_score=0)
    record_event(repo, watch_fixture, setup["teams"][0], "goal", 80)
    watch_board = season_result_patterns(repo, int(setup["season"]["id"]),
                                         as_of="2026-09-06")
    assert watch_board["fixtures"] == 1 and watch_board["flagged"] == 1
    watch_line = board_lines(watch_board)[0]
    assert watch_line["flags"] == ["blowout"]
    assert watch_line["margin"] == 6 and watch_line["late_goals"] == 1
    assert watch_line["half_recorded"] is True
    assert watch_board["blowout_margin"] == 4 and watch_board["outlier_bp"] == 20000


def test_result_patterns_empty_season(repo: Repository, setup: dict) -> None:
    watch_board = season_result_patterns(repo, int(setup["season"]["id"]),
                                         as_of="2026-09-06")
    assert watch_board["fixtures"] == 0 and watch_board["lines"] == []


def test_official_pairings_over_seeded_season(repo: Repository, setup: dict,
                                              official: dict) -> None:
    from seasonline.integrity_adapters import season_official_pairings
    from tests.factories import assign_official

    watch_fixture = make_fixture(repo, setup)
    assign_official(repo, watch_fixture, official)
    watch_board = season_official_pairings(repo, int(setup["season"]["id"]),
                                           as_of="2026-09-06")
    assert watch_board["pairings"] == 2 and watch_board["flagged"] == 0
    watch_lines = board_lines(watch_board)
    assert {row["club"] for row in watch_lines} == {
        setup["teams"][0]["name"], setup["teams"][1]["name"]}
    assert all(row["appointments"] == 1 and row["official_total"] == 2
               for row in watch_lines)
    watch_empty = season_official_pairings(repo, int(setup["season"]["id"]),
                                           as_of="2026-09-01")
    assert watch_empty["pairings"] == 0 and watch_empty["lines"] == []


def test_discipline_anomalies_over_seeded_season(repo: Repository, setup: dict) -> None:
    from seasonline.integrity_adapters import season_discipline_anomalies
    from tests.factories import make_case, make_player

    watch_player = make_player(repo, "Case Player")
    for _ in range(3):
        make_case(repo, watch_player, setup["teams"][0])
    watch_board = season_discipline_anomalies(repo, int(setup["season"]["id"]),
                                              as_of="2026-09-06")
    assert watch_board["clubs"] == 2 and watch_board["officials"] == []
    watch_alpha = board_lines(watch_board)[0]
    assert watch_alpha["subject"] == setup["teams"][0]["name"]
    assert watch_alpha["cases"] == 3 and watch_alpha["open"] == 3
    assert "open_backlog" in watch_alpha["flags"]


def test_movement_patterns_over_seeded_season(repo: Repository, setup: dict) -> None:
    from seasonline.integrity_adapters import season_movement_patterns

    make_fixture(repo, setup)
    watch_board = season_movement_patterns(repo, int(setup["season"]["id"]),
                                           as_of="2026-09-06")
    assert watch_board["clubs"] == 2 and watch_board["flagged"] == 0
    assert all(row["fixtures"] == 1 and row["disrupted"] == 0
               for row in board_lines(watch_board))
    watch_empty = season_movement_patterns(repo, int(setup["season"]["id"]),
                                           as_of="2026-09-01")
    assert watch_empty["clubs"] == 0 and watch_empty["lines"] == []


def test_conflict_register_over_seeded_season(repo: Repository, setup: dict,
                                              official: dict) -> None:
    from seasonline.integrity_adapters import season_conflict_register

    watch_board = season_conflict_register(repo, int(setup["season"]["id"]),
                                           as_of="2026-09-06",
                                           declared_declarations=1)
    assert watch_board["officials"] == 1 and watch_board["flagged"] == 0
    assert watch_board["coverage_basis_points"] == 10000
    assert watch_board["coverage_verdict"] == "complete"
    assert watch_board["declarations_basis"] == "declared_not_stored"
    assert board_lines(watch_board)[0]["official"] == official["full_name"]


def test_integrity_triage_composes_cases_and_flags(repo: Repository, setup: dict,
                                                   official: dict) -> None:
    from seasonline.integrity_views import season_integrity_triage
    from tests.factories import make_case, make_player

    watch_fixture = make_fixture(repo, setup)
    record_result(repo, watch_fixture, 6, 0, home_half_score=2, away_half_score=0)
    make_case(repo, make_player(repo, "Queue Player"), setup["teams"][0])
    watch_board = season_integrity_triage(repo, int(setup["season"]["id"]),
                                          as_of="2026-09-06")
    watch_kinds = {row["kind"] for row in board_lines(watch_board)}
    assert "result_pattern" in watch_kinds and "discipline_case" in watch_kinds
    watch_scores = [row["score"] for row in board_lines(watch_board)]
    assert watch_scores == sorted(watch_scores, reverse=True)
    assert watch_board["items"] == len(watch_scores)
