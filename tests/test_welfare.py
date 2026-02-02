"""Welfare engines: derived minutes and load judged exactly."""

from datetime import date

from seasonline.welfare import NamingFact, derive_appearances
from tests.factories import refusal_batch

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
    with refusal_batch("naming_shapes_refuse_typed") as case:
        case('welfare_namings_empty', lambda: derive_appearances(()))
        case("welfare_player_id", lambda: derive_appearances((_naming(0, "starter"),)))
        case("welfare_role_bad", lambda: derive_appearances((_naming(1, "captain"),)))
        case("welfare_match_minutes", lambda: derive_appearances((_naming(1, "starter", match=5),)))
        case("welfare_change_minute", lambda: derive_appearances(
            (_naming(1, "starter", sub_off=106),)))
        case("welfare_starter_enters",
             lambda: derive_appearances((_naming(1, "starter", sub_on=60),)))
        case("welfare_bench_withdrawn",
             lambda: derive_appearances((_naming(1, "bench", sub_off=60),)))
        case("welfare_change_order", lambda: derive_appearances(
            (_naming(1, "bench", sub_on=70, sub_off=70),)))


def _appearance(player: int, on: date, role: str, minutes: int,
                competition: str = "Premier") -> object:
    from seasonline.welfare import AppearanceFact

    return AppearanceFact(appearance_player_id=player, appearance_on=on,
                          appearance_competition=competition, appearance_role=role,
                          appearance_minutes=minutes, appearance_match_minutes=90)


def test_load_board_rolls_window_and_caps_exactly() -> None:
    from seasonline.welfare import load_lines

    load_facts = (
        _appearance(1, date(2026, 9, 5), "starter", 90),
        _appearance(1, date(2026, 9, 12), "starter", 90, "Cup"),
        _appearance(1, date(2026, 9, 19), "substitute", 30),
        _appearance(1, date(2026, 8, 1), "starter", 90),
        _appearance(2, date(2026, 9, 19), "unused", 0))
    load_board = load_lines(load_facts, as_of=date(2026, 9, 20), window_days=28,
                            max_minutes=180, max_appearances=6)
    load_first, load_second = load_board
    assert load_first.load_player_id == 1 and load_first.load_minutes == 210
    assert load_first.load_appearances == 3 and load_first.load_starts == 2
    assert load_first.load_substitute_appearances == 1 and load_first.load_unused_bench == 0
    assert load_first.load_competition_names == ("Cup", "Premier")
    assert load_first.load_minutes_share_basis_points == 7777
    assert load_first.load_board_verdict == "overloaded"
    assert load_second.load_minutes == 0 and load_second.load_unused_bench == 1
    assert load_second.load_board_verdict == "clear"


def test_load_board_bounds_refuse_typed() -> None:
    from seasonline.welfare import load_lines

    load_one = (_appearance(1, WELFARE_SEP5, "starter", 90),)
    with refusal_batch("load_board_bounds_refuse_typed") as case:
        case('welfare_load_window', lambda: load_lines(load_one, as_of=WELFARE_SEP5, window_days=0))
        case("welfare_load_minutes_cap", lambda: load_lines(load_one, as_of=WELFARE_SEP5,
            max_minutes=0))
        case("welfare_appearance_future", lambda: load_lines(load_one, as_of=date(2026, 9, 4)))
        case("welfare_load_empty", lambda: load_lines(load_one, as_of=date(2026, 10, 20),
            window_days=7))


def test_congestion_counts_played_matches_in_span_only() -> None:
    from seasonline.welfare import congestion_lines

    congested_facts = (
        _appearance(1, date(2026, 9, 4), "starter", 90),
        _appearance(1, date(2026, 9, 7), "starter", 90, "Cup"),
        _appearance(1, date(2026, 9, 10), "substitute", 20),
        _appearance(1, date(2026, 9, 11), "unused", 0, "Cup"),
        _appearance(2, date(2026, 9, 6), "starter", 90))
    congested_board = congestion_lines(congested_facts, window_days=7, max_matches=2)
    congested_first, congested_second = congested_board
    assert congested_first.congested_player_id == 1 and congested_first.congested_matches == 3
    assert congested_first.congested_busiest_starts_on == date(2026, 9, 4)
    assert congested_first.congested_busiest_minutes == 200
    assert congested_first.congested_competition_names == ("Cup", "Premier")
    assert congested_first.congested_board_verdict == "congested"
    assert congested_second.congested_matches == 1
    assert congested_second.congested_board_verdict == "clear"


def test_congestion_bounds_refuse_typed() -> None:
    from seasonline.welfare import congestion_lines

    congested_unused = (_appearance(1, WELFARE_SEP5, "unused", 0),)
    with refusal_batch("congestion_bounds_refuse_typed") as case:
        case('welfare_congestion_window', lambda: congestion_lines(congested_unused, window_days=0))
        case("welfare_congestion_cap", lambda: congestion_lines(congested_unused, max_matches=0))
        case("welfare_congestion_empty", lambda: congestion_lines(congested_unused))


def test_player_rest_breaches_split_cross_competition() -> None:
    from seasonline.welfare import player_rest_lines

    rest_facts = (
        _appearance(1, date(2026, 9, 6), "starter", 90),
        _appearance(1, date(2026, 9, 8), "starter", 90, "Cup"),
        _appearance(1, date(2026, 9, 15), "starter", 90),
        _appearance(2, date(2026, 9, 6), "substitute", 15),
        _appearance(3, date(2026, 9, 6), "starter", 90),
        _appearance(3, date(2026, 9, 13), "starter", 90))
    rest_board = player_rest_lines(rest_facts, min_rest_days=2)
    rest_first, rest_second, rest_third = rest_board
    assert rest_first.rest_player_id == 1 and rest_first.rest_matches == 3
    assert rest_first.rest_minimum_gap_days == 2 and rest_first.rest_breaches == 1
    assert rest_first.rest_cross_competition_breaches == 1
    assert rest_first.rest_worst_shortfall_days == 1
    assert rest_first.rest_board_verdict == "breaching"
    assert rest_third.rest_player_id == 3 and rest_third.rest_board_verdict == "clear"
    assert rest_second.rest_player_id == 2 and rest_second.rest_board_verdict == "single"
    assert rest_second.rest_minimum_gap_days is None


def test_player_rest_bounds_refuse_typed() -> None:
    from seasonline.welfare import player_rest_lines

    rest_unused = (_appearance(9, WELFARE_SEP5, "unused", 0),)
    with refusal_batch("player_rest_bounds_refuse_typed") as case:
        case('welfare_rest_minimum', lambda: player_rest_lines(rest_unused, min_rest_days=15))
        case("welfare_rest_empty", lambda: player_rest_lines(rest_unused))


def test_load_property_wider_window_never_counts_less() -> None:
    from seasonline.welfare import load_lines

    load_facts = tuple(_appearance(1, date(2026, 9, day), "starter", 90)
                       for day in (5, 12, 19, 26))
    load_minutes = []
    for load_window in (7, 14, 21, 28):
        load_board = load_lines(load_facts, as_of=date(2026, 9, 26),
                                window_days=load_window, max_minutes=10000,
                                max_appearances=100)
        load_minutes.append(load_board[0].load_minutes)
    assert load_minutes == [90, 180, 270, 360]


def test_derived_minutes_property_change_splits_the_match() -> None:
    for change_minute in range(1, 106):
        change_board = derive_appearances((
            _naming(1, "starter", sub_off=change_minute),
            _naming(2, "bench", sub_on=change_minute)))
        change_total = sum(row.appearance_minutes for row in change_board)
        assert change_total == 90, change_minute
