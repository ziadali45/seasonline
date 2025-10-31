"""Exact-cent tests for transfer fees, loans, compensation and registration."""

from datetime import date as D

import pytest

from seasonline.transfers_planning import (
    appearance_bonus_due,
    buy_back_price,
    deadline_day_queue,
    loan_terms,
    registration_impact,
    sell_on_amount,
    training_compensation,
    transfer_package,
)
from tests.factories import refusal_batch


def test_transfer_package_instalments_sum_exactly_with_bonus_cap():
    package = transfer_package(100001, 3, D(2026, 1, 31), interval_months=6,
                               appearance_bonus_cap_cents=5000)
    assert package.instalments == ((D(2026, 1, 31), 33334), (D(2026, 7, 31), 33334),
                                   (D(2027, 1, 31), 33333))
    assert (package.guaranteed_cents, package.bonus_cap_cents, package.maximum_cents) == \
        (100001, 5000, 105001)
    assert sum(amount for _, amount in package.instalments) == 100001

def test_transfer_package_month_end_anchor_and_single_payment():
    leap = transfer_package(300, 3, D(2024, 1, 31), interval_months=1)
    assert [due for due, _ in leap.instalments] == [D(2024, 1, 31), D(2024, 2, 29), D(2024, 3, 31)]
    single = transfer_package(12345, 1, D(2026, 8, 1))
    assert single.instalments == ((D(2026, 8, 1), 12345),)
    assert single.maximum_cents == 12345

@pytest.mark.parametrize(("per_block", "block", "appearances", "cap", "expected"), [
    (1000, 10, 0, 5000, 0), (1000, 10, 9, 5000, 0), (1000, 10, 10, 5000, 1000),
    (1000, 10, 29, 5000, 2000), (1000, 10, 100, 2500, 2500), (0, 5, 50, 100, 0),
    (750, 1, 3, 10000, 2250)])
def test_appearance_bonus_blocks_and_cap(per_block, block, appearances, cap, expected):
    assert appearance_bonus_due(per_block, block, appearances, cap) == expected

def test_sell_on_profit_basis_floors_to_the_cent():
    sell_result = sell_on_amount(400000, 650001, 2000)
    assert (sell_result.basis_cents, sell_result.due_cents, sell_result.net_resale_cents) == \
        (250001, 50000, 600001)

def test_sell_on_fee_basis_and_loss_cases():
    on_fee = sell_on_amount(400000, 650001, 2000, basis="fee")
    assert (on_fee.basis_cents, on_fee.due_cents, on_fee.net_resale_cents) == \
        (650001, 130000, 520001)
    loss_profit = sell_on_amount(500000, 300000, 2500)
    assert (loss_profit.basis_cents, loss_profit.due_cents,
            loss_profit.net_resale_cents) == (0, 0, 300000)
    loss_fee = sell_on_amount(500000, 300000, 2500, basis="fee")
    assert (loss_fee.due_cents, loss_fee.net_resale_cents) == (75000, 225000)
    assert sell_on_amount(500000, 500000, 10000).due_cents == 0
    assert sell_on_amount(0, 123456, 10000).due_cents == 123456

@pytest.mark.parametrize(("fee", "seasons", "depreciation", "floor", "premium", "expected"), [
    (1000000, 0, 1500, 0, 0, 1000000), (1000000, 2, 1500, 0, 1000, 770000),
    (1000000, 2, 1500, 800000, 1000, 800000), (500000, 10, 1500, 10000, 0, 10000),
    (99999, 1, 3333, 0, 0, 66669), (250000, 4, 2500, 0, 5000, 0)])
def test_buy_back_price_depreciation_premium_floor(fee, seasons, depreciation, floor,
                                                   premium, expected):
    assert buy_back_price(fee, seasons, depreciation, floor_cents=floor,
                          premium_bp=premium) == expected

def test_loan_terms_wage_split_recall_and_parent_fixtures():
    terms = loan_terms(D(2026, 8, 1), D(2027, 5, 31), max_duration_days=400,
                       weekly_wage_cents=100001, parent_share_bp=3333,
                       recall_windows=[(D(2027, 1, 1), D(2027, 1, 31)),
                                       (D(2027, 3, 1), D(2027, 3, 15))],
                       parent_fixtures=[D(2026, 9, 12), D(2026, 7, 1), D(2027, 5, 31),
                                        D(2027, 6, 5), D(2026, 8, 1)])
    assert terms.duration_days == 303
    assert terms.excluded_parent_fixtures == (D(2026, 8, 1), D(2026, 9, 12), D(2027, 5, 31))
    assert (terms.parent_wage_cents, terms.borrowing_wage_cents) == (33330, 66671)
    assert terms.parent_wage_cents + terms.borrowing_wage_cents == 100001
    assert terms.recall_windows[0] == (D(2027, 1, 1), D(2027, 1, 31))

def test_loan_terms_duration_and_wage_share_boundaries():
    at_limit = loan_terms(D(2026, 1, 1), D(2026, 1, 31), max_duration_days=30,
                          weekly_wage_cents=50000, parent_share_bp=0)
    assert (at_limit.duration_days, at_limit.parent_wage_cents,
            at_limit.borrowing_wage_cents) == (30, 0, 50000)
    full_parent = loan_terms(D(2026, 1, 1), D(2026, 2, 1), max_duration_days=31,
                             weekly_wage_cents=50000, parent_share_bp=10000)
    assert (full_parent.parent_wage_cents, full_parent.borrowing_wage_cents) == (50000, 0)
    assert full_parent.excluded_parent_fixtures == ()

def test_training_compensation_bands_and_cap_trimming():
    full = training_compensation(21, 4, 3, youth_rate_cents=10000, senior_rate_cents=25000)
    assert (full.eligible, full.youth_cents, full.senior_cents, full.total_cents) == \
        (True, 40000, 75000, 115000)
    capped = training_compensation(21, 4, 3, youth_rate_cents=10000,
                                   senior_rate_cents=25000, cap_cents=100000)
    assert (capped.youth_cents, capped.senior_cents, capped.total_cents) == (40000, 60000, 100000)
    deep = training_compensation(21, 4, 3, youth_rate_cents=10000,
                                 senior_rate_cents=25000, cap_cents=30000)
    assert (deep.youth_cents, deep.senior_cents, deep.total_cents) == (30000, 0, 30000)

def test_training_compensation_age_boundaries():
    oldest = training_compensation(23, 4, 8, youth_rate_cents=1000, senior_rate_cents=2000)
    assert (oldest.eligible, oldest.total_cents) == (True, 20000)
    too_old = training_compensation(24, 4, 8, youth_rate_cents=1000, senior_rate_cents=2000)
    assert (too_old.eligible, too_old.youth_cents, too_old.senior_cents,
            too_old.total_cents) == (False, 0, 0, 0)
    youngest = training_compensation(12, 1, 0, youth_rate_cents=5000, senior_rate_cents=9000)
    assert (youngest.youth_cents, youngest.senior_cents, youngest.total_cents) == (5000, 0, 5000)

def test_deadline_day_queue_ready_then_fewest_missing_gates():
    deadline_queue = deadline_day_queue([
        ("ready-late", 30, True, True, True), ("ready-early", 600, True, True, True),
        ("one-missing-early", 900, False, True, True), ("one-missing-late", 10, True, False, True),
        ("two-missing", 800, False, True, False), ("three-missing", 1000, False, False, False),
        ("ready-tie-b", 600, True, True, True)])
    assert [(e.deal_id, e.position, e.status, e.missing_gates) for e in deadline_queue] == [
        ("ready-early", 1, "ready", ()), ("ready-tie-b", 2, "ready", ()),
        ("ready-late", 3, "ready", ()), ("one-missing-early", 4, "blocked", ("medical",)),
        ("one-missing-late", 5, "blocked", ("clearance",)),
        ("two-missing", 6, "blocked", ("medical", "paperwork")),
        ("three-missing", 7, "blocked", ("medical", "clearance", "paperwork"))]
    assert deadline_day_queue([("at-deadline", 0, True, True, True)])[0].position == 1

def test_registration_impact_compliant_signing_and_swap():
    signing = registration_impact(24, 25, 8, 8, incoming_homegrown=True)
    assert (signing.size_before, signing.size_after, signing.homegrown_before,
            signing.homegrown_after) == (24, 25, 8, 9)
    assert (signing.slots_free_after, signing.homegrown_shortfall_after,
            signing.compliant_before, signing.compliant_after) == (0, 0, True, True)
    swap = registration_impact(25, 25, 9, 8, incoming_homegrown=False, departing_homegrown=True)
    assert (swap.size_after, swap.homegrown_after, swap.compliant_after) == (25, 8, True)
    like = registration_impact(20, 25, 8, 8, incoming_homegrown=True, departing_homegrown=False)
    assert (like.size_after, like.homegrown_after) == (20, 9)

def test_registration_impact_breaches_are_reported_not_refused():
    over = registration_impact(25, 25, 8, 8, incoming_homegrown=False)
    assert (over.size_after, over.slots_free_after, over.compliant_before,
            over.compliant_after) == (26, -1, True, False)
    quota = registration_impact(24, 25, 8, 8, incoming_homegrown=False, departing_homegrown=True)
    assert (quota.homegrown_after, quota.homegrown_shortfall_after, quota.slots_free_after,
            quota.compliant_after) == (7, 1, 1, False)
    already = registration_impact(26, 25, 5, 8, incoming_homegrown=True)
    assert (already.compliant_before, already.compliant_after, already.slots_free_after,
            already.homegrown_shortfall_after) == (False, False, -2, 2)

LOAN = {"max_duration_days": 400, "weekly_wage_cents": 1000, "parent_share_bp": 5000}
RATES = {"youth_rate_cents": 1000, "senior_rate_cents": 2000}

def test_transfer_refusal_codes_are_stable_and_distinct() -> None:
    with refusal_batch("transfer_refusal_codes_are_stable_and_distinct") as case:
        case('transfer_fee', lambda: transfer_package(0, 3, D(2026, 8, 1)))
        case("transfer_instalments", lambda: transfer_package(1000, 21, D(2026, 8, 1)))
        case("transfer_interval",
             lambda: transfer_package(1000, 3, D(2026, 8, 1), interval_months=0))
        case("transfer_bonus_cap", lambda: transfer_package(1000, 3, D(2026, 8, 1),
                                                        appearance_bonus_cap_cents=-1))
        case("bonus_per_block", lambda: appearance_bonus_due(-1, 10, 20, 5000))
        case("bonus_block_size", lambda: appearance_bonus_due(1000, 0, 20, 5000))
        case("bonus_appearances", lambda: appearance_bonus_due(1000, 10, -1, 5000))
        case("bonus_cap_negative", lambda: appearance_bonus_due(1000, 10, 20, -1))
        case("sell_on_original", lambda: sell_on_amount(-1, 1000, 2000))
        case("sell_on_resale", lambda: sell_on_amount(1000, -1, 2000))
        case("sell_on_bp", lambda: sell_on_amount(1000, 2000, 10001))
        case("sell_on_basis", lambda: sell_on_amount(1000, 2000, 2000, basis="gross"))
        case("buy_back_fee", lambda: buy_back_price(0, 1, 1000))
        case("buy_back_seasons", lambda: buy_back_price(100000, 21, 1000))
        case("buy_back_depreciation", lambda: buy_back_price(100000, 1, 10001))
        case("buy_back_floor", lambda: buy_back_price(100000, 1, 1000, floor_cents=-1))
        case("buy_back_floor_above_fee",
             lambda: buy_back_price(100000, 1, 1000, floor_cents=100001))
        case("buy_back_premium", lambda: buy_back_price(100000, 1, 1000, premium_bp=-1))
        case("loan_dates", lambda: loan_terms(D(2026, 8, 1), D(2026, 8, 1), **LOAN))
        case("loan_max_duration", lambda: loan_terms(D(2026, 8, 1), D(2026, 9, 1),
                                                 **{**LOAN, "max_duration_days": 0}))
        case("loan_too_long", lambda: loan_terms(D(2026, 1, 1), D(2026, 2, 1),
                                             **{**LOAN, "max_duration_days": 30}))
        case("loan_wage", lambda: loan_terms(D(2026, 8, 1), D(2026, 9, 1),
                                         **{**LOAN, "weekly_wage_cents": -1}))
        case("loan_wage_share", lambda: loan_terms(D(2026, 8, 1), D(2026, 9, 1),
                                               **{**LOAN, "parent_share_bp": 10001}))
        case("loan_recall_span", lambda: loan_terms(D(2026, 8, 1), D(2027, 5, 31), **LOAN,
                                                recall_windows=[(D(2027, 1, 31), D(2027, 1, 1))]))
        case("loan_recall_outside", lambda: loan_terms(D(2026, 8, 1), D(2027, 5, 31), **LOAN,
                                                   recall_windows=[(D(2027, 5, 1),
                                                                    D(2027, 6, 15))]))
        case("loan_recall_overlap", lambda: loan_terms(D(2026, 8, 1), D(2027, 5, 31), **LOAN,
            recall_windows=[(D(2027, 1, 1), D(2027, 1, 31)), (D(2027, 1, 15), D(2027, 2, 15))]))
        case("loan_fixture_duplicate", lambda: loan_terms(D(2026, 8, 1), D(2027, 5, 31), **LOAN,
                                                      parent_fixtures=[D(2026, 9, 12)] * 2))
        case("training_age", lambda: training_compensation(11, 0, 0, **RATES))
        case("training_youth_years", lambda: training_compensation(18, -1, 0, **RATES))
        case("training_senior_years", lambda: training_compensation(18, 0, -1, **RATES))
        case("training_youth_band", lambda: training_compensation(21, 5, 0, **RATES))
        case("training_senior_band", lambda: training_compensation(23, 0, 9, **RATES))
        case("training_years_span", lambda: training_compensation(16, 4, 3, **RATES))
        case("training_youth_rate", lambda: training_compensation(18, 2, 1, youth_rate_cents=-1,
                                                               senior_rate_cents=2000))
        case("training_senior_rate", lambda: training_compensation(18, 2, 1, youth_rate_cents=1000,
                                                                senior_rate_cents=-1))
        case("training_cap", lambda: training_compensation(18, 2, 1, **RATES, cap_cents=-1))
        case("queue_empty", lambda: deadline_day_queue([]))
        case("queue_deal_duplicate", lambda: deadline_day_queue([("a", 10, True, True, True),
                                                             ("a", 20, True, True, True)]))
        case("queue_deal_blank", lambda: deadline_day_queue([(" ", 10, True, True, True)]))
        case("queue_after_deadline", lambda: deadline_day_queue([("late", -1, True, True, True)]))
        case("squad_limit", lambda: registration_impact(0, 0, 0, 0, incoming_homegrown=True))
        case("squad_size", lambda: registration_impact(-1, 25, 0, 8, incoming_homegrown=True))
        case("squad_homegrown_negative", lambda: registration_impact(
            20, 25, -1, 8, incoming_homegrown=True))
        case("squad_homegrown_above_size", lambda: registration_impact(
            20, 25, 21, 8, incoming_homegrown=True))
        case('squad_homegrown_minimum',
             lambda: registration_impact(20, 25, 8, 26, incoming_homegrown=True))


def test_clause_verbs_over_stored_rows(repo, setup) -> None:
    from seasonline.transfer_adapters import (
        player_training_compensation,
        transfer_buy_back,
        transfer_sell_on,
    )
    from tests.factories import ACTOR, AT, make_player

    clause_player = make_player(repo, "Clause Kid", date_of_birth="2008-03-10")
    clause_transfer = repo.create("transfer", {
        "player_id": clause_player["id"], "from_team_id": setup["teams"][0]["id"],
        "to_team_id": setup["teams"][1]["id"],
        "season_id": int(setup["season"]["id"]), "requested_on": "2026-08-20",
        "fee_cents": 100000}, actor=ACTOR, at=AT, status="completed")
    sell_on = transfer_sell_on(repo, int(clause_transfer["id"]),
                               resale_fee_cents=150000, sell_on_bp=2000)
    assert (sell_on["basis_cents"], sell_on["due_cents"]) == (50000, 10000)
    buy_back = transfer_buy_back(repo, int(clause_transfer["id"]),
                                 seasons_elapsed=2, depreciation_bp=1000)
    assert buy_back["buy_back_cents"] == 80000
    training = player_training_compensation(
        repo, int(clause_player["id"]), as_of="2026-09-01", youth_years=3,
        senior_years=2, youth_rate_cents=1000, senior_rate_cents=2000)
    assert training["age_years"] == 18
    assert training["total_cents"] == 7000


def test_clause_cli_verbs(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    training = cli_json(capsys, demo_db, "player", "training-compensation",
                        "--player-id", "1", "--as-of", "2026-09-01",
                        "--youth-years", "2", "--senior-years", "1",
                        "--youth-rate", "10.00", "--senior-rate", "20.00")
    assert training["player_id"] == 1


def test_deadline_queue_and_registration_impact(repo, setup) -> None:
    from seasonline.transfer_adapters import (
        season_deadline_queue,
        team_registration_impact,
    )
    from tests.factories import ACTOR, AT, make_player, register_for

    queue_player = make_player(repo, "Queue Kid", date_of_birth="2008-03-10")
    register_for(repo, queue_player, setup["teams"][0])
    queue_payload = {"player_id": queue_player["id"], "from_team_id": setup["teams"][0]["id"],
                     "to_team_id": int(setup["teams"][1]["id"]), "season_id": setup["season"]["id"],
                     "requested_on": "2026-09-01", "effective_on": "2026-09-02"}
    repo.create("transfer", queue_payload, actor=ACTOR, at=AT, status="requested")
    queue = season_deadline_queue(repo, int(setup["season"]["id"]), deadline_on="2026-09-01")
    assert queue["deals"][0]["missing_gates"] == ["medical"]
    assert (queue["ready"], queue["blocked"]) == (0, 1)
    impact = team_registration_impact(repo, int(setup["teams"][0]["id"]),
        season_id=int(setup["season"]["id"]), squad_limit=25,
        homegrown_minimum=1, incoming_homegrown=bool(1))
    assert (impact["size_before"], impact["size_after"]) == (1, 2)
    assert (impact["homegrown_before"], impact["homegrown_after"]) == (1, 2)
    assert impact["compliant_after"] is True


def test_transfer_terms_adapters_over_stored_rows(repo, setup) -> None:
    from seasonline.transfer_terms_adapters import (
        player_appearance_bonus,
        team_loan_terms,
        transfer_package_board,
    )
    from tests.factories import ACTOR, AT, make_fixture, make_player

    terms_alpha, terms_beta = setup["teams"]
    player = make_player(repo, "Bonus Kid", date_of_birth="2005-05-05")
    transfer = repo.create("transfer", {
        "player_id": player["id"], "from_team_id": terms_beta["id"],
        "to_team_id": terms_alpha["id"], "season_id": int(setup["season"]["id"]),
        "requested_on": "2026-08-20", "fee_cents": 100_001},
        actor=ACTOR, at=AT, status="completed")  # stored fee
    package = transfer_package_board(repo, int(transfer["id"]), instalment_count=2,
        first_due="2026-09-01", appearance_bonus_cap_cents=5000)
    assert [transfer_row["cents"] for transfer_row in package["instalments"]] == [50001, 50000]
    assert package["maximum_cents"] == 105_001
    terms_fixture = make_fixture(repo, setup)
    repo.create("team-sheet", {"fixture_id": terms_fixture["id"], "team_id": terms_alpha["id"],
        "submitted_on": "2026-09-04", "starters": str(player["id"])},
        actor=ACTOR, at=AT, status="locked")
    bonus = player_appearance_bonus(repo, int(player["id"]), season_id=int(setup["season"]["id"]),
        per_block_cents=1000, block_appearances=1, cap_cents=5000)
    assert (bonus["appearances"], bonus["bonus_cents"]) == (1, 1000)
    terms = team_loan_terms(repo, int(terms_alpha["id"]), season_id=int(setup["season"]["id"]),
        starts_on="2026-09-01", ends_on="2027-01-31",
        max_duration_days=200, weekly_wage_cents=100_001, parent_share_bp=6000)
    assert terms["parent_wage_cents"] == 60_000
    assert terms["borrowing_wage_cents"] == 40_001
    assert terms["excluded_parent_fixtures"] == [terms_fixture["scheduled_on"]]


def test_transfer_deadline_extension_verb(repo, setup) -> None:
    from seasonline.transfer_adapters import transfer_deadline_extension
    from tests.factories import make_registered_player, request_transfer

    transfer_player = make_registered_player(repo, "Deadline Deal", setup["teams"][0])
    transfer = request_transfer(repo, transfer_player, setup["teams"][1])
    verdict = transfer_deadline_extension(repo, int(transfer["id"]), submitted_on="2026-10-02",
        deal_sheet_on="2026-09-30", extension_days=2)
    assert verdict["status"] == "extension_granted"
    assert verdict["effective_close"] == "2026-10-02"
    assert verdict["days_late"] == 0
