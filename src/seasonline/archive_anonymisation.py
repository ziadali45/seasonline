"""Archive anonymisation: historic records beyond retention.

Historic season archives keep sporting facts (results,
scorers) but personal fields must be anonymised once the
declared archive age passes; the board names record classes
still carrying identifiers, weighted by records affected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("ArchiveBoard", "ArchiveClass", "ArchiveLine",
           "archive_board")


class ArchiveClass(NamedTuple):
    """One archived record class and its identifier state."""

    archive_class: str
    archive_season_year: int
    archive_records: int
    archive_identifiers_present: bool
    archive_anonymised: bool


class ArchiveLine(NamedTuple):
    """Anonymisation verdict for one archive class."""

    archive_line_class: str
    archive_line_age_years: int
    archive_line_records: int
    archive_line_verdict: str


class ArchiveBoard(NamedTuple):
    """All classes with exposed historic records."""

    archive_lines: tuple[ArchiveLine, ...]
    archive_exposed_records: int
    archive_classes_open: int


def archive_board(classes: Sequence[ArchiveClass], *,
                  current_year: int,
                  anonymise_after_years: int = 6) -> ArchiveBoard:
    """Historic archives judged on identifier removal."""
    refuse_empty(classes, "archive_no_classes",
                 "no archive classes declared")
    refuse_negative("archive_window_negative", "archive window",
                    anonymise_after_years)
    lines: list[ArchiveLine] = []
    exposed = open_classes = 0
    for archive_class in classes:
        refuse_negative("archive_count_negative",
                        f"class {archive_class.archive_class!r}",
                        archive_class.archive_records)
        age = current_year - archive_class.archive_season_year
        verdict = ("anonymised" if archive_class.archive_anonymised
                   else "identifiers_overdue"
                   if archive_class.archive_identifiers_present
                   and age > anonymise_after_years
                   else "within_archive_window"
                   if archive_class.archive_identifiers_present
                   else "no_identifiers")
        if verdict == "identifiers_overdue":
            open_classes += 1
            exposed += archive_class.archive_records
        lines.append(ArchiveLine(archive_class.archive_class, age,
                                 archive_class.archive_records, verdict))
    lines.sort(key=lambda line: -line.archive_line_age_years)
    return ArchiveBoard(tuple(lines), exposed, open_classes)
