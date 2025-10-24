"""Bracket progression audit: impossible stored progression is named."""

from seasonline.playoff_integrity import SlotFact, audit_progression
from tests.factories import refusal_batch


def _sound_bracket() -> tuple[SlotFact, ...]:
    return (SlotFact("semi-final", 1, "decided", "Alpha", "Delta", "Alpha", 1, 4),
        SlotFact("semi-final", 2, "decided", "Beta", "Gamma", "Beta", 2, 3),
        SlotFact("final", 1, "decided", "Alpha", "Beta", "Alpha", 1, 2),
        SlotFact("third-place", 1, "seeded", "Delta", "Gamma"),)

def test_slot_fact_defaults_are_undecided() -> None:
    fact = SlotFact("final", 1, "empty")
    assert fact.fact_home_team is None and fact.fact_winner is None
    assert _sound_bracket()[2].fact_winner == "Alpha"


def test_sound_progression_reports_champion_and_completion() -> None:
    sound_audit = audit_progression(_sound_bracket())
    assert sound_audit.audit_sound is True and sound_audit.audit_findings == ()
    assert sound_audit.audit_champion == "Alpha"
    assert (sound_audit.audit_slots, sound_audit.audit_decided,
            sound_audit.audit_pending) == (4, 3, 1)
    assert sound_audit.audit_completion_bp == 7500 and sound_audit.audit_byes == 0


def test_winner_who_never_played_the_slot_is_named() -> None:
    winner_facts = (SlotFact("final", 1, "decided", "Alpha", "Beta", "Gamma"),)
    winner_audit = audit_progression(winner_facts)
    assert winner_audit.audit_findings == ("winner_not_playing:final:1:Gamma",)
    assert winner_audit.audit_sound is False and winner_audit.audit_champion == "Gamma"


def test_decided_before_feeder_and_team_twice_in_round() -> None:
    decided_facts = (SlotFact("semi-final", 1, "seeded", "Alpha", "Delta"),
        SlotFact("semi-final", 2, "seeded", "Alpha", "Gamma"),
        SlotFact("final", 1, "decided", "Alpha", "Beta", "Alpha"),)
    decided_audit = audit_progression(decided_facts)
    assert "team_twice_in_round:semi-final:Alpha" in decided_audit.audit_findings
    assert "decided_before_feeder:final_before_semi-final" in decided_audit.audit_findings


def test_bye_and_premature_winner_findings() -> None:
    bye_facts = (SlotFact("quarter-final", 1, "bye", "Alpha", "Beta", "Beta"),
        SlotFact("quarter-final", 2, "seeded", "Gamma", "Delta", "Gamma"),
        SlotFact("quarter-final", 3, "scheduled", "Echo"),
        SlotFact("quarter-final", 4, "decided", "Foxtrot", "Golf"),)
    bye_audit = audit_progression(bye_facts)
    assert bye_audit.audit_findings == (
        "bye_side_count:quarter-final:1:2", "bye_winner_mismatch:quarter-final:1",
        "winner_before_decision:quarter-final:2", "scheduled_without_both_sides:quarter-final:3",
        "decided_without_winner:quarter-final:4")
    assert bye_audit.audit_byes == 1 and bye_audit.audit_completion_bp == 5000


def test_same_team_both_sides_and_multiple_finals() -> None:
    same_facts = (SlotFact("final", 1, "decided", "Alpha", "Alpha", "Alpha"),
             SlotFact("final", 2, "seeded", "Beta", "Gamma"))
    same_audit = audit_progression(same_facts)
    assert "same_team_both_sides:final:1:Alpha" in same_audit.audit_findings
    assert "multiple_finals:2" in same_audit.audit_findings


def test_audit_refusals_are_typed() -> None:
    with refusal_batch("audit_refusals_are_typed") as case:
        case('audit_empty', lambda: audit_progression(()))
        case("audit_round",
             lambda: audit_progression((SlotFact("play-in", 1, "seeded", "A", "B"),)))
        case("audit_status", lambda: audit_progression((SlotFact("final", 1, "played", "A", "B"),)))
        case("audit_slot", lambda: audit_progression((SlotFact("final", 0, "seeded", "A", "B"),)))
        case("audit_seed", lambda: audit_progression(
            (SlotFact("final", 1, "seeded", "A", "B", None, 65),)))
        case("audit_duplicate_slot", lambda: audit_progression(
            (SlotFact("final", 1, "seeded", "A", "B"), SlotFact("final", 1, "seeded", "C", "D"))))


def test_verify_tie_record_agrees_with_ladder() -> None:
    from seasonline.playoff_integrity import TieRecord, verify_tie_record

    verify_record = TieRecord("semi-final", 1, "Alpha", "Beta", ((2, 0), (1, 1)), "Alpha")
    verify_verdict = verify_tie_record(verify_record, away_goals_rule=True)
    assert verify_verdict.verify_ladder_winner == "Alpha"
    assert verify_verdict.verify_decided_by == "aggregate"
    assert verify_verdict.verify_aggregate == (3, 1)
    assert verify_verdict.verify_away_goals == (1, 0)
    assert verify_verdict.verify_findings == ()


def test_verify_tie_record_names_contradictions() -> None:
    from seasonline.playoff_integrity import TieRecord, verify_tie_record

    wrong = TieRecord("final", 1, "Alpha", "Beta", ((0, 1),), "Alpha")
    assert verify_tie_record(wrong, away_goals_rule=False).verify_findings == (
        "recorded_winner_contradicts_ladder:final:1:Alpha!=Beta",)
    undecided = TieRecord("final", 1, "Alpha", "Beta", ((1, 1),), "Alpha")
    assert verify_tie_record(undecided, away_goals_rule=False).verify_findings == (
        "winner_recorded_for_undecided_tie:final:1",)
    unrecorded = TieRecord("final", 1, "Alpha", "Beta", ((2, 1),))
    assert verify_tie_record(unrecorded, away_goals_rule=False).verify_findings == (
        "decided_tie_without_recorded_winner:final:1",)


def test_aggregate_board_counts_each_failure_kind() -> None:
    from seasonline.playoff_integrity import TieRecord, aggregate_board

    aggregate_records = (TieRecord("semi-final", 1, "Alpha", "Beta", ((2, 0), (0, 1)), "Alpha"),
        TieRecord("semi-final", 2, "Gamma", "Delta", ((1, 0), (0, 2)), "Delta"),
        TieRecord("final", 1, "Alpha", "Gamma", ((1, 1),), "Alpha"),
        TieRecord("third-place", 1, "Beta", "Delta", ((3, 1),)),)
    board = aggregate_board(aggregate_records, away_goals_rule=True)
    assert (board.board_ties, board.board_verified) == (4, 1)
    assert (board.board_contradicted, board.board_undecided, board.board_unrecorded) == (1, 1, 1)
    assert board.board_decided_by == (("aggregate", 1),)
    assert board.board_sound is False and len(board.board_findings) == 3
    empty = aggregate_board((), away_goals_rule=False)
    assert empty.board_sound is True and empty.board_ties == 0


def test_champion_path_traces_upset_route() -> None:
    from seasonline.playoff_integrity import champion_path

    champion_facts = (SlotFact("quarter-final", 1, "bye", "Alpha", None, "Alpha", 1, None),
        SlotFact("semi-final", 1, "decided", "Alpha", "Delta", "Delta", 1, 4),
        SlotFact("semi-final", 2, "decided", "Beta", "Gamma", "Beta", 2, 3),
        SlotFact("final", 1, "decided", "Delta", "Beta", "Delta", 4, 2),)
    path = champion_path(champion_facts, "Delta")
    assert [step.step_outcome for step in path.path_steps] == ["win", "win"]
    assert path.path_wins == 2 and path.path_byes == 0
    assert path.path_upsets == 2 and path.path_hardest_opponent == "Alpha"
    assert path.path_steps[0].step_seed_gap == -3
    assert path.path_findings == ()
    alpha = champion_path(champion_facts, "Alpha")
    assert alpha.path_byes == 1 and alpha.path_wins == 0
    assert "champion_lost:semi-final:1" in alpha.path_findings
    assert "final_winner_is_not_champion:Alpha" in alpha.path_findings
    ghost = champion_path(champion_facts, "Echo")
    assert ghost.path_steps == ()
    assert "champion_not_in_bracket:Echo" in ghost.path_findings


def test_cup_completion_judges_status_against_slots() -> None:
    from seasonline.playoff_integrity import cup_completion

    done = (SlotFact("final", 1, "decided", "Alpha", "Beta", "Alpha"),)
    pending = (SlotFact("final", 1, "seeded", "Gamma", "Delta"),)
    cup_verdict = cup_completion((("Main Cup", "complete", done),
                                  ("Reserve Cup", "complete", pending),
                              ("Youth Cup", "draft", ())))
    assert cup_verdict.cup_complete == 1 and cup_verdict.cup_not_started == 1
    assert cup_verdict.cup_all_complete is False
    assert "complete_with_pending_slots:Reserve Cup:1" in cup_verdict.cup_blockers
    assert "complete_without_champion:Reserve Cup" in cup_verdict.cup_blockers
    clean = cup_completion((("Main Cup", "complete", done),))
    assert clean.cup_all_complete is True and clean.cup_blockers == ()
    stale = cup_completion((("Main Cup", "active", done),))
    assert stale.cup_blockers == ("decided_but_not_complete:Main Cup:active",)


def test_seeding_audit_matches_fold_plan() -> None:
    from seasonline.playoff_integrity import audit_seeding

    seeding_facts = (
        SlotFact("semi-final", 1, "bye", "Alpha", None, "Alpha", 1, None),
        SlotFact("semi-final", 2, "seeded", "Beta", "Gamma", None, 2, 3),
        SlotFact("final", 1, "seeded", "Alpha", None),
    )
    seeding_verdict = audit_seeding(seeding_facts, entrants=3)
    assert seeding_verdict.seeding_sound is True
    assert seeding_verdict.seeding_bracket_size == 4
    assert seeding_verdict.seeding_byes == 1
    seeding_swapped = (
        SlotFact("semi-final", 1, "seeded", "Alpha", "Delta", None, 1, 4),
        SlotFact("semi-final", 2, "seeded", "Gamma", "Beta", None, 3, 2),
    )
    seeding_bad = audit_seeding(seeding_swapped, entrants=4)
    assert seeding_bad.seeding_sound is False
    assert any(finding.startswith("home_seed_mismatch:semi-final:2")
               for finding in seeding_bad.seeding_findings)


def test_advancement_audit_checks_next_slot_placement() -> None:
    from seasonline.playoff_integrity import audit_advancement

    advance_facts = (
        SlotFact("semi-final", 1, "decided", "Alpha", "Delta", "Alpha"),
        SlotFact("semi-final", 2, "decided", "Beta", "Gamma", "Gamma"),
        SlotFact("final", 1, "seeded", "Alpha", "Beta"),
    )
    assert audit_advancement(advance_facts) == (
        "winner_not_advanced:semi-final:2:Gamma->final:1",)
    advance_sound = (
        SlotFact("semi-final", 1, "bye", "Alpha", None, "Alpha"),
        SlotFact("semi-final", 2, "decided", "Beta", "Gamma", "Beta"),
        SlotFact("final", 1, "seeded", "Alpha", "Beta"),
    )
    assert audit_advancement(advance_sound) == ()
    advance_missing = (
        SlotFact("semi-final", 1, "decided", "Alpha", "Delta", "Alpha"),)
    assert audit_advancement(advance_missing) == (
        "next_slot_missing:semi-final:1",)


def test_progression_audit_decided_without_sides_and_bye_winner() -> None:
    audit_facts = (
        SlotFact("semi-final", 1, "decided", "Alpha", None, "Alpha"),
        SlotFact("semi-final", 2, "bye", "Beta", None, "Beta"),
    )
    audit_verdict = audit_progression(audit_facts)
    assert "decided_without_both_sides:semi-final:1" in audit_verdict.audit_findings
