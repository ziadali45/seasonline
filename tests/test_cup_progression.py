"""Cup group hand-off and round order integrity."""

from seasonline.cup_progression import (
    QualifierFact,
    audit_group_handoff,
    cup_order_findings,
    cup_round_order,
)
from seasonline.errors import InputError
from tests.factories import assert_refusals

QUALIFIERS = (
    QualifierFact("A", 1, "Alpha"), QualifierFact("A", 2, "Beta"),
    QualifierFact("B", 1, "Gamma"), QualifierFact("B", 2, "Delta"),
)


def test_group_handoff_sound_when_field_matches() -> None:
    handoff_verdict = audit_group_handoff(
        QUALIFIERS, ("Alpha", "Beta", "Gamma", "Delta"))
    assert handoff_verdict.handoff_sound is True
    assert handoff_verdict.handoff_qualifiers == 4


def test_group_handoff_names_every_mismatch() -> None:
    handoff_bad = audit_group_handoff(
        (*QUALIFIERS, QualifierFact("C", 1, "Alpha")),
        ("Alpha", "Beta", "Gamma", "Echo"))
    assert handoff_bad.handoff_sound is False
    assert "group_places:C:1" in handoff_bad.handoff_findings
    assert "team_qualified_twice:Alpha" in handoff_bad.handoff_findings
    assert "qualifier_not_seeded:Delta" in handoff_bad.handoff_findings
    assert "seeded_without_qualifying:Echo" in handoff_bad.handoff_findings


def test_cup_round_order_and_findings() -> None:
    cup_rounds = (("groups", 12, 12), ("quarter-final", 4, 2),
                  ("semi-final", 2, 0))
    cup_rows = cup_round_order(cup_rounds)
    assert [row.round_completion_bp for row in cup_rows] == [10000, 5000, 0]
    assert cup_order_findings(cup_rounds) == ()
    cup_early = (("groups", 12, 10), ("quarter-final", 4, 1))
    assert cup_order_findings(cup_early) == (
        "round_started_before_groups_complete:quarter-final",)
    assert_refusals((
        ("handoff_per_group", lambda: audit_group_handoff(
            (), (), qualifiers_per_group=0)),
        ("cup_round_counts", lambda: cup_round_order((("final", 1, 2),))), ), InputError)


def test_bracket_completion_forecast_remaining_work() -> None:
    from seasonline.cup_progression import bracket_completion_forecast

    forecast_verdict = bracket_completion_forecast(
        (("semi-final", 2, 1), ("final", 1, 0), ("third-place", 1, 0)))
    assert forecast_verdict.forecast_remaining_slots == 3
    assert forecast_verdict.forecast_next_round == "semi-final"
    assert forecast_verdict.forecast_remaining_by_round == (
        ("semi-final", 1), ("final", 1), ("third-place", 1))
    forecast_done = bracket_completion_forecast((("final", 1, 1),))
    assert forecast_done.forecast_remaining_slots == 0
    assert forecast_done.forecast_next_round is None


def test_cup_completion_summary_row() -> None:
    from seasonline.cup_summaries import cup_completion_summary

    summary_row = cup_completion_summary(
        (("groups", 12, 12), ("final", 1, 0)))
    assert summary_row["fixtures"] == 13 and summary_row["played"] == 12
    assert summary_row["completion_basis_points"] == 9230
    assert summary_row["next_round"] == "final"


def test_group_handoff_summary_row() -> None:
    from seasonline.cup_progression import QualifierFact
    from seasonline.cup_summaries import group_handoff_summary

    handoff_row = group_handoff_summary(
        (QualifierFact("A", 1, "Alpha"), QualifierFact("A", 2, "Beta"),
         QualifierFact("B", 1, "Gamma"), QualifierFact("B", 2, "Delta")),
        ("Alpha", "Beta", "Gamma", "Epsilon"))
    assert handoff_row["groups"] == ["A", "B"]
    assert handoff_row["sound"] is False
    assert "qualifier_not_seeded:Delta" in handoff_row["findings"]
    assert "seeded_without_qualifying:Epsilon" in handoff_row["findings"]


def test_playoff_integrity_summaries() -> None:
    from seasonline.cup_summaries import (
        aggregate_summary,
        champion_path_summary,
        progression_summary,
    )
    from seasonline.playoff_integrity import SlotFact, TieRecord

    summary_facts = (
        SlotFact("semi-final", 1, "decided", "Alpha", "Delta", "Alpha", 1, 4),
        SlotFact("semi-final", 2, "decided", "Beta", "Gamma", "Beta", 2, 3),
        SlotFact("final", 1, "decided", "Alpha", "Beta", "Alpha", 1, 2))
    progression_row = progression_summary(summary_facts)
    assert progression_row["champion"] == "Alpha"
    assert progression_row["sound"] is True
    aggregate_row = aggregate_summary((
        TieRecord("semi-final", 1, "Alpha", "Delta", ((2, 0), (1, 1)), "Alpha"),
        TieRecord("semi-final", 2, "Beta", "Gamma", ((0, 1), (2, 0)), "Beta")))
    assert aggregate_row["verified"] == 1
    assert aggregate_row["contradicted"] == 1
    path_row = champion_path_summary(summary_facts, "Alpha")
    assert path_row["wins"] == 2 and path_row["upsets"] == 0
    assert [step["opponent"] for step in path_row["steps"]] == [
        "Delta", "Beta"]


def test_seeding_advancement_completion_summaries() -> None:
    from seasonline.cup_summaries import (
        advancement_summary,
        cup_completion_row,
        seeding_summary,
    )
    from seasonline.playoff_integrity import SlotFact

    summary_facts = (
        SlotFact("semi-final", 1, "decided", "Alpha", "Delta", "Alpha", 1, 4),
        SlotFact("semi-final", 2, "decided", "Beta", "Gamma", "Beta", 2, 3),
        SlotFact("final", 1, "decided", "Alpha", "Beta", "Alpha", 1, 2))
    seeding_row = seeding_summary(summary_facts, entrants=4)
    assert seeding_row["bracket_size"] == 4 and seeding_row["byes"] == 0
    advancement_row = advancement_summary(summary_facts)
    assert advancement_row["slots"] == 3
    completion_row = cup_completion_row(
        (("League Cup", "complete", summary_facts),))
    assert completion_row["complete"] == 1
    assert completion_row["champions"] == ["Alpha"]
    assert completion_row["all_complete"] is True


def test_tie_verification_summary_row() -> None:
    from seasonline.cup_summaries import tie_verification_summary
    from seasonline.playoff_integrity import TieRecord

    tie_row = tie_verification_summary(
        TieRecord("final", 1, "Alpha", "Beta", ((2, 1), (0, 0)), "Alpha"))
    assert tie_row["ladder_winner"] == "Alpha"
    assert tie_row["aggregate"] == [2, 1]
    assert tie_row["findings"] == []
