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
from seasonline.playoff_integrity import (
    SlotFact,
    TieRecord,
    aggregate_board,
    audit_advancement,
    audit_progression,
    audit_seeding,
    champion_path,
    cup_completion,
)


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


class CompletionForecast(NamedTuple):
    """Remaining work to complete a bracket, by round."""

    forecast_remaining_slots: int
    forecast_remaining_by_round: tuple[tuple[str, int], ...]
    forecast_next_round: str | None
    forecast_blockers: tuple[str, ...]


def bracket_completion_forecast(
        rounds: Sequence[tuple[str, int, int]]) -> CompletionForecast:
    """Forecast remaining bracket work from per-round completion.

    Rounds are (name, slots, decided) in playing order.  The next
    round needing work is the first incomplete one; later rounds
    with decided slots while an earlier round is incomplete block
    as out of order, matching the cup order audit.
    """
    forecast_rows = cup_round_order(rounds)
    forecast_remaining = tuple(
        (row.round_name, row.round_fixtures - row.round_played)
        for row in forecast_rows if row.round_played < row.round_fixtures)
    return CompletionForecast(
        forecast_remaining_slots=sum(count for _name, count
                                     in forecast_remaining),
        forecast_remaining_by_round=forecast_remaining,
        forecast_next_round=(forecast_remaining[0][0]
                             if forecast_remaining else None),
        forecast_blockers=cup_order_findings(rounds))


def cup_completion_summary(
        rounds: Sequence[tuple[str, int, int]]) -> dict[str, object]:
    """One-row cup completion summary for boards and reports."""
    summary_forecast = bracket_completion_forecast(rounds)
    summary_rows = cup_round_order(rounds)
    summary_total = sum(row.round_fixtures for row in summary_rows)
    summary_played = sum(row.round_played for row in summary_rows)
    from seasonline.money import basis_points_of

    return {"rounds": len(summary_rows), "fixtures": summary_total,
            "played": summary_played,
            "completion_basis_points": basis_points_of(summary_played,
                                                       summary_total),
            "remaining_slots": summary_forecast.forecast_remaining_slots,
            "next_round": summary_forecast.forecast_next_round,
            "blockers": list(summary_forecast.forecast_blockers)}


def group_handoff_summary(qualifiers: Sequence[QualifierFact],
                          seeded_teams: Sequence[str], *,
                          qualifiers_per_group: int = 2) -> dict[str, object]:
    """One-row group-to-knockout hand-off verdict for boards."""
    handoff_verdict = audit_group_handoff(
        qualifiers, seeded_teams,
        qualifiers_per_group=qualifiers_per_group)
    handoff_groups = sorted({fact.qualifier_group for fact in qualifiers})
    return {"groups": handoff_groups,
            "qualifiers": handoff_verdict.handoff_qualifiers,
            "seeded": handoff_verdict.handoff_seeded,
            "sound": handoff_verdict.handoff_sound,
            "findings": list(handoff_verdict.handoff_findings)}


def progression_summary(facts: Sequence[SlotFact]) -> dict[str, object]:
    """One-row bracket progression audit verdict for boards."""
    progression_verdict = audit_progression(facts)
    return {"slots": progression_verdict.audit_slots,
            "decided": progression_verdict.audit_decided,
            "pending": progression_verdict.audit_pending,
            "byes": progression_verdict.audit_byes,
            "completion_basis_points":
                progression_verdict.audit_completion_bp,
            "champion": progression_verdict.audit_champion,
            "sound": progression_verdict.audit_sound,
            "findings": list(progression_verdict.audit_findings)}


def aggregate_summary(records: Sequence[TieRecord], *,
                      away_goals_rule: bool = False) -> dict[str, object]:
    """One-row two-legged aggregate verification verdict."""
    aggregate_verdict = aggregate_board(
        records, away_goals_rule=away_goals_rule)
    return {"ties": aggregate_verdict.board_ties,
            "verified": aggregate_verdict.board_verified,
            "contradicted": aggregate_verdict.board_contradicted,
            "undecided": aggregate_verdict.board_undecided,
            "unrecorded": aggregate_verdict.board_unrecorded,
            "decided_by": dict(aggregate_verdict.board_decided_by),
            "sound": aggregate_verdict.board_sound,
            "findings": list(aggregate_verdict.board_findings)}


def champion_path_summary(facts: Sequence[SlotFact],
                          champion: str) -> dict[str, object]:
    """One-row champion path verdict for boards."""
    path_verdict = champion_path(facts, champion)
    return {"champion": path_verdict.path_champion,
            "wins": path_verdict.path_wins,
            "byes": path_verdict.path_byes,
            "upsets": path_verdict.path_upsets,
            "hardest_opponent": path_verdict.path_hardest_opponent,
            "steps": [{"round_name": step.step_round,
                       "opponent": step.step_opponent,
                       "outcome": step.step_outcome}
                      for step in path_verdict.path_steps],
            "findings": list(path_verdict.path_findings)}


def seeding_summary(facts: Sequence[SlotFact], *,
                    entrants: int) -> dict[str, object]:
    """One-row seeding integrity verdict for boards."""
    seeding_verdict = audit_seeding(facts, entrants=entrants)
    return {"entrants": seeding_verdict.seeding_entrants,
            "bracket_size": seeding_verdict.seeding_bracket_size,
            "byes": seeding_verdict.seeding_byes,
            "sound": seeding_verdict.seeding_sound,
            "findings": list(seeding_verdict.seeding_findings)}


def advancement_summary(facts: Sequence[SlotFact]) -> dict[str, object]:
    """One-row advancement integrity verdict for boards."""
    advancement_findings = audit_advancement(facts)
    return {"slots": len(facts),
            "sound": not advancement_findings,
            "findings": list(advancement_findings)}


def cup_completion_row(
        brackets: Sequence[tuple[str, str, Sequence[SlotFact]]],
) -> dict[str, object]:
    """One-row season cup completion verdict for boards."""
    completion_verdict = cup_completion(brackets)
    return {"brackets": len(completion_verdict.cup_brackets),
            "complete": completion_verdict.cup_complete,
            "in_progress": completion_verdict.cup_in_progress,
            "not_started": completion_verdict.cup_not_started,
            "all_complete": completion_verdict.cup_all_complete,
            "champions": [standing.standing_champion
                          for standing in completion_verdict.cup_brackets
                          if standing.standing_champion],
            "blockers": list(completion_verdict.cup_blockers)}
