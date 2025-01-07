"""Sponsor recognition and fee-type ageing: exact cents, refusals."""

from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.sponsor_recognition import (
    OpenBalance,
    arrears_ageing_by_fee_type,
    sponsor_recognition,
)
from tests.factories import refused

WINDOW = {"starts_on": "2026-09-01", "ends_on": "2026-11-29"}  # 90 days


def test_recognition_exact_legs() -> None:
    # 45 of 90 days elapsed: half the 900_00 package recognised.
    recognition_row = sponsor_recognition(90_000, 45_000, 45_000, as_of="2026-10-15", **WINDOW)
    assert (recognition_row.recognition_recognised_cents,
            recognition_row.recognition_deferred_cents, recognition_row.recognition_elapsed_days,
            recognition_row.recognition_total_days, recognition_row.recognition_invoiced_gap_cents,
            recognition_row.recognition_paid_gap_cents, recognition_row.recognition_verdict) == (
        45_000, 45_000, 45, 90, 0, 0, "on_track")
    before = sponsor_recognition(90_000, 0, 0, as_of="2026-08-01", **WINDOW)
    assert (before.recognition_elapsed_days, before.recognition_recognised_cents) == (0, 0)
    after = sponsor_recognition(90_000, 90_000, 90_000, as_of="2027-01-01", **WINDOW)
    assert (after.recognition_elapsed_days, after.recognition_recognised_cents,
            after.recognition_deferred_cents) == (90, 90_000, 0)


def test_recognition_verdicts() -> None:
    assert sponsor_recognition(90_000, 95_000, 95_000, as_of="2026-10-15", **WINDOW
                               ).recognition_verdict == "over_invoiced"
    assert sponsor_recognition(90_000, 60_000, 60_000, as_of="2026-10-15", **WINDOW
                               ).recognition_verdict == "billing_ahead"
    assert sponsor_recognition(90_000, 30_000, 30_000, as_of="2026-10-15", **WINDOW
                               ).recognition_verdict == "billing_behind"
    assert sponsor_recognition(90_000, 45_000, 10_000, as_of="2026-10-15", **WINDOW
                               ).recognition_verdict == "cash_behind"


def test_ageing_by_fee_type_exact() -> None:
    balances = (OpenBalance("sponsor", date(2026, 12, 1), 10_000),
        OpenBalance("sponsor", date(2026, 9, 15), 20_000),
        OpenBalance("team_fee", date(2026, 10, 20), 5_000),
        OpenBalance("team_fee", date(2026, 11, 20), 15_000),)
    lines = arrears_ageing_by_fee_type(balances, as_of="2026-11-14")
    assert [(row.ageing_fee_type, row.ageing_invoices,
             row.ageing_current_cents, row.ageing_1_30_cents,
             row.ageing_31_60_cents, row.ageing_61_90_cents,
             row.ageing_over_90_cents, row.ageing_total_cents,
             row.ageing_overdue_basis_points, row.ageing_verdict)
            for row in lines] == [("sponsor", 2, 10_000, 0, 20_000, 0, 0, 30_000, 6_666, "watch"),
        ("team_fee", 2, 15_000, 5_000, 0, 0, 0, 20_000, 2_500, "clear")]
    critical = arrears_ageing_by_fee_type(
        (OpenBalance("fine", date(2026, 7, 1), 700),), as_of="2026-11-14")
    assert (critical[0].ageing_over_90_cents, critical[0].ageing_verdict) == (700, "critical")


def test_recognition_and_ageing_refusals() -> None:
    with refused("recognition_package", InputError):
        sponsor_recognition(0, 0, 0, as_of="2026-10-15", **WINDOW)
    with refused("recognition_invoiced", InputError):
        sponsor_recognition(90_000, -1, 0, as_of="2026-10-15", **WINDOW)
    with refused("recognition_window", InputError):
        sponsor_recognition(90_000, 0, 0, starts_on="2026-11-29",
                            ends_on="2026-09-01", as_of="2026-10-15")
    with refused("ageing_balances_empty", InputError):
        arrears_ageing_by_fee_type((), as_of="2026-11-14")
    with refused("ageing_fee_type_blank", InputError):
        arrears_ageing_by_fee_type((OpenBalance(" ", date(2026, 11, 1), 100),), as_of="2026-11-14")
    with refused("ageing_balance_nonpositive", InputError):
        arrears_ageing_by_fee_type(
            (OpenBalance("fine", date(2026, 11, 1), 0),), as_of="2026-11-14")


def test_reconciliation_exceptions_exact() -> None:
    from seasonline.sponsor_recognition import reconciliation_exceptions

    lines = reconciliation_exceptions((
        ("Acme", 90_000, 95_000, 95_000, "2026-09-01", "2026-11-29"),
        ("Beta", 90_000, 45_000, 50_000, "2026-09-01", "2026-11-29"),
        ("Gamma", 90_000, 45_000, 0, "2026-09-01", "2026-11-29"),
        ("Delta", 0, 5_000, 5_000, "", ""),
        ("Epsilon", 90_000, 45_000, 45_000, "2026-09-01", "2026-11-29"),), as_of="2026-10-15")
    assert [(row.exception_sponsor, row.exception_kind,
             row.exception_amount_cents) for row in lines] == [("Acme", "over_invoiced", 5_000),
        ("Beta", "overpaid", 5_000), ("Gamma", "recognised_unpaid", 45_000),
        ("Delta", "no_package_billing", 5_000)]
    expired = reconciliation_exceptions((
        ("Zeta", 90_000, 45_000, 45_000, "2026-09-01", "2026-11-29"),), as_of="2026-12-15")
    assert [(row.exception_kind, row.exception_amount_cents)
            for row in expired] == [("uninvoiced_expired", 45_000), ("recognised_unpaid", 45_000)]
    with refused("exceptions_sponsors_empty", InputError):
        from seasonline.sponsor_recognition import reconciliation_exceptions
        reconciliation_exceptions((), as_of="2026-10-15")


def test_recognition_exceptions_ageing_boards(repo, setup) -> None:
    from seasonline.repository import Repository
    from seasonline.sponsorship_adapters import (
        fees_ageing_by_type,
        sponsor_exceptions_board,
        sponsor_recognition_board,
    )
    from tests.factories import (
        ACTOR,
        AT,
        add_invoice_line,
        create_invoice,
        issue_invoice,
    )

    assert isinstance(repo, Repository)
    sponsor = repo.create("sponsor", {
        "name": "Acme", "package_name": "official", "amount_cents": 90_000,
        "starts_on": "2026-09-01", "ends_on": "2026-11-29"}, actor=ACTOR, at=AT, status="active")
    repo.create("sponsor", {"name": "Undated", "amount_cents": 10_000},
                actor=ACTOR, at=AT, status="active")
    invoice = create_invoice(repo, setup, description="Acme instalment",
                             sponsor_id=int(sponsor["id"]), due_on="2026-09-15")
    add_invoice_line(repo, invoice, description="Rights", quantity=1, unit_cents=45_000)
    issue_invoice(repo, invoice, as_of="2026-09-01")
    recognition_board = sponsor_recognition_board(repo, as_of="2026-10-15")
    assert recognition_board["unrecognised"] == ["Undated"]
    assert (recognition_board["recognised_cents"],
            recognition_board["deferred_cents"]) == (45_000, 45_000)
    assert recognition_board["sponsors"][0]["verdict"] == "cash_behind"
    schedule = recognition_board["sponsors"][0]["schedule"]
    assert [(row["month_start"], row["recognised_cents"],
             row["cumulative_cents"]) for row in schedule] == [
        ("2026-09-01", 30_000, 30_000), ("2026-10-01", 31_000, 61_000),
        ("2026-11-01", 29_000, 90_000)]
    exceptions = sponsor_exceptions_board(repo, as_of="2026-10-15")
    assert [(row["sponsor"], row["kind"], row["amount_cents"])
            for row in exceptions["exceptions"]] == [("Acme", "recognised_unpaid", 45_000)]
    assert [(row["kind"], row["share_basis_points"])
            for row in exceptions["kinds"]] == [("recognised_unpaid", 10_000)]
    ageing = fees_ageing_by_type(repo, as_of="2026-11-14")
    assert ageing["concentration"]["worst_fee_type"] == "sponsor"
    assert ageing["concentration"]["verdict"] == "concentrated"
    assert [(row["party"], row["overdue_cents"], row["oldest_days"],
             row["verdict"]) for row in ageing["parties"]] == [("Acme", 45_000, 60, "watch")]
    assert ageing["total_cents"] == 45_000
    assert [(row["fee_type"], row["days_31_60_cents"], row["verdict"])
            for row in ageing["fee_types"]] == [("sponsor", 45_000, "watch")]


def test_recognition_schedule_exact_months() -> None:
    from seasonline.sponsor_recognition import (
        deferred_at_month_end,
        recognition_schedule,
    )

    # 90_000 over 90 days: Sep 30d, Oct 31d, Nov 29d.
    recognition_lines = recognition_schedule(90_000, **WINDOW)
    assert [(recognition_row.month_start.isoformat(), recognition_row.month_days_covered,
             recognition_row.month_recognised_cents, recognition_row.month_cumulative_cents,
             recognition_row.month_cumulative_basis_points)
             for recognition_row in recognition_lines] == [
        ("2026-09-01", 30, 30_000, 30_000, 3_333), ("2026-10-01", 31, 31_000, 61_000, 6_777),
        ("2026-11-01", 29, 29_000, 90_000, 10_000)]
    # Odd cents: floors per month, last month takes the remainder.
    odd = recognition_schedule(100_001, starts_on="2026-09-15", ends_on="2026-11-14")
    assert sum(recognition_row.month_recognised_cents for recognition_row in odd) == 100_001
    assert [recognition_row.month_days_covered for recognition_row in odd] == [16, 31, 14]
    assert deferred_at_month_end(90_000, as_of="2026-08-15", **WINDOW) == 90_000
    assert deferred_at_month_end(90_000, as_of="2026-10-20", **WINDOW) == 29_000
    assert deferred_at_month_end(90_000, as_of="2027-02-01", **WINDOW) == 0
    with refused("schedule_package", InputError):
        recognition_schedule(0, **WINDOW)
    with refused("schedule_window", InputError):
        recognition_schedule(90_000, starts_on="2026-11-29", ends_on="2026-09-01")


def test_recognition_schedule_year_boundary_and_single_day() -> None:
    from seasonline.sponsor_recognition import recognition_schedule

    crossing = recognition_schedule(62_000, starts_on="2026-12-15", ends_on="2027-01-15")
    assert [(row.month_start.isoformat(), row.month_days_covered,
             row.month_recognised_cents) for row in crossing] == [
        ("2026-12-01", 17, 32_937), ("2027-01-01", 15, 29_063)]
    single = recognition_schedule(5_000, starts_on="2026-09-10", ends_on="2026-09-10")
    assert [(row.month_days_covered, row.month_recognised_cents,
             row.month_cumulative_basis_points) for row in single] == [(1, 5_000, 10_000)]
    leap = recognition_schedule(29_000, starts_on="2028-02-01", ends_on="2028-02-29")
    assert [(row.month_days_covered, row.month_recognised_cents)
            for row in leap] == [(29, 29_000)]


def test_ageing_bucket_boundaries_exact() -> None:
    balances = tuple(OpenBalance("team_fee", date(2026, 11, 14)
                    - timedelta(days=overdue), 100 * (index + 1))
        for index, overdue in enumerate((0, 1, 30, 31, 60, 61, 90, 91)))
    ageing_line = arrears_ageing_by_fee_type(balances, as_of="2026-11-14")[0]
    assert (ageing_line.ageing_current_cents, ageing_line.ageing_1_30_cents,
            ageing_line.ageing_31_60_cents, ageing_line.ageing_61_90_cents,
            ageing_line.ageing_over_90_cents, ageing_line.ageing_total_cents,
            ageing_line.ageing_verdict) == (100, 500, 900, 1_300, 800, 3_600, "critical")


def test_exception_kinds_and_ageing_concentration() -> None:
    from seasonline.sponsor_recognition import (
        ageing_concentration,
        exception_kind_lines,
        reconciliation_exceptions,
    )

    exceptions = reconciliation_exceptions((
        ("Acme", 90_000, 95_000, 95_000, "2026-09-01", "2026-11-29"),
        ("Beta", 90_000, 45_000, 50_000, "2026-09-01", "2026-11-29"),
        ("Gamma", 90_000, 45_000, 0, "2026-09-01", "2026-11-29"),), as_of="2026-10-15")
    kinds = exception_kind_lines(exceptions)
    assert [(exception_row.kind_name, exception_row.kind_count, exception_row.kind_amount_cents,
             exception_row.kind_share_basis_points, exception_row.kind_sponsors)
            for exception_row in kinds] == [("recognised_unpaid", 1, 45_000, 8_181, ("Gamma",)),
        ("over_invoiced", 1, 5_000, 909, ("Acme",)), ("overpaid", 1, 5_000, 909, ("Beta",))]
    ageing = arrears_ageing_by_fee_type((OpenBalance("sponsor", date(2026, 9, 15), 30_000),
        OpenBalance("team_fee", date(2026, 12, 1), 10_000),), as_of="2026-11-14")
    concentration = ageing_concentration(ageing)
    assert (concentration.concentration_fee_types, concentration.concentration_total_cents,
            concentration.concentration_worst_fee_type,
            concentration.concentration_worst_basis_points,
            concentration.concentration_overdue_cents, concentration.concentration_verdict) == (
        2, 40_000, "sponsor", 7_500, 30_000, "concentrated")
    with refused("exception_kinds_empty", InputError):
        exception_kind_lines(())
    with refused("concentration_lines_empty", InputError):
        ageing_concentration(())


def test_ageing_by_party_exact() -> None:
    from seasonline.sponsor_recognition import (
        PartyBalance,
        arrears_ageing_by_party,
    )

    lines = arrears_ageing_by_party((PartyBalance("Acme", "sponsor", date(2026, 8, 1), 40_000),
        PartyBalance("Acme", "sponsor", date(2026, 12, 1), 10_000),
        PartyBalance("Alpha", "team_fee", date(2026, 11, 1), 5_000),
        PartyBalance("Beta", "team_fee", date(2026, 12, 15), 7_500),), as_of="2026-11-14")
    assert [(ageing_row.partyageing_name, ageing_row.partyageing_invoices,
             ageing_row.partyageing_fee_types, ageing_row.partyageing_current_cents,
             ageing_row.partyageing_overdue_cents, ageing_row.partyageing_oldest_days,
             ageing_row.partyageing_total_cents, ageing_row.partyageing_verdict)
            for ageing_row in lines] == [
        ("Acme", 2, ("sponsor",), 10_000, 40_000, 105, 50_000, "critical"),
        ("Alpha", 1, ("team_fee",), 0, 5_000, 13, 5_000, "watch"),
        ("Beta", 1, ("team_fee",), 7_500, 0, 0, 7_500, "clear")]
    with refused("party_balances_empty", InputError):
        arrears_ageing_by_party((), as_of="2026-11-14")
    with refused("party_balance_blank", InputError):
        arrears_ageing_by_party((PartyBalance(" ", "sponsor", date(2026, 11, 1), 100),),
            as_of="2026-11-14")
    with refused("party_balance_nonpositive", InputError):
        arrears_ageing_by_party((PartyBalance("Acme", "sponsor", date(2026, 11, 1), 0),),
            as_of="2026-11-14")


def test_instalment_alignment_exact() -> None:
    from seasonline.sponsor_recognition import instalment_alignment

    lines = instalment_alignment(90_000, (45_000, 45_000), ("2026-09-01", "2026-11-29"), **WINDOW)
    assert [(instalment_row.alignment_number, instalment_row.alignment_due_on.isoformat(),
             instalment_row.alignment_billed_cumulative_cents,
             instalment_row.alignment_recognised_cents, instalment_row.alignment_gap_cents,
             instalment_row.alignment_verdict) for instalment_row in lines] == [
        (1, "2026-09-01", 45_000, 1_000, 44_000, "ahead"),
        (2, "2026-11-29", 90_000, 90_000, 0, "aligned")]
    behind = instalment_alignment(90_000, (10_000, 80_000), ("2026-10-15", "2026-11-29"), **WINDOW)
    assert behind[0].alignment_verdict == "behind"
    with refused("alignment_schedule_total", InputError):
        instalment_alignment(90_000, (45_000,), ("2026-09-01",), **WINDOW)
    with refused("alignment_due_order", InputError):
        instalment_alignment(90_000, (45_000, 45_000), ("2026-11-29", "2026-09-01"), **WINDOW)
    with refused("alignment_schedule_shape", InputError):
        instalment_alignment(90_000, (90_000,), (), **WINDOW)


def test_sponsor_cash_forecast_exact() -> None:
    from seasonline.sponsor_forecast import sponsor_cash_forecast

    sponsor_lines = sponsor_cash_forecast((("Acme", 90_000, 45_000, "2026-09-01", "2026-11-29", 2),
        ("Beta", 60_000, 60_000, "2026-09-01", "2026-11-29", 2),
        ("Gamma", 30_000, 0, "2026-12-01", "2027-02-28", 3),
    ), as_of="2026-10-15", horizon_months=4)
    assert [(sponsor_row.forecast_month_start.isoformat(), sponsor_row.forecast_due_cents,
             sponsor_row.forecast_overdue_cents, sponsor_row.forecast_cumulative_cents,
             sponsor_row.forecast_sponsors) for sponsor_row in sponsor_lines] == [
        ("2026-10-01", 45_000, 45_000, 45_000, ("Acme",)), ("2026-11-01", 0, 0, 45_000, ()),
        ("2026-12-01", 10_000, 0, 55_000, ("Gamma",)),
        ("2027-01-01", 10_000, 0, 65_000, ("Gamma",))]
    overdue = sponsor_cash_forecast((("Acme", 90_000, 0, "2026-09-01", "2026-11-29", 2),),
        as_of="2026-10-15", horizon_months=2)
    assert (overdue[0].forecast_due_cents, overdue[0].forecast_overdue_cents) == (90_000, 90_000)
    with refused("forecast_overpaid", InputError):
        sponsor_cash_forecast((("Acme", 100, 200, "2026-09-01", "2026-11-29", 1),),
            as_of="2026-10-15")
    with refused("forecast_horizon", InputError):
        sponsor_cash_forecast((("Acme", 100, 0, "2026-09-01", "2026-11-29", 1),),
            as_of="2026-10-15", horizon_months=25)


def test_deferred_summary_exact() -> None:
    from seasonline.sponsor_forecast import deferred_summary

    summary = deferred_summary((("Acme", 90_000, "2026-09-01", "2026-11-29"),
        ("Beta", 30_000, "2026-12-01", "2027-02-28"),), as_of="2026-10-15")
    assert (summary.deferred_sponsors, summary.deferred_package_cents,
            summary.deferred_recognised_cents, summary.deferred_deferred_cents,
            summary.deferred_recognised_basis_points, summary.deferred_next_month_cents,
            summary.deferred_verdict) == (2, 120_000, 45_000, 75_000, 3_750, 29_000, "midway")
    with refused("deferred_sponsors_empty", InputError):
        deferred_summary((), as_of="2026-10-15")


def test_recognition_board_deferred_and_forecast(repo, setup) -> None:
    from seasonline.sponsorship_adapters import sponsor_recognition_board
    from tests.factories import (
        ACTOR,
        AT,
        add_invoice_line,
        create_invoice,
        issue_invoice,
    )

    forecast_sponsor = repo.create("sponsor", {"name": "Acme", "package_name": "official",
        "amount_cents": 90_000, "starts_on": "2026-09-01",
        "ends_on": "2026-11-29"}, actor=ACTOR, at=AT, status="active")
    forecast_invoice = create_invoice(repo, setup, description="Acme instalment",
        sponsor_id=int(forecast_sponsor["id"]), due_on="2026-09-15")
    add_invoice_line(repo, forecast_invoice, description="Rights", quantity=1, unit_cents=45_000)
    issue_invoice(repo, forecast_invoice, as_of="2026-09-01")
    forecast_board = sponsor_recognition_board(repo, as_of="2026-10-15")
    forecast_summary = forecast_board["deferred_summary"]
    assert (forecast_summary["sponsors"], forecast_summary["package_cents"],
            forecast_summary["recognised_cents"], forecast_summary["deferred_cents"],
            forecast_summary["recognised_basis_points"], forecast_summary["next_month_cents"],
            forecast_summary["verdict"]) == (1, 90_000, 45_000, 45_000, 5_000, 29_000, "midway")
    assert [(forecast_row["month_start"], forecast_row["due_cents"], forecast_row["overdue_cents"],
             forecast_row["cumulative_cents"], forecast_row["sponsors"]) for forecast_row in
            forecast_board["cash_forecast"]] == [("2026-10-01", 45_000, 45_000, 45_000, ["Acme"]),
        ("2026-11-01", 22_500, 0, 67_500, ["Acme"]), ("2026-12-01", 22_500, 0, 90_000, ["Acme"]),
        ("2027-01-01", 0, 0, 90_000, []), ("2027-02-01", 0, 0, 90_000, []),
        ("2027-03-01", 0, 0, 90_000, [])]
    forecast_line = forecast_board["sponsors"][0]
    assert (forecast_line["sponsor"], forecast_line["package_cents"],
            forecast_line["invoiced_cents"], forecast_line["paid_cents"],
            forecast_line["recognised_cents"], forecast_line["deferred_cents"],
            forecast_line["invoiced_gap_cents"], forecast_line["paid_gap_cents"],
            forecast_line["verdict"]) == ("Acme", 90_000, 45_000, 0, 45_000, 45_000, 0, -45_000,
        "cash_behind")


def test_renewal_risk_lines_exact() -> None:
    from seasonline.sponsor_forecast import renewal_risk_lines

    renewal_lines = renewal_risk_lines((("Acme", 90_000, 30_000, "2026-11-29"),
        ("Beta", 60_000, 60_000, "2026-11-20"), ("Gamma", 50_000, 45_000, "2026-12-31"),
        ("Delta", 40_000, 0, "2026-09-30"), ("Epsilon", 40_000, 0, "2027-06-30"),
    ), as_of="2026-11-14")
    assert [(renewal_row.renewal_sponsor, renewal_row.renewal_package_cents,
             renewal_row.renewal_paid_cents, renewal_row.renewal_days_left,
             renewal_row.renewal_unpaid_basis_points,
             renewal_row.renewal_verdict) for renewal_row in
            renewal_lines] == [("Acme", 90_000, 30_000, 15, 6_666, "at_risk"),
        ("Gamma", 50_000, 45_000, 47, 1_000, "watch"), ("Beta", 60_000, 60_000, 6, 0, "settled")]
    with refused("renewal_horizon", InputError):
        renewal_risk_lines((("Acme", 1, 0, "2026-11-29"),), as_of="2026-11-14", horizon_days=0)
    with refused("renewal_paid", InputError):
        renewal_risk_lines((("Acme", 100, 101, "2026-11-29"),), as_of="2026-11-14")


def test_recognition_board_renewal_risk_exact(repo, setup) -> None:
    from seasonline.sponsorship_adapters import sponsor_recognition_board
    from tests.factories import ACTOR, AT

    repo.create("sponsor", {"name": "Acme", "package_name": "official",
        "amount_cents": 90_000, "starts_on": "2026-09-01",
        "ends_on": "2026-11-29"}, actor=ACTOR, at=AT, status="active")
    repo.create("sponsor", {"name": "Beta", "package_name": "partner",
        "amount_cents": 60_000, "starts_on": "2026-09-01",
        "ends_on": "2027-05-31"}, actor=ACTOR, at=AT, status="active")
    renewal_board = sponsor_recognition_board(repo, as_of="2026-11-14")
    assert [(renewal_row["sponsor"], renewal_row["package_cents"],
             renewal_row["paid_cents"], renewal_row["days_left"],
             renewal_row["unpaid_basis_points"], renewal_row["verdict"])
            for renewal_row in renewal_board["renewal_risk"]] == [
        ("Acme", 90_000, 0, 15, 10_000, "at_risk")]


def test_package_coverage_lines_exact() -> None:
    from seasonline.sponsor_forecast import package_coverage_lines

    coverage_lines = package_coverage_lines((("Acme", 90_000, 95_000, 95_000),
        ("Beta", 90_000, 30_000, 30_000), ("Gamma", 90_000, 80_000, 20_000),
        ("Delta", 90_000, 60_000, 50_000), ("Epsilon", 90_000, 90_000, 90_000),
    ))
    assert [(coverage_row.coverage_sponsor, coverage_row.coverage_package_cents,
             coverage_row.coverage_invoiced_basis_points, coverage_row.coverage_paid_basis_points,
             coverage_row.coverage_unbilled_cents, coverage_row.coverage_unpaid_cents,
             coverage_row.coverage_verdict) for coverage_row in
            coverage_lines] == [("Acme", 90_000, 10_555, 10_555, -5_000, -5_000, "over_billed"),
        ("Beta", 90_000, 3_333, 3_333, 60_000, 60_000, "billing_lagging"),
        ("Gamma", 90_000, 8_888, 2_222, 10_000, 70_000, "cash_lagging"),
        ("Delta", 90_000, 6_666, 5_555, 30_000, 40_000, "progressing"),
        ("Epsilon", 90_000, 10_000, 10_000, 0, 0, "fully_covered")]
    with refused("coverage_sponsors_empty", InputError):
        package_coverage_lines(())
    with refused("coverage_amount_negative", InputError):
        package_coverage_lines((("Acme", 100, -1, 0),))


def test_recognition_board_coverage_exact(repo, setup) -> None:
    from seasonline.sponsorship_adapters import sponsor_recognition_board
    from tests.factories import (
        ACTOR,
        AT,
        add_invoice_line,
        create_invoice,
        issue_invoice,
    )

    coverage_sponsor = repo.create("sponsor", {"name": "Acme", "package_name": "official",
        "amount_cents": 90_000, "starts_on": "2026-09-01",
        "ends_on": "2026-11-29"}, actor=ACTOR, at=AT, status="active")
    coverage_invoice = create_invoice(repo, setup, description="Acme instalment",
        sponsor_id=int(coverage_sponsor["id"]), due_on="2026-09-15")
    add_invoice_line(repo, coverage_invoice, description="Rights", quantity=1, unit_cents=45_000)
    issue_invoice(repo, coverage_invoice, as_of="2026-09-01")
    coverage_board = sponsor_recognition_board(repo, as_of="2026-10-15")
    assert [(coverage_row["sponsor"], coverage_row["package_cents"],
             coverage_row["invoiced_basis_points"], coverage_row["paid_basis_points"],
             coverage_row["unbilled_cents"], coverage_row["unpaid_cents"], coverage_row["verdict"])
            for coverage_row in coverage_board["coverage"]] == [
        ("Acme", 90_000, 5_000, 0, 45_000, 90_000, "cash_lagging")]
