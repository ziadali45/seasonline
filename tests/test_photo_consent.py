"""Photography consent scope board."""

from seasonline.errors import InputError
from seasonline.photo_consent import PhotoUse, photo_board
from tests.factories import assert_refusals


def test_photo_use_against_scope() -> None:
    board = photo_board([
        PhotoUse("Alex", False, "sponsor", "club_media"),
        PhotoUse("Ben", True, "programme", "sponsor"),
        PhotoUse("Cal", True, "club_media", "programme"),
        PhotoUse("Dan", False, "none", "programme"),
        PhotoUse("Eli", True, "sponsor", "sponsor"),
    ])
    by_player = {line.photo_line_player: line for line in board.photo_lines}
    assert by_player["Alex"].photo_line_verdict == "within_scope"
    assert by_player["Ben"].photo_line_verdict == "beyond_scope"
    assert by_player["Cal"].photo_line_verdict == "within_scope"
    assert by_player["Dan"].photo_line_verdict == "beyond_scope"
    assert by_player["Eli"].photo_line_verdict == "within_scope"
    assert board.photo_beyond_scope == 2
    assert board.photo_minors_beyond_scope == 1
    assert board.photo_lines[0].photo_line_verdict == "beyond_scope"


def test_photo_all_within_scope() -> None:
    board = photo_board([PhotoUse("Alex", True, "programme", "programme")])
    assert board.photo_beyond_scope == 0
    assert board.photo_minors_beyond_scope == 0


def test_photo_refusals() -> None:
    assert_refusals([
        ("photo_no_uses", lambda: photo_board([])),
        ("photo_scope_unknown",
         lambda: photo_board([PhotoUse("Alex", True, "everywhere",
                                       "programme")])),
        ("photo_use_not_declared",
         lambda: photo_board([PhotoUse("Alex", True, "sponsor", "none")])),
    ], InputError)
