"""Privacy training currency board."""

from datetime import date

from seasonline.privacy_training import PrivacytrainingRole, privacytraining_board
from tests.factories import refusal_batch

AS_OF = date(2026, 11, 1)


def test_privacy_training_judged_per_role() -> None:
    board = privacytraining_board((
        PrivacytrainingRole("registrar", 3, 3, date(2026, 6, 1)),
        PrivacytrainingRole("coach", 24, 18, date(2026, 8, 1)),
        PrivacytrainingRole("photographer", 2, 0, None),
        PrivacytrainingRole("physio", 4, 4, date(2025, 8, 1)),
    ), as_of=AS_OF)
    by_role = {line.privacy_line_role: line for line in board.privacy_lines}
    assert by_role["registrar"].privacy_line_verdict == "current"
    assert by_role["coach"].privacy_line_untrained == 6
    assert by_role["coach"].privacy_line_verdict == "gaps"
    assert by_role["photographer"].privacy_line_verdict == "uncovered"
    assert by_role["physio"].privacy_line_verdict == "refresh_overdue"
    assert board.privacy_uncovered_roles == 1
    assert board.privacy_untrained_staff == 8


def test_privacy_training_refusals() -> None:
    with refusal_batch("privacy_training_refusals") as case:
        case("privacy_no_roles", lambda: privacytraining_board([], as_of=AS_OF))
        case("privacy_count_negative",
         lambda: privacytraining_board([PrivacytrainingRole("coach", -1, 0, None)],
                                as_of=AS_OF))
