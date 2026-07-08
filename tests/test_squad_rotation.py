"""Exact tests for squad rotation."""

import pytest

from seasonline.errors import RefusalError
from seasonline.squad_rotation import Player, acwr_bp, load_score

STEADY = Player("steady", "MF", 90, 360, 25, 4)
SPIKED = Player("spiked", "MF", 180, 360, 25, 2)
FRESH = Player("fresh", "MF", 0, 0, 22, 30)


def test_acwr_neutral_spiked_and_idle() -> None:
    assert acwr_bp(STEADY) == 10_000
    assert acwr_bp(SPIKED) == 20_000
    assert acwr_bp(FRESH) == 10_000
    assert acwr_bp(Player("low", "DF", 45, 360, 25, 6)) == 5_000


def test_acwr_rounds_half_up() -> None:
    # 40000 * 1 / 32 = 1250 exactly; 40000 * 3 / 64 = 1875 exactly;
    # 40000 * 1 / 6 = 6666.66.. rounds to 6667.
    assert acwr_bp(Player("a", "MF", 1, 32, 25, 1)) == 1_250
    assert acwr_bp(Player("b", "MF", 3, 64, 25, 1)) == 1_875
    assert acwr_bp(Player("c", "MF", 1, 6, 25, 1)) == 6_667


def test_load_score_exact() -> None:
    assert load_score(STEADY) == 180 + 90
    # 360 recent + 90 chronic + (20000-13000)//25 = 280 excess.
    assert load_score(SPIKED) == 730
    assert load_score(FRESH) == 0


@pytest.mark.parametrize(
    ("player", "code"),
    [(Player("x", "MF", 100, 90, 25, 1), "squad_minutes_window"),
     (Player("x", "MF", 841, 900, 25, 1), "squad_minutes_7d"),
     (Player("x", "MF", 0, 3_361, 25, 1), "squad_minutes_28d"),
     (Player("x", "MF", 0, 0, 13, 1), "squad_age"),
     (Player("x", "MF", 0, 0, 25, -1), "squad_rest_days"),
     (Player(" ", "MF", 0, 0, 25, 1), "squad_blank_player")],
)
def test_player_declarations_are_validated(player: Player, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        acwr_bp(player)
    assert caught.value.code == code
