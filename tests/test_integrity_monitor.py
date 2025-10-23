"""Integrity result facts: validation refuses impossible scorelines."""

from dataclasses import replace
from datetime import date

from seasonline.integrity_monitor import ResultFact, checked_results
from tests.factories import refusal_batch


def result_row(fixture_id: int = 1, **overrides: object) -> ResultFact:
    """One played Premier fixture, Alpha beat Beta 2-1 from 1-0."""
    result_base = ResultFact(res_fixture_id=fixture_id, res_division="Premier",
        res_home="Alpha", res_away="Beta", res_on=date(2026, 9, 5),
        res_status="played", res_home_score=2, res_away_score=1,
        res_home_half=1, res_away_half=0, res_late_home_goals=1,
        res_result_status="verified")
    return result_base._replace(**overrides)


def test_checked_results_sorts_by_date_then_id() -> None:
    watch_later = result_row(2, res_on=date(2026, 9, 12))
    watch_earlier = result_row(3)
    assert [row.res_fixture_id for row in checked_results(
        (watch_later, watch_earlier))] == [3, 2]


def test_checked_results_refuses_malformed_facts() -> None:
    with refusal_batch("checked_results_refuses_malformed_facts") as case:
        case('watch_results_empty', lambda: checked_results(()))
        case("watch_fixture_id", lambda: checked_results((result_row(0),)))
        case("watch_fixture_duplicate",
         lambda: checked_results((result_row(1), result_row(1))))
        case("watch_names_blank", lambda: checked_results((result_row(res_home=" "),)))
        case("watch_club_self", lambda: checked_results((result_row(res_away="Alpha"),)))
        case("watch_score_partial",
         lambda: checked_results((result_row(res_away_score=None),)))
        case("watch_score_negative",
         lambda: checked_results((result_row(res_home_score=-1),)))
        case("watch_half_above_final",
         lambda: checked_results((result_row(res_home_half=3),)))
        case("watch_late_goals",
         lambda: checked_results((result_row(res_late_home_goals=3),)))
        case('watch_status_blank', lambda: checked_results((result_row(res_status=' '),)))


def test_checked_results_keeps_missing_half_visible() -> None:
    watch_unmeasured = result_row(res_home_half=None, res_away_half=None)
    watch_checked = checked_results((watch_unmeasured,))
    assert watch_checked[0].res_home_half is None
    assert watch_checked[0].res_home_score == 2


def test_pattern_lines_flag_blowout_outlier_and_swing() -> None:
    from seasonline.integrity_monitor import pattern_lines

    watch_rows = (
        result_row(1), result_row(2, res_home="Gamma", res_away="Delta", res_home_score=1,
                   res_away_score=1, res_home_half=1, res_away_half=0, res_late_home_goals=0),
        result_row(3, res_home="Alpha", res_away="Gamma", res_home_score=7,
                   res_away_score=0, res_home_half=3, res_away_half=0,
                   res_late_home_goals=3),
        result_row(4, res_home="Beta", res_away="Delta", res_home_score=1,
                   res_away_score=2, res_home_half=1, res_away_half=0,
                   res_late_home_goals=0, res_late_away_goals=2),
        result_row(5, res_status="scheduled", res_home_score=None,
                   res_away_score=None, res_home_half=None, res_away_half=None,
                   res_late_home_goals=0, res_result_status=None),
    )
    watch_board = pattern_lines(watch_rows)
    assert [row.pat_fixture_id for row in watch_board] == [3, 4, 2, 1]
    watch_blowout = watch_board[0]
    assert watch_blowout.pat_flags == ("blowout", "scoreline_outlier", "late_flurry")
    assert watch_blowout.pat_severity == 7 and watch_blowout.pat_verdict == "flagged"
    assert watch_blowout.pat_median_total == 3 and watch_blowout.pat_margin == 7
    assert watch_board[1].pat_flags == ("late_swing",)
    assert watch_board[2].pat_flags == ("late_swing",)
    assert watch_board[3].pat_verdict == "clear" and watch_board[3].pat_flags == ()


def test_pattern_lines_unmeasured_half_and_disputed() -> None:
    from seasonline.integrity_monitor import pattern_lines

    watch_board = pattern_lines((result_row(1, res_home_half=None, res_away_half=None),
        result_row(2, res_home="Gamma", res_away="Delta",
                   res_result_status="disputed"),
        result_row(3, res_home="Alpha", res_away="Gamma",
                   res_result_status="void"),
    ))
    assert [row.pat_fixture_id for row in watch_board] == [2, 1]
    assert watch_board[0].pat_flags == ("disputed_result",)
    assert watch_board[1].pat_verdict == "unmeasured"
    assert watch_board[1].pat_half_recorded is False


def test_pattern_lines_refuse_bad_thresholds() -> None:
    from seasonline.integrity_monitor import pattern_lines

    with refusal_batch("pattern_lines_refuse_bad_thresholds") as case:
        case('watch_blowout_margin', lambda: pattern_lines((result_row(),), blowout_margin=0))
        case("watch_outlier_bp",
         lambda: pattern_lines((result_row(),), outlier_bp=9999))
        case('watch_late_flurry', lambda: pattern_lines((result_row(),), late_flurry_goals=0))


def test_pattern_severity_is_monotone_in_margin() -> None:
    from seasonline.integrity_monitor import pattern_lines

    watch_rows = tuple(result_row(index + 1, res_home_score=index,
                                  res_away_score=0, res_home_half=0, res_late_home_goals=0)
                       for index in range(9))
    watch_board = pattern_lines(watch_rows, outlier_bp=100000)
    watch_severities = [row.pat_severity for row in watch_board]
    assert watch_severities == sorted(watch_severities, reverse=True)
    assert watch_board[0].pat_margin == 8


def test_pairing_lines_flag_concentration_and_affiliation() -> None:
    from seasonline.integrity_monitor import PairingFact, pairing_lines

    watch_board = pairing_lines((PairingFact(1, "Ref One", "Alpha", 4, 4),
        PairingFact(1, "Ref One", "Beta", 2, 1),
        PairingFact(2, "Ref Two", "Gamma", 1, 0, True),
        PairingFact(2, "Ref Two", "Delta", 5, 2),
    ))
    assert [(row.pair_official, row.pair_club) for row in watch_board] == [
        ("Ref One", "Alpha"), ("Ref Two", "Delta"), ("Ref Two", "Gamma"),
        ("Ref One", "Beta")]
    watch_alpha = watch_board[0]
    assert watch_alpha.pair_flags == ("repeat_concentration", "home_only_pairing")
    assert watch_alpha.pair_share_basis_points == 6666
    assert watch_alpha.pair_home_share_basis_points == 10000
    assert watch_board[2].pair_flags == ("affiliated_pairing",)
    assert watch_board[3].pair_verdict == "routine"


def test_pairing_lines_refuse_malformed_facts() -> None:
    from seasonline.integrity_monitor import PairingFact, pairing_lines

    watch_fact = PairingFact(1, "Ref One", "Alpha", 2, 1)
    with refusal_batch("pairing_lines_refuse_malformed_facts") as case:
        case('watch_pairings_empty', lambda: pairing_lines(()))
        case("watch_pairing_floor",
         lambda: pairing_lines((watch_fact,), min_appointments=0))
        case("watch_pairing_share",
         lambda: pairing_lines((watch_fact,), concentrated_bp=0))
        case("watch_pairing_names",
         lambda: pairing_lines((replace(watch_fact, pair_club=" "),)))
        case("watch_pairing_counts",
         lambda: pairing_lines((replace(watch_fact, pair_home_appointments=3),)))
        case('watch_pairing_duplicate', lambda: pairing_lines((watch_fact, watch_fact)))


def test_pattern_board_is_order_independent() -> None:
    from seasonline.integrity_monitor import pattern_lines

    watch_rows = tuple(result_row(index, res_home_score=pattern_score, res_away_score=1,
                   res_home_half=None, res_away_half=None, res_late_home_goals=0)
        for index, pattern_score in enumerate((1, 2, 3, 8), start=1))
    watch_forward = pattern_lines(watch_rows)
    watch_reverse = pattern_lines(tuple(reversed(watch_rows)))
    assert [row.pat_fixture_id for row in watch_forward] == [
        row.pat_fixture_id for row in watch_reverse]
    assert watch_forward[0].pat_flags == ("blowout", "scoreline_outlier")


def test_pattern_draw_from_two_down_and_second_half_exact() -> None:
    from seasonline.integrity_monitor import pattern_lines

    watch_board = pattern_lines((result_row(1, res_home_score=2, res_away_score=2, res_home_half=0,
                   res_away_half=2, res_late_home_goals=1),
        result_row(2, res_home="Gamma", res_away="Delta", res_home_score=1,
                   res_away_score=1, res_home_half=0, res_away_half=1, res_late_home_goals=0),
        result_row(3, res_home="Alpha", res_away="Gamma", res_home_score=0,
                   res_away_score=0, res_home_half=None, res_away_half=None, res_late_home_goals=0),
    ), outlier_bp=100000)
    watch_comeback = next(row for row in watch_board if row.pat_fixture_id == 1)
    assert watch_comeback.pat_flags == ("late_swing", "draw_from_two_down")
    assert watch_comeback.pat_severity == 5
    assert watch_comeback.pat_second_half_home == 2
    assert watch_comeback.pat_second_half_away == 0
    assert watch_comeback.pat_late_share_bp == 2500
    watch_one_down = next(row for row in watch_board if row.pat_fixture_id == 2)
    assert "draw_from_two_down" not in watch_one_down.pat_flags
    assert watch_one_down.pat_second_half_home == 1
    assert watch_one_down.pat_second_half_away == 0
    watch_unmeasured = next(row for row in watch_board if row.pat_fixture_id == 3)
    assert watch_unmeasured.pat_second_half_home is None
    assert watch_unmeasured.pat_second_half_away is None
    assert watch_unmeasured.pat_late_share_bp == 0


def test_pattern_second_half_reconciles_with_final() -> None:
    from seasonline.integrity_monitor import pattern_lines

    watch_rows = tuple(result_row(index + 1, res_home_score=home, res_away_score=away,
                   res_home_half=home // 2, res_away_half=away // 2,
                   res_late_home_goals=0)
        for index, (home, away) in enumerate(
            ((0, 0), (1, 0), (2, 2), (4, 1), (1, 3), (5, 5))))
    for watch_row in pattern_lines(watch_rows):
        assert watch_row.pat_second_half_home is not None
        assert watch_row.pat_second_half_away is not None
        assert watch_row.pat_second_half_home + watch_row.pat_second_half_away \
            <= watch_row.pat_total_goals
        assert 0 <= watch_row.pat_late_share_bp <= 10000


def test_pairing_away_only_leg_and_exact_away_share() -> None:
    from seasonline.integrity_monitor import PairingFact, pairing_lines

    watch_board = pairing_lines((PairingFact(3, "Ref Three", "Alpha", 3, 0),
        PairingFact(3, "Ref Three", "Beta", 7, 7),
        PairingFact(4, "Ref Four", "Gamma", 2, 0),
        PairingFact(4, "Ref Four", "Delta", 8, 4),
    ))
    watch_alpha = next(row for row in watch_board if row.pair_club == "Alpha")
    assert watch_alpha.pair_flags == ("away_only_pairing",)
    assert watch_alpha.pair_away_appointments == 3
    assert watch_alpha.pair_away_share_basis_points == 10000
    assert watch_alpha.pair_home_share_basis_points == 0
    watch_gamma = next(row for row in watch_board if row.pair_club == "Gamma")
    assert watch_gamma.pair_flags == ()
    assert watch_gamma.pair_away_appointments == 2


def test_pairing_home_away_split_reconciles() -> None:
    from seasonline.integrity_monitor import PairingFact, pairing_lines

    watch_facts = tuple(PairingFact(1, "Ref One", f"Club {index}",
                                    index + 2, index)
                        for index in range(5))
    for watch_row in pairing_lines(watch_facts):
        assert watch_row.pair_home_appointments \
            + watch_row.pair_away_appointments == watch_row.pair_appointments
        watch_split = (watch_row.pair_home_share_basis_points
                       + watch_row.pair_away_share_basis_points)
        assert 9999 <= watch_split <= 10000
