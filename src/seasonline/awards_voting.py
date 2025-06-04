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
from dataclasses import dataclass
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _vote_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date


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


class TurnoutVerdict(NamedTuple):
    """Declared ballot window and turnout judgement."""

    vote_opens_on: str
    vote_closes_on: str
    vote_as_of: str
    vote_window_days: int
    vote_days_remaining: int
    vote_eligible_voters: int
    vote_ballots_cast: int
    vote_turnout_basis_points: int
    vote_state: str
    vote_verdict: str


def turnout_verdict(*, opens_on: str, closes_on: str, as_of: str,
                    eligible_voters: int, ballots_cast: int,
                    quorum_bp: int = 5000) -> TurnoutVerdict:
    """Voting window and turnout at declared ballot parameters.

    Ballots are not stored, so eligible voters and ballots cast
    are declared counts; cast above eligible refuses rather than
    reporting turnout over a hundred percent.  The window state
    is judged at the explicit ``as_of`` day, inclusive both ends.
    """
    opens = parse_date(opens_on, field="opens_on")
    closes = parse_date(closes_on, field="closes_on")
    reading = parse_date(as_of, field="as_of")
    _vote_bad(closes < opens, "vote_window_order", "voting window closes before it opens")
    _vote_bad(eligible_voters < 1, "vote_eligible_voters",
              "eligible voters must be at least one")
    _vote_bad(ballots_cast < 0 or ballots_cast > eligible_voters, "vote_ballots_cast",
              "ballots cast must lie within eligible voters")
    _vote_bad(not 1 <= quorum_bp <= 10000, "vote_quorum",
              "quorum must lie in 1..10000 basis points")
    turnout = basis_points_of(ballots_cast, eligible_voters)
    state = ("not_open" if reading < opens else
             "open" if reading <= closes else "closed")
    verdict = ("quorum_met" if turnout >= quorum_bp else
               "quorum_at_risk" if state == "open" else
               "quorum_missed" if state == "closed" else "not_open")
    return TurnoutVerdict(vote_opens_on=opens_on, vote_closes_on=closes_on,
        vote_as_of=as_of, vote_window_days=(closes - opens).days + 1,
        vote_days_remaining=max(0, (closes - reading).days),
        vote_eligible_voters=eligible_voters, vote_ballots_cast=ballots_cast,
        vote_turnout_basis_points=turnout, vote_state=state, vote_verdict=verdict)


@dataclass(frozen=True, slots=True)
class TallyFact:
    """Declared votes for one nominee in one voter class."""

    tally_subject: str
    tally_player_votes: int = 0
    tally_coach_votes: int = 0
    tally_media_votes: int = 0


@dataclass(frozen=True, slots=True)
class TallyLine(TallyFact):
    """One nominee's weighted tally with exact tie handling."""

    tally_weighted_points: int = 0
    tally_share_basis_points: int = 0
    tally_rank: int = 1
    tally_tied: bool = False
    tally_verdict: str = "placed"


def tally_lines(facts: Sequence[TallyFact], *, player_weight: int = 3,
                coach_weight: int = 2, media_weight: int = 1
                ) -> tuple[TallyLine, ...]:
    """Weighted tally, exact points, shared ranks for exact ties.

    Weights are declared integers and points are exact; tied
    nominees share a rank and the next rank skips, so a tie at
    the top reports ``tied_winner`` for both rather than picking
    a winner by name order.
    """
    _vote_bad(not facts, "vote_tally_empty", "at least one tally fact is required")
    _vote_bad(min(player_weight, coach_weight, media_weight) < 0
              or player_weight + coach_weight + media_weight == 0, "vote_weights",
              "tally weights must be non-negative and not all zero")
    _vote_bad(any(not row.tally_subject.strip() for row in facts),
              "vote_tally_names", "tally subjects must be named")
    _vote_bad(len({row.tally_subject for row in facts}) != len(facts),
              "vote_tally_duplicate", "tally subjects must be unique")
    _vote_bad(any(min(row.tally_player_votes, row.tally_coach_votes,
                      row.tally_media_votes) < 0 for row in facts),
              "vote_tally_votes", "tally votes must not be negative")
    points = {row.tally_subject: row.tally_player_votes * player_weight
              + row.tally_coach_votes * coach_weight
              + row.tally_media_votes * media_weight for row in facts}
    total = sum(points.values())
    ordered = sorted(facts, key=lambda row: (-points[row.tally_subject],
                                             row.tally_subject))
    found: list[TallyLine] = []
    for row in ordered:
        tied = sum(1 for value in points.values()
                   if value == points[row.tally_subject]) > 1
        rank = 1 + sum(1 for value in points.values()
                       if value > points[row.tally_subject])
        found.append(TallyLine(tally_subject=row.tally_subject,
            tally_player_votes=row.tally_player_votes,
            tally_coach_votes=row.tally_coach_votes,
            tally_media_votes=row.tally_media_votes,
            tally_weighted_points=points[row.tally_subject],
            tally_share_basis_points=basis_points_of(points[row.tally_subject], total),
            tally_rank=rank, tally_tied=tied,
            tally_verdict=("tied_winner" if rank == 1 and tied and total else
                           "winner" if rank == 1 and total else
                           "no_votes" if not total else "placed")))
    return tuple(found)
