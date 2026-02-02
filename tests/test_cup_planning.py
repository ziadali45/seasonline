"""Exact tests for multi-competition congestion, rest and displacement."""

from datetime import date as CupDay

from seasonline.cup_planning import CupFixtureSlot, congestion_profile
from tests.factories import refusal_batch


def _slot(team: int, competition: str, day: int) -> CupFixtureSlot:
    return CupFixtureSlot(team, competition, CupDay(2026, 9, day))


def test_congestion_counts_cup_and_league_in_one_window():
    slots = [_slot(1, "league", 5), _slot(1, "cup", 8), _slot(1, "league", 12),
             _slot(1, "cup", 15), _slot(1, "league", 19), _slot(2, "league", 5),
             _slot(2, "league", 19)]
    lines = congestion_profile(slots, window_days=14, max_fixtures=4)
    assert [line.congested_team_id for line in lines] == [1, 2]
    alpha, beta = lines
    assert (alpha.congested_total, alpha.congested_cup_total) == (5, 2)
    assert (alpha.busiest_window_start, alpha.busiest_window_count) == (CupDay(2026, 9, 5), 4)
    assert alpha.busiest_window_competitions == ("cup", "league")
    assert (alpha.windows_over_limit, alpha.congestion_basis_points) == (0, 10000)
    assert alpha.congestion_verdict == "at_limit"
    assert (beta.busiest_window_count, beta.congestion_verdict) == (1, "clear")
    assert beta.congestion_basis_points == 2500


def test_congestion_overload_and_window_edges_are_inclusive():
    slots = [_slot(7, "league", 1), _slot(7, "cup", 3), _slot(7, "league", 5),
             _slot(7, "cup", 7), _slot(7, "league", 8), _slot(7, "league", 22)]
    line = congestion_profile(slots, window_days=8, max_fixtures=4)[0]
    assert (line.busiest_window_start, line.busiest_window_count) == (CupDay(2026, 9, 1), 5)
    assert line.windows_over_limit == 1
    assert (line.congestion_basis_points, line.congestion_verdict) == (12500, "overloaded")
    narrower = congestion_profile(slots, window_days=7, max_fixtures=4)[0]
    assert narrower.busiest_window_count == 4


def test_congestion_same_day_two_competitions_is_legal_and_counted():
    line = congestion_profile([_slot(3, "league", 10), _slot(3, "cup", 10)],
                              window_days=1, max_fixtures=1)[0]
    assert (line.busiest_window_count, line.congestion_verdict) == (2, "overloaded")
    assert line.congested_cup_total == 1


def test_congestion_refusals_are_typed():
    good = [_slot(1, "league", 5)]
    with refusal_batch("congestion_refusals_are_typed") as case:
        case('cup_slots_empty', lambda: congestion_profile([]))
        case("cup_window_days", lambda: congestion_profile(good, window_days=0))
        case("cup_window_days", lambda: congestion_profile(good, window_days=63))
        case("cup_window_limit", lambda: congestion_profile(good, max_fixtures=0))
        case("cup_competition_blank", lambda: congestion_profile(good, cup_competition=" "))
        case("cup_slot_team", lambda: congestion_profile([_slot(0, "league", 5)]))
        case("cup_slot_competition", lambda: congestion_profile([_slot(1, " ", 5)]))
        case("cup_slot_duplicate", lambda: congestion_profile(good + good))


def test_rest_violations_span_competition_boundaries():
    from seasonline.cup_planning import rest_summaries, rest_violations

    slots = [_slot(1, "league", 5), _slot(1, "cup", 7), _slot(1, "league", 12),
             _slot(1, "cup", 13), _slot(2, "league", 5), _slot(2, "league", 12)]
    found = rest_violations(slots, min_rest_days=2)
    assert [(row.rest_previous_on.day, row.rest_next_on.day, row.rest_gap_days,
             row.rest_shortfall_days, row.rest_cross_competition) for row in found] == [
        (12, 13, 1, 2, True), (5, 7, 2, 1, True)]
    summaries = rest_summaries(slots, min_rest_days=2)
    assert [(row.summary_team_id, row.summary_minimum_gap_days,
             row.summary_violations, row.summary_cross_competition_violations,
             row.summary_worst_shortfall_days) for row in summaries] == [
        (1, 1, 2, 2, 2), (2, 7, 0, 0, 0)]


def test_rest_gap_exactly_above_minimum_is_clear_and_single_is_none():
    from seasonline.cup_planning import rest_summaries, rest_violations

    slots = [_slot(4, "league", 1), _slot(4, "cup", 4), _slot(5, "cup", 9)]
    assert rest_violations(slots, min_rest_days=2) == ()
    single = next(row for row in rest_summaries(slots) if row.summary_team_id == 5)
    assert (single.summary_fixtures, single.summary_minimum_gap_days) == (1, None)
    same_day = rest_violations([_slot(6, "league", 3), _slot(6, "cup", 3)],
                               min_rest_days=0)
    assert [(row.rest_gap_days, row.rest_shortfall_days) for row in same_day] == [(0, 1)]


def test_rest_minimum_refusals():
    from seasonline.cup_planning import rest_violations

    with refusal_batch("rest_minimum_refusals") as case:
        case('cup_rest_minimum', lambda: rest_violations([_slot(1, 'league', 5)], min_rest_days=-1))
        case('cup_rest_minimum', lambda: rest_violations([_slot(1, 'league', 5)], min_rest_days=15))


def test_cup_displacement_pairs_nearest_cup_tie_and_side():
    from seasonline.cup_planning import cup_displacement, displacement_lines

    squeezed_slots = [_slot(1, "league", 5), _slot(1, "cup", 7), _slot(1, "league", 12),
             _slot(1, "cup", 11), _slot(1, "league", 26), _slot(2, "cup", 6),
             _slot(2, "league", 20)]
    pairs = cup_displacement(squeezed_slots, min_gap_days=3)
    assert [(row.displaced_team_id, row.displaced_league_on.day,
             row.displaced_cup_on.day, row.displaced_gap_days,
             row.displaced_side) for row in pairs] == [
        (1, 12, 11, 1, "before"), (1, 5, 7, 2, "after")]
    lines = displacement_lines(squeezed_slots, min_gap_days=3)
    assert [(row.displacement_team_id, row.displacement_league_fixtures,
             row.displacement_squeezed,
             row.displacement_share_basis_points,
             row.displacement_verdict) for row in lines] == [
        (1, 3, 2, 6666, "displaced"), (2, 1, 0, 0, "clear")]


def test_cup_displacement_same_day_and_no_league_verdict():
    from seasonline.cup_planning import cup_displacement, displacement_lines

    slots = [_slot(8, "league", 10), _slot(8, "cup", 10), _slot(9, "cup", 10)]
    pairs = cup_displacement(slots, min_gap_days=0)
    assert [(row.displaced_gap_days, row.displaced_side) for row in pairs] == [
        (0, "same_day")]
    cup_only = next(row for row in displacement_lines(slots)
                    if row.displacement_team_id == 9)
    assert (cup_only.displacement_share_basis_points,
            cup_only.displacement_verdict) == (0, "no_league")
    with refusal_batch("cup_displacement_same_day_and_no_league_verdict") as case:
        case('cup_displacement_gap', lambda: cup_displacement(slots, min_gap_days=15))
        case('cup_displacement_names', lambda: cup_displacement(slots, cup_competition='league'))


def test_congestion_property_wider_window_never_counts_less():
    slots = [_slot(1, "league", day) for day in (1, 4, 8, 11, 15, 22)]
    slots += [_slot(1, "cup", day) for day in (6, 13, 20)]
    counts = [congestion_profile(slots, window_days=window,
                                 max_fixtures=31)[0].busiest_window_count
              for window in (3, 7, 14, 21, 30)]
    assert counts == sorted(counts)
    assert counts[-1] == 9
    for limit in (1, 2, 3, 5, 9):
        line = congestion_profile(slots, window_days=30,
                                  max_fixtures=limit)[0]
        assert line.congestion_basis_points == 9 * 10000 // limit


def test_displacement_property_wider_buffer_squeezes_at_least_as_many():
    from seasonline.cup_planning import displacement_lines

    slots = [_slot(1, "league", day) for day in (1, 8, 15, 22)]
    slots += [_slot(1, "cup", day) for day in (5, 18)]
    squeezed = [displacement_lines(slots, min_gap_days=buffer)[0]
                .displacement_squeezed for buffer in (0, 2, 4, 7)]
    assert squeezed == sorted(squeezed)
    assert squeezed[0] == 0
    assert squeezed[-1] == 4
