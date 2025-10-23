"""Integrity boards: discipline anomaly against the season median."""

from dataclasses import replace

from seasonline.integrity_boards import DisciplineFact, discipline_lines
from tests.factories import refusal_batch


def test_discipline_lines_flag_anomaly_backlog_and_points() -> None:
    watch_board = discipline_lines((DisciplineFact("Alpha", 8, 5, 3, 3, 15000, 10),
        DisciplineFact("Beta", 2, 2, 0, 0, 2000, 10),
        DisciplineFact("Gamma", 1, 1, 0, 0, 0, 10),
        DisciplineFact("Delta", 2, 0, 2, 0, 0, 10),
    ))
    assert [row.disc_subject for row in watch_board] == [
        "Alpha", "Delta", "Beta", "Gamma"]
    watch_alpha = watch_board[0]
    assert watch_alpha.disc_flags == ("case_anomaly", "open_backlog", "points_deducted")
    assert watch_alpha.disc_median_cases == 2
    assert watch_alpha.disc_share_basis_points == 6153
    assert watch_alpha.disc_cases_per_fixture_bp == 8000
    assert watch_board[1].disc_flags == ("open_backlog",)
    assert watch_board[2].disc_verdict == "routine"


def test_discipline_lines_refuse_malformed_facts() -> None:
    watch_fact = DisciplineFact("Alpha", 2, 1, 1)
    with refusal_batch("discipline_lines_refuse_malformed_facts") as case:
        case('watch_discipline_empty', lambda: discipline_lines(()))
        case("watch_discipline_floor",
         lambda: discipline_lines((watch_fact,), min_cases=0))
        case("watch_discipline_multiple",
         lambda: discipline_lines((watch_fact,), anomaly_bp=9999))
        case("watch_discipline_open",
         lambda: discipline_lines((watch_fact,), open_floor=0))
        case("watch_discipline_names",
         lambda: discipline_lines((replace(watch_fact, disc_subject=" "),)))
        case("watch_discipline_duplicate",
         lambda: discipline_lines((watch_fact, watch_fact)))
        case('watch_discipline_counts',
             lambda: discipline_lines((replace(watch_fact, disc_open=5),)))


def test_movement_lines_flag_disruption_and_missing_reason() -> None:
    from seasonline.integrity_boards import MovementFact, movement_lines

    watch_board = movement_lines((MovementFact("Alpha", 10, 2, 2, 0, 3, 1),
        MovementFact("Beta", 10, 1, 0, 0, 1, 0), MovementFact("Gamma", 4, 0, 0, 0, 0, 0),
    ))
    assert [row.move_club for row in watch_board] == ["Alpha", "Beta", "Gamma"]
    watch_alpha = watch_board[0]
    assert watch_alpha.move_flags == (
        "disruption_pattern", "repeat_forfeit", "postponement_reason_missing")
    assert watch_alpha.move_disrupted == 4 and watch_alpha.move_disruption_bp == 4000
    assert watch_board[1].move_verdict == "routine"


def test_movement_lines_refuse_malformed_facts() -> None:
    from seasonline.integrity_boards import MovementFact, movement_lines

    watch_fact = MovementFact("Alpha", 4, 1)
    with refusal_batch("movement_lines_refuse_malformed_facts") as case:
        case('watch_movement_empty', lambda: movement_lines(()))
        case("watch_movement_floor", lambda: movement_lines((watch_fact,), min_disrupted=0))
        case("watch_movement_share", lambda: movement_lines((watch_fact,), disruption_bp=0))
        case("watch_movement_names",
         lambda: movement_lines((replace(watch_fact, move_club=" "),)))
        case("watch_movement_duplicate", lambda: movement_lines((watch_fact, watch_fact)))
        case('watch_movement_counts',
             lambda: movement_lines((replace(watch_fact, move_postponed=5),)))


def test_conflict_lines_flag_affiliated_appointments() -> None:
    from seasonline.integrity_boards import ConflictFact, conflict_lines

    watch_board = conflict_lines((ConflictFact(1, "Ref One", "Alpha", 6, 2),
        ConflictFact(2, "Ref Two", "Beta", 4, 0),
        ConflictFact(3, "Ref Three", None, 9, 0),
    ))
    assert [row.conf_official for row in watch_board] == [
        "Ref One", "Ref Two", "Ref Three"]
    assert watch_board[0].conf_flags == ("affiliated_appointment", "affiliation_declared_on_row")
    assert watch_board[0].conf_verdict == "flagged"
    assert watch_board[1].conf_verdict == "clear"
    assert watch_board[2].conf_flags == ()


def test_declaration_coverage_is_exact_and_uncapped() -> None:
    from seasonline.integrity_boards import declaration_coverage

    assert declaration_coverage(4, 4) == (10000, "complete")
    assert declaration_coverage(4, 1) == (2500, "partial")
    assert declaration_coverage(4, 0) == (0, "none_declared")
    assert declaration_coverage(4, 5) == (12500, "excess_declarations")
    with refusal_batch("declaration_coverage_is_exact_and_uncapped") as case:
        case('watch_declaration_panel', lambda: declaration_coverage(0, 0))
        case('watch_declaration_count', lambda: declaration_coverage(4, -1))


def test_discipline_fine_heavy_leg_and_exact_shares() -> None:
    watch_board = discipline_lines((DisciplineFact("Alpha", 2, 2, 0, 0, 60000, 10),
        DisciplineFact("Beta", 2, 1, 1, 0, 4000, 10),
        DisciplineFact("Gamma", 0, 0, 0, 0, 0, 10),
    ))
    watch_alpha = next(row for row in watch_board if row.disc_subject == "Alpha")
    assert watch_alpha.disc_flags == ("fine_heavy",)
    assert watch_alpha.disc_decided_bp == 10000 and watch_alpha.disc_open_bp == 0
    assert watch_alpha.disc_fine_per_case_cents == 30000
    watch_beta = next(row for row in watch_board if row.disc_subject == "Beta")
    assert watch_beta.disc_flags == ()
    assert watch_beta.disc_decided_bp == 5000 and watch_beta.disc_open_bp == 5000
    assert watch_beta.disc_fine_per_case_cents == 2000
    watch_gamma = next(row for row in watch_board if row.disc_subject == "Gamma")
    assert watch_gamma.disc_fine_per_case_cents is None
    assert watch_gamma.disc_decided_bp == 0 and watch_gamma.disc_share_basis_points == 0
    with refusal_batch("discipline_fine_heavy_leg_and_exact_shares") as case:
        case('watch_discipline_fine',
             lambda: discipline_lines((DisciplineFact('Alpha', 1),), fine_floor_cents=-1))


def test_discipline_shares_never_exceed_whole() -> None:
    watch_facts = tuple(DisciplineFact(f"Club {index}", index + 1, index, 1,
                                       0, 1000 * index, 10)
                        for index in range(6))
    watch_board = discipline_lines(watch_facts, fine_floor_cents=0)
    assert sum(row.disc_share_basis_points for row in watch_board) <= 10000
    for watch_row in watch_board:
        assert watch_row.disc_decided_bp + watch_row.disc_open_bp <= 10000
        assert watch_row.disc_fine_per_case_cents is not None
        assert watch_row.disc_fine_per_case_cents * watch_row.disc_cases \
            <= watch_row.disc_fine_cents


def test_movement_abandoned_leg_and_exact_shares() -> None:
    from seasonline.integrity_boards import MovementFact, movement_lines

    watch_board = movement_lines((MovementFact("Alpha", 10, 1, 0, 1, 1, 0),
        MovementFact("Beta", 10, 0, 1, 0, 0, 0),
        MovementFact("Gamma", 8, 2, 0, 0, 2, 1),
    ))
    watch_by_club = {row.move_club: row for row in watch_board}
    assert watch_by_club["Alpha"].move_flags == ("abandoned_fixture",)
    assert watch_by_club["Alpha"].move_postponed_bp == 1000
    assert watch_by_club["Alpha"].move_reason_missing_bp == 0
    assert watch_by_club["Beta"].move_reason_missing_bp is None
    assert watch_by_club["Beta"].move_forfeited_bp == 1000
    assert watch_by_club["Gamma"].move_reason_missing_bp == 5000
    assert watch_by_club["Gamma"].move_postponed_bp == 2500


def test_movement_board_is_order_independent() -> None:
    from seasonline.integrity_boards import MovementFact, movement_lines

    watch_facts = (MovementFact("Alpha", 10, 2, 2, 0, 3, 1),
                   MovementFact("Beta", 10, 1, 0, 0, 1, 0), MovementFact("Gamma", 4, 0, 0, 1, 0, 0))
    watch_forward = movement_lines(watch_facts)
    watch_reverse = movement_lines(tuple(reversed(watch_facts)))
    assert [row.move_club for row in watch_forward] == \
        [row.move_club for row in watch_reverse]
    assert [row.move_flags for row in watch_forward] == \
        [row.move_flags for row in watch_reverse]


def test_conflict_affiliated_majority_leg_and_share() -> None:
    from seasonline.integrity_boards import ConflictFact, conflict_lines

    watch_board = conflict_lines((ConflictFact(1, "Ref One", "Alpha", 6, 4),
        ConflictFact(2, "Ref Two", "Beta", 6, 3),
        ConflictFact(3, "Ref Three", None, 0, 0),
    ))
    assert watch_board[0].conf_flags == ("affiliated_appointment", "affiliation_declared_on_row",
        "affiliated_majority")
    assert watch_board[0].conf_affiliated_share_bp == 6666
    assert "affiliated_majority" not in watch_board[1].conf_flags
    assert watch_board[1].conf_affiliated_share_bp == 5000
    assert watch_board[2].conf_affiliated_share_bp == 0
    assert watch_board[2].conf_verdict == "clear"
