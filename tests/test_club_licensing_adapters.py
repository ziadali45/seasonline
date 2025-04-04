"""Club licensing adapters over a seeded season."""

from seasonline.club_licensing_adapters import (
    season_club_licence,
    season_club_renewal,
    season_compliance_horizon,
)
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, make_player, register_for


def _licensed_season(repo: Repository, setup: dict) -> dict:
    """Alpha with venue facts, squad and licence papers stored."""
    club_alpha = setup["teams"][0]
    repo.update("team", int(club_alpha["id"]),
                {"home_venue_id": int(setup["venue"]["id"]), "club_name": "Alpha"},
                actor=ACTOR, at=AT)  # home venue
    repo.update("venue", int(setup["venue"]["id"]),
                {"capacity": 3000, "surface": "grass", "floodlights": True},
                actor=ACTOR, at=AT)  # venue facts
    for club_index in range(3):
        register_for(repo, make_player(repo, f"Alpha Player {club_index}"), club_alpha)
    for club_kind in ("licence", "insurance", "constitution"):
        repo.create("document", {"owner_type": "team", "owner_id": int(club_alpha["id"]),
            "title": f"Alpha {club_kind}", "document_type": club_kind,
            "issued_on": "2026-08-01", "expires_on": "2027-06-01",
            "reference": f"REF-{club_kind}"}, actor=ACTOR, at=AT, status="valid")
    return {"season_id": int(setup["season"]["id"]), "alpha": club_alpha}


def test_licence_renewal_horizon_boards_over_seeded_season(
        repo: Repository, setup: dict) -> None:  # licensing boards
    club = _licensed_season(repo, setup)
    licence_board = season_club_licence(repo, club["season_id"], as_of="2026-09-01",
                                        changing_rooms=4)
    licence_lines = licence_board["lines"]
    assert isinstance(licence_lines, list) and licence_board["clubs"] == 2
    licence_alpha = next(row for row in licence_lines if row["club"] == "Alpha")
    assert licence_alpha["documents_valid"] == 3 and licence_alpha["squad"] == 3
    assert licence_alpha["venue_level"] == "B"
    renewal_board = season_club_renewal(repo, club["season_id"], as_of="2026-09-01")
    renewal_lines = renewal_board["lines"]
    assert isinstance(renewal_lines, list)
    renewal_alpha = next(row for row in renewal_lines if row["club"] == "Alpha")
    assert renewal_alpha["verdict"] == "ready"
    assert renewal_alpha["next_expiry_on"] == "2027-06-01"
    horizon_board = season_compliance_horizon(repo, club["season_id"], as_of="2026-09-01",
                                              horizon_days=400)
    horizon_lines = horizon_board["lines"]
    assert isinstance(horizon_lines, list) and horizon_board["deadlines"] == 3
    assert all(row["club"] == "Alpha" for row in horizon_lines)
