"""Season awards voting engines over stored award rows.

Award nominations are stored (``award`` rows in nominated,
shortlisted, awarded or withdrawn status); ballots are not.
Turnout and tally therefore take declared ballot parameters
echoed in every board, and minutes are modelled from stored
team-sheet starts at a declared minutes-per-start rate, never
presented as recorded playing time.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _vote_bad


class NomineeFact(NamedTuple):
    """One stored award nomination with its season evidence."""

    nom_award_id: int
    nom_award: str
    nom_category: str
    nom_subject: str
    nom_status: str
    nom_appearances: int = 0
    nom_starts: int = 0
    nom_goals: int = 0
    nom_cards: int = 0
    nom_cases: int = 0
    nom_suspensions: int = 0


class ShortlistLine(NamedTuple):
    """One nominee judged against the shortlist gates."""

    nom_award_id: int
    nom_award: str
    nom_category: str
    nom_subject: str
    nom_status: str
    nom_appearances: int
    nom_modelled_minutes: int
    nom_goals: int
    nom_cards: int
    nom_cases: int
    nom_blockers: tuple[str, ...]
    nom_verdict: str


def shortlist_lines(facts: Sequence[NomineeFact], *, min_appearances: int = 5,
                    minutes_per_start: int = 90, min_minutes: int = 0,
                    max_cases: int = 0) -> tuple[ShortlistLine, ...]:
    """Shortlist eligibility per nominee, eligible first.

    Appearances and starts come from stored team sheets; the
    minutes figure is starts at the declared rate and is named
    modelled in the line.  A withdrawn or already-awarded
    nomination is not shortlistable, and discipline cases above
    the declared cap block regardless of appearances.
    """
    _vote_bad(not facts, "vote_nominees_empty", "at least one nominee is required")
    _vote_bad(not 0 <= min_appearances <= 200, "vote_min_appearances",
              "minimum appearances must lie in 0..200")
    _vote_bad(not 1 <= minutes_per_start <= 300, "vote_minutes_per_start",
              "minutes per start must lie in 1..300")
    _vote_bad(not 0 <= min_minutes <= 100000, "vote_min_minutes",
              "minimum modelled minutes must lie in 0..100000")
    _vote_bad(not 0 <= max_cases <= 100, "vote_max_cases",
              "maximum discipline cases must lie in 0..100")
    _vote_bad(any(row.nom_award_id < 1 or not row.nom_award.strip()
                  or not row.nom_subject.strip() for row in facts),
              "vote_nominee_names", "nominee award and subject must be named")
    _vote_bad(len({row.nom_award_id for row in facts}) != len(facts),
              "vote_nominee_duplicate", "nominee award ids must be unique")
    _vote_bad(any(min(row.nom_appearances, row.nom_starts, row.nom_goals,
                      row.nom_cards, row.nom_cases, row.nom_suspensions) < 0
                  or row.nom_starts > row.nom_appearances for row in facts),
              "vote_nominee_counts",
              "nominee counts must be non-negative and starts within appearances")
    found: list[ShortlistLine] = []
    for row in facts:
        minutes = row.nom_starts * minutes_per_start
        blockers: list[str] = []
        if row.nom_status not in ("nominated", "shortlisted"):
            blockers.append(f"status_not_open:{row.nom_status}")
        if row.nom_appearances < min_appearances:
            blockers.append(f"appearances:{row.nom_appearances}<{min_appearances}")
        if minutes < min_minutes:
            blockers.append(f"modelled_minutes:{minutes}<{min_minutes}")
        if row.nom_cases > max_cases:
            blockers.append(f"discipline_cases:{row.nom_cases}>{max_cases}")
        if row.nom_suspensions:
            blockers.append(f"suspensions:{row.nom_suspensions}")
        found.append(ShortlistLine(nom_award_id=row.nom_award_id,
            nom_award=row.nom_award, nom_category=row.nom_category,
            nom_subject=row.nom_subject, nom_status=row.nom_status,
            nom_appearances=row.nom_appearances, nom_modelled_minutes=minutes,
            nom_goals=row.nom_goals, nom_cards=row.nom_cards, nom_cases=row.nom_cases,
            nom_blockers=tuple(blockers),
            nom_verdict="eligible" if not blockers else "ineligible"))
    return tuple(sorted(found, key=lambda row: (row.nom_verdict != "eligible",
        -row.nom_appearances, -row.nom_goals, row.nom_award, row.nom_subject)))
