"""Exact standings projections: points ranges and top-N certainty.

Certainty claims are conservative and say so: rivals may win or lose every
remaining fixture independently (even against each other), and a points tie
may fall either way on tiebreaks.  "Clinched" therefore holds under every
completion; "not clinched" may only mean the bound cannot prove it yet.
Zone, magic-number, form and schedule outlooks live in ``standings_outlook``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from seasonline.errors import require_input as _proj_check


@dataclass(frozen=True, slots=True)  # points awarded per result outcome
class ProjectionScoring:
    """Win must beat draw, draw must not lose to loss, loss may be negative."""

    win: int = 3  # points for winning one remaining fixture
    draw: int = 1  # points for drawing one remaining fixture
    loss: int = 0  # points for losing; negative models penalty scoring

    def __post_init__(self) -> None:  # scoring must reward winning
        _proj_check(self.win > self.draw >= self.loss, "proj_scoring_order",
               f"scoring {self.win}/{self.draw}/{self.loss} is not ordered")


DEFAULT_SCORING = ProjectionScoring()  # shared immutable 3/1/0 default


@dataclass(frozen=True, slots=True)  # one side's current table line
class ProjectionRow:
    """The subset of a table line projections reason about.

    ``points`` may be negative after deductions; counting fields may not.
    ``difference``/``scored`` only break head-to-head ties, and
    ``disciplinary`` ranks fewer-is-better, matching the live table.
    """

    team_id: int  # caller-stable identity used in every mapping below
    name: str  # display name, also the final deterministic tie-break
    points: int  # current points, already net of any deductions
    played: int = 0  # fixtures completed so far this season
    difference: int = 0  # overall score difference, may be negative
    scored: int = 0  # overall scores for, used after difference
    disciplinary: int = 0  # disciplinary points; fewer ranks higher

    def __post_init__(self) -> None:  # counting fields cannot be negative
        _proj_check(bool(self.name.strip()), "proj_name_blank", f"team {self.team_id} name blank")
        for label, value in (("played", self.played), ("scored", self.scored),
                             ("disciplinary", self.disciplinary)):
            _proj_check(value >= 0, "proj_count_negative", f"{label} {value} cannot be negative")


@dataclass(frozen=True, slots=True)  # reachable final-points interval
class PointsRange:
    """Minimum assumes losing out, maximum assumes winning out."""

    team_id: int  # side whose interval this is
    name: str  # side's display name, carried for reporting
    current: int  # points already banked
    minimum: int  # final points if every remaining fixture is lost
    maximum: int  # final points if every remaining fixture is won
    remaining: int  # fixtures still to play when projected


@dataclass(frozen=True, slots=True)  # points still required against one rival
class NeededPoints:
    """Strictly above means outscoring the rival's maximum, tie excluded."""

    team_id: int  # chasing side
    rival_id: int  # side to finish strictly above
    points_needed: int  # extra points guaranteeing that finish, zero if done
    achievable: bool  # whether winning out can supply that many points
    max_gain: int  # most the chasing side can still add


@dataclass(frozen=True, slots=True)  # certainty verdict for a top-N finish
class TopNStatus:
    """Threats can still reach the side; guaranteed-ahead sides cannot drop."""

    team_id: int  # side being judged
    top_n: int  # finish threshold, one meaning champions
    clinched: bool  # top-N holds under every completion of the season
    eliminated: bool  # top-N is impossible under every completion
    threats: tuple[int, ...]  # rivals whose maximum reaches the minimum
    guaranteed_ahead: tuple[int, ...]  # rivals whose minimum beats the maximum


def row_index(rows: Sequence[ProjectionRow]) -> dict[int, ProjectionRow]:
    """Index rows by id, refusing duplicates that would split a side."""
    indexed: dict[int, ProjectionRow] = {}
    for projection_row in rows:
        _proj_check(projection_row.team_id not in indexed, "proj_duplicate_team",
               f"team {projection_row.team_id} appears twice")
        indexed[projection_row.team_id] = projection_row
    _proj_check(bool(indexed), "proj_no_teams", "a projection needs at least one team")
    return indexed


def checked_remaining(indexed: Mapping[int, ProjectionRow],
                       remaining: Mapping[int, int]) -> dict[int, int]:
    """Require an explicit remaining count for exactly the known teams.

    A missing entry is refused rather than read as zero: treating an
    unreported run-in as finished would fabricate clinches.
    """
    for team_id, count in remaining.items():
        _proj_check(team_id in indexed, "proj_remaining_unknown", f"remaining names {team_id}")
        _proj_check(count >= 0, "proj_remaining_negative", f"team {team_id} has {count} left")
    missing = sorted(set(indexed) - set(remaining))
    _proj_check(not missing, "proj_remaining_missing", f"no remaining count for {missing}")
    return dict(remaining)


def range_of(row: ProjectionRow, remaining: int, scoring: ProjectionScoring) -> PointsRange:
    """Interval for one row whose inputs are already validated."""
    return PointsRange(row.team_id, row.name, row.points, row.points + remaining * scoring.loss,
                       row.points + remaining * scoring.win, remaining)


def subject_row(indexed: Mapping[int, ProjectionRow], team_id: int) -> ProjectionRow:
    """Fetch the judged row or refuse an unknown id."""
    row = indexed.get(team_id)
    _proj_check(row is not None, "proj_unknown_team", f"team {team_id} is not in the table")
    return row if row is not None else indexed[team_id]


def require_distinct(row: ProjectionRow, rival: ProjectionRow, context: str) -> None:
    """Refuse a side chasing itself in the ``context`` comparison."""
    _proj_check(row.team_id != rival.team_id, "proj_self_rival",
                f"team {row.team_id} cannot chase itself ({context})")


def require_top_n(top_n: int, total: int, context: str) -> None:
    """Refuse a finish threshold outside a ``total``-team table."""
    _proj_check(1 <= top_n <= total, "proj_top_n_range",
                f"{context} top {top_n} outside a {total}-team table")


def points_range(row: ProjectionRow, remaining: int,
                 scoring: ProjectionScoring = DEFAULT_SCORING) -> PointsRange:
    """Reachable final-points interval for one side."""
    _proj_check(remaining >= 0, "proj_remaining_negative", f"{remaining} fixtures cannot remain")
    return range_of(row, remaining, scoring)


def projection_table(rows: Sequence[ProjectionRow], remaining: Mapping[int, int],
                     scoring: ProjectionScoring = DEFAULT_SCORING) -> tuple[PointsRange, ...]:
    """Every side's interval, ordered by ceiling, current points, name, id."""
    counts = checked_remaining(row_index(rows), remaining)
    ranges = [range_of(row, counts[row.team_id], scoring) for row in rows]
    return tuple(sorted(ranges, key=lambda r: (-r.maximum, -r.current, r.name, r.team_id)))


def points_needed_to_guarantee_above(
        row: ProjectionRow, rival: ProjectionRow, *, own_remaining: int, rival_remaining: int,
        scoring: ProjectionScoring = DEFAULT_SCORING) -> NeededPoints:
    """Extra points after which ``rival`` cannot finish level or above.

    The target is the rival's maximum plus one, because finishing level
    leaves the order to tiebreaks this projection refuses to guess.
    """
    require_distinct(row, rival, "points needed")
    own = points_range(row, own_remaining, scoring)
    needed = max(0, points_range(rival, rival_remaining, scoring).maximum - row.points + 1)
    return NeededPoints(row.team_id, rival.team_id, needed,
                        needed <= own.maximum - row.points, own.maximum - row.points)


def guaranteed_above(row: ProjectionRow, rival: ProjectionRow, rival_remaining: int,
                     scoring: ProjectionScoring = DEFAULT_SCORING) -> bool:
    """True when banked points already beat the rival's ceiling."""
    require_distinct(row, rival, "guaranteed above")
    return row.points > points_range(rival, rival_remaining, scoring).maximum


def can_finish_above(row: ProjectionRow, rival: ProjectionRow, own_remaining: int,
                     scoring: ProjectionScoring = DEFAULT_SCORING,
                     ) -> bool:
    """True when winning out can still outscore the rival's banked points.

    The rival is assumed to lose out; level does not count, since a
    tiebreak could still leave the chasing side behind.
    """
    require_distinct(row, rival, "can finish above")
    return points_range(row, own_remaining, scoring).maximum > rival.points


def _rank_bounds(rows: Sequence[ProjectionRow], remaining: Mapping[int, int], team_id: int,
                 scoring: ProjectionScoring) -> tuple[list[int], list[int]]:
    """Threat and guaranteed-ahead rival ids, each sorted ascending.

    A rival threatens when its maximum reaches the subject's minimum (a tie
    may fall against the subject) and is guaranteed ahead only when its
    minimum strictly beats the subject's maximum (a tie may favour them).
    That asymmetry makes both verdicts sound under any tiebreak.
    """
    indexed = row_index(rows)
    counts = checked_remaining(indexed, remaining)
    subject = range_of(subject_row(indexed, team_id), counts[team_id], scoring)
    threats: list[int] = []
    ahead: list[int] = []
    for rival in rows:
        if rival.team_id != team_id:
            rival_range = range_of(rival, counts[rival.team_id], scoring)
            if rival_range.maximum >= subject.minimum:
                threats.append(rival.team_id)
            if rival_range.minimum > subject.maximum:
                ahead.append(rival.team_id)
    return sorted(threats), sorted(ahead)


def top_n_status(rows: Sequence[ProjectionRow], remaining: Mapping[int, int], team_id: int,
                 top_n: int, scoring: ProjectionScoring = DEFAULT_SCORING) -> TopNStatus:
    """Whether a top-``top_n`` finish is sealed, impossible, or still open."""
    require_top_n(top_n, len(rows), "certainty")
    threats, ahead = _rank_bounds(rows, remaining, team_id, scoring)
    return TopNStatus(team_id, top_n, len(threats) <= top_n - 1, len(ahead) >= top_n,
                      tuple(threats), tuple(ahead))


@dataclass(frozen=True, slots=True)  # attainable final-position interval
class RankBounds:
    """Best/worst final positions the conservative bounds cannot exclude.

    ``best_position`` counts only rivals guaranteed ahead (their minimum
    beats the subject maximum); ``worst_position`` counts every threat
    whose maximum reaches the subject minimum.  The true finish lies
    inside the interval under every completion, tiebreaks included.
    """

    team_id: int  # side whose finish interval is judged
    best_position: int  # highest finish still attainable, 1-based
    worst_position: int  # lowest finish still possible, 1-based
    guaranteed_ahead: tuple[int, ...]  # rivals certain to finish above
    threats: tuple[int, ...]  # rivals who can still finish above
    position_locked: bool  # interval collapsed to a single position


def rank_bounds(rows: Sequence[ProjectionRow], remaining: Mapping[int, int],
                team_id: int,
                scoring: ProjectionScoring = DEFAULT_SCORING) -> RankBounds:
    """Attainable-position interval for one side from the rank bounds.

    A side with no threats has locked first place; a side every rival
    is guaranteed ahead of has locked last.  Between those extremes
    the interval is deliberately wide -- rivals are treated as
    independent, so it never claims a finish is impossible when the
    fixture list might still allow it.
    """
    threats, ahead = _rank_bounds(rows, remaining, team_id, scoring)
    best = len(ahead) + 1
    worst = len(threats) + 1
    return RankBounds(team_id=team_id, best_position=best,
                      worst_position=worst,
                      guaranteed_ahead=tuple(ahead), threats=tuple(threats),
                      position_locked=best == worst)
