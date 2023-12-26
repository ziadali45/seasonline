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
