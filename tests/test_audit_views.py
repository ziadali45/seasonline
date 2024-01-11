"""Audit views: trail analytics bound to the stored log."""

from seasonline import audit_views
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import ACTOR, refused


def test_trail_reports_demo_activity(repo: Repository, demo: dict) -> None:
    report = audit_views.audit_trail(repo)
    assert report["total_rows"] > 40 and report["row_count"] == report["total_rows"]
    assert report["chain"]["ok"] is True
    assert report["chain"]["verified_ok"] is True
    assert dict(report["summary"]["by_actor"])[ACTOR] == report["total_rows"]
    assert report["parameters"]["burst_threshold"] == 50


def test_trail_actor_filter_keeps_chain_whole(repo: Repository,
                                              demo: dict) -> None:
    mine = audit_views.audit_trail(repo, actor_name=ACTOR)
    nobody = audit_views.audit_trail(repo, actor_name="ghost")
    assert mine["row_count"] == mine["total_rows"]
    assert nobody["row_count"] == 0
    assert nobody["chain"]["ok"] is True  # chain judged over everyone
    assert nobody["total_rows"] == mine["total_rows"]


def test_trail_refuses_bad_parameters(repo: Repository, demo: dict) -> None:
    with refused("audit_threshold", InputError):
        audit_views.audit_trail(repo, burst_threshold=0)
    with refused("audit_window", InputError):
        audit_views.audit_trail(repo, burst_window_minutes=0)
    with refused("audit_window", InputError):
        audit_views.audit_trail(repo, reversal_window_minutes=-1)


def test_segment_verifies_anchor_and_links(repo: Repository, demo: dict) -> None:
    segment_total = repo.store.scalar_int("SELECT COUNT(*) FROM audit_log")
    whole = audit_views.audit_segment(repo, from_id=1, to_id=segment_total)
    assert whole["ok"] is True and whole["rows"] == segment_total
    middle = audit_views.audit_segment(repo, from_id=5, to_id=12)
    assert middle["ok"] is True and middle["rows"] == 8
    assert middle["actors"] == {ACTOR: 8}
    beyond = audit_views.audit_segment(repo, from_id=segment_total, to_id=segment_total + 2)
    assert beyond["ok"] is False
    assert beyond["missing_ids"] == [segment_total + 1, segment_total + 2]


def test_segment_refuses_bad_range_and_tamper(repo: Repository,
                                              demo: dict) -> None:
    with refused("audit_segment_range", InputError):
        audit_views.audit_segment(repo, from_id=0, to_id=3)
    with refused("audit_segment_range", InputError):
        audit_views.audit_segment(repo, from_id=9, to_id=3)
    repo.store.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 7")
    segment = audit_views.audit_segment(repo, from_id=5, to_id=12)
    assert segment["ok"] is False
    assert segment["broken"][0]["audit_id"] == 7
    assert segment["broken"][0]["digest_matches"] is False


def test_entity_history_replays_status(repo: Repository, demo: dict) -> None:
    history = audit_views.audit_entity(repo, entity="team", entity_id=1)
    assert history["exists"] is True
    assert history["current_status"] == "active"
    assert history["entry_count"] >= 1
    assert history["entries"][0]["action"] == "create"
    assert history["continuous"] is True
    assert history["actors"] == [ACTOR]
    ghost = audit_views.audit_entity(repo, entity="team", entity_id=999)
    assert ghost["exists"] is False and ghost["entries"] == []


def test_entity_history_refuses_unknown(repo: Repository, demo: dict) -> None:
    with refused("audit_entity_unknown", InputError):
        audit_views.audit_entity(repo, entity="spaceship", entity_id=1)
    with refused("audit_entity_id", InputError):
        audit_views.audit_entity(repo, entity="team", entity_id=0)


def test_actor_activity_demo_footprint(repo: Repository, demo: dict) -> None:
    activity = audit_views.actor_activity(repo, ACTOR)
    activity_total = repo.store.scalar_int("SELECT COUNT(*) FROM audit_log")
    assert activity["rows"] == activity_total and activity["whole_log_rows"] == activity_total
    assert activity["share_basis_points"] == 10000
    assert activity["first_audit_id"] == 1
    assert activity["last_audit_id"] == activity_total
    assert activity["by_action"]["create"] > 40
    assert activity["by_entity"]["team"] >= 4
    assert activity["entities_touched"] == len(activity["by_entity"])
    assert sum(activity["by_day"].values()) == activity_total


def test_actor_activity_empty_and_blank(repo: Repository, demo: dict) -> None:
    ghost = audit_views.actor_activity(repo, "ghost")
    assert ghost["rows"] == 0 and ghost["share_basis_points"] == 0
    assert ghost["by_action"] == {} and ghost["first_audit_id"] is None
    with refused("audit_actor_blank", InputError):
        audit_views.actor_activity(repo, "  ")


def test_chain_head_names_handover_row(repo: Repository, demo: dict) -> None:
    head = audit_views.chain_head(repo, tail=10)
    head_total = repo.store.scalar_int("SELECT COUNT(*) FROM audit_log")
    assert head["rows"] == head_total and head["chain_ok"] is True
    assert head["head"]["audit_id"] == head_total
    assert head["head"]["actor"] == ACTOR
    assert head["head_hash"] == head["verified_head"]
    assert head["tail_from_id"] == head_total - 9
    assert head["tail_ok"] is True and head["tail_rows"] == 10
    assert len(head["genesis_hash"]) == 64


def test_chain_head_empty_log_and_bad_tail(repo: Repository) -> None:
    head = audit_views.chain_head(repo)
    assert head["rows"] == 0 and head["head"] is None
    assert head["head_hash"] == head["genesis_hash"]
    assert head["tail_ok"] is True and head["tail_rows"] == 0
    with refused("audit_tail", InputError):
        audit_views.chain_head(repo, tail=0)
