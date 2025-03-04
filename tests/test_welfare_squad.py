"""Squad welfare engines: rotation, youth caps, return readiness."""

from seasonline.welfare_squad import rotation_lines
from tests.factories import assert_refusals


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
    assert_refusals((("squad_registered_empty", lambda: rotation_lines({}, ())),
        ("squad_thin_bound", lambda: rotation_lines({1: (1, 2)}, (), thin_starters=0)),
        ("squad_registered_bad", lambda: rotation_lines({1: (1, 1)}, ())),
        ("squad_sheet_team_unknown", lambda: rotation_lines({1: (1, 2)}, ((9, (1,)),))),
        ("squad_sheet_starters_bad", lambda: rotation_lines({1: (1, 2)}, ((1, (1, 1)),))),
        ("squad_starter_unregistered", lambda: rotation_lines({1: (1, 2)}, ((1, (3,)),))),
    ))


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
    assert_refusals((("squad_youth_empty", lambda: youth_load_lines(())),
        ("squad_youth_age", lambda: youth_load_lines(youth_adult, youth_age=4)),
        ("squad_youth_minutes_cap", lambda: youth_load_lines(youth_adult, max_minutes=0)),
        ("squad_youth_fact_bad", lambda: youth_load_lines((YouthLoadFact(6, 17, -1, 0),))),
        ("squad_youth_duplicate", lambda: youth_load_lines(
            (YouthLoadFact(7, 17, 1, 90), YouthLoadFact(7, 17, 2, 180)))),
        ("squad_youth_none", lambda: youth_load_lines(youth_adult)),
    ))
