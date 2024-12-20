"""Combined-calendar load by week: league, cup and playoff together.

``cup_planning`` judges rolling windows and ``cup_rest`` the gaps
between fixtures; this module buckets the same slots into calendar
weeks (Monday-start) so an operator reads load the way a fixture
list is published -- one row per club per week, split by the kind
of competition filling it.  Pure functions over ``CupFixtureSlot``
values; malformed input is a typed refusal, never a repaired week.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.cup_planning import CupFixtureSlot, _checked_slots
from seasonline.errors import refuse_input_if as _load_bad
from seasonline.money import basis_points_of


class WeeklyLoadLine(NamedTuple):
    """One club's fixtures inside one Monday-start calendar week."""

    load_team_id: int
    load_week_start: date
    load_league: int
    load_cup: int
    load_playoff: int
    load_total: int
    load_competitions: tuple[str, ...]
    load_verdict: str


class WeeklyLoadSummary(NamedTuple):
    """Per-club roll-up of the weekly board across the judged slots."""

    weekly_team_id: int
    weekly_weeks: int
    weekly_league: int
    weekly_cup: int
    weekly_playoff: int
    weekly_busiest_week: date
    weekly_busiest_total: int
    weekly_overloaded_weeks: int
    weekly_multi_competition_weeks: int
    weekly_verdict: str


def _load_kind(competition: str, *, cup_competition: str, playoff_competition: str) -> str:
    """Bucket one competition name as cup, playoff or league."""
    if competition == cup_competition:
        return "cup"
    return "playoff" if competition == playoff_competition else "league"


def _checked_load_names(cup_competition: str, playoff_competition: str, max_per_week: int) -> None:
    """Shared bounds for the weekly board's names and weekly cap."""
    _load_bad(not cup_competition.strip(), "load_cup_blank",
              "cup competition name must be non-blank")
    _load_bad(not playoff_competition.strip(), "load_playoff_blank",
              "playoff competition name must be non-blank")
    _load_bad(cup_competition == playoff_competition, "load_names_clash",
              "cup and playoff competitions must differ")
    _load_bad(not 1 <= max_per_week <= 14, "load_week_cap", "weekly fixture cap must lie in 1..14")


def weekly_load_board(slots: Sequence[CupFixtureSlot], *, cup_competition: str = "Cup",
                      playoff_competition: str = "Playoffs",
                      max_per_week: int = 3) -> tuple[WeeklyLoadLine, ...]:
    """Fixtures per club per week, split league/cup/playoff.

    Every competition that is neither the named cup nor the named
    playoff division counts as league, however many league
    divisions the season fields.  A week is ``overloaded`` above
    ``max_per_week`` fixtures, ``at_cap`` exactly on it, ``busy``
    one below it when that still spans two competitions, and
    ``clear`` otherwise -- two competitions in one week is the
    congestion signal even under the cap.  Rows sort by week,
    then heaviest load, then club, so a published week reads
    worst-first.
    """
    _checked_load_names(cup_competition, playoff_competition, max_per_week)
    load_ordered = _checked_slots(slots)
    load_buckets: dict[tuple[int, date], list[CupFixtureSlot]] = {}
    for load_slot in load_ordered:
        load_monday = load_slot.slot_on - timedelta(days=load_slot.slot_on.weekday())
        load_buckets.setdefault((load_slot.slot_team_id, load_monday), []).append(load_slot)
    load_lines: list[WeeklyLoadLine] = []
    for (load_team, load_monday), load_week in load_buckets.items():
        load_kinds = [_load_kind(slot.slot_competition, cup_competition=cup_competition,
                                 playoff_competition=playoff_competition)
                      for slot in load_week]
        load_total = len(load_week)
        load_span = len({slot.slot_competition for slot in load_week})
        load_verdict = ("overloaded" if load_total > max_per_week
                        else "at_cap" if load_total == max_per_week
                        else "busy" if load_span > 1 else "clear")
        load_lines.append(WeeklyLoadLine(load_team_id=load_team, load_week_start=load_monday,
            load_league=load_kinds.count("league"), load_cup=load_kinds.count("cup"),
            load_playoff=load_kinds.count("playoff"), load_total=load_total,
            load_competitions=tuple(sorted({slot.slot_competition for slot in load_week})),
            load_verdict=load_verdict))
    return tuple(sorted(load_lines, key=lambda row: (row.load_week_start, -row.load_total,
                                                     row.load_team_id)))


def weekly_load_summaries(slots: Sequence[CupFixtureSlot], *, cup_competition: str = "Cup",
                          playoff_competition: str = "Playoffs", max_per_week: int = 3
                          ) -> tuple[WeeklyLoadSummary, ...]:
    """Per-club weekly roll-up: busiest week and overloaded count.

    The busiest week breaks ties to the earliest Monday, so the
    first week an operator must relieve is the one named.  The
    verdict is ``overloaded`` when any week beats the cap,
    ``stretched`` when a multi-competition week sits at the cap
    without beating it, and ``clear`` otherwise.
    """
    weekly_board = weekly_load_board(slots, cup_competition=cup_competition,
        playoff_competition=playoff_competition, max_per_week=max_per_week)
    weekly_summaries: list[WeeklyLoadSummary] = []
    for weekly_team in sorted({row.load_team_id for row in weekly_board}):
        weekly_mine = [row for row in weekly_board
                       if row.load_team_id == weekly_team]
        weekly_busiest = max(weekly_mine, key=lambda row: (
            row.load_total, -row.load_week_start.toordinal()))
        weekly_over = sum(1 for row in weekly_mine
                          if row.load_verdict == "overloaded")
        weekly_multi = sum(1 for row in weekly_mine
                           if len(row.load_competitions) > 1)
        weekly_verdict = ("overloaded" if weekly_over
                          else "stretched" if any(row.load_verdict == "at_cap"
                              and len(row.load_competitions) > 1
                              for row in weekly_mine) else "clear")
        weekly_summaries.append(WeeklyLoadSummary(
            weekly_team_id=weekly_team, weekly_weeks=len(weekly_mine),
            weekly_league=sum(row.load_league for row in weekly_mine),
            weekly_cup=sum(row.load_cup for row in weekly_mine),
            weekly_playoff=sum(row.load_playoff for row in weekly_mine),
            weekly_busiest_week=weekly_busiest.load_week_start,
            weekly_busiest_total=weekly_busiest.load_total, weekly_overloaded_weeks=weekly_over,
            weekly_multi_competition_weeks=weekly_multi, weekly_verdict=weekly_verdict))
    return tuple(sorted(weekly_summaries, key=lambda row: (-row.weekly_overloaded_weeks,
                                         -row.weekly_busiest_total, row.weekly_team_id)))


def load_share_basis_points(board: Sequence[WeeklyLoadLine]) -> int:
    """Share of judged club-weeks that span two-plus competitions.

    Basis points floored once; an empty board refuses rather than
    reporting a fabricated zero share over no weeks at all.
    """
    _load_bad(not board, "load_board_empty", "at least one weekly load line is required")
    load_multi = sum(1 for row in board if len(row.load_competitions) > 1)
    return basis_points_of(load_multi, len(board))


class CongestionRiskLine(NamedTuple):
    """Postponement risk for one club across the combined calendar."""

    risk_team_id: int
    risk_score: int
    risk_rest_breaches: int
    risk_cross_breaches: int
    risk_overloaded_weeks: int
    risk_busiest_total: int
    risk_worst_shortfall_days: int
    risk_verdict: str


def congestion_risk_lines(slots: Sequence[CupFixtureSlot], *,
                          min_rest_days: int = 2, max_per_week: int = 3,
                          cup_competition: str = "Cup", playoff_competition: str = "Playoffs"
                          ) -> tuple[CongestionRiskLine, ...]:
    """Postponement risk per club from rest breaches and weekly load.

    The score is an exact, auditable sum, never a model: each rest
    breach across a competition boundary weighs three, a breach
    inside one competition two, each overloaded week four, and
    each day of worst shortfall one.  Cross-competition breaches
    weigh more because neither competition's scheduler owns the
    gap, so no single postponement conversation fixes it.  The
    verdict is ``postpone`` at score eight or more, ``watch`` at
    three or more, and ``clear`` below that.  Rows sort worst
    score first, then club.
    """
    from seasonline.cup_rest import rest_violations

    risk_summaries = weekly_load_summaries(slots, cup_competition=cup_competition,
        playoff_competition=playoff_competition, max_per_week=max_per_week)
    risk_breaches = rest_violations(slots, min_rest_days=min_rest_days)
    risk_lines: list[CongestionRiskLine] = []
    for risk_summary in risk_summaries:
        risk_own = [row for row in risk_breaches
                    if row.rest_team_id == risk_summary.weekly_team_id]
        risk_cross = sum(1 for row in risk_own if row.rest_cross_competition)
        risk_worst = max((row.rest_shortfall_days for row in risk_own), default=0)
        risk_score = (3 * risk_cross + 2 * (len(risk_own) - risk_cross)
                      + 4 * risk_summary.weekly_overloaded_weeks + risk_worst)
        risk_verdict = ("postpone" if risk_score >= 8
                        else "watch" if risk_score >= 3 else "clear")
        risk_lines.append(CongestionRiskLine(
            risk_team_id=risk_summary.weekly_team_id, risk_score=risk_score,
            risk_rest_breaches=len(risk_own), risk_cross_breaches=risk_cross,
            risk_overloaded_weeks=risk_summary.weekly_overloaded_weeks,
            risk_busiest_total=risk_summary.weekly_busiest_total,
            risk_worst_shortfall_days=risk_worst, risk_verdict=risk_verdict))
    return tuple(sorted(risk_lines, key=lambda row: (-row.risk_score, row.risk_team_id)))


class CongestionStreakLine(NamedTuple):
    """Longest run of loaded weeks for one club."""

    streak_team_id: int
    streak_longest_loaded_weeks: int
    streak_starts_on: date | None
    streak_loaded_weeks: int
    streak_verdict: str


def congestion_streak_lines(slots: Sequence[CupFixtureSlot], *, cup_competition: str = "Cup",
                            playoff_competition: str = "Playoffs", max_per_week: int = 3,
                            streak_limit: int = 3) -> tuple[CongestionStreakLine, ...]:
    """Consecutive loaded weeks per club across competitions.

    A week is loaded when it sits at or over the weekly cap or
    spans two-plus competitions under it (the board's ``busy``);
    a calendar week with no fixture breaks the run, because a
    clear week is recovery however loaded its neighbours are.
    The verdict is ``sustained`` when the longest run reaches
    ``streak_limit`` weeks, ``watch`` at two, and ``clear``
    below that.  The streak start is the Monday the longest run
    began, earliest on ties, or ``None`` with no loaded week.
    """
    _load_bad(not 1 <= streak_limit <= 52, "load_streak_limit",
              "streak limit must lie in 1..52 weeks")
    streak_board = weekly_load_board(slots, cup_competition=cup_competition,
        playoff_competition=playoff_competition, max_per_week=max_per_week)
    streak_lines: list[CongestionStreakLine] = []
    for streak_team in sorted({row.load_team_id for row in streak_board}):
        streak_mine = [row for row in streak_board
                       if row.load_team_id == streak_team]
        streak_loaded = [row for row in streak_mine
                         if row.load_verdict != "clear"]
        streak_best = 0
        streak_best_start: date | None = None
        streak_run = 0
        streak_run_start: date | None = None
        streak_previous: date | None = None
        for streak_row in streak_loaded:
            if (streak_previous is not None
                    and (streak_row.load_week_start
                         - streak_previous).days == 7):
                streak_run += 1
            else:
                streak_run = 1
                streak_run_start = streak_row.load_week_start
            if streak_run > streak_best:
                streak_best = streak_run
                streak_best_start = streak_run_start
            streak_previous = streak_row.load_week_start
        streak_verdict = ("sustained" if streak_best >= streak_limit
                          else "watch" if streak_best == 2 else "clear")
        streak_lines.append(CongestionStreakLine(streak_team_id=streak_team,
            streak_longest_loaded_weeks=streak_best, streak_starts_on=streak_best_start,
            streak_loaded_weeks=len(streak_loaded), streak_verdict=streak_verdict))
    return tuple(sorted(streak_lines, key=lambda row: (
        -row.streak_longest_loaded_weeks, row.streak_team_id)))


class CompetitionMixLine(NamedTuple):
    """One club's calendar split by competition kind, in shares."""

    mix_team_id: int
    mix_total: int
    mix_league_basis_points: int
    mix_cup_basis_points: int
    mix_playoff_basis_points: int
    mix_competitions: int
    mix_verdict: str


def competition_mix_lines(slots: Sequence[CupFixtureSlot], *, cup_competition: str = "Cup",
                          playoff_competition: str = "Playoffs", heavy_bp: int = 2500
                          ) -> tuple[CompetitionMixLine, ...]:
    """League/cup/playoff share of each club's combined calendar.

    Shares are basis points of the club's own fixture total,
    floored per kind, so the three may sum a point or two under
    10000 -- the raw total beside them keeps that honest.  The
    verdict is ``cup_heavy`` when cup plus playoff share beats
    ``heavy_bp``, ``mixed`` when the club plays two-plus kinds
    under that, and ``league_only`` otherwise: a club whose
    season is a quarter knockout football plans recovery
    differently from a league-only side.  Rows sort heaviest
    knockout share first, then club.
    """
    _load_bad(not 0 <= heavy_bp <= 10_000, "load_mix_heavy",
              "heavy share threshold must lie in 0..10000bp")
    _checked_load_names(cup_competition, playoff_competition, 3)
    mix_ordered = _checked_slots(slots)
    mix_lines: list[CompetitionMixLine] = []
    for mix_team in sorted({slot.slot_team_id for slot in mix_ordered}):
        mix_mine = [slot for slot in mix_ordered
                    if slot.slot_team_id == mix_team]
        mix_kinds = [_load_kind(slot.slot_competition, cup_competition=cup_competition,
                                playoff_competition=playoff_competition)
                     for slot in mix_mine]
        mix_total = len(mix_mine)
        mix_cup_bp = basis_points_of(mix_kinds.count("cup"), mix_total)
        mix_playoff_bp = basis_points_of(mix_kinds.count("playoff"), mix_total)
        mix_verdict = ("cup_heavy" if mix_cup_bp + mix_playoff_bp > heavy_bp
            else "mixed" if len(set(mix_kinds)) > 1 else "league_only")
        mix_lines.append(CompetitionMixLine(mix_team_id=mix_team, mix_total=mix_total,
            mix_league_basis_points=basis_points_of(mix_kinds.count("league"), mix_total),
            mix_cup_basis_points=mix_cup_bp, mix_playoff_basis_points=mix_playoff_bp,
            mix_competitions=len({slot.slot_competition
                                  for slot in mix_mine}), mix_verdict=mix_verdict))
    return tuple(sorted(mix_lines, key=lambda row: (
        -(row.mix_cup_basis_points + row.mix_playoff_basis_points), row.mix_team_id)))


class RestGapLine(NamedTuple):
    """Rest-gap distribution for one club across competitions."""

    gap_team_id: int
    gap_fixtures: int
    gap_same_day: int
    gap_one_day: int
    gap_two_days: int
    gap_three_plus: int
    gap_mean_basis_points: int
    gap_verdict: str


def rest_gap_lines(slots: Sequence[CupFixtureSlot], *,
                   min_rest_days: int = 2) -> tuple[RestGapLine, ...]:
    """Gap histogram between consecutive fixtures per club.

    Buckets count whole-date gaps of 0, 1, 2 and 3-plus days
    across every competition boundary; the mean gap is reported
    in basis points of a week (10000bp is a seven-day mean) so
    clubs compare on one scale.  A club with one fixture has no
    gap to judge and reports ``single`` rather than a fabricated
    clear.  The verdict is ``tight`` when any gap does not
    exceed ``min_rest_days``, else ``clear``.
    """
    from itertools import pairwise

    _load_bad(not 0 <= min_rest_days <= 14, "load_gap_minimum",
              "minimum rest must lie in 0..14 days")
    gap_ordered = _checked_slots(slots)
    gap_lines: list[RestGapLine] = []
    for gap_team in sorted({slot.slot_team_id for slot in gap_ordered}):
        gap_mine = [slot for slot in gap_ordered
                    if slot.slot_team_id == gap_team]
        gap_gaps = [(later.slot_on - earlier.slot_on).days
                    for earlier, later in pairwise(gap_mine)]
        gap_verdict = ("single" if not gap_gaps
                       else "tight" if min(gap_gaps) <= min_rest_days
                       else "clear")
        gap_lines.append(RestGapLine(gap_team_id=gap_team, gap_fixtures=len(gap_mine),
            gap_same_day=gap_gaps.count(0), gap_one_day=gap_gaps.count(1),
            gap_two_days=gap_gaps.count(2), gap_three_plus=sum(1 for gap in gap_gaps if gap >= 3),
            gap_mean_basis_points=basis_points_of(
                sum(gap_gaps), len(gap_gaps) * 7) if gap_gaps else 0, gap_verdict=gap_verdict))
    gap_rank = {"tight": 0, "clear": 1, "single": 2}
    return tuple(sorted(gap_lines, key=lambda row: (gap_rank[row.gap_verdict], row.gap_team_id)))


class CongestionSummary(NamedTuple):
    """Season-level congestion across every club and competition."""

    summary_clubs: int
    summary_fixtures: int
    summary_competitions: tuple[str, ...]
    summary_clubs_overloaded: int
    summary_clubs_at_risk: int
    summary_rest_breaches: int
    summary_cross_breaches: int
    summary_overloaded_weeks: int
    summary_worst_club_id: int
    summary_worst_score: int
    summary_verdict: str


def congestion_summary(slots: Sequence[CupFixtureSlot], *,
                       min_rest_days: int = 2, max_per_week: int = 3, cup_competition: str = "Cup",
                       playoff_competition: str = "Playoffs") -> CongestionSummary:
    """One-line season congestion verdict over the combined calendar.

    Composes the weekly board and the risk lines: clubs with an
    overloaded week, clubs at postponement risk, breach totals
    and the worst club by risk score.  The verdict is
    ``congested`` when any club is at postponement risk,
    ``stretched`` when any week is overloaded or any breach is
    cross-competition, and ``clear`` otherwise -- the season
    reads congested exactly when a club does, never averaged
    away across clubs with light calendars.
    """
    summary_board = weekly_load_board(slots, cup_competition=cup_competition,
        playoff_competition=playoff_competition, max_per_week=max_per_week)
    summary_risk = congestion_risk_lines(
        slots, min_rest_days=min_rest_days, max_per_week=max_per_week,
        cup_competition=cup_competition, playoff_competition=playoff_competition)
    summary_worst = max(summary_risk, key=lambda row: (row.risk_score, -row.risk_team_id))
    summary_overloaded_weeks = sum(1 for row in summary_board if row.load_verdict == "overloaded")
    summary_cross = sum(row.risk_cross_breaches for row in summary_risk)
    summary_at_risk = sum(1 for row in summary_risk
                          if row.risk_verdict == "postpone")
    summary_verdict = ("congested" if summary_at_risk
        else "stretched" if summary_overloaded_weeks or summary_cross
        else "clear")
    return CongestionSummary(summary_clubs=len({row.load_team_id for row in summary_board}),
        summary_fixtures=sum(row.load_total for row in summary_board),
        summary_competitions=tuple(sorted({competition for row in summary_board
             for competition in row.load_competitions})), summary_clubs_overloaded=len(
            {row.load_team_id for row in summary_board
             if row.load_verdict == "overloaded"}), summary_clubs_at_risk=summary_at_risk,
        summary_rest_breaches=sum(row.risk_rest_breaches
                                  for row in summary_risk), summary_cross_breaches=summary_cross,
        summary_overloaded_weeks=summary_overloaded_weeks,
        summary_worst_club_id=summary_worst.risk_team_id,
        summary_worst_score=summary_worst.risk_score, summary_verdict=summary_verdict)


class VenueClashLine(NamedTuple):
    """One venue hosting fixtures from several competitions."""

    venue_name: str
    venue_fixtures: int
    venue_competitions: tuple[str, ...]
    venue_same_day: int
    venue_busiest_week: date
    venue_busiest_week_fixtures: int
    venue_verdict: str


def venue_clash_lines(fixtures: Sequence[tuple[str, str, date]], *,
        max_per_week: int = 4) -> tuple[VenueClashLine, ...]:
    """Venue load across competitions from (venue, competition, date).

    A venue shared by league and cup is judged on the combined
    calendar like a club: same-day counts dates hosting two-plus
    fixtures, the busiest Monday-start week is named, and the
    verdict is ``overloaded`` above ``max_per_week`` fixtures in
    that week, ``shared`` when competitions mix under it, and
    ``clear`` otherwise.  Exact duplicate fixtures refuse.
    """
    _load_bad(not fixtures, "venue_fixtures_empty", "at least one venue fixture is required")
    _load_bad(not 1 <= max_per_week <= 21, "venue_week_cap", "venue weekly cap must lie in 1..21")
    _load_bad(any(not venue.strip() or not competition.strip()
                  for venue, competition, _on in fixtures),
              "venue_fixture_blank", "venue and competition must be named")
    _load_bad(len(set(fixtures)) != len(fixtures), "venue_fixture_duplicate",
              "venue fixtures must be unique")
    venue_lines: list[VenueClashLine] = []
    for venue_name in sorted({fixture[0] for fixture in fixtures}):
        venue_mine = [fixture for fixture in fixtures
                      if fixture[0] == venue_name]
        venue_days = [fixture[2] for fixture in venue_mine]
        venue_weeks: dict[date, int] = {}
        for venue_day in venue_days:
            venue_monday = venue_day - timedelta(days=venue_day.weekday())
            venue_weeks[venue_monday] = venue_weeks.get(venue_monday, 0) + 1
        venue_busiest_week, venue_busiest = max(venue_weeks.items(),
            key=lambda item: (item[1], -item[0].toordinal()))
        venue_competitions = tuple(sorted({fixture[1] for fixture in venue_mine}))
        venue_verdict = ("overloaded" if venue_busiest > max_per_week
            else "shared" if len(venue_competitions) > 1 else "clear")
        venue_lines.append(VenueClashLine(venue_name=venue_name, venue_fixtures=len(venue_mine),
            venue_competitions=venue_competitions,
            venue_same_day=sum(1 for venue_day in set(venue_days)
                               if venue_days.count(venue_day) > 1),
            venue_busiest_week=venue_busiest_week, venue_busiest_week_fixtures=venue_busiest,
            venue_verdict=venue_verdict))
    venue_rank = {"overloaded": 0, "shared": 1, "clear": 2}
    return tuple(sorted(venue_lines, key=lambda row: (
        venue_rank[row.venue_verdict], -row.venue_fixtures, row.venue_name)))


class PostponementCandidate(NamedTuple):
    """One fixture whose move relieves the most congestion."""

    candidate_team_id: int
    candidate_competition: str
    candidate_on: date
    candidate_relief: int
    candidate_breaches_removed: int
    candidate_week_total: int


def postponement_candidates(slots: Sequence[CupFixtureSlot], *, min_rest_days: int = 2,
                            max_per_week: int = 3, cup_competition: str = "Cup",
                            playoff_competition: str = "Playoffs", limit: int = 5
                            ) -> tuple[PostponementCandidate, ...]:
    """Fixtures to move first, ranked by congestion relief.

    Relief is exact, not modelled: removing the fixture is
    re-judged, and relief counts rest breaches removed plus
    overloaded weeks removed, weighted as the risk score weights
    them (breach two, overloaded week four).  Only fixtures with
    positive relief are candidates; a clear calendar returns an
    empty tuple rather than naming fixtures to move for nothing.
    Ties break earliest date, then club, then competition.
    """
    from seasonline.cup_rest import rest_violations

    _load_bad(not 1 <= limit <= 50, "load_candidate_limit", "candidate limit must lie in 1..50")
    candidate_ordered = _checked_slots(slots)
    candidate_base_breaches = len(rest_violations(candidate_ordered, min_rest_days=min_rest_days))
    candidate_board = weekly_load_board(candidate_ordered, cup_competition=cup_competition,
        playoff_competition=playoff_competition, max_per_week=max_per_week)
    candidate_base_overloaded = sum(
        1 for row in candidate_board if row.load_verdict == "overloaded")
    candidate_week_totals = {(row.load_team_id, row.load_week_start): row.load_total
        for row in candidate_board}
    candidate_lines: list[PostponementCandidate] = []
    for candidate_slot in candidate_ordered:
        candidate_rest = tuple(slot for slot in candidate_ordered if slot != candidate_slot)
        if not candidate_rest:
            continue  # moving the only fixture relieves nothing
        candidate_breaches_removed = candidate_base_breaches - len(
            rest_violations(candidate_rest, min_rest_days=min_rest_days))
        candidate_overloaded_removed = candidate_base_overloaded - sum(
            1 for row in weekly_load_board(candidate_rest, cup_competition=cup_competition,
                playoff_competition=playoff_competition, max_per_week=max_per_week)
            if row.load_verdict == "overloaded")
        candidate_relief = (2 * candidate_breaches_removed
                            + 4 * candidate_overloaded_removed)
        if candidate_relief <= 0:
            continue
        candidate_monday = candidate_slot.slot_on - timedelta(
            days=candidate_slot.slot_on.weekday())
        candidate_lines.append(PostponementCandidate(candidate_team_id=candidate_slot.slot_team_id,
            candidate_competition=candidate_slot.slot_competition,
            candidate_on=candidate_slot.slot_on, candidate_relief=candidate_relief,
            candidate_breaches_removed=candidate_breaches_removed,
            candidate_week_total=candidate_week_totals[
                (candidate_slot.slot_team_id, candidate_monday)]))
    return tuple(sorted(candidate_lines, key=lambda row: (
        -row.candidate_relief, row.candidate_on, row.candidate_team_id,
        row.candidate_competition))[:limit])


class CompetitionPairLine(NamedTuple):
    """Rest gaps between one ordered pair of competitions."""

    pair_from_competition: str
    pair_to_competition: str
    pair_gaps: int
    pair_minimum_gap_days: int
    pair_mean_gap_basis_points: int
    pair_breaches: int
    pair_verdict: str


def competition_pair_lines(slots: Sequence[CupFixtureSlot], *, min_rest_days: int = 2
                           ) -> tuple[CompetitionPairLine, ...]:
    """Which competition transitions squeeze clubs hardest.

    Consecutive fixtures per club form ordered competition
    pairs (league to cup, cup to league, league to league);
    each pair's gaps are judged together.  Mean gap is basis
    points of a week.  The verdict is ``squeezed`` when any gap
    breaches the rest minimum, ``tight`` when the minimum gap
    sits within a day above it, and ``clear`` otherwise.  Rows
    sort most breaches first, then smallest mean gap.
    """
    from itertools import pairwise

    _load_bad(not 0 <= min_rest_days <= 14, "load_pair_minimum",
              "minimum rest must lie in 0..14 days")
    pair_ordered = _checked_slots(slots)
    pair_gaps: dict[tuple[str, str], list[int]] = {}
    for pair_earlier, pair_later in pairwise(pair_ordered):
        if pair_earlier.slot_team_id != pair_later.slot_team_id:
            continue  # sorted by club first; pairs never span clubs
        pair_key = (pair_earlier.slot_competition, pair_later.slot_competition)
        pair_gaps.setdefault(pair_key, []).append((pair_later.slot_on - pair_earlier.slot_on).days)
    _load_bad(not pair_gaps, "load_pair_empty", "at least one club needs two fixtures")
    pair_lines: list[CompetitionPairLine] = []
    for (pair_from, pair_to), pair_values in pair_gaps.items():
        pair_breaches = sum(1 for gap in pair_values
                            if gap <= min_rest_days)
        pair_minimum = min(pair_values)
        pair_verdict = ("squeezed" if pair_breaches
                        else "tight" if pair_minimum <= min_rest_days + 1
                        else "clear")
        pair_lines.append(CompetitionPairLine(
            pair_from_competition=pair_from, pair_to_competition=pair_to,
            pair_gaps=len(pair_values), pair_minimum_gap_days=pair_minimum,
            pair_mean_gap_basis_points=basis_points_of(sum(pair_values), len(pair_values) * 7),
            pair_breaches=pair_breaches, pair_verdict=pair_verdict))
    return tuple(sorted(pair_lines, key=lambda row: (
        -row.pair_breaches, row.pair_mean_gap_basis_points,
        row.pair_from_competition, row.pair_to_competition)))


class ClubSpanLine(NamedTuple):
    """Calendar span and fixture density for one club."""

    span_team_id: int
    span_first_on: date
    span_last_on: date
    span_days: int
    span_fixtures: int
    span_competitions: tuple[str, ...]
    span_density_basis_points: int
    span_longest_gap_days: int
    span_verdict: str


def club_span_lines(slots: Sequence[CupFixtureSlot]) -> tuple[ClubSpanLine, ...]:
    """How compressed each club's whole calendar span is.

    Density is fixtures per week over the span from first to
    last fixture inclusive, in basis points of three fixtures
    a week.  The verdict is ``compressed`` at two-thirds of
    that density or more, ``spread`` under one third, and
    ``balanced`` between, so a club crammed into a short window
    reads apart from one stretched over a season.  A single
    fixture spans one day.  Rows sort densest first, then club.
    """
    from itertools import pairwise

    span_ordered = _checked_slots(slots)
    span_lines: list[ClubSpanLine] = []
    for span_team_id in sorted({slot.slot_team_id for slot in span_ordered}):
        span_mine = [slot for slot in span_ordered
                     if slot.slot_team_id == span_team_id]
        span_first = min(slot.slot_on for slot in span_mine)
        span_last = max(slot.slot_on for slot in span_mine)
        span_days = (span_last - span_first).days + 1
        span_density = basis_points_of(len(span_mine) * 7, span_days * 3)
        span_gaps = [(later.slot_on - earlier.slot_on).days
                     for earlier, later in pairwise(span_mine)]
        span_verdict = ("compressed" if span_density >= 6_666
                        else "spread" if span_density < 3_333
                        else "balanced")
        span_lines.append(ClubSpanLine(span_team_id=span_team_id, span_first_on=span_first,
            span_last_on=span_last, span_days=span_days, span_fixtures=len(span_mine),
            span_competitions=tuple(sorted({slot.slot_competition for slot in span_mine})),
            span_density_basis_points=span_density, span_longest_gap_days=max(span_gaps, default=0),
            span_verdict=span_verdict))
    return tuple(sorted(span_lines, key=lambda row: (
        -row.span_density_basis_points, row.span_team_id)))


class WeekdayLoadLine(NamedTuple):
    """Fixture load falling on one weekday."""

    weekday_name: str
    weekday_fixtures: int
    weekday_clubs: int
    weekday_competitions: tuple[str, ...]
    weekday_share_basis_points: int
    weekday_verdict: str


def weekday_load_lines(slots: Sequence[CupFixtureSlot]) -> tuple[WeekdayLoadLine, ...]:
    """Which weekdays carry the combined calendar.

    Share is basis points of every judged fixture.  The
    verdict is ``peak`` over a third of fixtures, ``quiet``
    under a tenth, and ``standard`` between, so a calendar
    stacked on Saturdays reads apart from one spread across
    the week.  Only weekdays holding fixtures appear; an
    empty weekday is absence, not a zero line.  Rows sort
    largest share first, then weekday order Monday to Sunday.
    """
    weekday_ordered = _checked_slots(slots)
    weekday_names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    weekday_lines: list[WeekdayLoadLine] = []
    for weekday_index, weekday_name in enumerate(weekday_names):
        weekday_mine = [slot for slot in weekday_ordered
                        if slot.slot_on.weekday() == weekday_index]
        if not weekday_mine:
            continue  # no fixtures that weekday: no line to judge
        weekday_share = basis_points_of(len(weekday_mine), len(weekday_ordered))
        weekday_verdict = ("peak" if weekday_share > 3_333
                           else "quiet" if weekday_share < 1_000
                           else "standard")
        weekday_lines.append(WeekdayLoadLine(weekday_name=weekday_name,
            weekday_fixtures=len(weekday_mine), weekday_clubs=len({slot.slot_team_id
                               for slot in weekday_mine}), weekday_competitions=tuple(sorted(
                {slot.slot_competition for slot in weekday_mine})),
            weekday_share_basis_points=weekday_share, weekday_verdict=weekday_verdict))
    return tuple(sorted(weekday_lines, key=lambda row: (-row.weekday_share_basis_points,
        weekday_names.index(row.weekday_name))))


class MonthLoadLine(NamedTuple):
    """Fixture load falling in one calendar month."""

    monthload_start: date
    monthload_fixtures: int
    monthload_clubs: int
    monthload_competitions: tuple[str, ...]
    monthload_share_basis_points: int
    monthload_busiest_club_fixtures: int
    monthload_verdict: str


def month_load_lines(slots: Sequence[CupFixtureSlot]
                     ) -> tuple[MonthLoadLine, ...]:
    """Which months carry the combined calendar.

    Share is basis points of every judged fixture.  The
    verdict is ``peak`` over a third of fixtures, ``quiet``
    under a tenth, and ``standard`` between.  The busiest
    club count names the worst single-club month inside the
    total, so a month heavy only because many clubs play
    reads apart from a month crushing one club.  Rows sort
    chronologically; a calendar reads in time order.
    """
    monthload_ordered = _checked_slots(slots)
    monthload_months = sorted({date(slot.slot_on.year, slot.slot_on.month, 1)
                               for slot in monthload_ordered})
    monthload_lines: list[MonthLoadLine] = []
    for monthload_start in monthload_months:
        monthload_mine = [slot for slot in monthload_ordered
                          if slot.slot_on.year == monthload_start.year
                          and slot.slot_on.month == monthload_start.month]
        monthload_share = basis_points_of(len(monthload_mine),
                                          len(monthload_ordered))
        monthload_verdict = ("peak" if monthload_share > 3_333
                             else "quiet" if monthload_share < 1_000
                             else "standard")
        monthload_per_club = [
            sum(1 for slot in monthload_mine
                if slot.slot_team_id == monthload_team_id)
            for monthload_team_id in
            {slot.slot_team_id for slot in monthload_mine}]
        monthload_lines.append(MonthLoadLine(
            monthload_start=monthload_start,
            monthload_fixtures=len(monthload_mine),
            monthload_clubs=len({slot.slot_team_id
                                 for slot in monthload_mine}),
            monthload_competitions=tuple(sorted(
                {slot.slot_competition for slot in monthload_mine})),
            monthload_share_basis_points=monthload_share,
            monthload_busiest_club_fixtures=max(monthload_per_club),
            monthload_verdict=monthload_verdict))
    return tuple(monthload_lines)
