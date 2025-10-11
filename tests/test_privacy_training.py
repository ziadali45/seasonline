"""Privacy training currency board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.privacy_training import TrainingRole, training_board
from tests.factories import assert_refusals

AS_OF = date(2026, 11, 1)


def test_privacy_training_judged_per_role() -> None:
    board = training_board([
        TrainingRole("registrar", 3, 3, date(2026, 6, 1)),
        TrainingRole("coach", 24, 18, date(2026, 8, 1)),
        TrainingRole("photographer", 2, 0, None),
        TrainingRole("physio", 4, 4, date(2025, 8, 1)),
    ], as_of=AS_OF)
    by_role = {line.privacy_line_role: line for line in board.privacy_lines}
    assert by_role["registrar"].privacy_line_verdict == "current"
    assert by_role["coach"].privacy_line_untrained == 6
    assert by_role["coach"].privacy_line_verdict == "gaps"
    assert by_role["photographer"].privacy_line_verdict == "uncovered"
    assert by_role["physio"].privacy_line_verdict == "refresh_overdue"
    assert board.privacy_uncovered_roles == 1
    assert board.privacy_untrained_staff == 8


def test_privacy_training_refusals() -> None:
    assert_refusals([
        ("privacy_no_roles", lambda: training_board([], as_of=AS_OF)),
        ("privacy_count_negative",
         lambda: training_board([TrainingRole("coach", -1, 0, None)],
                                as_of=AS_OF)),
    ], InputError)
