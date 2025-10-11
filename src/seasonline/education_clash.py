"""Education-calendar clashes for pathway fixtures.

Exam periods and school holidays are declared spans; a youth
fixture inside an exam span is a clash, inside a holiday it is
an opportunity only when the declared policy allows holiday
fixtures.  Both readings are stated per fixture, never merged.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _edu_bad

__all__ = ("EducationBoard", "EducationFixture", "EducationLine",
           "EducationSpan", "education_board")


class EducationSpan(NamedTuple):
    """One declared exam or holiday span, inclusive."""

    span_label: str
    span_kind: str
    span_starts_on: date
    span_ends_on: date


class EducationFixture(NamedTuple):
    """One pathway fixture judged against the spans."""

    edu_fixture_id: int
    edu_label: str
    edu_on: date


class EducationLine(NamedTuple):
    """One fixture's education-calendar verdict."""

    edu_line_fixture_id: int
    edu_line_label: str
    edu_line_on: date
    edu_line_span_label: str | None
    edu_line_verdict: str


class EducationBoard(NamedTuple):
    """All fixtures with exam-clash and holiday counts."""

    edu_lines: tuple[EducationLine, ...]
    edu_exam_clashes: int
    edu_holiday_fixtures: int


def education_board(fixtures: Sequence[EducationFixture],
                    spans: Sequence[EducationSpan], *,
                    holiday_fixtures_allowed: bool = True) -> EducationBoard:
    """Exam clashes and holiday fixtures, judged separately."""
    refuse_empty(spans, "education_no_spans", "no education spans declared")
    for span in spans:
        _edu_bad(span.span_kind not in ("exam", "holiday"),
                 "education_span_kind_unknown",
                 f"span {span.span_label!r} kind {span.span_kind!r} unknown")
        _edu_bad(span.span_ends_on < span.span_starts_on,
                 "education_span_inverted",
                 f"span {span.span_label!r} ends before it starts")
    lines: list[EducationLine] = []
    clashes = holidays = 0
    for fixture in fixtures:
        covering = [span for span in spans
                    if span.span_starts_on <= fixture.edu_on <= span.span_ends_on]
        exam = next((span for span in covering if span.span_kind == "exam"),
                    None)
        holiday = next((span for span in covering
                        if span.span_kind == "holiday"), None)
        if exam is not None:
            verdict, label = "exam_clash", exam.span_label
            clashes += 1
        elif holiday is not None:
            verdict = ("holiday_fixture" if holiday_fixtures_allowed
                       else "holiday_clash")
            label = holiday.span_label
            holidays += 1
        else:
            verdict, label = "clear", None
        lines.append(EducationLine(fixture.edu_fixture_id, fixture.edu_label,
                                   fixture.edu_on, label, verdict))
    lines.sort(key=lambda line: (line.edu_line_on, line.edu_line_fixture_id))
    return EducationBoard(tuple(lines), clashes, holidays)
