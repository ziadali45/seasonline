"""Background check currency by staff group board."""

from seasonline.safeguarding_dbs_currency import (
    DbscoverRow,
    dbscover_board,
    dbscover_summary,
)
from tests.factories import refusal_batch


def test_dbscover_rates_binding_and_summary() -> None:
    board = dbscover_board((
        DbscoverRow("coaches", 120, 120),
        DbscoverRow("medical staff", 40, 37),
        DbscoverRow("drivers", 25, 25),
    ))
    assert [line.dbscover_line_rate_bp
            for line in board.dbscover_lines] == [10000, 9250, 10000]
    assert [line.dbscover_line_verdict
            for line in board.dbscover_lines] == [
        'dbscover_current',
        'dbscover_expiring',
        'dbscover_current']
    assert board.dbscover_binding == "medical staff"
    assert board.dbscover_overall_bp == 9837
    assert board.dbscover_total_failed == 3
    summary = dbscover_summary(board)
    assert summary.dbscover_summary_verdict == "dbscover_summary_strong"
    assert summary.dbscover_summary_binding == "medical staff"
    assert summary.dbscover_summary_overall_bp == 9837


def test_dbscover_refusals() -> None:
    with refusal_batch("dbscover_refusals") as case:
        case("dbscover_no_rows", lambda: dbscover_board(()))
        case("dbscover_count_negative",
             lambda: dbscover_board((DbscoverRow("probe", -1, 0),)))
        case("dbscover_floor_range",
             lambda: dbscover_board((DbscoverRow("probe", 10, 5),),
                                    dbscover_floor_bp=10001))
