"""One-row cup and playoff integrity summaries for boards.

Progression, aggregate, champion-path, seeding, advancement and
group hand-off boards read these rows instead of re-deriving
counts from audit tuples, so every cup surface presents the
numbers the pure integrity engines judged.
"""

from __future__ import annotations

from collections.abc import Sequence

from seasonline.cup_progression import (
    QualifierFact,
    audit_group_handoff,
    bracket_completion_forecast,
    cup_round_order,
)
from seasonline.money import basis_points_of
from seasonline.playoff_integrity import (
    SlotFact,
    TieRecord,
    aggregate_board,
    audit_advancement,
    audit_progression,
    audit_seeding,
    champion_path,
    cup_completion,
    verify_tie_record,
)
from seasonline.playoff_summary import (
    bracket_aggregate_board,
    bracket_champion_path,
    bracket_progression_audit,
    season_cup_completion,
)
from seasonline.repository import Repository


def cup_completion_summary(
        rounds: Sequence[tuple[str, int, int]]) -> dict[str, object]:
    """One-row cup completion summary for boards and reports."""
    summary_forecast = bracket_completion_forecast(rounds)
    summary_rows = cup_round_order(rounds)
    summary_total = sum(row.round_fixtures for row in summary_rows)
    summary_played = sum(row.round_played for row in summary_rows)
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

def tie_verification_summary(record: TieRecord, *,
                             away_goals_rule: bool = False,
) -> dict[str, object]:
    """One-row two-legged tie verification verdict for boards."""
    tie_verdict = verify_tie_record(record, away_goals_rule=away_goals_rule)
    return {"round_name": tie_verdict.verify_round,
            "slot_number": tie_verdict.verify_slot,
            "ladder_winner": tie_verdict.verify_ladder_winner,
            "recorded_winner": tie_verdict.verify_recorded_winner,
            "decided_by": tie_verdict.verify_decided_by,
            "aggregate": list(tie_verdict.verify_aggregate),
            "away_goals": list(tie_verdict.verify_away_goals),
            "findings": list(tie_verdict.verify_findings)}


def bracket_audit_summary(repo: Repository,
                          bracket_id: int) -> dict[str, object]:
    """One-row bracket progression audit verdict for boards."""
    audit_board = bracket_progression_audit(repo, bracket_id)
    return {"bracket_id": bracket_id, "name": audit_board["name"],
            "status": audit_board["status"],
            "sound": audit_board["sound"],
            "slots": audit_board["slots"],
            "decided": audit_board["decided"],
            "pending": audit_board["pending"],
            "champion": audit_board["champion"],
            "findings": audit_board["findings"]}


def bracket_aggregate_summary(repo: Repository,
                              bracket_id: int) -> dict[str, object]:
    """One-row bracket aggregate verification verdict."""
    aggregate_board_row = bracket_aggregate_board(repo, bracket_id)
    return {"bracket_id": bracket_id,
            "name": aggregate_board_row["name"],
            "sound": aggregate_board_row["sound"],
            "decided_slots": aggregate_board_row["decided_slots"],
            "verified": aggregate_board_row["verified"],
            "contradicted": aggregate_board_row["contradicted"],
            "unverifiable": aggregate_board_row["unverifiable"],
            "findings": aggregate_board_row["findings"]}


def bracket_champion_summary(repo: Repository,
                             bracket_id: int) -> dict[str, object]:
    """One-row champion path verdict; refuses undecided finals."""
    champion_board = bracket_champion_path(repo, bracket_id)
    return {"bracket_id": bracket_id,
            "name": champion_board["name"],
            "champion": champion_board["champion"],
            "wins": champion_board["wins"],
            "byes": champion_board["byes"],
            "upsets": champion_board["upsets"],
            "hardest_opponent": champion_board["hardest_opponent"],
            "findings": champion_board["findings"]}


def season_cup_summary(repo: Repository, *, season_id: int,
                       as_of: str) -> dict[str, object]:
    """One-row season cup completion verdict for boards."""
    season_board = season_cup_completion(
        repo, season_id=season_id, as_of=as_of)
    return {"season_id": season_id, "season": season_board["season"],
            "as_of": as_of, "brackets": season_board["brackets"],
            "complete": season_board["complete"],
            "in_progress": season_board["in_progress"],
            "not_started": season_board["not_started"],
            "all_complete": season_board["all_complete"],
            "blockers": season_board["blockers"]}


def bracket_soundness_summary(repo: Repository,
                              bracket_id: int) -> dict[str, object]:
    """Progression and aggregate soundness judged together."""
    soundness_audit = bracket_progression_audit(repo, bracket_id)
    soundness_aggregate = bracket_aggregate_board(repo, bracket_id)
    return {"bracket_id": bracket_id, "name": soundness_audit["name"],
            "progression_sound": soundness_audit["sound"],
            "aggregate_sound": soundness_aggregate["sound"],
            "sound": bool(soundness_audit["sound"])
            and bool(soundness_aggregate["sound"]),
            "champion": soundness_audit["champion"],
            "findings": _cup_str_list(soundness_audit["findings"])
            + _cup_str_list(soundness_aggregate["findings"])
            + _cup_str_list(soundness_aggregate["unverifiable"])}


def _cup_str_list(value: object) -> list[str]:
    """String list from a board row, empty for anything else."""
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def cup_ready_summary(repo: Repository, *, season_id: int,
                      as_of: str) -> dict[str, object]:
    """All cups complete or not, with blockers named."""
    ready_board = season_cup_completion(
        repo, season_id=season_id, as_of=as_of)
    return {"season_id": season_id, "as_of": as_of,
            "all_complete": ready_board["all_complete"],
            "complete": ready_board["complete"],
            "brackets": ready_board["brackets"],
            "blockers": ready_board["blockers"]}
