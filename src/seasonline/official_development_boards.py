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
from seasonline.money import basis_points_of as _obs_bp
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


class ObservationLine(NamedTuple):
    """Observed-match trend and role consistency for one official."""

    obs_official_id: int
    obs_official: str
    obs_completed: int
    obs_observed: int
    obs_observed_share_bp: int
    obs_first_half_observed: int
    obs_second_half_observed: int
    obs_trend: str
    obs_modal_role: str | None
    obs_modal_role_share_bp: int
    obs_tiers_covered: tuple[int, ...]
    obs_verdict: str


def observation_lines(facts: Sequence[DevOfficialFact], *,
                      min_observed_share_bp: int = 2000) -> tuple[ObservationLine, ...]:
    """How often, and how recently, each official is observed.

    Completed appointments split into first and second halves
    by date; observed counts in each half give the trend, so
    an official observed early and never since reads
    ``falling`` however good the season share looks.  Role
    consistency is the modal assignment role's share of
    completed appointments.  Below ``min_observed_share_bp``
    an official with completed matches is ``rarely_observed``;
    with none completed, ``unobserved`` -- never a clear board.
    """
    _board_bad(not 0 <= min_observed_share_bp <= 10_000, "dev_observed_share",
               "minimum observed share must lie in 0..10000bp")

    obs_found: list[ObservationLine] = []
    for obs_fact in checked_officials(facts):
        obs_done = completed_rows(obs_fact)
        obs_half = len(obs_done) // 2
        obs_first = sum(1 for row in obs_done[:obs_half] if row.dev_observed)
        obs_second = sum(1 for row in obs_done[obs_half:] if row.dev_observed)
        obs_observed = obs_first + obs_second
        obs_share = _obs_bp(obs_observed, len(obs_done))
        obs_roles = Counter(row.dev_assignment_role for row in obs_done)
        obs_modal = (min(obs_roles, key=lambda role: (-obs_roles[role], role))
                     if obs_roles else None)
        obs_verdict = ("unobserved" if not obs_done
                       else "rarely_observed" if obs_share < min_observed_share_bp
                       else "observed")
        obs_found.append(ObservationLine(obs_official_id=obs_fact.dev_official_id,
            obs_official=obs_fact.dev_name, obs_completed=len(obs_done),
            obs_observed=obs_observed, obs_observed_share_bp=obs_share,
            obs_first_half_observed=obs_first, obs_second_half_observed=obs_second,
            obs_trend=("rising" if obs_second > obs_first
                       else "falling" if obs_second < obs_first else "flat"),
            obs_modal_role=obs_modal,
            obs_modal_role_share_bp=_obs_bp(obs_roles[obs_modal], len(obs_done))
            if obs_modal else 0,
            obs_tiers_covered=tuple(sorted({row.dev_tier for row in obs_done})),
            obs_verdict=obs_verdict))
    obs_rank = {"rarely_observed": 0, "unobserved": 1, "observed": 2}
    return tuple(sorted(obs_found, key=lambda row: (obs_rank[row.obs_verdict],
                                                    row.obs_observed_share_bp, row.obs_official)))


class ReliabilityLine(NamedTuple):
    """Offer-to-completion reliability for one official."""

    rel_official_id: int
    rel_official: str
    rel_offers: int
    rel_completed: int
    rel_declined: int
    rel_no_shows: int
    rel_pending: int
    rel_reliability_bp: int
    rel_decline_bp: int
    rel_median_confirm_lead_days: int | None
    rel_late_confirmations: int
    rel_verdict: str
    rel_blockers: tuple[str, ...]


def reliability_lines(facts: Sequence[DevOfficialFact], *,
                      late_confirm_days: int = 2) -> tuple[ReliabilityLine, ...]:
    """Whether offers become completed appointments, and how late.

    Reliability is completed over decided offers (completed,
    declined and no-show); pending offered or confirmed
    appointments are counted apart, never as failures.
    Confirmation lead is fixture date minus ``confirmed_on``
    where stored; a lead under ``late_confirm_days`` is a late
    confirmation, and the median is the lower median so one
    early confirmation cannot hide a late pattern.  Any
    no-show, or reliability under 7000bp on decided offers,
    verdicts ``unreliable``; under 9000bp, ``watch``.
    """
    _board_bad(not 0 <= late_confirm_days <= 30, "dev_late_confirm",
               "late confirmation window must lie in 0..30 days")
    rel_found: list[ReliabilityLine] = []
    for rel_fact in checked_officials(facts):
        rel_rows = rel_fact.dev_assignments
        rel_completed = sum(1 for row in rel_rows
                            if row.dev_assignment_status == "completed")
        rel_declined = sum(1 for row in rel_rows if row.dev_assignment_status == "declined")
        rel_no_shows = sum(1 for row in rel_rows if row.dev_assignment_status == "no-show")
        rel_decided = rel_completed + rel_declined + rel_no_shows
        rel_reliability = _obs_bp(rel_completed, rel_decided)
        rel_leads = sorted((row.dev_on - row.dev_confirmed_on).days for row in rel_rows
                           if row.dev_confirmed_on is not None
                           and row.dev_assignment_status in ("confirmed", "completed"))
        rel_blockers = tuple(blocker for blocker in (
            f"no_shows:{rel_no_shows}" if rel_no_shows else "",
            f"reliability:{rel_reliability}bp" if rel_decided and rel_reliability < 9000
            else "") if blocker)
        rel_verdict = ("no_offers" if not rel_rows
                       else "unreliable" if rel_no_shows
                       or (rel_decided and rel_reliability < 7000)
                       else "watch" if rel_decided and rel_reliability < 9000
                       else "reliable")
        rel_found.append(ReliabilityLine(rel_official_id=rel_fact.dev_official_id,
            rel_official=rel_fact.dev_name, rel_offers=len(rel_rows),
            rel_completed=rel_completed, rel_declined=rel_declined,
            rel_no_shows=rel_no_shows, rel_pending=len(rel_rows) - rel_decided,
            rel_reliability_bp=rel_reliability,
            rel_decline_bp=_obs_bp(rel_declined, rel_decided),
            rel_median_confirm_lead_days=(rel_leads[(len(rel_leads) - 1) // 2]
                                          if rel_leads else None),
            rel_late_confirmations=sum(1 for lead in rel_leads if lead < late_confirm_days),
            rel_verdict=rel_verdict, rel_blockers=rel_blockers))
    rel_rank = {"unreliable": 0, "watch": 1, "no_offers": 2, "reliable": 3}
    return tuple(sorted(rel_found, key=lambda row: (rel_rank[row.rel_verdict],
                                                    row.rel_reliability_bp, row.rel_official)))
