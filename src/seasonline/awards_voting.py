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
from dataclasses import dataclass as _nominee_fact_dc
from dataclasses import dataclass as _shortlist_line_dc
from dataclasses import dataclass as _tally_fact_dc
from dataclasses import dataclass as _tally_line_dc
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _vote_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date


@_nominee_fact_dc(frozen=True, slots=True)
class NomineeFact:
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


@_shortlist_line_dc(frozen=True, slots=True)
class ShortlistLine(NomineeFact):
    """One nominee judged against the shortlist gates."""

    nom_modelled_minutes: int = 0
    nom_start_share_bp: int = 0
    nom_goals_per_appearance_bp: int = 0
    nom_cards_per_appearance_bp: int = 0
    nom_blockers: tuple[str, ...] = ()
    nom_verdict: str = "ineligible"


def shortlist_lines(facts: Sequence[NomineeFact], *, min_appearances: int = 5,
                    minutes_per_start: int = 90, min_minutes: int = 0,
                    max_cases: int = 0, max_cards: int = 10) -> tuple[ShortlistLine, ...]:
    """Shortlist eligibility per nominee, eligible first.

    Appearances and starts come from stored team sheets; the
    minutes figure is starts at the declared rate and is named
    modelled in the line.  A withdrawn or already-awarded
    nomination is not shortlistable, and discipline cases or
    cards above their declared caps block regardless of
    appearances.  Start share and per-appearance goal and card
    rates are exact basis points beside the blockers.
    """
    refuse_empty(facts, "vote_nominees_empty", "at least one nominee is required")
    _vote_bad(not 0 <= min_appearances <= 200, "vote_min_appearances",
              "minimum appearances must lie in 0..200")
    _vote_bad(not 1 <= minutes_per_start <= 300, "vote_minutes_per_start",
              "minutes per start must lie in 1..300")
    _vote_bad(not 0 <= min_minutes <= 100000, "vote_min_minutes",
              "minimum modelled minutes must lie in 0..100000")
    _vote_bad(not 0 <= max_cases <= 100, "vote_max_cases",
              "maximum discipline cases must lie in 0..100")
    _vote_bad(not 0 <= max_cards <= 200, "vote_max_cards", "maximum cards must lie in 0..200")
    _vote_bad(any(nominee.nom_award_id < 1 or not nominee.nom_award.strip()
                  or not nominee.nom_subject.strip() for nominee in facts),
              "vote_nominee_names", "nominee award and subject must be named")
    _vote_bad(len({nominee.nom_award_id for nominee in facts}) != len(facts),
              "vote_nominee_duplicate", "nominee award ids must be unique")
    _vote_bad(any(min(nominee.nom_appearances, nominee.nom_starts, nominee.nom_goals,
                      nominee.nom_cards, nominee.nom_cases, nominee.nom_suspensions) < 0
                  or nominee.nom_starts > nominee.nom_appearances for nominee in facts),
              "vote_nominee_counts",
              "nominee counts must be non-negative and starts within appearances")
    shortlisted: list[ShortlistLine] = []
    for nominee in facts:
        minutes = nominee.nom_starts * minutes_per_start
        shortlist_blockers: list[str] = []
        if nominee.nom_status not in ("nominated", "shortlisted"):
            shortlist_blockers.append(f"status_not_open:{nominee.nom_status}")
        if nominee.nom_appearances < min_appearances:
            shortlist_blockers.append(f"appearances:{nominee.nom_appearances}<{min_appearances}")
        if minutes < min_minutes:
            shortlist_blockers.append(f"modelled_minutes:{minutes}<{min_minutes}")
        if nominee.nom_cases > max_cases:
            shortlist_blockers.append(f"discipline_cases:{nominee.nom_cases}>{max_cases}")
        if nominee.nom_suspensions:
            shortlist_blockers.append(f"suspensions:{nominee.nom_suspensions}")
        if nominee.nom_cards > max_cards:
            shortlist_blockers.append(f"cards:{nominee.nom_cards}>{max_cards}")
        shortlisted.append(ShortlistLine(nom_award_id=nominee.nom_award_id,
            nom_award=nominee.nom_award, nom_category=nominee.nom_category,
            nom_subject=nominee.nom_subject, nom_status=nominee.nom_status,
            nom_appearances=nominee.nom_appearances, nom_starts=nominee.nom_starts,
            nom_modelled_minutes=minutes, nom_start_share_bp=basis_points_of(nominee.nom_starts,
                                               nominee.nom_appearances),
            nom_goals_per_appearance_bp=basis_points_of(nominee.nom_goals, nominee.nom_appearances),
            nom_cards_per_appearance_bp=basis_points_of(nominee.nom_cards, nominee.nom_appearances),
            nom_goals=nominee.nom_goals, nom_cards=nominee.nom_cards,
            nom_cases=nominee.nom_cases, nom_suspensions=nominee.nom_suspensions,
            nom_blockers=tuple(shortlist_blockers),
            nom_verdict="eligible" if not shortlist_blockers else "ineligible"))
    return tuple(sorted(shortlisted, key=lambda nominee: (nominee.nom_verdict != "eligible",
        -nominee.nom_appearances, -nominee.nom_goals, nominee.nom_award, nominee.nom_subject)))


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
    vote_days_elapsed: int
    vote_ballots_remaining: int
    vote_quorum_shortfall: int
    vote_state: str
    vote_verdict: str


def turnout_verdict(*, opens_on: str, closes_on: str, as_of: str,
                    eligible_voters: int, ballots_cast: int,
                    quorum_bp: int = 5000) -> TurnoutVerdict:
    """Voting window and turnout at declared ballot parameters.

    Ballots are not stored, so eligible voters and ballots cast
    are declared counts; cast above eligible refuses rather than
    reporting turnout over a hundred percent.  The window state
    is judged at the explicit ``as_of`` day, inclusive both ends,
    with elapsed days, ballots still outstanding and the exact
    ballot shortfall to quorum beside the turnout rate.
    """
    opens = parse_date(opens_on, field="opens_on")
    closes = parse_date(closes_on, field="closes_on")
    reading = parse_date(as_of, field="as_of")
    _vote_bad(closes < opens, "vote_window_order", "voting window closes before it opens")
    _vote_bad(eligible_voters < 1, "vote_eligible_voters", "eligible voters must be at least one")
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
        vote_turnout_basis_points=turnout, vote_days_elapsed=min(max((reading - opens).days, 0),
                              (closes - opens).days),
        vote_ballots_remaining=eligible_voters - ballots_cast, vote_quorum_shortfall=max(
            0, -(-quorum_bp * eligible_voters // 10000) - ballots_cast),
        vote_state=state, vote_verdict=verdict)


@_tally_fact_dc(frozen=True, slots=True)
class TallyFact:
    """Declared votes for one nominee in one voter class."""

    tally_subject: str
    tally_player_votes: int = 0
    tally_coach_votes: int = 0
    tally_media_votes: int = 0


@_tally_line_dc(frozen=True, slots=True)
class TallyLine(TallyFact):
    """One nominee's weighted tally with exact tie handling."""

    tally_weighted_points: int = 0
    tally_share_basis_points: int = 0
    tally_margin_to_leader: int = 0
    tally_player_share_bp: int = 0
    tally_coach_share_bp: int = 0
    tally_media_share_bp: int = 0
    tally_rank: int = 1
    tally_tied: bool = False
    tally_verdict: str = "placed"


def tally_lines(facts: Sequence[TallyFact], *, player_weight: int = 3,
                coach_weight: int = 2, media_weight: int = 1) -> tuple[TallyLine, ...]:
    """Weighted tally, exact points, shared ranks for exact ties.

    Weights are declared integers and points are exact; tied
    nominees share a rank and the next rank skips, so a tie at
    the top reports ``tied_winner`` for both rather than picking
    a winner by name order.  Each line also carries its exact
    margin to the leader and its share of each voter bloc, so a
    bloc-driven result is visible beside the weighted points.
    """
    refuse_empty(facts, "vote_tally_empty", "at least one tally fact is required")
    _vote_bad(min(player_weight, coach_weight, media_weight) < 0
              or player_weight + coach_weight + media_weight == 0, "vote_weights",
              "tally weights must be non-negative and not all zero")
    _vote_bad(any(not candidate.tally_subject.strip() for candidate in facts),
              "vote_tally_names", "tally subjects must be named")
    _vote_bad(len({candidate.tally_subject for candidate in facts}) != len(facts),
              "vote_tally_duplicate", "tally subjects must be unique")
    _vote_bad(any(min(candidate.tally_player_votes, candidate.tally_coach_votes,
                      candidate.tally_media_votes) < 0 for candidate in facts),
              "vote_tally_votes", "tally votes must not be negative")
    points = {candidate.tally_subject: candidate.tally_player_votes * player_weight
              + candidate.tally_coach_votes * coach_weight
              + candidate.tally_media_votes * media_weight for candidate in facts}
    total = sum(points.values())
    leader_points = max(points.values())
    bloc_totals = (sum(fact.tally_player_votes for fact in facts),
                   sum(fact.tally_coach_votes for fact in facts),
                   sum(fact.tally_media_votes for fact in facts))
    ordered = sorted(facts, key=lambda candidate: (-points[candidate.tally_subject],
                                             candidate.tally_subject))
    tally_found: list[TallyLine] = []
    for candidate in ordered:
        tied = sum(1 for value in points.values()
                   if value == points[candidate.tally_subject]) > 1
        rank = 1 + sum(1 for value in points.values()
                       if value > points[candidate.tally_subject])
        tally_found.append(TallyLine(tally_subject=candidate.tally_subject,
            tally_player_votes=candidate.tally_player_votes,
            tally_coach_votes=candidate.tally_coach_votes,
            tally_media_votes=candidate.tally_media_votes,
            tally_weighted_points=points[candidate.tally_subject],
            tally_share_basis_points=basis_points_of(points[candidate.tally_subject], total),
            tally_margin_to_leader=leader_points - points[candidate.tally_subject],
            tally_player_share_bp=basis_points_of(candidate.tally_player_votes, bloc_totals[0]),
            tally_coach_share_bp=basis_points_of(candidate.tally_coach_votes,
                                                 bloc_totals[1]),
            tally_media_share_bp=basis_points_of(candidate.tally_media_votes,
                                                 bloc_totals[2]),
            tally_rank=rank, tally_tied=tied,
            tally_verdict=("tied_winner" if rank == 1 and tied and total else
                           "winner" if rank == 1 and total else
                           "no_votes" if not total else "placed")))
    return tuple(tally_found)
