"""Archive anonymisation board."""

from seasonline.archive_anonymisation import ArchiveClass, archive_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_archive_identifiers_judged_by_age() -> None:
    board = archive_board([
        ArchiveClass("2018 registrations", 2018, 900, True, False),
        ArchiveClass("2019 medical notes", 2019, 200, True, True),
        ArchiveClass("2024 registrations", 2024, 800, True, False),
        ArchiveClass("2017 results", 2017, 380, False, False),
    ], current_year=2026)
    by_class = {line.archive_line_class: line
                for line in board.archive_lines}
    assert by_class["2018 registrations"].archive_line_age_years == 8
    assert by_class["2018 registrations"].archive_line_verdict == (
        "identifiers_overdue")
    assert by_class["2019 medical notes"].archive_line_verdict == (
        "anonymised")
    assert by_class["2024 registrations"].archive_line_verdict == (
        "within_archive_window")
    assert by_class["2017 results"].archive_line_verdict == "no_identifiers"
    assert board.archive_exposed_records == 900
    assert board.archive_classes_open == 1
    assert board.archive_lines[0].archive_line_class == "2017 results"


def test_archive_window_declared() -> None:
    board = archive_board(
        [ArchiveClass("2024 registrations", 2024, 800, True, False)],
        current_year=2026, anonymise_after_years=1)
    assert board.archive_lines[0].archive_line_verdict == (
        "identifiers_overdue")
    assert board.archive_exposed_records == 800


def test_archive_refusals() -> None:
    assert_refusals([
        ("archive_no_classes", lambda: archive_board([], current_year=2026)),
        ("archive_count_negative",
         lambda: archive_board([ArchiveClass("x", 2020, -1, True, False)],
                               current_year=2026)),
    ], InputError)
