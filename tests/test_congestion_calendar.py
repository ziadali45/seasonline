"""Weekly combined-calendar load: exact buckets, verdicts, refusals."""

from datetime import date

from seasonline.congestion_calendar import (
    load_share_basis_points,
    weekly_load_board,
    weekly_load_summaries,
)
from seasonline.cup_planning import CupFixtureSlot
from seasonline.errors import InputError
from tests.factories import refused


def _slot(team: int, competition: str, on: date) -> CupFixtureSlot:
    return CupFixtureSlot(slot_team_id=team, slot_competition=competition, slot_on=on)


# 2026-09-07 is a Monday; the week runs to Sunday 2026-09-13.
SLOTS = (_slot(1, "Premier", date(2026, 9, 7)), _slot(1, "Cup", date(2026, 9, 9)),
    _slot(1, "Premier", date(2026, 9, 12)), _slot(1, "Playoffs", date(2026, 9, 13)),
    _slot(1, "Premier", date(2026, 9, 19)), _slot(2, "Premier", date(2026, 9, 8)),
    _slot(2, "Championship", date(2026, 9, 10)),)


def test_weekly_board_buckets_kinds_and_verdicts() -> None:
    weekly_board = weekly_load_board(SLOTS)
    assert [(weekly_row.load_team_id, weekly_row.load_week_start.isoformat(),
             weekly_row.load_league, weekly_row.load_cup, weekly_row.load_playoff,
             weekly_row.load_total, weekly_row.load_verdict) for weekly_row in weekly_board] == [
        (1, "2026-09-07", 2, 1, 1, 4, "overloaded"), (2, "2026-09-07", 2, 0, 0, 2, "busy"),
        (1, "2026-09-14", 1, 0, 0, 1, "clear")]
    assert weekly_board[0].load_competitions == ("Cup", "Playoffs", "Premier")
    assert weekly_board[1].load_competitions == ("Championship", "Premier")


def test_weekly_board_at_cap_and_custom_names() -> None:
    weekly_board = weekly_load_board(SLOTS, max_per_week=4)
    assert weekly_board[0].load_verdict == "at_cap"
    renamed = weekly_load_board((_slot(3, "League Cup", date(2026, 9, 7)),
         _slot(3, "Finals", date(2026, 9, 8))),
        cup_competition="League Cup", playoff_competition="Finals")
    assert (renamed[0].load_cup, renamed[0].load_playoff, renamed[0].load_league) == (1, 1, 0)


def test_weekly_summaries_roll_up_per_club() -> None:
    summaries = weekly_load_summaries(SLOTS)
    assert [(row.weekly_team_id, row.weekly_weeks, row.weekly_league,
             row.weekly_cup, row.weekly_playoff,
             row.weekly_busiest_week.isoformat(), row.weekly_busiest_total,
             row.weekly_overloaded_weeks, row.weekly_multi_competition_weeks, row.weekly_verdict)
            for row in summaries] == [(1, 2, 3, 1, 1, "2026-09-07", 4, 1, 1, "overloaded"),
        (2, 1, 2, 0, 0, "2026-09-07", 2, 0, 1, "clear")]
    stretched = weekly_load_summaries(SLOTS, max_per_week=4)
    assert stretched[0].weekly_verdict == "stretched"
    assert load_share_basis_points(weekly_load_board(SLOTS)) == 6666


def test_weekly_board_refusals() -> None:
    with refused("load_cup_blank", InputError):
        weekly_load_board(SLOTS, cup_competition=" ")
    with refused("load_playoff_blank", InputError):
        weekly_load_board(SLOTS, playoff_competition="")
    with refused("load_names_clash", InputError):
        weekly_load_board(SLOTS, playoff_competition="Cup")
    with refused("load_week_cap", InputError):
        weekly_load_board(SLOTS, max_per_week=0)
    with refused("load_week_cap", InputError):
        weekly_load_board(SLOTS, max_per_week=15)
    with refused("cup_slots_empty", InputError):
        weekly_load_board(())
    with refused("load_board_empty", InputError):
        load_share_basis_points(())


def test_congestion_risk_scores_breaches_and_overload() -> None:
    from seasonline.congestion_calendar import congestion_risk_lines

    congestion_lines = congestion_risk_lines(SLOTS)
    # Club 1: gaps 2 (cross, shortfall 1), 3, 1 (cross, shortfall 2),
    # 6 -- two cross breaches, one overloaded week: 6+4+2 = 12.
    # Club 2: Premier to Championship is cross-division, gap 2
    # (shortfall 1): 3+0+1 = 4.
    assert [(row.risk_team_id, row.risk_score, row.risk_rest_breaches,
             row.risk_cross_breaches, row.risk_overloaded_weeks,
             row.risk_busiest_total, row.risk_worst_shortfall_days,
             row.risk_verdict) for row in congestion_lines] == [(1, 12, 2, 2, 1, 4, 2, "postpone"),
        (2, 4, 1, 1, 0, 2, 1, "watch")]
    calm = congestion_risk_lines((_slot(4, "Premier", date(2026, 9, 7)),
         _slot(4, "Premier", date(2026, 9, 14))))
    assert (calm[0].risk_score, calm[0].risk_verdict) == (0, "clear")
    with refused("cup_rest_minimum", InputError):
        congestion_risk_lines(SLOTS, min_rest_days=15)


def test_congestion_streaks_exact() -> None:
    from seasonline.congestion_calendar import congestion_streak_lines

    congestion_slots = (_slot(1, "Premier", date(2026, 9, 7)),
        _slot(1, "Cup", date(2026, 9, 9)), _slot(1, "Premier", date(2026, 9, 14)),
        _slot(1, "Cup", date(2026, 9, 16)), _slot(1, "Premier", date(2026, 9, 21)),
        _slot(1, "Playoffs", date(2026, 9, 23)), _slot(1, "Premier", date(2026, 10, 5)),
        _slot(2, "Premier", date(2026, 9, 7)),)
    lines = congestion_streak_lines(congestion_slots)
    assert [(row.streak_team_id, row.streak_longest_loaded_weeks,
             row.streak_starts_on.isoformat() if row.streak_starts_on else None,
             row.streak_loaded_weeks, row.streak_verdict)
            for row in lines] == [(1, 3, "2026-09-07", 3, "sustained"), (2, 0, None, 0, "clear")]
    watched = congestion_streak_lines(congestion_slots, streak_limit=4)
    assert watched[0].streak_verdict == "clear"  # 3 < limit, not watch=2
    with refused("load_streak_limit", InputError):
        congestion_streak_lines(congestion_slots, streak_limit=0)


def test_competition_mix_and_rest_gaps_exact() -> None:
    from seasonline.congestion_calendar import (
        competition_mix_lines,
        rest_gap_lines,
    )

    mix = competition_mix_lines(SLOTS)
    assert [(row.mix_team_id, row.mix_total, row.mix_league_basis_points,
             row.mix_cup_basis_points, row.mix_playoff_basis_points,
             row.mix_competitions, row.mix_verdict) for row in mix] == [
        (1, 5, 6_000, 2_000, 2_000, 3, "cup_heavy"), (2, 2, 10_000, 0, 0, 2, "league_only")]
    gaps = rest_gap_lines(SLOTS)
    # Club 1 gaps: 2, 3, 1, 6 (mean 3.0 days = 4285bp of a week).
    assert [(row.gap_team_id, row.gap_fixtures, row.gap_same_day,
             row.gap_one_day, row.gap_two_days, row.gap_three_plus,
             row.gap_mean_basis_points, row.gap_verdict)
            for row in gaps] == [(1, 5, 0, 1, 1, 2, 4_285, "tight"),
        (2, 2, 0, 0, 1, 0, 2_857, "tight")]
    single = rest_gap_lines((_slot(9, "Premier", date(2026, 9, 7)),))
    assert single[0].gap_verdict == "single"
    with refused("load_mix_heavy", InputError):
        competition_mix_lines(SLOTS, heavy_bp=10_001)
    with refused("load_gap_minimum", InputError):
        rest_gap_lines(SLOTS, min_rest_days=15)


def test_congestion_summary_exact() -> None:
    from seasonline.congestion_calendar import congestion_summary

    summary = congestion_summary(SLOTS)
    assert (summary.summary_clubs, summary.summary_fixtures,
            summary.summary_competitions, summary.summary_clubs_overloaded,
            summary.summary_clubs_at_risk, summary.summary_rest_breaches,
            summary.summary_cross_breaches, summary.summary_overloaded_weeks,
            summary.summary_worst_club_id, summary.summary_worst_score,
            summary.summary_verdict) == (
        2, 7, ("Championship", "Cup", "Playoffs", "Premier"), 1, 1, 3, 3, 1, 1, 12, "congested")
    calm = congestion_summary((_slot(1, "Premier", date(2026, 9, 7)),
                               _slot(1, "Premier", date(2026, 9, 14))))
    assert (calm.summary_verdict, calm.summary_worst_score) == ("clear", 0)


def test_venue_clash_lines_exact() -> None:
    from seasonline.congestion_calendar import venue_clash_lines

    lines = venue_clash_lines((("Arena", "Premier", date(2026, 9, 12)),
        ("Arena", "Cup", date(2026, 9, 12)), ("Arena", "Premier", date(2026, 9, 19)),
        ("Dome", "Premier", date(2026, 9, 12)),))
    assert [(row.venue_name, row.venue_fixtures, row.venue_competitions,
             row.venue_same_day, row.venue_busiest_week.isoformat(),
             row.venue_busiest_week_fixtures, row.venue_verdict)
            for row in lines] == [("Arena", 3, ("Cup", "Premier"), 1, "2026-09-07", 2, "shared"),
        ("Dome", 1, ("Premier",), 0, "2026-09-07", 1, "clear")]
    overloaded = venue_clash_lines((("Arena", "Premier", date(2026, 9, 7)),
        ("Arena", "Cup", date(2026, 9, 8)),), max_per_week=1)
    assert overloaded[0].venue_verdict == "overloaded"
    with refused("venue_fixtures_empty", InputError):
        venue_clash_lines(())
    with refused("venue_fixture_duplicate", InputError):
        venue_clash_lines((("Arena", "Cup", date(2026, 9, 8)), ("Arena", "Cup", date(2026, 9, 8))))


def test_postponement_candidates_exact() -> None:
    from seasonline.congestion_calendar import postponement_candidates

    candidates = postponement_candidates(SLOTS)
    assert candidates
    assert candidates[0].candidate_relief >= candidates[-1].candidate_relief
    assert all(postponement_row.candidate_relief > 0 for postponement_row in candidates)
    top = candidates[0]
    assert (top.candidate_team_id, top.candidate_week_total) == (1, 4)
    calm = postponement_candidates((_slot(1, "Premier", date(2026, 9, 7)),
         _slot(1, "Premier", date(2026, 9, 14))))
    assert calm == ()
    limited = postponement_candidates(SLOTS, limit=1)
    assert len(limited) == 1
    with refused("load_candidate_limit", InputError):
        postponement_candidates(SLOTS, limit=0)


def test_competition_pair_lines_exact() -> None:
    from seasonline.congestion_spans import competition_pair_lines

    competition_lines = competition_pair_lines(SLOTS)
    assert [(competition_row.pair_from_competition, competition_row.pair_to_competition,
             competition_row.pair_gaps, competition_row.pair_minimum_gap_days,
             competition_row.pair_mean_gap_basis_points, competition_row.pair_breaches,
             competition_row.pair_verdict) for competition_row in competition_lines] == [
        ("Premier", "Playoffs", 1, 1, 1_428, 1, "squeezed"),
        ("Premier", "Championship", 1, 2, 2_857, 1, "squeezed"),
        ("Premier", "Cup", 1, 2, 2_857, 1, "squeezed"),
        ("Cup", "Premier", 1, 3, 4_285, 0, "tight"),
        ("Playoffs", "Premier", 1, 6, 8_571, 0, "clear")]
    with refused("load_pair_empty", InputError):
        competition_pair_lines((_slot(1, "Premier", date(2026, 9, 7)),))


def test_club_span_lines_exact() -> None:
    from seasonline.congestion_spans import club_span_lines

    span_lines = club_span_lines(SLOTS)
    assert [(span_row.span_team_id, span_row.span_first_on.isoformat(),
             span_row.span_last_on.isoformat(), span_row.span_days,
             span_row.span_fixtures, span_row.span_competitions,
             span_row.span_density_basis_points,
             span_row.span_longest_gap_days, span_row.span_verdict)
            for span_row in span_lines] == [
        (2, "2026-09-08", "2026-09-10", 3, 2,
         ("Championship", "Premier"), 15_555, 2, "compressed"),
        (1, "2026-09-07", "2026-09-19", 13, 5,
         ("Cup", "Playoffs", "Premier"), 8_974, 6, "compressed")]
    span_single = club_span_lines(
        (_slot(7, "Premier", date(2026, 10, 3)),))
    assert (span_single[0].span_days, span_single[0].span_longest_gap_days,
            span_single[0].span_verdict) == (1, 0, "compressed")
    span_spread = club_span_lines((
        _slot(8, "Premier", date(2026, 9, 5)),
        _slot(8, "Premier", date(2026, 11, 28))))
    assert span_spread[0].span_verdict == "spread"
    assert span_spread[0].span_longest_gap_days == 84


def test_weekday_load_lines_exact() -> None:
    from seasonline.congestion_spans import weekday_load_lines

    weekday_lines = weekday_load_lines(SLOTS)
    assert [(weekday_row.weekday_name, weekday_row.weekday_fixtures,
             weekday_row.weekday_clubs, weekday_row.weekday_competitions,
             weekday_row.weekday_share_basis_points,
             weekday_row.weekday_verdict) for weekday_row in
            weekday_lines] == [
        ("Saturday", 2, 1, ("Premier",), 2_857, "standard"),
        ("Monday", 1, 1, ("Premier",), 1_428, "standard"),
        ("Tuesday", 1, 1, ("Premier",), 1_428, "standard"),
        ("Wednesday", 1, 1, ("Cup",), 1_428, "standard"),
        ("Thursday", 1, 1, ("Championship",), 1_428, "standard"),
        ("Sunday", 1, 1, ("Playoffs",), 1_428, "standard")]


def test_month_load_lines_exact() -> None:
    from seasonline.congestion_spans import month_load_lines

    monthload_lines = month_load_lines(SLOTS)
    assert [(monthload_row.monthload_start.isoformat(),
             monthload_row.monthload_fixtures,
             monthload_row.monthload_clubs,
             monthload_row.monthload_competitions,
             monthload_row.monthload_share_basis_points,
             monthload_row.monthload_busiest_club_fixtures,
             monthload_row.monthload_verdict)
            for monthload_row in monthload_lines] == [
        ("2026-09-01", 7, 2,
         ("Championship", "Cup", "Playoffs", "Premier"),
         10_000, 5, "peak")]
    monthload_two = month_load_lines((
        _slot(1, "Premier", date(2026, 9, 26)),
        _slot(1, "Cup", date(2026, 10, 3)),
        _slot(2, "Premier", date(2026, 10, 3))))
    assert [(monthload_row.monthload_start.isoformat(),
             monthload_row.monthload_fixtures,
             monthload_row.monthload_verdict)
            for monthload_row in monthload_two] == [
        ("2026-09-01", 1, "standard"), ("2026-10-01", 2, "peak")]
