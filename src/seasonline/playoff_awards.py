"""Champion determination and awards recording for a finished bracket.

The champion is the final slot's winner, never a stored guess: this
module reads it back from the decided final, refuses while the
bracket is open, and records the team award only once the season has
reached the playoffs phase.  Recording the award does not move the
season; the playoffs-to-awards gate still refuses while any bracket
is open, which the tests prove end to end.
"""

from __future__ import annotations

from seasonline.domain_playoffs import bracket_and_division
from seasonline.domain_season import require_phase
from seasonline.domain_workflows import decide_award
from seasonline.errors import RefusalError
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date

AWARD_PHASES = ("playoffs", "awards")


def champion_of(repo: Repository, bracket_id: int) -> Row | None:
    """Champion team row from the decided final, or None if undecided."""
    final = repo.store.query_one(
        "SELECT winner_team_id FROM bracket_slots"
        " WHERE bracket_id = ? AND round_name = 'final'"
        " AND status = 'decided'", (bracket_id,))
    if final is None or final["winner_team_id"] is None:
        return None
    return repo.get("team", int(final["winner_team_id"]))


@atomic("record_champion_award")
def record_champion_award(
    repo: Repository, bracket_id: int, *, awarded_on: str, actor: str,
    at: str, name: str = "Champions", citation: str = "") -> dict[str, object]:
    """Record the bracket champion as a decided team award."""
    parse_date(awarded_on, field="awarded_on")
    champion_bracket, division = bracket_and_division(repo, bracket_id)
    if champion_bracket["status"] != "complete":
        raise RefusalError("bracket_not_complete",
            f"bracket is {champion_bracket['status']}; no champion to award yet")
    champion = champion_of(repo, bracket_id)
    if champion is None:
        raise RefusalError(
            "bracket_no_champion", "complete bracket has no final winner")
    season_id = int(division["season_id"])
    require_phase(repo, season_id, AWARD_PHASES)
    existing = repo.store.query_one(
        "SELECT id FROM awards WHERE season_id = ? AND name = ?",
        (season_id, name))
    if existing is not None:
        raise RefusalError(
            "award_exists", f"award {name!r} already exists this season")
    award = repo.create(
        "award",
        {"season_id": season_id, "name": name, "category": "team"},
        actor=actor, at=at, status="nominated")
    decided = decide_award(
        repo, int(award["id"]), awarded_on=awarded_on, actor=actor, at=at,
        team_id=int(champion["id"]),
        citation=citation or f"{champion_bracket['name']} champion")
    return {"award": decided, "champion_team_id": int(champion["id"]),
            "champion": champion["name"], "bracket_id": bracket_id,
            "season_id": season_id}
