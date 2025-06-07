"""Standings outlooks: zones, magic numbers, form, head-to-head, run-ins.

Built on the exact bounds in ``standings_projection``; the same conservative
assumptions apply (rivals independent, ties may fall either way).  Averages
stay ``Fraction`` so no float ever rounds a boundary case.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from seasonline.errors import require_input as _outlook_check
from seasonline.standings_form import (
    FormWindow,
    MiniLine,
    ScheduleStrength,
    form_window_points,
    head_to_head_order,
    remaining_counts,
    strength_of_schedule,
)
from seasonline.standings_projection import (
    DEFAULT_SCORING,
    ProjectionRow,
    ProjectionScoring,
    checked_remaining,
    range_of,
    require_top_n,
    row_index,
    subject_row,
    top_n_status,
)

__all__ = ["FormWindow", "MiniLine", "ScheduleStrength",
           "form_window_points", "head_to_head_order",
           "remaining_counts", "strength_of_schedule"]


@dataclass(frozen=True, slots=True)  # zone verdicts derived from top-N logic
class ZoneCertainty:
    """Relegation certainty is elimination from the safe places above it."""

    team_id: int  # side whose zone fate is judged
    champion_clinched: bool  # first place is already mathematically sealed
    promotion_clinched: bool  # a promotion place is sealed
    promotion_eliminated: bool  # no promotion place remains reachable
    relegation_certain: bool  # a relegation place is unavoidable
    relegation_avoided: bool  # safety from relegation is sealed


@dataclass(frozen=True, slots=True)  # classic magic-number verdict
class MagicNumber:
    """Earning ``points`` more seals the finish whatever rivals do."""

    team_id: int  # side chasing the finish
    top_n: int  # finish the magic number seals
    points: int  # additional points required, zero when already sealed
    achievable: bool  # whether the remaining fixtures can supply them
    max_gain: int  # ceiling on points still earnable


def zone_certainty(rows: Sequence[ProjectionRow], remaining: Mapping[int, int], team_id: int,
                   *, promotion_places: int, relegation_places: int,
                   scoring: ProjectionScoring = DEFAULT_SCORING) -> ZoneCertainty:
    """Champion, promotion and relegation certainty from the top-N bounds.

    The zones must leave at least one safe place between them; overlapping
    zones would make "safe" meaningless.
    """
    _outlook_check(promotion_places >= 1 and relegation_places >= 1, "proj_zone_places",
           "each zone needs at least one place")
    _outlook_check(promotion_places + relegation_places < len(rows), "proj_zone_overlap",
           f"{promotion_places}+{relegation_places} zones fill {len(rows)} places")
    champion = top_n_status(rows, remaining, team_id, 1, scoring)
    promotion = top_n_status(rows, remaining, team_id, promotion_places, scoring)
    safety = top_n_status(rows, remaining, team_id, len(rows) - relegation_places, scoring)
    return ZoneCertainty(team_id, champion.clinched, promotion.clinched, promotion.eliminated,
                         safety.eliminated, safety.clinched)


def magic_number(rows: Sequence[ProjectionRow], remaining: Mapping[int, int], team_id: int,
                 top_n: int = 1, scoring: ProjectionScoring = DEFAULT_SCORING) -> MagicNumber:
    """Additional points that seal a top-``top_n`` finish outright.

    Rivals are ranked by ceiling; the subject must finish strictly above
    the ``top_n``-th ceiling so at most ``top_n - 1`` rivals can reach it.
    With fewer rivals than places the finish is already sealed at zero.
    """
    require_top_n(top_n, len(rows), "magic number")
    by_id = row_index(rows)
    magic_counts = checked_remaining(by_id, remaining)
    subject = subject_row(by_id, team_id)
    ceilings = sorted((range_of(rival, magic_counts[rival.team_id], scoring).maximum
                       for rival in rows if rival.team_id != team_id), reverse=True)
    needed = 0 if len(ceilings) < top_n else max(0, ceilings[top_n - 1] - subject.points + 1)
    max_gain = magic_counts[team_id] * scoring.win
    return MagicNumber(team_id, top_n, needed, needed <= max_gain, max_gain)
