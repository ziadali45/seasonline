"""Squad age balance against declared quotas."""

from datetime import date

from seasonline.errors import InputError
from seasonline.squad_age_balance import balance_board
from tests.factories import refused

AS_OF = date(2026, 9, 1)
QUOTAS = {12: 6, 13: 6, 14: 6}


def _born(age: int) -> date:
    return date(2026 - age, 3, 10)


def test_balance_counts_and_stacked_verdict() -> None:
    squad = [_born(12)] * 2 + [_born(13)] * 2 + [_born(14)] * 8
    board = balance_board(squad, as_of=AS_OF, quotas=QUOTAS)
    assert board.balance_board_squad == 12 and board.balance_board_outside_band == 0
    assert board.balance_board_oldest_year_share_bp == 6666
    assert board.balance_board_verdict == "oldest_year_stacked"
    oldest = board.balance_board_lines[-1]
    assert oldest.balance_line_age == 14 and oldest.balance_line_players == 8
    assert oldest.balance_line_verdict == "over_quota"


def test_balance_balanced_and_outside() -> None:
    board = balance_board([_born(12), _born(13), _born(14)],
                          as_of=AS_OF, quotas=QUOTAS)
    assert board.balance_board_verdict == "balanced"
    outside = balance_board([_born(12), _born(16)], as_of=AS_OF,
                            quotas=QUOTAS)
    assert outside.balance_board_outside_band == 1
    assert outside.balance_board_verdict == "outside_band_present"
    assert outside.balance_board_lines[1].balance_line_verdict == "empty"


def test_balance_refusals() -> None:
    with refused("balance_no_players", InputError):
        balance_board([], as_of=AS_OF, quotas=QUOTAS)
    with refused("balance_no_quotas", InputError):
        balance_board([_born(12)], as_of=AS_OF, quotas={})
    with refused("balance_quota_negative", InputError):
        balance_board([_born(12)], as_of=AS_OF, quotas={12: -1})
