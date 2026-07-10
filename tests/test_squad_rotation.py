"""Exact tests for squad rotation."""

import pytest

from seasonline.errors import RefusalError
from seasonline.squad_rotation import (
    Player,
    acwr_bp,
    assess_player,
    load_score,
    plan_rotation,
    projected_loads,
)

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


def _squad() -> tuple[Player, ...]:
    def player(pid: str, pos: str, m7: int, m28: int,
               age: int = 25, rest: int = 4) -> Player:
        return Player(pid, pos, m7, m28, age, rest)

    return (
        player("g1", "GK", 0, 0), player("g2", "GK", 90, 360),
        player("d1", "DF", 0, 0), player("d2", "DF", 45, 360),
        player("d3", "DF", 90, 360), player("d4", "DF", 90, 720),
        player("d5", "DF", 180, 360),
        player("m1", "MF", 0, 0), player("m2", "MF", 45, 180),
        player("m3", "MF", 90, 360), player("m4", "MF", 90, 360),
        player("m5", "MF", 90, 360),
        player("f1", "FW", 45, 180), player("f2", "FW", 90, 360),
        player("f3", "FW", 0, 0, age=17, rest=1),
    )


FORMATION = (("GK", 1), ("DF", 4), ("MF", 4), ("FW", 2))


def test_plan_picks_freshest_xi_and_bench() -> None:
    plan = plan_rotation(_squad(), FORMATION, bench_size=3)
    assert plan.starters == ("g1", "d1", "d2", "d3", "d4",
                             "m1", "m2", "m3", "m4", "f1", "f2")
    # Goalkeeper cover first, then freshest remaining; the
    # overloaded defender may sit on the bench, the youth may not.
    assert plan.bench == ("g2", "m5", "d5")
    assert plan.rested == ("d5", "f3")
    assert plan.starter_acwr_bp_total == 100_000
    assert plan.starter_acwr_bp_max == 10_000
    assert plan.bench_acwr_bp_total == 40_000


def test_plan_refuses_shortage_and_bad_formation() -> None:
    thin = tuple(p for p in _squad() if p.player_id not in ("d3", "d4"))
    with pytest.raises(RefusalError) as caught:
        plan_rotation(thin, FORMATION, bench_size=0)
    assert caught.value.code == "squad_shortage"
    assert "DF" in caught.value.message
    with pytest.raises(RefusalError) as caught:
        plan_rotation(_squad(), (("GK", 1), ("DF", 4), ("MF", 4), ("FW", 1)))
    assert caught.value.code == "squad_formation_total"
    with pytest.raises(RefusalError) as caught:
        plan_rotation(_squad(), FORMATION, bench_size=9)
    assert caught.value.code == "squad_bench_shortage"


def test_projected_loads_add_match_minutes() -> None:
    plan = plan_rotation(_squad(), FORMATION, bench_size=3)
    rows = projected_loads(plan, _squad())
    assert len(rows) == 14
    # g1: 0+90 over 0+90 is a full spike, 40000 bp.
    assert rows[0].player_id == "g1"
    assert rows[0].projected_minutes_7d == 90
    assert rows[0].projected_acwr_bp == 40_000
    # d2: (45+90) against (360+90): 40000*135/450 = 12000 bp.
    d2 = next(row for row in rows if row.player_id == "d2")
    assert d2.projected_acwr_bp == 12_000
    # Bench g2 plays 30: 40000*120/390 = 12307.69.. -> 12308 bp.
    g2 = next(row for row in rows if row.player_id == "g2")
    assert (g2.role, g2.match_minutes, g2.projected_acwr_bp) == ("bench", 30, 12_308)
