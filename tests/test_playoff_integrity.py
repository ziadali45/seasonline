"""Bracket progression audit: impossible stored progression is named."""

from seasonline.playoff_integrity import SlotFact


def _sound_bracket() -> tuple[SlotFact, ...]:
    return (
        SlotFact("semi-final", 1, "decided", "Alpha", "Delta", "Alpha", 1, 4),
        SlotFact("semi-final", 2, "decided", "Beta", "Gamma", "Beta", 2, 3),
        SlotFact("final", 1, "decided", "Alpha", "Beta", "Alpha", 1, 2),
        SlotFact("third-place", 1, "seeded", "Delta", "Gamma"),
    )

def test_slot_fact_defaults_are_undecided() -> None:
    fact = SlotFact("final", 1, "empty")
    assert fact.fact_home_team is None and fact.fact_winner is None
    assert _sound_bracket()[2].fact_winner == "Alpha"
