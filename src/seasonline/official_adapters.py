"""Live adapters binding assessment engines to stored officials.

Observer marks are not stored rows, so this board judges what the
store does hold: each official's grade against the tiers it covers,
their season offer history through the decline-pattern engine, and
declared club affiliation.  Two batched queries however large the
panel; nothing here writes, and a season with no officials refuses
rather than reporting an empty panel as assessed.
"""

from __future__ import annotations

from seasonline.board_shapes import season_board
from seasonline.errors import RefusalError
from seasonline.official_appointment import (
    OfferRecord,
    decline_patterns,
    eligible_tiers,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import assignment_fixture_join
from seasonline.timeutil import parse_date

AssessmentBoard = dict[str, object]


def season_official_assessment(repo: Repository, season_id: int, *,
                               as_of: str) -> AssessmentBoard:
    """Grade, tier coverage and decline pattern per official.

    Offers are the season's assignments scheduled on or before
    ``as_of``; a declined assignment's response date is not stored,
    so late declines cannot be judged from rows and are reported as
    the stored count only through the pattern flags that need no
    response date.  Officials with no offers still appear, with
    zeroed pattern counts, because an unused official is a finding.
    """
    assessed_season = repo.get("season", season_id)
    judged_until = parse_date(as_of, field="as_of").isoformat()
    panel_rows = repo.store.query(
        "SELECT o.id, o.full_name, o.role, o.qualification_level, o.status,"
        " t.club_name AS affiliated_club, t.name AS affiliated_team"
        " FROM officials o LEFT JOIN teams t ON t.id = o.affiliated_team_id"
        " WHERE o.status != 'archived' ORDER BY o.full_name, o.id", ())
    if not panel_rows:
        raise RefusalError("assessment_no_officials",
                           "no officials are registered to assess")
    offer_rows = repo.store.query(
        "SELECT a.official_id, a.status, f.scheduled_on"
        + assignment_fixture_join("d.season_id = ? AND f.scheduled_on <= ?")
        + " ORDER BY a.official_id, f.scheduled_on, a.id",
        (season_id, judged_until))
    offers = [OfferRecord(offer_official_id=int(row["official_id"]),
                          offer_match_on=str(row["scheduled_on"]),
                          offer_status=str(row["status"]))
              for row in offer_rows]
    patterns = {pattern.pattern_official_id: pattern
                for pattern in decline_patterns(offers)} if offers else {}
    assessed_officials: list[dict[str, object]] = []
    for panel_row in panel_rows:
        official_id = int(panel_row["id"])
        pattern = patterns.get(official_id)
        grade = int(panel_row["qualification_level"])
        assessed_officials.append({
            "official_id": official_id, "official": panel_row["full_name"],
            "role": panel_row["role"], "status": panel_row["status"],
            "grade": grade,
            "eligible_referee_tiers": list(eligible_tiers(grade, "referee")),
            "affiliated_club": (panel_row["affiliated_club"]
                                or panel_row["affiliated_team"]),
            "offers": pattern.pattern_offers if pattern else 0,
            "declines": pattern.pattern_declines if pattern else 0,
            "decline_basis_points": pattern.pattern_decline_bp if pattern else 0,
            "no_shows": pattern.pattern_no_shows if pattern else 0,
            "completed": pattern.pattern_completed if pattern else 0,
            "flags": list(pattern.pattern_flags) if pattern else []})
    return season_board(int(assessed_season["id"]), as_of,
        officials=assessed_officials, panel_size=len(assessed_officials),
        flagged=sum(1 for entry in assessed_officials if entry["flags"]),
        unused=sum(1 for entry in assessed_officials
                          if entry["offers"] == 0))
