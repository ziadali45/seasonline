"""Academy release outcomes board."""

from seasonline.academy_release import ReleaseDecision, release_board
from tests.factories import refusal_batch


def test_release_support_coverage() -> None:
    board = release_board((
        ReleaseDecision("Alex", "retained", False),
        ReleaseDecision("Ben", "scholarship_offered", True),
        ReleaseDecision("Cal", "released", True),
        ReleaseDecision("Dan", "released", False),
    ))
    assert board.release_retained == 1
    assert board.release_scholarships == 1
    assert board.release_released == 2
    assert board.release_unsupported == ("Dan",)
    assert board.release_verdict == "unsupported_releases"


def test_release_supported_and_refusals() -> None:
    board = release_board([ReleaseDecision("Alex", "released", True)])
    assert board.release_verdict == "decisions_supported"
    with refusal_batch("release_supported_and_refusals") as batch:
        batch.case("release_no_decisions", lambda: release_board([]))
        batch.case("release_outcome_unknown",
         lambda: release_board([ReleaseDecision("Alex", "pending", True)]))
