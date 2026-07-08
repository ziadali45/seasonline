"""Exact tests for squad rotation."""

import pytest

from seasonline.errors import RefusalError
from seasonline.squad_rotation import Player, acwr_bp, assess_player, load_score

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


def test_assess_statuses_and_boundaries() -> None:
    assert assess_player(STEADY).status == "available"
    assert assess_player(SPIKED).status == "overloaded"
    at_cap = Player("cap", "MF", 135, 360, 25, 3)  # ratio exactly 15000
    assert assess_player(at_cap).acwr_bp == 15_000
    assert assess_player(at_cap).status == "available"
    out = Player("out", "MF", 180, 360, 17, 0, available=False)
    assert assess_player(out).status == "unavailable"


def test_assess_youth_rest_rules() -> None:
    tired_youth = Player("kid", "FW", 90, 360, 17, 2)
    assert assess_player(tired_youth).status == "youth_rest"
    rested_youth = Player("kid", "FW", 90, 360, 17, 3)
    assert assess_player(rested_youth).status == "available"
    loaded_youth = Player("kid", "FW", 181, 720, 17, 5)
    assert assess_player(loaded_youth).status == "youth_rest"
    at_youth_cap = Player("kid", "FW", 180, 720, 17, 5)
    assert assess_player(at_youth_cap).status == "available"
    adult = Player("pro", "FW", 181, 720, 18, 0)
    assert assess_player(adult).status == "available"


def test_assess_refuses_bad_rules() -> None:
    with pytest.raises(RefusalError) as caught:
        assess_player(STEADY, acwr_cap_bp=9_999)
    assert caught.value.code == "squad_acwr_cap"
    with pytest.raises(RefusalError) as caught:
        assess_player(STEADY, youth_min_rest_days=15)
    assert caught.value.code == "squad_youth_rest"
