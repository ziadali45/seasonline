"""Welfare engines: derived minutes and load judged exactly."""

from datetime import date

from seasonline.welfare import NamingFact, derive_appearances
from tests.factories import assert_refusals

WELFARE_SEP5 = date(2026, 9, 5)


def _naming(player: int, role: str, *, sub_on: int | None = None,
            sub_off: int | None = None, match: int = 90) -> NamingFact:
    return NamingFact(naming_player_id=player, naming_on=WELFARE_SEP5, naming_competition="Premier",
                      naming_role=role, naming_match_minutes=match,
                      naming_sub_on_minute=sub_on, naming_sub_off_minute=sub_off)


def test_derived_minutes_credit_starters_substitutes_and_bench() -> None:
    derived_board = derive_appearances((
        _naming(1, "starter"), _naming(2, "starter", sub_off=63),
        _naming(3, "bench", sub_on=63), _naming(4, "bench"),
        _naming(5, "bench", sub_on=60, sub_off=85),
        _naming(6, "starter", sub_off=95)))
    derived_by_player = {row.appearance_player_id: row for row in derived_board}
    assert derived_by_player[1].appearance_minutes == 90
    assert derived_by_player[2].appearance_minutes == 63
    assert derived_by_player[3].appearance_minutes == 27
    assert derived_by_player[3].appearance_role == "substitute"
    assert derived_by_player[4].appearance_minutes == 0
    assert derived_by_player[4].appearance_role == "unused"
    assert derived_by_player[5].appearance_minutes == 25
    assert derived_by_player[6].appearance_minutes == 90


def test_naming_shapes_refuse_typed() -> None:
    assert_refusals((("welfare_namings_empty", lambda: derive_appearances(())),
        ("welfare_player_id", lambda: derive_appearances((_naming(0, "starter"),))),
        ("welfare_role_bad", lambda: derive_appearances((_naming(1, "captain"),))),
        ("welfare_match_minutes", lambda: derive_appearances((_naming(1, "starter", match=5),))),
        ("welfare_change_minute", lambda: derive_appearances(
            (_naming(1, "starter", sub_off=106),))),
        ("welfare_starter_enters", lambda: derive_appearances((_naming(1, "starter", sub_on=60),))),
        ("welfare_bench_withdrawn", lambda: derive_appearances((_naming(1, "bench", sub_off=60),))),
        ("welfare_change_order", lambda: derive_appearances(
            (_naming(1, "bench", sub_on=70, sub_off=70),))),
    ))
