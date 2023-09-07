"""Live venue adapters: pitch rotation over stored fixtures."""

from __future__ import annotations

from datetime import timedelta

from seasonline.repository import Repository
from seasonline.timeutil import parse_date
from seasonline.venue_planning import PitchState, assign_fixtures_to_pitches


def venue_pitch_plan(repo: Repository, venue_id: int, *,
                     week_start: str,
                     fixture_minutes: tuple[int, ...],
                     weekly_cap: int) -> dict[str, object]:
    """Assign proposed fixtures to a venue's pitches by stored wear.

    Wear is occupancy minutes (division match plus turnaround) from
    played or forfeited fixtures at the venue before ``week_start``;
    matches this week counts scheduled, confirmed, played and
    forfeited fixtures inside the seven days from ``week_start``.
    Fixtures stored on a pitch beyond the venue's pitch count are
    listed as issues and excluded from both tallies rather than
    silently widening the venue.  The rotation engine refuses when
    the weekly cap leaves too few slots.
    """
    venue = repo.get("venue", venue_id)
    start = parse_date(week_start, field="week_start")
    week_end = start + timedelta(days=7)
    pitch_count = int(venue["pitches"])
    rows = repo.store.query(
        "SELECT f.id, f.pitch, f.scheduled_on, f.status,"
        " d.match_minutes + d.turnaround_minutes AS occupancy"
        " FROM fixtures f JOIN divisions d ON d.id = f.division_id"
        " WHERE f.venue_id = ?"
        " AND f.status IN ('scheduled', 'confirmed', 'played',"
        "                  'forfeited')"
        " ORDER BY f.scheduled_on, f.id", (venue_id,))
    wear = {pitch: 0 for pitch in range(1, pitch_count + 1)}
    weekly = {pitch: 0 for pitch in range(1, pitch_count + 1)}
    issues: list[str] = []
    for row in rows:
        pitch = int(row["pitch"])
        if pitch > pitch_count:
            issues.append(f"pitch_beyond_venue:{row['id']}:{pitch}")
            continue
        played_on = parse_date(str(row["scheduled_on"]),
                               field="scheduled_on")
        if row["status"] in ("played", "forfeited") and played_on < start:
            wear[pitch] += int(row["occupancy"])
        if start <= played_on < week_end:
            weekly[pitch] += 1
    plan = assign_fixtures_to_pitches(
        tuple(PitchState(pitch, wear[pitch], weekly[pitch])
              for pitch in range(1, pitch_count + 1)),
        fixture_minutes, weekly_cap)
    return {"venue_id": venue_id, "venue": venue["name"],
            "week_start": week_start, "weekly_cap": weekly_cap,
            "issues": issues,
            "pitches": [{"pitch": pitch, "wear_minutes": wear[pitch],
                         "matches_this_week": weekly[pitch]}
                        for pitch in range(1, pitch_count + 1)],
            "assignments": [{"fixture_index": index, "pitch": pitch,
                             "minutes": fixture_minutes[index]}
                            for index, pitch in plan.assignments],
            "resulting_wear": [list(pair)
                               for pair in plan.resulting_wear],
            "matches_after": [list(pair) for pair in plan.matches_after],
            "wear_imbalance_minutes": plan.wear_imbalance_minutes}
