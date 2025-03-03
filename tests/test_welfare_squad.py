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
