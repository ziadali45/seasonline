"""New pathway team formation viability.

A proposed girls' or youth team is viable only when players, a
qualified lead coach, a home venue slot and a minimum fixture
programme all exist together; any one missing is named, never
averaged away by strength elsewhere.  Requirements are
declared per proposal, counts are declared facts.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _form_bad
from seasonline.errors import refuse_negative

__all__ = ("FormationBoard", "FormationLine", "TeamProposal", "formation_board")


class TeamProposal(NamedTuple):
    """One proposed pathway team and what it has secured."""

    proposal_name: str
    proposal_players: int
    proposal_min_players: int
    proposal_qualified_coaches: int
    proposal_venue_slots: int
    proposal_fixtures_offered: int
    proposal_min_fixtures: int


class FormationLine(NamedTuple):
    """Viability verdict for one proposed team."""

    formation_name: str
    formation_players_short: int
    formation_fixtures_short: int
    formation_blockers: tuple[str, ...]
    formation_verdict: str


class FormationBoard(NamedTuple):
    """All proposals with the viable count."""

    formation_lines: tuple[FormationLine, ...]
    formation_viable: int
    formation_blocked: int


def formation_board(proposals: Sequence[TeamProposal]) -> FormationBoard:
    """Judge each proposal against its declared requirements."""
    _form_bad(not proposals, "formation_no_proposals",
              "no team proposals supplied")
    lines: list[FormationLine] = []
    viable = 0
    for proposal in proposals:
        refuse_negative("formation_count_negative",
                        f"proposal {proposal.proposal_name!r}",
                        proposal.proposal_players, proposal.proposal_min_players,
                        proposal.proposal_qualified_coaches,
                        proposal.proposal_venue_slots,
                        proposal.proposal_fixtures_offered,
                        proposal.proposal_min_fixtures)
        blockers = tuple(
            label for label, missing in (
                ("players_short",
                 proposal.proposal_players < proposal.proposal_min_players),
                ("no_qualified_coach", not proposal.proposal_qualified_coaches),
                ("no_venue_slot", not proposal.proposal_venue_slots),
                ("fixtures_short",
                 proposal.proposal_fixtures_offered
                 < proposal.proposal_min_fixtures),
            ) if missing)
        verdict = "viable" if not blockers else "blocked"
        viable += verdict == "viable"
        lines.append(FormationLine(
            proposal.proposal_name,
            max(0, proposal.proposal_min_players - proposal.proposal_players),
            max(0, proposal.proposal_min_fixtures
                - proposal.proposal_fixtures_offered),
            blockers, verdict))
    lines.sort(key=lambda line: (line.formation_verdict == "viable",
                                 line.formation_name))
    return FormationBoard(tuple(lines), viable, len(proposals) - viable)
