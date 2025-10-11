"""Weekend density after breaks, blackouts and cup weekends."""

from datetime import date

from seasonline.break_density import density_board
from seasonline.errors import InputError
from tests.factories import refused

START, END = date(2026, 9, 5), date(2026, 10, 31)  # Saturdays


def test_density_removals_and_pressure() -> None:
    board = density_board(
        starts_on=START, ends_on=END, rounds=6,
        break_spans=((date(2026, 9, 7), date(2026, 9, 15)),),
        blackout_dates=(date(2026, 9, 26),),
        cup_weekends=(date(2026, 10, 17),))
    reasons = {line.density_line_saturday: line.density_line_reason
               for line in board.density_board_weekends}
    assert board.density_board_total_weekends == 9
    assert reasons[date(2026, 9, 5)] == "available"
    assert reasons[date(2026, 9, 12)] == "international_break"
    assert reasons[date(2026, 9, 26)] == "blackout"
    assert reasons[date(2026, 10, 17)] == "cup_weekend"
    assert board.density_board_available_weekends == 6
    assert board.density_board_spare_weekends == 0
    assert board.density_board_verdict == "exact_fit"
    assert board.density_board_rounds_per_weekend_bp == 10000


def test_density_overfull_and_refusals() -> None:
    board = density_board(starts_on=START, ends_on=END, rounds=10)
    assert board.density_board_verdict == "overfull"
    assert board.density_board_spare_weekends == -1
    with refused("density_span_inverted", InputError):
        density_board(starts_on=END, ends_on=START, rounds=1)
    with refused("density_rounds_not_positive", InputError):
        density_board(starts_on=START, ends_on=END, rounds=0)
    with refused("density_break_inverted", InputError):
        density_board(starts_on=START, ends_on=END, rounds=1,
                      break_spans=((END, START),))
