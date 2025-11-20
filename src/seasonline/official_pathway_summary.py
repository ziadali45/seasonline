"""Pathway blockers summary: one verdict per official.

Composes the progression, fatigue and reliability lines with
the official's stored licence document expiry into the board
an appointments officer reads first.  Composition only: every
blocker keeps the stable code its own board minted, prefixed
by the board that owns it, so a summary line can always be
traced back to the board that judged it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass as _path_dataclass
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _path_bad
from seasonline.errors import refuse_range
from seasonline.official_development import FatigueLine, ProgressionLine
from seasonline.official_development_boards import ReliabilityLine
from seasonline.verdicts import BlockerVerdict


class LicenceFact(NamedTuple):
    """Stored licence document expiry for one official, if any."""

    licence_official_id: int
    licence_expires_on: date | None


@_path_dataclass(frozen=True, slots=True, kw_only=True)
class PathwayLine(BlockerVerdict):
    """One official's pathway verdict across every board."""

    path_official_id: int
    path_official: str
    path_grade: int
    path_progression: str
    path_fatigue: str
    path_reliability: str
    path_licence_days_left: int | None
    path_verdict: str


def pathway_lines(progression: Sequence[ProgressionLine],
                  fatigue: Sequence[FatigueLine],
                  reliability: Sequence[ReliabilityLine],
                  licences: Sequence[LicenceFact], *,
                  as_of: date, licence_warn_days: int = 30) -> tuple[PathwayLine, ...]:
    """Compose board lines into ready, watch or blocked verdicts.

    The three boards must judge the same panel; a line for an
    official another board never judged refuses rather than
    composing around the gap.  ``blocked`` is a blocked
    progression, a fatigued load, an unreliable record or an
    expired licence; ``ready`` needs a review-ready or
    top-grade progression with clear fatigue, a reliable
    record and a licence outside the warning window; anything
    else is ``watch``.  No licence document is a blocker named
    ``licence:missing``, never a silent pass.
    """
    refuse_range(licence_warn_days, 0, 365, 'dev_licence_warn', 'licence warning window', ' days')
    path_fatigue = {row.fat_official_id: row for row in fatigue}
    path_reliability = {row.rel_official_id: row for row in reliability}
    path_licences = {row.licence_official_id: row.licence_expires_on for row in licences}
    _path_bad(len(path_licences) != len(licences), "dev_licence_duplicate",
              "one licence fact per official in a pathway summary")
    path_panel = {row.prog_official_id for row in progression}
    _path_bad(not path_panel, "dev_pathway_empty", "pathway summary needs a panel")
    _path_bad(set(path_fatigue) != path_panel or set(path_reliability) != path_panel,
              "dev_pathway_panel_mismatch",
              "progression, fatigue and reliability must judge the same panel")
    path_found: list[PathwayLine] = []
    for prog_row in progression:
        fat_row = path_fatigue[prog_row.prog_official_id]
        rel_row = path_reliability[prog_row.prog_official_id]
        licence_expires = path_licences.get(prog_row.prog_official_id)
        licence_days = ((licence_expires - as_of).days
                        if licence_expires is not None else None)
        path_blockers = tuple(
            [f"progression:{blocker}" for blocker in prog_row.prog_blockers]
            + [f"fatigue:{blocker}" for blocker in fat_row.fat_blockers]
            + [f"reliability:{blocker}" for blocker in rel_row.rel_blockers]
            + (["licence:missing"] if licence_days is None
               else [f"licence:expired:{-licence_days}d"] if licence_days < 0
               else [f"licence:expiring:{licence_days}d"]
               if licence_days <= licence_warn_days else []))
        path_blocked = (prog_row.prog_verdict == "blocked"
                        or fat_row.fat_verdict == "fatigued"
                        or rel_row.rel_verdict == "unreliable"
                        or licence_days is None or licence_days < 0)
        path_ready = (prog_row.prog_verdict in ("ready_for_review", "top_grade")
                      and fat_row.fat_verdict == "clear"
                      and rel_row.rel_verdict == "reliable"
                      and licence_days is not None and licence_days > licence_warn_days)
        path_found.append(PathwayLine(path_official_id=prog_row.prog_official_id,
            path_official=prog_row.prog_official, path_grade=prog_row.prog_grade,
            path_progression=prog_row.prog_verdict, path_fatigue=fat_row.fat_verdict,
            path_reliability=rel_row.rel_verdict, path_licence_days_left=licence_days,
            path_verdict=("blocked" if path_blocked else "ready" if path_ready else "watch"),
            blockers=path_blockers))
    path_rank = {"blocked": 0, "watch": 1, "ready": 2}
    return tuple(sorted(path_found, key=lambda row: (path_rank[row.path_verdict],
                                                     row.path_official)))
