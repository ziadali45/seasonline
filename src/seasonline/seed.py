"""Demo seed: one league, one division, four teams, a played round.

Deterministic dates and names so the quick-start output and the test suite
can assert exact standings.  Refuses to seed a database that already has a
league -- demo data must never mix into a real season silently.
"""

from __future__ import annotations

from seasonline import domain_eligibility, domain_fees, domain_results, domain_scheduling
from seasonline.errors import RefusalError
from seasonline.repository import Repository

TEAMS = (
    ("Northgate United", "NGU", "Northgate"),
    ("Eastvale Rovers", "EVR", "Eastvale"),
    ("Southport Athletic", "SPA", "Southport"),
    ("Westfield Town", "WFT", "Westfield"),
)
PLAYERS_PER_TEAM = 6


def seed_demo(repo: Repository, *, actor: str, at: str) -> dict[str, object]:
    if repo.count("league"):
        raise RefusalError("seed_not_empty", "database already has a league; refusing to seed")
    with repo.store.transaction():
        league = repo.create(
            "league",
            {"name": "Demo Premier League", "code": "DPL", "sport": "football",
             "country": "Exampleland", "contact_email": "secretary@example.org"},
            actor=actor, at=at,
        )
        season = repo.create(
            "season",
            {
                "league_id": league["id"], "name": "2026-27",
                "starts_on": "2026-09-05", "ends_on": "2027-05-29",
                "registration_opens_on": "2026-07-01",
                "registration_closes_on": "2026-09-30",
            },
            actor=actor, at=at, status="registration",
        )
        division = repo.create(
            "division",
            {
                "season_id": season["id"], "name": "Premier Division", "tier": 1,
                "min_age": 16, "roster_min": 5, "roster_max": 25,
                "match_minutes": 90, "turnaround_minutes": 30, "rest_days": 2,
                "promotion_places": 0, "relegation_places": 1,
            },
            actor=actor, at=at, status="active",
        )
        venue = repo.create(
            "venue",
            {"name": "Demo Arena", "city": "Example City", "pitches": 2,
             "floodlights": True, "contact_email": "venue@example.org"},
            actor=actor, at=at,
        )
        team_ids: list[int] = []
        for name, short, _town in TEAMS:
            team = repo.create(
                "team",
                {
                    "division_id": division["id"], "name": name, "short_name": short,
                    "home_venue_id": venue["id"],
                    "contact_email": f"{short.lower()}@example.org",
                },
                actor=actor, at=at, status="active",
            )
            team_ids.append(int(team["id"]))
            for index in range(1, PLAYERS_PER_TEAM + 1):
                player = repo.create(
                    "player",
                    {
                        "full_name": f"{short} Player {index}",
                        "date_of_birth": f"200{index % 5}-0{index}-15",
                        "email": f"{short.lower()}{index}@example.org",
                        "position": "midfielder" if index > 1 else "goalkeeper",
                    },
                    actor=actor, at=at,
                )
                registration = domain_eligibility.register_player(
                    repo, player_id=int(player["id"]), team_id=int(team["id"]),
                    registered_on="2026-08-15", actor=actor, at=at,
                    shirt_number=index, consent_recorded=True,
                )
                domain_eligibility.decide_registration(
                    repo, int(registration["id"]), approve=True, actor=actor, at=at
                )
        official = repo.create(
            "official",
            {"full_name": "Demo Referee", "role": "referee",
             "qualification_level": 8, "email": "referee@example.org"},
            actor=actor, at=at,
        )
        fixtures = domain_scheduling.generate_round_robin(
            repo, division_id=int(division["id"]), first_round_on="2026-09-05",
            kickoff_at="15:00", actor=actor, at=at, venue_id=int(venue["id"]),
        )
        # Play round 1 deterministically: first-listed home side wins 2-1,
        # the other draws 1-1, so the demo table has a clear leader.
        round_one = [f for f in fixtures if f["round_number"] == 1]
        scores = [(2, 1), (1, 1)]
        for fixture, (home_score, away_score) in zip(round_one, scores, strict=True):
            domain_results.record_result(
                repo, int(fixture["id"]), home_score=home_score,
                away_score=away_score, recorded_on="2026-09-05",
                actor=actor, at=at, attendance=250,
            )
        schedule = repo.create(
            "fee-schedule",
            {
                "season_id": season["id"], "name": "Team entry fee",
                "applies_to": "team", "amount_cents": 50000, "due_days": 30,
                "late_fee_basis_points": 500, "instalments": 2,
            },
            actor=actor, at=at, status="active",
        )
        invoices = domain_fees.generate_team_fees(
            repo, fee_schedule_id=int(schedule["id"]), issued_on="2026-08-20",
            actor=actor, at=at,
        )
        repo.transition("season", int(season["id"]), "active", actor=actor, at=at)
        return {
            "league_id": league["id"],
            "season_id": season["id"],
            "division_id": division["id"],
            "venue_id": venue["id"],
            "team_ids": team_ids,
            "official_id": official["id"],
            "fixtures": len(fixtures),
            "invoices": len(invoices),
        }
