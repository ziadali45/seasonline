"""Safety certificate currency board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.safety_certificate import StandCertificate, certificate_board
from tests.factories import assert_refusals

AS_OF, END = date(2026, 9, 1), date(2027, 5, 29)


def test_certificate_verdicts() -> None:
    board = certificate_board([
        StandCertificate("North", "SC-1", date(2026, 8, 1)),
        StandCertificate("South", "SC-2", date(2027, 1, 15)),
        StandCertificate("East", "SC-3", date(2027, 9, 1)),
    ], as_of=AS_OF, season_ends_on=END)
    by_stand = {line.certificate_line_stand: line
                for line in board.certificate_lines}
    assert by_stand["North"].certificate_line_verdict == "expired"
    assert by_stand["North"].certificate_line_days_left == -31
    assert by_stand["South"].certificate_line_verdict == "expires_mid_season"
    assert by_stand["East"].certificate_line_verdict == "current"
    assert board.certificate_expired == 1
    assert board.certificate_renew_soon == 1
    assert board.certificate_earliest_expiry == date(2026, 8, 1)


def test_certificate_refusals() -> None:
    assert_refusals([
        ("certificate_no_stands", lambda: certificate_board([], as_of=AS_OF, season_ends_on=END)),
        ("certificate_season_inverted",
         lambda: certificate_board(
             [StandCertificate('North', 'SC-1', END)], as_of=END, season_ends_on=AS_OF)),
    ], InputError)
