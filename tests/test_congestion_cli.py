"""New congestion, tariff and sponsor verbs on the seeded demo.

The demo seed fields fixtures and invoices but no confirmed
appointments, decided cases or sponsors, so those boards must
refuse with exit 1 and their stable codes rather than report
empty boards as clear.
"""

import pytest

from tests.factories import cli_json as _payload
from tests.factories import cli_run


def test_congestion_verbs_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    weekly = _payload(capsys, demo_db, "season", "weekly-load",
                      "--season-id", "1", "--as-of", "2026-09-01")
    assert weekly["club_weeks"] == len(weekly["weeks"])
    assert weekly["clubs"] and weekly["streaks"]
    risk = _payload(capsys, demo_db, "season", "congestion-risk",
                    "--season-id", "1", "--as-of", "2026-09-01")
    assert risk["clubs_at_risk"] == sum(
        1 for row in risk["clubs"] if row["verdict"] == "postpone")
    assert cli_run(demo_db, "season", "official-double-duty",
                   "--season-id", "1", "--as-of", "2026-09-01") == 1
    assert "double_duty_no_appointments" in capsys.readouterr().err


def test_tariff_and_sponsor_verbs_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_run(demo_db, "season", "tariff-consistency",
                   "--season-id", "1") == 1
    assert "tariff_consistency_no_cases" in capsys.readouterr().err
    assert cli_run(demo_db, "season", "appeal-deviations",
                   "--season-id", "1") == 1
    assert "appeal_deviations_no_cases" in capsys.readouterr().err
    assert cli_run(demo_db, "sponsor", "recognition",
                   "--as-of", "2026-10-01") == 1
    assert "recognition_board_empty" in capsys.readouterr().err
    assert cli_run(demo_db, "sponsor", "exceptions",
                   "--as-of", "2026-10-01") == 1
    assert "exceptions_board_empty" in capsys.readouterr().err
    ageing = _payload(capsys, demo_db, "fees", "ageing-by-type",
                      "--as-of", "2026-10-01")
    assert ageing["total_cents"] == sum(
        row["total_cents"] for row in ageing["fee_types"])
    assert ageing["fee_types"]
