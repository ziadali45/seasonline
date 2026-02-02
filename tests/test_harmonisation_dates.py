"""Harmonised date engines: free slots ranked by clearance."""

from datetime import date

from seasonline.harmonisation import DatedFixture
from seasonline.harmonisation_dates import free_date_lines
from tests.factories import refusal_batch


def _dates_fixture(fid: int, competition: str, on: date, home: str, away: str) -> DatedFixture:
    return DatedFixture(harm_fixture_id=fid, harm_competition=competition, harm_on=on,  # dated
                        harm_home_club=home, harm_away_club=away)


FREE_FIXTURES = (
    _dates_fixture(41, "Premier", date(2026, 9, 5), "Alpha", "Beta"),
    _dates_fixture(42, "Cup", date(2026, 9, 19), "Alpha", "Gamma"),
    _dates_fixture(43, "Premier", date(2026, 9, 12), "Beta", "Gamma"))


def test_free_dates_clear_every_competition_and_rest_rule() -> None:
    free_board = free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
                                 to_on=date(2026, 9, 19), min_rest_days=2, limit=5)
    assert [row.free_on for row in free_board] == [date(2026, 9, 8), date(2026, 9, 9),
        date(2026, 9, 15), date(2026, 9, 16)]
    assert all(row.free_clearance_days > 2 for row in free_board)
    assert all(row.free_on not in (date(2026, 9, 5), date(2026, 9, 12), date(2026, 9, 19))
               for row in free_board)
    free_alpha = free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
                                 to_on=date(2026, 9, 19), clubs=("Alpha",), min_rest_days=2)
    assert free_alpha[0].free_on == date(2026, 9, 12)
    assert free_alpha[0].free_clearance_days == 7 and free_alpha[0].free_verdict == "wide"
    assert free_alpha[0].free_weekday == "Saturday"
    assert free_alpha[0].free_nearest_on == date(2026, 9, 5)


def test_free_dates_empty_is_an_answer_and_bounds_refuse() -> None:
    free_none = free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 4),
                                to_on=date(2026, 9, 7), min_rest_days=2)
    assert free_none == ()
    with refusal_batch("free_dates_empty_is_an_answer_and_bounds_refuse") as case:
        case('harm_free_span',
             lambda: free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 7), to_on=date(2026, 9,
             5)))
        case("harm_free_rest", lambda: free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
            to_on=date(2026, 9, 19), min_rest_days=15))
        case("harm_free_limit", lambda: free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
            to_on=date(2026, 9, 19), limit=0))
        case("harm_free_clubs", lambda: free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
            to_on=date(2026, 9, 19), clubs=("Alpha", "Alpha")))
        case("harm_free_club_unknown", lambda: free_date_lines(FREE_FIXTURES,
            from_on=date(2026, 9, 5), to_on=date(2026, 9, 19), clubs=("Delta",)))


def test_displacement_judges_new_date_against_other_competitions() -> None:
    from seasonline.harmonisation_dates import displacement_lines

    displaced_calendar = (*FREE_FIXTURES,
        _dates_fixture(44, "Premier", date(2026, 9, 26), "Alpha", "Beta"),
        _dates_fixture(45, "Cup", date(2026, 10, 10), "Beta", "Gamma"))
    displaced_postponed = (
        (_dates_fixture(44, "Premier", date(2026, 9, 26), "Alpha", "Beta"), date(2026, 9, 5)),
        (_dates_fixture(45, "Cup", date(2026, 10, 10), "Beta", "Gamma"), date(2026, 9, 19)))
    displaced_board = displacement_lines(displaced_postponed, displaced_calendar,
                                         min_gap_days=8)
    displaced_first, displaced_second = displaced_board
    assert displaced_first.displaced_fixture_id == 44
    assert displaced_first.displaced_delay_days == 21
    assert displaced_first.displaced_knock_on == 1
    assert displaced_first.displaced_nearest_gap_days == 7
    assert displaced_first.displaced_verdict == "squeezed"
    assert displaced_second.displaced_delay_days == 21
    assert displaced_second.displaced_verdict == "clear"
    displaced_clash = displacement_lines(
        ((_dates_fixture(44, "Premier", date(2026, 9, 19), "Alpha", "Beta"),
          date(2026, 9, 5)),), FREE_FIXTURES, min_gap_days=3)
    assert displaced_clash[0].displaced_verdict == "clashing"
    assert displaced_clash[0].displaced_nearest_gap_days == 0


def test_displacement_inputs_refuse_typed() -> None:
    from seasonline.harmonisation_dates import displacement_lines

    displaced_one = ((_dates_fixture(46, "Cup", date(2026, 9, 5), "A", "B"),
                      date(2026, 9, 12)),)
    with refusal_batch("displacement_inputs_refuse_typed") as case:
        case('harm_displaced_empty', lambda: displacement_lines((), FREE_FIXTURES))
        case("harm_displaced_gap", lambda: displacement_lines(displaced_one, FREE_FIXTURES,
            min_gap_days=31))
        case("harm_displaced_earlier", lambda: displacement_lines(displaced_one, FREE_FIXTURES))


def test_phase_audit_names_outside_and_overlapping_spans() -> None:
    from seasonline.harmonisation_dates import phase_lines

    phase_fixtures = (
        _dates_fixture(51, "Premier", date(2026, 9, 5), "Alpha", "Beta"),
        _dates_fixture(52, "Premier", date(2027, 5, 15), "Beta", "Alpha"),
        _dates_fixture(53, "Cup", date(2026, 10, 3), "Alpha", "Gamma"),
        _dates_fixture(54, "Cup", date(2027, 1, 16), "Gamma", "Beta"),
        _dates_fixture(55, "Playoffs", date(2027, 6, 5), "Alpha", "Beta"))
    phase_board = phase_lines(phase_fixtures, season_starts_on=date(2026, 9, 1),
                              season_ends_on=date(2027, 5, 29))
    assert [row.phase_competition for row in phase_board] == ["Playoffs", "Cup", "Premier"]
    phase_playoffs, phase_cup, phase_premier = phase_board
    assert phase_playoffs.phase_verdict == "outside_window"
    assert phase_playoffs.phase_outside_window == 1 and phase_playoffs.phase_span_days == 1
    assert phase_premier.phase_verdict == "overlapping"
    assert phase_premier.phase_overlaps_with == "Cup"
    assert phase_premier.phase_max_overlap_days == 106
    assert phase_cup.phase_span_days == 106 and phase_cup.phase_fixtures == 2
    phase_sequential = phase_lines(phase_fixtures[4:], season_starts_on=date(2027, 6, 1),
                                   season_ends_on=date(2027, 6, 30))
    assert phase_sequential[0].phase_verdict == "sequential"
    assert phase_sequential[0].phase_overlaps_with is None


def test_phase_window_refuses_reversed_season() -> None:
    from seasonline.harmonisation_dates import phase_lines

    with refusal_batch("phase_window_refuses_reversed_season") as case:
        case('harm_phase_window',
             lambda: phase_lines(FREE_FIXTURES, season_starts_on=date(2027, 5, 29),
             season_ends_on=date(2026, 9, 1)))


def test_free_date_property_wider_rest_never_frees_more() -> None:
    from seasonline.harmonisation_dates import free_date_lines

    free_counts = []
    for free_rest in range(0, 8):
        free_board = free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 1),
                                     to_on=date(2026, 10, 15), min_rest_days=free_rest,
                                     limit=60)
        assert all(row.free_clearance_days > free_rest for row in free_board)
        free_counts.append(len(free_board))
    assert free_counts == sorted(free_counts, reverse=True)


def test_clash_property_fixture_order_never_changes_board() -> None:
    from seasonline.harmonisation import clash_lines

    order_fixtures = (
        _dates_fixture(61, "Premier", date(2026, 9, 5), "Alpha", "Beta"),
        _dates_fixture(62, "Cup", date(2026, 9, 5), "Alpha", "Gamma"),
        _dates_fixture(63, "Cup", date(2026, 9, 12), "Beta", "Gamma"))
    assert clash_lines(order_fixtures) == clash_lines(tuple(reversed(order_fixtures)))
    assert len(clash_lines(order_fixtures)) == 1
