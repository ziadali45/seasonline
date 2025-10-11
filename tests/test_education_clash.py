"""Education calendar clash board."""

from datetime import date

from seasonline.education_clash import (
    EducationFixture,
    EducationSpan,
    education_board,
)
from seasonline.errors import InputError
from tests.factories import refused

SPANS = (EducationSpan("GCSE exams", "exam", date(2027, 5, 10),
                       date(2027, 6, 18)),
         EducationSpan("Half term", "holiday", date(2026, 10, 24),
                       date(2026, 11, 1)))


def test_education_verdicts() -> None:
    board = education_board([
        EducationFixture(1, "Alpha v Beta", date(2027, 5, 15)),
        EducationFixture(2, "Gamma v Delta", date(2026, 10, 28)),
        EducationFixture(3, "Echo v Foxtrot", date(2026, 9, 12)),
    ], SPANS)
    by_id = {line.edu_line_fixture_id: line for line in board.edu_lines}
    assert by_id[1].edu_line_verdict == "exam_clash"
    assert by_id[1].edu_line_span_label == "GCSE exams"
    assert by_id[2].edu_line_verdict == "holiday_fixture"
    assert by_id[3].edu_line_verdict == "clear"
    assert board.edu_exam_clashes == 1 and board.edu_holiday_fixtures == 1
    strict = education_board(
        [EducationFixture(2, "Gamma v Delta", date(2026, 10, 28))], SPANS,
        holiday_fixtures_allowed=False)
    assert strict.edu_lines[0].edu_line_verdict == "holiday_clash"


def test_education_refusals() -> None:
    with refused("education_no_spans", InputError):
        education_board([], ())
    with refused("education_span_kind_unknown", InputError):
        education_board([], (EducationSpan("X", "party", date(2026, 9, 1),
                                           date(2026, 9, 2)),))
    with refused("education_span_inverted", InputError):
        education_board([], (EducationSpan("X", "exam", date(2026, 9, 2),
                                           date(2026, 9, 1)),))
