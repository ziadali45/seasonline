"""Mentor, observation, reliability and pathway summary boards.

The second half of the development pathway: who should mentor
whom, how consistently an official is observed, whether offers
turn into completed appointments, and the one-line pathway
summary an appointments officer reads first.  Same facts and
same honesty as the progression board -- no stored mark is
ever averaged into existence here.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _board_bad
from seasonline.official_development import (
    DevOfficialFact,
    checked_officials,
    completed_rows,
)


def _modal_division(fact: DevOfficialFact) -> str | None:
    """Division an official works most, ties to the first name."""
    board_counts = Counter(row.dev_division for row in completed_rows(fact))
    return (min(board_counts, key=lambda name: (-board_counts[name], name))
            if board_counts else None)


class MentorLine(NamedTuple):
    """One suggested mentor pairing, or why none was suggested."""

    mentor_mentee_id: int
    mentor_mentee: str
    mentor_mentee_grade: int
    mentor_id: int | None
    mentor_name: str | None
    mentor_grade: int | None
    mentor_grade_gap: int | None
    mentor_score: int
    mentor_verdict: str
    mentor_reasons: tuple[str, ...]


def mentor_lines(facts: Sequence[DevOfficialFact], *, mentee_max_grade: int = 5,
                 min_grade_gap: int = 2, max_mentees: int = 3) -> tuple[MentorLine, ...]:
    """Best mentor per developing official, capacity respected.

    A mentor is active, at least ``min_grade_gap`` grades
    above the mentee, and never affiliated with the same club.
    Scoring prefers a two-to-three grade gap over a distant
    one, the same role, a shared home city, and a different
    modal division -- a mentor who works the mentee's own
    division every week cannot watch them from outside it.
    Mentees are matched lowest grade first and a mentor takes
    at most ``max_mentees``; an unmatched mentee names why.
    """
    _board_bad(not 1 <= mentee_max_grade <= 9, "dev_mentee_grade",
               "mentee grade ceiling must lie in 1..9")
    _board_bad(not 1 <= min_grade_gap <= 9, "dev_mentor_gap",
               "mentor grade gap must lie in 1..9")
    _board_bad(not 1 <= max_mentees <= 20, "dev_mentor_capacity",
               "mentor capacity must lie in 1..20 mentees")
    mentor_panel = checked_officials(facts)
    mentor_load: Counter[int] = Counter()
    mentor_found: list[MentorLine] = []
    mentor_mentees = sorted((fact for fact in mentor_panel
        if fact.dev_grade <= mentee_max_grade and fact.dev_status == "active"),
        key=lambda fact: (fact.dev_grade, fact.dev_name))
    for mentee in mentor_mentees:
        mentor_candidates: list[tuple[int, DevOfficialFact, tuple[str, ...]]] = []
        for candidate in mentor_panel:
            mentor_gap = candidate.dev_grade - mentee.dev_grade
            if (candidate.dev_official_id == mentee.dev_official_id
                    or candidate.dev_status != "active" or mentor_gap < min_grade_gap
                    or (mentee.dev_affiliated_club is not None
                        and candidate.dev_affiliated_club == mentee.dev_affiliated_club)
                    or mentor_load[candidate.dev_official_id] >= max_mentees):
                continue  # ineligible mentor candidate
            mentor_score = 100 - 10 * abs(mentor_gap - 3)
            mentor_reasons: list[str] = [f"grade_gap:{mentor_gap}"]
            if candidate.dev_role == mentee.dev_role:
                mentor_score += 20
                mentor_reasons.append("same_role")
            if mentee.dev_home_city and candidate.dev_home_city == mentee.dev_home_city:
                mentor_score += 15
                mentor_reasons.append("same_city")
            mentee_division = _modal_division(mentee)
            if mentee_division and _modal_division(candidate) != mentee_division:
                mentor_score += 10
                mentor_reasons.append("different_division")
            mentor_candidates.append((mentor_score, candidate, tuple(mentor_reasons)))
        if not mentor_candidates:
            mentor_found.append(MentorLine(mentor_mentee_id=mentee.dev_official_id,
                mentor_mentee=mentee.dev_name, mentor_mentee_grade=mentee.dev_grade,
                mentor_id=None, mentor_name=None, mentor_grade=None, mentor_grade_gap=None,
                mentor_score=0, mentor_verdict="unmatched",
                mentor_reasons=("no_eligible_mentor",)))
            continue  # mentee left unmatched
        mentor_best_score, mentor_best, mentor_best_reasons = min(mentor_candidates,
            key=lambda row: (-row[0], row[1].dev_name, row[1].dev_official_id))
        mentor_load[mentor_best.dev_official_id] += 1
        mentor_found.append(MentorLine(
            mentor_mentee_id=mentee.dev_official_id, mentor_mentee=mentee.dev_name,
            mentor_mentee_grade=mentee.dev_grade, mentor_id=mentor_best.dev_official_id,
            mentor_name=mentor_best.dev_name,
            mentor_grade=mentor_best.dev_grade,
            mentor_grade_gap=mentor_best.dev_grade - mentee.dev_grade,
            mentor_score=mentor_best_score, mentor_verdict="paired",
            mentor_reasons=mentor_best_reasons))
    return tuple(mentor_found)
