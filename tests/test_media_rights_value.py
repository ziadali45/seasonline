"""Media rights delivery board."""

from seasonline.errors import InputError
from seasonline.media_rights_value import MediaPackage, media_board
from tests.factories import assert_refusals


def test_media_make_good_exact() -> None:
    board = media_board([
        MediaPackage("live rights", 1000000, 850000, 2000),
        MediaPackage("highlights", 400000, 460000, 1000),
        MediaPackage("radio", 100000, 100000, 500),
    ])
    by_name = {line.media_line_name: line for line in board.media_lines}
    assert by_name["live rights"].media_line_shortfall_viewers == 150000
    assert by_name["live rights"].media_line_make_good_cents == 300000
    assert by_name["live rights"].media_line_verdict == "shortfall"
    assert by_name["highlights"].media_line_verdict == "over_delivered"
    assert by_name["radio"].media_line_verdict == "delivered"
    assert board.media_make_good_cents == 300000
    assert board.media_packages_short == 1


def test_media_refusals() -> None:
    assert_refusals([
        ("media_no_packages", lambda: media_board([])),
        ("media_count_negative",
         lambda: media_board([MediaPackage("x", -1, 0, 1)])),
    ], InputError)
