"""Youth mentor cover by age group board."""

from seasonline.safeguarding_mentor_cover import (
    MentorcoverRow,
    mentorcover_board,
    mentorcover_summary,
)
from tests.factories import refusal_batch


def test_mentorcover_rates_binding_and_summary() -> None:
    board = mentorcover_board((
        MentorcoverRow("under twelve", 60, 57),
        MentorcoverRow("under sixteen", 55, 44),
        MentorcoverRow("under eighteen", 40, 39),
    ))
    assert [line.mentorcover_line_rate_bp
            for line in board.mentorcover_lines] == [9500, 8000, 9750]
    assert [line.mentorcover_line_verdict
            for line in board.mentorcover_lines] == [
        'mentorcover_supported',
        'mentorcover_thin',
        'mentorcover_supported']
    assert board.mentorcover_binding == "under eighteen"
    assert board.mentorcover_overall_bp == 9032
    assert board.mentorcover_total_spare == 15
    summary = mentorcover_summary(board)
    assert summary.mentorcover_summary_verdict == "mentorcover_summary_strong"
    assert summary.mentorcover_summary_binding == "under eighteen"
    assert summary.mentorcover_summary_overall_bp == 9032


def test_mentorcover_refusals() -> None:
    with refusal_batch("mentorcover_refusals") as case:
        case("mentorcover_no_rows", lambda: mentorcover_board(()))
        case("mentorcover_count_negative",
             lambda: mentorcover_board((MentorcoverRow("probe", -1, 0),)))
        case("mentorcover_floor_range",
             lambda: mentorcover_board((MentorcoverRow("probe", 10, 5),),
                                    mentorcover_floor_bp=10001))
