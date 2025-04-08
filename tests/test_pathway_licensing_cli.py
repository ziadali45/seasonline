"""Pathway and licensing verbs on the seeded demo season."""

import pytest

from tests.factories import cli_json as _payload
from tests.factories import cli_run

PATH_SEASON_ARGS = (*("--season-id", "1"), "--as-of", "2026-09-30")


def test_official_pathway_verbs_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:  # pathway
    prog_board = _payload(capsys, demo_db, "season", "official-progression",
                          *PATH_SEASON_ARGS)
    assert prog_board["officials"] == 1 and prog_board["average_mark_basis"] == "not_stored"
    assert prog_board["lines"][0]["average_mark_milli"] is None
    fat_board = _payload(capsys, demo_db, "season", "official-fatigue", *PATH_SEASON_ARGS)
    assert fat_board["lines"][0]["duties"] == 0
    mentor_board = _payload(capsys, demo_db, "season", "official-mentors", *PATH_SEASON_ARGS)
    assert mentor_board["mentees"] == 0 and mentor_board["paired"] == 0
    obs_board = _payload(capsys, demo_db, "season", "official-observation", *PATH_SEASON_ARGS)
    assert obs_board["lines"][0]["verdict"] == "unobserved"
    rel_board = _payload(capsys, demo_db, "season", "official-reliability", *PATH_SEASON_ARGS)
    assert rel_board["lines"][0]["verdict"] == "no_offers"
    path_board = _payload(capsys, demo_db, "season", "official-pathway", *PATH_SEASON_ARGS)
    assert path_board["blocked"] == 1
    assert "licence:missing" in path_board["lines"][0]["blockers"]
    assert cli_run(demo_db, "season", "official-fatigue", *PATH_SEASON_ARGS,
                   "--window-days", "0") == 2
    assert "dev_fatigue_window" in capsys.readouterr().err


def test_club_licensing_verbs_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:  # licensing
    licence_board = _payload(capsys, demo_db, "season", "club-licence", *PATH_SEASON_ARGS)
    assert licence_board["clubs"] == 4 and licence_board["licensed"] == 0
    assert all(row["documents_valid"] == 0 for row in licence_board["lines"])
    renewal_board = _payload(capsys, demo_db, "season", "club-renewal", *PATH_SEASON_ARGS)
    assert renewal_board["overdue"] == 4
    horizon_board = _payload(capsys, demo_db, "season", "compliance-horizon", *PATH_SEASON_ARGS)
    assert horizon_board["deadlines"] == 0
    risk_board = _payload(capsys, demo_db, "season", "club-risk", *PATH_SEASON_ARGS)
    assert risk_board["clubs"] == 4
    evidence_board = _payload(capsys, demo_db, "season", "club-evidence", *PATH_SEASON_ARGS)
    assert evidence_board["complete"] == 0
    audit_board = _payload(capsys, demo_db, "season", "club-audit", *PATH_SEASON_ARGS)
    assert audit_board["fail"] == 4 and audit_board["pass"] == 0
    assert cli_run(demo_db, "season", "club-risk", *PATH_SEASON_ARGS,
                   "--high-score", "10", "--medium-score", "20") == 2
    assert "lic_risk_scores" in capsys.readouterr().err
