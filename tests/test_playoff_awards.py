"""Champion award recording and the playoffs-to-awards lifecycle gate."""

from seasonline import playoff_awards
from seasonline.repository import Repository
from tests.factories import (
    advance_season,
    champion_award,
    complete_playoff,
    refused,
    seeded_playoff,
    slot_winner,
)


def test_champion_award_after_playoffs_phase(repo: Repository) -> None:
    setup, bracket = complete_playoff(repo, name="Award Cup")
    champion = playoff_awards.champion_of(repo, int(bracket["id"]))
    assert champion is not None and champion["name"] == "Alpha"
    with refused("season_phase_gate"):
        champion_award(repo, bracket)
    advance_season(repo, setup, "2026-10-15")  # play -> playoffs
    outcome = champion_award(repo, bracket)
    assert outcome["champion"] == "Alpha"
    assert outcome["award"]["status"] == "awarded"
    assert outcome["award"]["team_id"] == setup["teams"][0]["id"]
    with refused("award_exists"):
        champion_award(repo, bracket, awarded_on="2026-10-21")
    assert advance_season(repo, setup, "2026-10-22")["phase"] == "awards"


def test_awards_gate_refuses_while_bracket_open(repo: Repository) -> None:
    setup, bracket, semis = seeded_playoff(repo, name="Open Cup")
    advance_season(repo, setup, "2026-10-15")
    with refused("bracket_not_complete"):
        champion_award(repo, bracket)
    assert playoff_awards.champion_of(repo, int(bracket["id"])) is None
    with refused("season_phase_blocked", message="open_brackets:1"):
        advance_season(repo, setup, "2026-10-16")
    slot_winner(repo, semis[0], setup["teams"][0])
    final = slot_winner(repo, semis[1], setup["teams"][1])["advanced_to"]
    slot_winner(repo, final, setup["teams"][1])
    assert advance_season(repo, setup, "2026-10-17")["phase"] == "awards"
