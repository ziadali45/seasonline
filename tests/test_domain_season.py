"""Season facts and phase view over a seeded league setup."""

from seasonline import domain_season
from seasonline import season_lifecycle as life
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.specs import entity
from tests.factories import (
    ACTOR,
    AT,
    advance_season,
    archive_season,
    forfeit_fixture,
    make_bracket,
    make_division,
    make_fixture,
    make_league,
    make_season,
    make_team,
    record_result,
    refused,
    season_facts,
    season_phase,
    setup_ids,
)


def test_facts_count_divisions_teams_and_fixtures(repo: Repository, setup: dict) -> None:
    test_facts_count_ids = setup_ids(setup)
    test_before = season_facts(repo, test_facts_count_ids["season"])
    assert (test_before.divisions, test_before.short_divisions) == (1, 0)
    assert test_before.fixtures_total == 0
    assert test_before.divisions_without_fixtures == 1
    make_fixture(repo, setup)
    test_after = season_facts(repo, test_facts_count_ids["season"])
    assert test_after.fixtures_total == 1
    assert test_after.unsettled_fixtures == 1
    assert test_after.divisions_without_fixtures == 0
    assert test_after.fixtures_without_venue == 0
    assert test_after.played_fixtures == 0


def test_phase_view_names_phase_targets_and_blockers(repo: Repository, setup: dict) -> None:
    test_view = season_phase(repo, setup_ids(setup)["season"])
    assert test_view["phase"] == "play"  # factory seasons start active
    assert test_view["status"] == "active"
    assert test_view["next_phase"] == "playoffs"
    assert test_view["targets"] == {"playoffs": ["no_bracket_declared",
                                            "no_fixtures_played"],
                                "awards": []}
    test_facts = test_view["facts"]
    assert isinstance(test_facts, dict) and test_facts["divisions"] == 1


def test_season_statuses_cover_every_phase() -> None:

    test_spec = entity("season")
    assert test_spec.domain_managed
    assert {life.phase_of_status(status) for status in test_spec.statuses} == set(life.PHASES)
    for test_phase in life.PHASES:
        test_targets = test_spec.allowed_transitions(life.status_of_phase(test_phase))
        assert {life.phase_of_status(test_target) for test_target in test_targets} == set(
            life.allowed_targets(test_phase))


def _draft_season(repo: Repository) -> tuple[dict, dict, int]:
    draft_league = make_league(repo)
    draft_season = make_season(repo, int(draft_league["id"]), status="draft")
    draft_division = make_division(repo, int(draft_season["id"]), status="forming")
    return draft_season, draft_division, int(draft_season["id"])


def test_advance_walks_setup_to_fixtures_with_guards(repo: Repository) -> None:
    _season, test_division, test_season_id = _draft_season(repo)
    test_opened = advance_season(repo, test_season_id, "2026-07-01")
    assert test_opened["phase"] == "registration"
    with refused("season_phase_blocked", message="divisions_short_of_teams:1"):
        advance_season(repo, test_season_id, "2026-08-01")
    make_team(repo, int(test_division["id"]), "Alpha")
    make_team(repo, int(test_division["id"]), "Beta")
    test_closed = advance_season(repo, test_season_id, "2026-08-31")
    assert (test_closed["from_phase"], test_closed["phase"]) == ("registration", "fixtures")
    with refused("season_phase_blocked", message="no_fixtures_published"):
        advance_season(repo, test_season_id, "2026-09-05")


def test_advance_refuses_skip_regress_and_same(repo: Repository) -> None:
    _season, _division, test_season_id = _draft_season(repo)
    test_cases = [("season_phase_skip", "play"), ("season_phase_same", "setup")]
    for test_code, test_target in test_cases:
        with refused(test_code, RefusalError):
            advance_season(repo, test_season_id, "2026-07-01", target=test_target)
    advance_season(repo, test_season_id, "2026-07-01")
    with refused("season_phase_regress"):
        advance_season(repo, test_season_id, "2026-07-02", target="setup")


def test_early_archive_and_terminal_refusal(repo: Repository) -> None:
    _season, _division, test_season_id = _draft_season(repo)
    test_archived = archive_season(repo, test_season_id, "2026-07-01", reason="league folded")
    assert test_archived["phase"] == "archive"
    with refused("season_phase_terminal"):
        advance_season(repo, test_season_id, "2026-07-02")


def test_scheduling_refused_before_fixtures_phase(repo: Repository) -> None:
    from seasonline import domain_scheduling

    test_season, test_division, _season_id = _draft_season(repo)
    test_alpha = make_team(repo, int(test_division["id"]), "Alpha")
    test_beta = make_team(repo, int(test_division["id"]), "Beta")
    test_conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(test_division["id"]), home_team_id=int(test_alpha["id"]),
        away_team_id=int(test_beta["id"]), venue_id=None, pitch=1,
        scheduled_on="2026-09-05", kickoff_at="15:00")
    assert test_conflicts == ["season is in setup; this needs fixtures or play "
                         "or playoffs"]
    assert test_season["status"] == "draft"


def test_timeline_records_phase_moves_with_actor(repo: Repository) -> None:
    _season, test_division, test_season_id = _draft_season(repo)
    make_team(repo, int(test_division["id"]), "Alpha")
    make_team(repo, int(test_division["id"]), "Beta")
    advance_season(repo, test_season_id, "2026-07-01")
    domain_season.advance_season(repo, test_season_id, as_of="2026-08-31",
                                 actor="registrar", at=AT, reason="entries closed")
    test_timeline = domain_season.season_timeline(repo, test_season_id)
    assert test_timeline["phase"] == "fixtures"
    test_moves = [test_event for test_event in test_timeline["events"]
             if test_event["action"] == "transition"]
    assert [(test_move["from_phase"], test_move["phase"]) for test_move in test_moves] == [
        ("setup", "registration"), ("registration", "fixtures")]
    assert test_moves[1]["actor"] == "registrar"
    assert "entries closed" in str(test_moves[1]["reason"])
    assert "as_of 2026-08-31" in str(test_moves[1]["reason"])


def test_archive_blocked_by_open_case_and_unsettled_fees(
        repo: Repository, setup: dict, alpha: dict) -> None:
    test_archive_blocked_ids = setup_ids(setup)
    repo.domain_transition("season", test_archive_blocked_ids["season"], "awards", ACTOR, AT)
    repo.domain_transition("season", test_archive_blocked_ids["season"], "complete", ACTOR, AT)
    test_case = repo.create("discipline-case", {
        "team_id": int(alpha["id"]), "offence": "crowd-trouble",
        "reported_on": "2027-05-20"}, actor=ACTOR, at=AT, status="reported")
    test_invoice = repo.create("invoice", {
        "season_id": test_archive_blocked_ids["season"], "team_id": int(alpha["id"]),
        "issued_on": "2027-05-01", "due_on": "2027-05-31",
        "description": "Final levy"}, actor=ACTOR, at=AT, status="issued")
    repo.set_derived("invoice", int(test_invoice["id"]),
                     {"balance_cents": 12500, "total_cents": 12500}, at=AT)
    with refused("season_phase_blocked",
                 message="open_discipline_cases:1; unsettled_fees_cents:12500"):
        archive_season(repo, test_archive_blocked_ids["season"], "2027-06-01")
    repo.domain_transition("discipline-case", int(test_case["id"]), "dismissed",
                           ACTOR, AT, reason="no case to answer")
    repo.set_derived("invoice", int(test_invoice["id"]),
                     {"balance_cents": 0, "paid_cents": 12500}, at=AT)
    test_archived = archive_season(repo, test_archive_blocked_ids["season"], "2027-06-02")
    assert test_archived["phase"] == "archive"
    assert repo.get("season", test_archive_blocked_ids["season"])["status"] == "archived"


def test_full_walk_playoffs_awards_complete_archive(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    test_full_walk_ids = setup_ids(setup)
    test_bracket = make_bracket(repo, setup, name="Cup", seeds=2)
    with refused("season_phase_blocked", message="unsettled_fixtures:1"):
        advance_season(repo, test_full_walk_ids["season"], "2027-05-01", target="playoffs")
    record_result(repo, fixture, 2, 0)
    test_playoffs = advance_season(repo, test_full_walk_ids["season"], "2027-05-01")
    assert test_playoffs["phase"] == "playoffs"
    with refused("season_phase_blocked", message="open_brackets:1"):
        advance_season(repo, test_full_walk_ids["season"], "2027-05-10", target="awards")
    repo.domain_transition("playoff-bracket", int(test_bracket["id"]), "complete", ACTOR, AT)
    test_award = repo.create("award", {"season_id": test_full_walk_ids["season"],
                                  "name": "Player of the season"},
                        actor=ACTOR, at=AT, status="nominated")
    test_awards = advance_season(repo, test_full_walk_ids["season"], "2027-05-20")
    assert test_awards["phase"] == "awards"
    with refused("season_phase_blocked", message="undecided_awards:1"):
        advance_season(repo, test_full_walk_ids["season"], "2027-05-25", target="complete")
    repo.domain_transition("award", int(test_award["id"]), "awarded", ACTOR, AT)
    test_complete = advance_season(repo, test_full_walk_ids["season"], "2027-05-25")
    assert test_complete["phase"] == "complete"
    test_archived = archive_season(repo, test_full_walk_ids["season"], "2027-06-01")
    assert test_archived["phase"] == "archive"


def test_result_recording_requires_play_phase(
        repo: Repository, setup: dict, fixture: dict) -> None:
    test_result_recording_ids = setup_ids(setup)
    with repo.store.transaction():
        repo.store.execute("UPDATE seasons SET status = 'fixtures' WHERE id = ?",
                           (test_result_recording_ids["season"],))
    with refused("season_phase_gate",
                 message="season is in fixtures; this needs play or playoffs"):
        record_result(repo, fixture, 1, 0)
    with refused("season_phase_gate"):
        forfeit_fixture(repo, fixture,
                        {"id": fixture["home_team_id"]},
                        reason="no-show")
    with repo.store.transaction():
        repo.store.execute("UPDATE seasons SET status = 'active' WHERE id = ?",
                           (test_result_recording_ids["season"],))
    test_result = record_result(repo, fixture, 1, 0)
    assert test_result["status"] == "recorded"


def test_phase_view_reports_every_fact(repo: Repository, setup: dict, fixture: dict) -> None:
    test_phase_view_ids = setup_ids(setup)
    test_view = season_phase(repo, test_phase_view_ids["season"], "2026-09-06")
    assert test_view["season"] == setup["season"]["name"]
    assert test_view["status"] == "active"
    assert test_view["next_phase"] == "playoffs"
    test_facts = test_view["facts"]
    assert test_facts["divisions"] == 1
    assert test_facts["fixtures_total"] == 1
    assert test_facts["unsettled_fixtures"] == 1
    assert test_facts["fixtures_without_venue"] == 0
    assert test_facts["open_cases"] == 0
    assert test_facts["open_balance_cents"] == 0
    test_targets = test_view["targets"]
    assert test_targets["playoffs"] == ["unsettled_fixtures:1",
                                   "no_bracket_declared", "no_fixtures_played"]
    assert test_targets["awards"] == ["unsettled_fixtures:1"]
