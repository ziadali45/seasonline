"""Season facts and phase view over a seeded league setup."""

from seasonline import domain_playoffs, domain_results, domain_season
from seasonline import season_lifecycle as life
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.specs import entity
from tests.factories import (
    ACTOR,
    AT,
    make_division,
    make_fixture,
    make_league,
    make_season,
    make_team,
    refused,
    setup_ids,
)


def _advance(repo: Repository, season_id: int, as_of: str,
             **overrides: object) -> dict:
    """Advance a season with the shared actor/clock defaults."""
    args: dict = {"as_of": as_of, "actor": ACTOR, "at": AT}
    args.update(overrides)
    return domain_season.advance_season(repo, season_id, **args)


def test_facts_count_divisions_teams_and_fixtures(
        repo: Repository, setup: dict) -> None:
    facts_count_ids = setup_ids(setup)
    before = domain_season.season_facts(repo, facts_count_ids["season"])
    assert (before.divisions, before.short_divisions) == (1, 0)
    assert before.fixtures_total == 0
    assert before.divisions_without_fixtures == 1
    make_fixture(repo, setup)
    after = domain_season.season_facts(repo, facts_count_ids["season"])
    assert after.fixtures_total == 1
    assert after.unsettled_fixtures == 1
    assert after.divisions_without_fixtures == 0
    assert after.fixtures_without_venue == 0
    assert after.played_fixtures == 0


def test_phase_view_names_phase_targets_and_blockers(
        repo: Repository, setup: dict) -> None:
    view = domain_season.season_phase(
        repo, setup_ids(setup)["season"], as_of="2026-09-05")
    assert view["phase"] == "play"  # factory seasons start active
    assert view["status"] == "active"
    assert view["next_phase"] == "playoffs"
    assert view["targets"] == {"playoffs": ["no_bracket_declared",
                                            "no_fixtures_played"],
                                "awards": []}
    facts = view["facts"]
    assert isinstance(facts, dict) and facts["divisions"] == 1


def test_season_statuses_cover_every_phase() -> None:

    spec = entity("season")
    assert spec.domain_managed
    assert {life.phase_of_status(status) for status in spec.statuses} == set(life.PHASES)
    for phase in life.PHASES:
        targets = spec.allowed_transitions(life.status_of_phase(phase))
        assert {life.phase_of_status(target) for target in targets} == set(
            life.allowed_targets(phase))




def _draft_season(repo: Repository) -> tuple[dict, dict]:
    league = make_league(repo)
    season = make_season(repo, int(league["id"]), status="draft")
    division = make_division(repo, int(season["id"]), status="forming")
    return season, division


def test_advance_walks_setup_to_fixtures_with_guards(repo: Repository) -> None:
    season, division = _draft_season(repo)
    season_id = int(season["id"])
    opened = _advance(repo, season_id, "2026-07-01")
    assert opened["phase"] == "registration"
    with refused("season_phase_blocked", message="divisions_short_of_teams:1"):
        _advance(repo, season_id, "2026-08-01")
    make_team(repo, int(division["id"]), "Alpha")
    make_team(repo, int(division["id"]), "Beta")
    closed = _advance(repo, season_id, "2026-08-31")
    assert (closed["from_phase"], closed["phase"]) == ("registration", "fixtures")
    with refused("season_phase_blocked", message="no_fixtures_published"):
        _advance(repo, season_id, "2026-09-05")


def test_advance_refuses_skip_regress_and_same(repo: Repository) -> None:
    season, _division = _draft_season(repo)
    season_id = int(season["id"])
    cases = [("season_phase_skip", "play"), ("season_phase_same", "setup")]
    for code, target in cases:
        with refused(code, RefusalError):
            _advance(repo, season_id, "2026-07-01", target=target)
    _advance(repo, season_id, "2026-07-01")
    with refused("season_phase_regress"):
        _advance(repo, season_id, "2026-07-02", target="setup")


def test_early_archive_and_terminal_refusal(repo: Repository) -> None:
    season, _division = _draft_season(repo)
    season_id = int(season["id"])
    archived = domain_season.archive_season(
        repo, season_id, as_of="2026-07-01", actor=ACTOR, at=AT,
        reason="league folded")
    assert archived["phase"] == "archive"
    with refused("season_phase_terminal"):
        _advance(repo, season_id, "2026-07-02")


def test_scheduling_refused_before_fixtures_phase(repo: Repository) -> None:
    from seasonline import domain_scheduling

    season, division = _draft_season(repo)
    alpha = make_team(repo, int(division["id"]), "Alpha")
    beta = make_team(repo, int(division["id"]), "Beta")
    conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(division["id"]), home_team_id=int(alpha["id"]),
        away_team_id=int(beta["id"]), venue_id=None, pitch=1,
        scheduled_on="2026-09-05", kickoff_at="15:00")
    assert conflicts == ["season is in setup; this needs fixtures or play "
                         "or playoffs"]
    assert season["status"] == "draft"


def test_timeline_records_phase_moves_with_actor(repo: Repository) -> None:
    season, division = _draft_season(repo)
    season_id = int(season["id"])
    make_team(repo, int(division["id"]), "Alpha")
    make_team(repo, int(division["id"]), "Beta")
    _advance(repo, season_id, "2026-07-01")
    domain_season.advance_season(repo, season_id, as_of="2026-08-31",
                                 actor="registrar", at=AT, reason="entries closed")
    timeline = domain_season.season_timeline(repo, season_id)
    assert timeline["phase"] == "fixtures"
    moves = [event for event in timeline["events"]
             if event["action"] == "transition"]
    assert [(move["from_phase"], move["phase"]) for move in moves] == [
        ("setup", "registration"), ("registration", "fixtures")]
    assert moves[1]["actor"] == "registrar"
    assert "entries closed" in str(moves[1]["reason"])
    assert "as_of 2026-08-31" in str(moves[1]["reason"])


def test_archive_blocked_by_open_case_and_unsettled_fees(
        repo: Repository, setup: dict, alpha: dict) -> None:
    archive_blocked_ids = setup_ids(setup)
    repo.domain_transition("season", archive_blocked_ids["season"], "awards", ACTOR, AT)
    repo.domain_transition("season", archive_blocked_ids["season"], "complete", ACTOR, AT)
    case = repo.create("discipline-case", {
        "team_id": int(alpha["id"]), "offence": "crowd-trouble",
        "reported_on": "2027-05-20"}, actor=ACTOR, at=AT, status="reported")
    invoice = repo.create("invoice", {
        "season_id": archive_blocked_ids["season"], "team_id": int(alpha["id"]),
        "issued_on": "2027-05-01", "due_on": "2027-05-31",
        "description": "Final levy"}, actor=ACTOR, at=AT, status="issued")
    repo.set_derived("invoice", int(invoice["id"]),
                     {"balance_cents": 12500, "total_cents": 12500}, at=AT)
    with refused("season_phase_blocked",
                 message="open_discipline_cases:1; unsettled_fees_cents:12500"):
        domain_season.archive_season(repo, archive_blocked_ids["season"], as_of="2027-06-01",
                                     actor=ACTOR, at=AT)
    repo.domain_transition("discipline-case", int(case["id"]), "dismissed",
                           ACTOR, AT, reason="no case to answer")
    repo.set_derived("invoice", int(invoice["id"]),
                     {"balance_cents": 0, "paid_cents": 12500}, at=AT)
    archived = domain_season.archive_season(
        repo, archive_blocked_ids["season"], as_of="2027-06-02", actor=ACTOR, at=AT)
    assert archived["phase"] == "archive"
    assert repo.get("season", archive_blocked_ids["season"])["status"] == "archived"


def test_full_walk_playoffs_awards_complete_archive(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    full_walk_ids = setup_ids(setup)
    bracket = domain_playoffs.create_bracket(
        repo, division_id=full_walk_ids["division"], name="Cup", seeds=2,
        actor=ACTOR, at=AT)
    with refused("season_phase_blocked", message="unsettled_fixtures:1"):
        _advance(repo, full_walk_ids["season"], "2027-05-01", target="playoffs")
    domain_results.record_result(
        repo, int(fixture["id"]), home_score=2, away_score=0,
        recorded_on="2026-09-05", actor=ACTOR, at=AT)
    playoffs = _advance(repo, full_walk_ids["season"], "2027-05-01")
    assert playoffs["phase"] == "playoffs"
    with refused("season_phase_blocked", message="open_brackets:1"):
        _advance(repo, full_walk_ids["season"], "2027-05-10", target="awards")
    repo.domain_transition("playoff-bracket", int(bracket["id"]), "complete",
                           ACTOR, AT)
    award = repo.create("award", {"season_id": full_walk_ids["season"],
                                  "name": "Player of the season"},
                        actor=ACTOR, at=AT, status="nominated")
    awards = _advance(repo, full_walk_ids["season"], "2027-05-20")
    assert awards["phase"] == "awards"
    with refused("season_phase_blocked", message="undecided_awards:1"):
        _advance(repo, full_walk_ids["season"], "2027-05-25", target="complete")
    repo.domain_transition("award", int(award["id"]), "awarded", ACTOR, AT)
    complete = _advance(repo, full_walk_ids["season"], "2027-05-25")
    assert complete["phase"] == "complete"
    archived = domain_season.archive_season(
        repo, full_walk_ids["season"], as_of="2027-06-01", actor=ACTOR, at=AT)
    assert archived["phase"] == "archive"


def test_result_recording_requires_play_phase(
        repo: Repository, setup: dict, fixture: dict) -> None:
    result_recording_ids = setup_ids(setup)
    with repo.store.transaction():
        repo.store.execute("UPDATE seasons SET status = 'fixtures' WHERE id = ?",
                           (result_recording_ids["season"],))
    with refused("season_phase_gate",
                 message="season is in fixtures; this needs play or playoffs"):
        domain_results.record_result(
            repo, int(fixture["id"]), home_score=1, away_score=0,
            recorded_on="2026-09-05", actor=ACTOR, at=AT)
    with refused("season_phase_gate"):
        domain_results.forfeit_fixture(
            repo, int(fixture["id"]),
            forfeiting_team_id=int(fixture["home_team_id"]),
            recorded_on="2026-09-05", actor=ACTOR, at=AT, reason="no-show")
    with repo.store.transaction():
        repo.store.execute("UPDATE seasons SET status = 'active' WHERE id = ?",
                           (result_recording_ids["season"],))
    result = domain_results.record_result(
        repo, int(fixture["id"]), home_score=1, away_score=0,
        recorded_on="2026-09-05", actor=ACTOR, at=AT)
    assert result["status"] == "recorded"


def test_phase_view_reports_every_fact(repo: Repository, setup: dict,
                                       fixture: dict) -> None:
    phase_view_ids = setup_ids(setup)
    view = domain_season.season_phase(repo, phase_view_ids["season"], as_of="2026-09-06")
    assert view["season"] == setup["season"]["name"]
    assert view["status"] == "active"
    assert view["next_phase"] == "playoffs"
    facts = view["facts"]
    assert facts["divisions"] == 1
    assert facts["fixtures_total"] == 1
    assert facts["unsettled_fixtures"] == 1
    assert facts["fixtures_without_venue"] == 0
    assert facts["open_cases"] == 0
    assert facts["open_balance_cents"] == 0
    targets = view["targets"]
    assert targets["playoffs"] == ["unsettled_fixtures:1",
                                   "no_bracket_declared", "no_fixtures_played"]
    assert targets["awards"] == ["unsettled_fixtures:1"]
