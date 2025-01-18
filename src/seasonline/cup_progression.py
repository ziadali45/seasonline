"""Cup progression integrity beyond the bracket: groups to knockout.

A cup is sound when the teams that qualified from its groups are
exactly the teams seeded into its knockout bracket, in the order
the draw promised.  This module judges that hand-off, plus the
completion order of cup rounds, over plain facts -- the bracket
audit judges slots, this judges whether the right teams reached
them.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _cup_bad


class QualifierFact(NamedTuple):
    """One group qualifier: group, placing and team."""

    qualifier_group: str
    qualifier_place: int
    qualifier_team: str


class HandOffAudit(NamedTuple):
    """Group-to-knockout hand-off verdict."""

    handoff_qualifiers: int
    handoff_seeded: int
    handoff_findings: tuple[str, ...]
    handoff_sound: bool


def audit_group_handoff(qualifiers: Sequence[QualifierFact],
                        seeded_teams: Sequence[str], *,
                        qualifiers_per_group: int = 2) -> HandOffAudit:
    """Verify group qualifiers are exactly the seeded knockout field.

    Every group must send ``qualifiers_per_group`` teams, places
    1..that number each once; a team cannot qualify from two
    groups.  The seeded field must match the qualifier set
    exactly -- a qualifier missing from the bracket and a seeded
    team that never qualified are both named, because either
    means the draw was not the one the groups produced.
    """
    _cup_bad(not 1 <= qualifiers_per_group <= 8, "handoff_per_group",
             "qualifiers per group must lie in 1..8")
    handoff_findings: list[str] = []
    handoff_groups: dict[str, list[QualifierFact]] = {}
    for handoff_fact in qualifiers:
        _cup_bad(not handoff_fact.qualifier_group.strip(), "handoff_group",
                 "qualifier fact must name its group")
        _cup_bad(not handoff_fact.qualifier_team.strip(), "handoff_team",
                 "qualifier fact must name its team")
        handoff_groups.setdefault(handoff_fact.qualifier_group, []).append(
            handoff_fact)
    for handoff_group, handoff_facts in sorted(handoff_groups.items()):
        handoff_places = sorted(fact.qualifier_place for fact in handoff_facts)
        if handoff_places != list(range(1, qualifiers_per_group + 1)):
            handoff_findings.append(
                f"group_places:{handoff_group}:"
                + ",".join(str(place) for place in handoff_places))
    handoff_teams = [fact.qualifier_team for fact in qualifiers]
    for handoff_team in sorted(set(handoff_teams)):
        if handoff_teams.count(handoff_team) > 1:
            handoff_findings.append(f"team_qualified_twice:{handoff_team}")
    handoff_seeded_set = set(seeded_teams)
    if len(handoff_seeded_set) != len(seeded_teams):
        handoff_findings.append("seeded_team_duplicated")
    for handoff_team in sorted(set(handoff_teams) - handoff_seeded_set):
        handoff_findings.append(f"qualifier_not_seeded:{handoff_team}")
    for handoff_team in sorted(handoff_seeded_set - set(handoff_teams)):
        handoff_findings.append(f"seeded_without_qualifying:{handoff_team}")
    return HandOffAudit(
        handoff_qualifiers=len(qualifiers), handoff_seeded=len(seeded_teams),
        handoff_findings=tuple(handoff_findings),
        handoff_sound=not handoff_findings)


class RoundCompletion(NamedTuple):
    """One cup round's completion standing."""

    round_name: str
    round_fixtures: int
    round_played: int
    round_completion_bp: int


def cup_round_order(rounds: Sequence[tuple[str, int, int]],
                    ) -> tuple[RoundCompletion, ...]:
    """Judge cup rounds complete in order, findings as blockers.

    Rounds are given in playing order as (name, fixtures, played)
    and returned with floored completion basis points each; the
    order verdict itself is ``cup_order_findings`` beside this.
    """
    from seasonline.money import basis_points_of

    cup_rows: list[RoundCompletion] = []
    for cup_name, cup_fixtures, cup_played in rounds:
        _cup_bad(not cup_name.strip(), "cup_round_name",
                 "cup round must be named")
        _cup_bad(cup_fixtures < 0 or cup_played < 0
                 or cup_played > cup_fixtures,
                 "cup_round_counts",
                 "played fixtures lie within the round total")
        cup_rows.append(RoundCompletion(
            round_name=cup_name, round_fixtures=cup_fixtures,
            round_played=cup_played,
            round_completion_bp=basis_points_of(cup_played, cup_fixtures)))
    return tuple(cup_rows)


def cup_order_findings(rounds: Sequence[tuple[str, int, int]],
                       ) -> tuple[str, ...]:
    """Out-of-order findings for cup rounds in playing order."""
    cup_findings: list[str] = []
    cup_incomplete: str | None = None
    for cup_name, cup_fixtures, cup_played in rounds:
        if cup_incomplete is not None and cup_played:
            cup_findings.append(
                f"round_started_before_{cup_incomplete}_complete:{cup_name}")
        if cup_played < cup_fixtures and cup_incomplete is None:
            cup_incomplete = cup_name
    return tuple(cup_findings)
