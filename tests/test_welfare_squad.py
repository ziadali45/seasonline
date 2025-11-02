"""Squad welfare engines: rotation, youth caps, return readiness."""

from seasonline.welfare_squad import rotation_lines
from tests.factories import refusal_batch


def test_rotation_depth_verdicts_and_shares_exactly() -> None:
    rotation_registered = {1: tuple(range(1, 19)), 2: tuple(range(21, 36)),
                           3: tuple(range(41, 56))}
    rotation_sheets = (
        (1, tuple(range(1, 12))), (1, tuple(range(1, 12))),
        (2, tuple(range(21, 32))), (2, (*range(22, 32), 32)),
        (2, (*range(23, 32), 32, 33)), (2, (*range(24, 32), 32, 33, 34)))
    rotation_board = rotation_lines(rotation_registered, rotation_sheets, thin_starters=13)
    rotation_thin, rotation_stretched, rotation_idle = rotation_board
    assert rotation_thin.rotation_team_id == 1 and rotation_thin.rotation_board_verdict == "thin"
    assert rotation_thin.rotation_distinct_starters == 11
    assert rotation_thin.rotation_ever_present == 11
    assert rotation_thin.rotation_unused_registered == 7
    assert rotation_thin.rotation_top_share_basis_points == 909
    assert rotation_stretched.rotation_team_id == 2
    assert rotation_stretched.rotation_distinct_starters == 14
    assert rotation_stretched.rotation_board_verdict == "stretched"
    assert rotation_stretched.rotation_ever_present == 8
    assert rotation_idle.rotation_board_verdict == "no_sheets"
    assert rotation_idle.rotation_sheets == 0


def test_rotation_inputs_refuse_typed() -> None:
    with refusal_batch("rotation_inputs_refuse_typed") as case:
        case('squad_registered_empty', lambda: rotation_lines({}, ()))
        case("squad_thin_bound", lambda: rotation_lines({1: (1, 2)}, (), thin_starters=0))
        case("squad_registered_bad", lambda: rotation_lines({1: (1, 1)}, ()))
        case("squad_sheet_team_unknown", lambda: rotation_lines({1: (1, 2)}, ((9, (1,)),)))
        case("squad_sheet_starters_bad", lambda: rotation_lines({1: (1, 2)}, ((1, (1, 1)),)))
        case("squad_starter_unregistered", lambda: rotation_lines({1: (1, 2)}, ((1, (3,)),)))


def test_youth_cap_audit_excludes_adults_and_names_excess() -> None:
    from seasonline.welfare_squad import YouthLoadFact, youth_load_lines

    youth_facts = (YouthLoadFact(1, 17, 25, 1950), YouthLoadFact(2, 16, 28, 1700),
                   YouthLoadFact(3, 15, 10, 600), YouthLoadFact(4, 24, 40, 3600))
    youth_board = youth_load_lines(youth_facts, youth_age=18, max_minutes=1800,
                                   max_appearances=30)
    assert [row.youthcap_player_id for row in youth_board] == [1, 2, 3]
    youth_first, youth_second, youth_third = youth_board
    assert youth_first.youthcap_board_verdict == "over_cap"
    assert youth_first.youthcap_minutes_over == 150
    assert youth_first.youthcap_appearances_over == 0
    assert youth_second.youthcap_board_verdict == "watch"
    assert youth_third.youthcap_board_verdict == "clear"


def test_youth_cap_bounds_refuse_typed() -> None:
    from seasonline.welfare_squad import YouthLoadFact, youth_load_lines

    youth_adult = (YouthLoadFact(5, 24, 10, 900),)
    with refusal_batch("youth_cap_bounds_refuse_typed") as case:
        case('squad_youth_empty', lambda: youth_load_lines(()))
        case("squad_youth_age", lambda: youth_load_lines(youth_adult, youth_age=4))
        case("squad_youth_minutes_cap", lambda: youth_load_lines(youth_adult, max_minutes=0))
        case("squad_youth_fact_bad", lambda: youth_load_lines((YouthLoadFact(6, 17, -1, 0),)))
        case("squad_youth_duplicate", lambda: youth_load_lines(
            (YouthLoadFact(7, 17, 1, 90), YouthLoadFact(7, 17, 2, 180))))
        case("squad_youth_none", lambda: youth_load_lines(youth_adult))


def test_return_board_blockers_in_declaration_order() -> None:
    from datetime import date

    from seasonline.welfare_squad import ReturnFact, return_board, return_verdict

    return_as_of = date(2026, 10, 1)
    return_facts = (
        ReturnFact(1, "active", 3, 1, "full", date(2027, 6, 30)),
        ReturnFact(2, "served", 3, 3, "return-to-play", date(2027, 6, 30)),
        ReturnFact(3, None, 0, 0, "restricted", date(2026, 9, 1)),
        ReturnFact(4, "lifted", 2, 0, None, None))
    return_rows = return_board(return_facts, as_of=return_as_of)
    assert [row.returnee_player_id for row in return_rows] == [3, 1, 4, 2]
    assert return_rows[0].blockers == ("clearance_expired", "clearance_restricted")
    assert return_rows[1].blockers == ("suspension_active:2",)
    assert return_rows[1].return_matches_remaining == 2
    assert return_rows[2].blockers == ("clearance_missing",)
    assert return_rows[3].ok is True and return_rows[3].blockers == ()
    assert return_verdict(return_facts[1], as_of=return_as_of).ok is True


def test_return_facts_refuse_typed() -> None:
    from datetime import date

    from seasonline.welfare_squad import ReturnFact, return_board, return_verdict

    return_day = date(2026, 10, 1)
    with refusal_batch("return_facts_refuse_typed") as case:
        case('squad_return_empty', lambda: return_board((), as_of=return_day))
        case("squad_return_player", lambda: return_verdict(
            ReturnFact(0, None, 0, 0, None, None), as_of=return_day))
        case("squad_return_suspension", lambda: return_verdict(
            ReturnFact(1, "pending", 0, 0, None, None), as_of=return_day))
        case("squad_return_matches", lambda: return_verdict(
            ReturnFact(1, "active", 2, 3, None, None), as_of=return_day))
        case("squad_return_clearance", lambda: return_verdict(
            ReturnFact(1, None, 0, 0, "partial", return_day), as_of=return_day))
        case("squad_return_clearance_dates", lambda: return_verdict(
            ReturnFact(1, None, 0, 0, "full", None), as_of=return_day))


def test_rotation_deep_when_starts_shared_without_ever_present() -> None:
    rotation_sheets = tuple((1, tuple(range(start, start + 11)))
                            for start in (1, 6, 11, 16))
    rotation_board = rotation_lines({1: tuple(range(1, 31))}, rotation_sheets,
                                    thin_starters=13)
    assert rotation_board[0].rotation_distinct_starters == 26
    assert rotation_board[0].rotation_ever_present == 0
    assert rotation_board[0].rotation_board_verdict == "deep"
    assert rotation_board[0].rotation_unused_registered == 4


def test_return_restricted_clearance_blocks_alone() -> None:
    from datetime import date

    from seasonline.welfare_squad import ReturnFact, return_verdict

    restricted_verdict = return_verdict(ReturnFact(9, None, 0, 0, "restricted",
        date(2027, 6, 30)), as_of=date(2026, 10, 1))
    assert restricted_verdict.ok is False
    assert restricted_verdict.blockers == ("clearance_restricted",)
    assert restricted_verdict.returnee_clearance_type == "restricted"
