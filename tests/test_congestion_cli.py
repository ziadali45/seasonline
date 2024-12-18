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


def test_weekly_and_risk_board_sections_present(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    section_weekly = _payload(
        capsys, demo_db, "season", "weekly-load",
        "--season-id", "1", "--as-of", "2026-09-01")
    assert {"season_id", "as_of", "club_weeks", "overloaded_weeks",
            "multi_competition_share_basis_points", "weeks", "clubs",
            "streaks", "venues", "spans"} <= set(section_weekly)
    assert section_weekly["spans"]
    for section_span in section_weekly["spans"]:
        assert section_span["days"] >= 1
        assert section_span["fixtures"] >= 1
        assert section_span["verdict"] in (
            "compressed", "balanced", "spread")
    section_risk = _payload(
        capsys, demo_db, "season", "congestion-risk",
        "--season-id", "1", "--as-of", "2026-09-01")
    assert {"clubs", "mix", "rest_gaps", "competition_pairs",
            "postponement_candidates", "summary"} <= set(section_risk)
    assert section_risk["summary"]["verdict"] in (
        "congested", "stretched", "clear")
    for section_candidate in section_risk["postponement_candidates"]:
        assert section_candidate["relief"] > 0
    section_ageing = _payload(
        capsys, demo_db, "fees", "ageing-by-type",
        "--as-of", "2026-10-01")
    assert {"fee_types", "parties", "concentration",
            "total_cents"} <= set(section_ageing)
    assert section_ageing["concentration"]["verdict"] in (
        "concentrated", "spread", "clear")


def test_weekly_board_weekdays_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    weekday_weekly = _payload(
        capsys, demo_db, "season", "weekly-load",
        "--season-id", "1", "--as-of", "2026-09-01")
    assert weekday_weekly["weekdays"]
    assert sum(weekday_row["fixtures"]
               for weekday_row in weekday_weekly["weekdays"]) == sum(
        week_row["total"] for week_row in weekday_weekly["weeks"])
    for weekday_row in weekday_weekly["weekdays"]:
        assert weekday_row["weekday"] in (
            "Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
            "Saturday", "Sunday")
        assert weekday_row["verdict"] in ("peak", "standard", "quiet")
        assert weekday_row["clubs"] >= 1
    weekday_risk = _payload(
        capsys, demo_db, "season", "congestion-risk",
        "--season-id", "1", "--as-of", "2026-09-01")
    assert weekday_risk["competition_pairs"]
    for pair_row in weekday_risk["competition_pairs"]:
        assert pair_row["gaps"] >= 1
        assert pair_row["verdict"] in ("squeezed", "tight", "clear")
