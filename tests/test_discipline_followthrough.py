"""Pure serving ledger: exact entries, scope, property."""

import random

from seasonline.discipline_followthrough import (
    ServingFixture,
    assess_serving_ledger,
)
from tests.factories import refusal_batch

FIXTURES = (ServingFixture(1, 10, "2026-09-05", "played"),
    ServingFixture(2, 10, "2026-09-12", "played"), ServingFixture(3, 20, "2026-09-19", "played"),
    ServingFixture(4, 10, "2026-09-26", "postponed"),
    ServingFixture(5, 10, "2026-10-03", "forfeited"), ServingFixture(6, 10, "2026-10-10", "played"),
    ServingFixture(7, 10, "2026-10-17", "scheduled"),
    ServingFixture(8, 20, "2026-10-24", "confirmed"),)


def test_scoped_ledger_counts_only_case_division() -> None:
    scoped_ledger = assess_serving_ledger(
        matches_banned=2, starts_on="2026-09-10", scope_division_id=10,
        fixtures=FIXTURES, as_of="2026-10-15")
    assert [(entry.fixture_id, entry.reason) for entry in scoped_ledger.entries] == [
        (1, "before_start"), (2, "counted"), (3, "wrong_division"),
        (4, "not_played"), (5, "counted"), (6, "beyond_ban"),
        (7, "not_played"), (8, "wrong_division")]
    assert (scoped_ledger.served, scoped_ledger.remaining, scoped_ledger.over_served) == (3, 0, 1)
    assert scoped_ledger.completed_on == "2026-10-03"
    assert scoped_ledger.next_counting_fixture_id == 7
    assert [(row.division_id, row.counted, row.ignored)
            for row in scoped_ledger.by_division] == [(10, 3, 3), (20, 0, 2)]


def test_unscoped_ledger_counts_every_competition() -> None:
    unscoped_ledger = assess_serving_ledger(
        matches_banned=5, starts_on="2026-09-01", scope_division_id=None,
        fixtures=FIXTURES, as_of="2026-10-15")
    assert unscoped_ledger.served == 5
    assert unscoped_ledger.remaining == 0
    assert unscoped_ledger.completed_on == "2026-10-10"
    assert unscoped_ledger.next_counting_fixture_id == 7
    early = assess_serving_ledger(matches_banned=5, starts_on="2026-09-01", scope_division_id=None,
        fixtures=FIXTURES, as_of="2026-09-20")
    assert (early.served, early.remaining) == (3, 2)
    assert early.completed_on is None
    assert [entry.reason for entry in early.entries[-3:]] == [
        "after_as_of", "not_played", "not_played"]


def test_serving_ledger_input_refusals() -> None:
    with refusal_batch("serving_ledger_input_refusals") as case:
        case('matches_banned',
             lambda: assess_serving_ledger(
                 matches_banned=0,
                 starts_on='2026-09-01',
                 scope_division_id=None,
                 fixtures=(),
                 as_of='2026-10-01',
             ))
        case('serving_as_of',
             lambda: assess_serving_ledger(
                 matches_banned=1,
                 starts_on='2026-09-10',
                 scope_division_id=None,
                 fixtures=(),
                 as_of='2026-09-01',
             ))
        case('date_format',
             lambda: assess_serving_ledger(
                 matches_banned=1,
                 starts_on='01/09/2026',
                 scope_division_id=None,
                 fixtures=(),
                 as_of='2026-10-01',
             ))
    empty_ledger = assess_serving_ledger(
        matches_banned=3, starts_on="2026-09-01", scope_division_id=10,
        fixtures=(), as_of="2026-10-01")
    assert (empty_ledger.served, empty_ledger.remaining) == (0, 3)
    assert empty_ledger.entries == ()
    assert empty_ledger.next_counting_fixture_id is None


def test_serving_ledger_counts_reconcile_property() -> None:
    rng = random.Random(20260912)
    statuses = ("played", "forfeited", "scheduled", "confirmed", "postponed", "cancelled")
    for _trial in range(250):
        banned = rng.randint(1, 6)
        scope = rng.choice((None, 10, 20))
        rows = tuple(ServingFixture(index + 1, rng.choice((10, 20)),
            f"2026-{rng.randint(9, 12):02d}-{rng.randint(1, 28):02d}",
            rng.choice(statuses)) for index in range(rng.randint(0, 14)))
        property_ledger = assess_serving_ledger(matches_banned=banned, starts_on="2026-09-15",
            scope_division_id=scope, fixtures=rows, as_of="2026-11-15")
        counted_entries = [entry for entry in property_ledger.entries if entry.counted]
        assert property_ledger.served == len(counted_entries)
        assert property_ledger.remaining == max(0, banned - property_ledger.served)
        assert property_ledger.over_served == max(0, property_ledger.served - banned)
        assert sum(row.counted for row in property_ledger.by_division) == property_ledger.served
        assert sum(row.counted + row.ignored
                   for row in property_ledger.by_division) == len(rows)
        if property_ledger.served >= banned:
            assert property_ledger.completed_on == counted_entries[banned - 1].scheduled_on
        else:
            assert property_ledger.completed_on is None


def _played_alpha_fixture(repo, setup, scheduled_on, round_number):
    from tests.factories import make_fixture, record_result

    played = make_fixture(repo, setup, scheduled_on=scheduled_on, round_number=round_number)
    record_result(repo, played, 2, 1, recorded_on=scheduled_on)
    return played


def test_suspension_serving_domain_ledger(repo, setup) -> None:
    from seasonline.discipline_followthrough import suspension_serving
    from tests.factories import (
        make_fixture,
        make_registered_player,
        make_suspension,
    )

    banned_player = make_registered_player(repo, "Banned Player", setup["teams"][0])
    make_registered_player(repo, "Alpha Mate", setup["teams"][0])
    make_registered_player(repo, "Beta One", setup["teams"][1])
    make_registered_player(repo, "Beta Two", setup["teams"][1])
    suspension = make_suspension(repo, banned_player, matches_banned=2)
    _played_alpha_fixture(repo, setup, "2026-09-05", 1)
    _played_alpha_fixture(repo, setup, "2026-09-12", 2)
    upcoming = make_fixture(repo, setup, scheduled_on="2026-09-19", round_number=3)
    domain_serving = suspension_serving(repo, int(suspension["id"]), as_of="2026-09-15")
    assert (domain_serving["served"], domain_serving["remaining"]) == (2, 0)
    assert domain_serving["completed_on"] == "2026-09-12"
    assert domain_serving["scope_division_id"] is None
    assert domain_serving["next_counting_fixture_id"] == int(upcoming["id"])
    assert domain_serving["serving_drift"] is True
    assert domain_serving["stored_matches_served"] == 0
    assert [entry["reason"] for entry in domain_serving["entries"]] == [
        "counted", "counted", "not_played"]


def test_suspension_serving_through_cli(repo, setup, db_path, capsys) -> None:
    from tests.factories import (
        cli_fails,
        cli_json,
        make_registered_player,
        make_suspension,
    )

    cli_player = make_registered_player(repo, "Cli Banned", setup["teams"][0])
    cli_suspension = make_suspension(repo, cli_player, matches_banned=3)
    cli_serving = cli_json(capsys, str(db_path), "suspension", "serving",
                       "--suspension-id", str(cli_suspension["id"]), "--as-of", "2026-09-15")
    assert (cli_serving["served"], cli_serving["remaining"]) == (0, 3)
    assert cli_serving["entries"] == []
    missing_err = cli_fails(capsys, str(db_path), 1, "suspension", "serving",
                            "--suspension-id", "4242", "--as-of", "2026-09-15")
    assert "not_found" in missing_err


APPEAL_CASE = {"fee_cents": 1001, "matches_banned": 5, "matches_served": 2,
    "fine_cents": 10001, "points_deducted": 3,}


def test_appeal_effects_by_outcome() -> None:
    from seasonline.discipline_followthrough import assess_appeal_effects

    upheld_effects = assess_appeal_effects(outcome="upheld", **APPEAL_CASE)
    assert (upheld_effects.refund_cents, upheld_effects.retained_cents) == (1001, 0)
    assert (upheld_effects.remaining_before, upheld_effects.remaining_after) == (3, 0)
    assert (upheld_effects.fine_payable_cents, upheld_effects.fine_waived_cents) == (0, 10001)
    assert upheld_effects.points_after == 0
    assert upheld_effects.sanction_lifted is True
    partial_effects = assess_appeal_effects(outcome="partially_upheld", **APPEAL_CASE)
    assert (partial_effects.refund_cents, partial_effects.retained_cents) == (500, 501)
    assert partial_effects.remaining_after == 1
    assert (partial_effects.fine_payable_cents, partial_effects.fine_waived_cents) == (5000, 5001)
    assert partial_effects.points_after == 1
    assert partial_effects.sanction_lifted is False
    dismissed_effects = assess_appeal_effects(outcome="dismissed", **APPEAL_CASE)
    assert (dismissed_effects.refund_cents, dismissed_effects.remaining_after) == (0, 3)
    assert dismissed_effects.fine_payable_cents == 10001
    assert dismissed_effects.points_after == 3


def test_appeal_withdrawal_refund_depends_on_hearing() -> None:
    from seasonline.discipline_followthrough import assess_appeal_effects

    before_hearing = assess_appeal_effects(outcome="withdrawn_before_hearing", **APPEAL_CASE)
    assert before_hearing.refund_cents == 750
    assert before_hearing.remaining_after == 3
    after_hearing = assess_appeal_effects(outcome="withdrawn_after_hearing", **APPEAL_CASE)
    assert after_hearing.refund_cents == 250
    assert after_hearing.fine_payable_cents == 10001


def test_appeal_effects_over_served_and_refusals() -> None:
    from seasonline.discipline_followthrough import assess_appeal_effects

    over_served = assess_appeal_effects(**{
        **APPEAL_CASE, "outcome": "partially_upheld", "matches_served": 9})
    assert (over_served.remaining_before, over_served.remaining_after) == (0, 0)
    with refusal_batch("appeal_effects_over_served_and_refusals") as case:
        case('unknown_appeal_outcome',
             lambda: assess_appeal_effects(outcome='ignored', **APPEAL_CASE))
        case('appeal_fine_cents',
             lambda: assess_appeal_effects(
                 outcome='upheld',
                 **{**APPEAL_CASE, 'fine_cents': -1},
             ))
        case('appeal_matches_served',
             lambda: assess_appeal_effects(
                 outcome='upheld',
                 **{**APPEAL_CASE, 'matches_served': -1},
             ))


def test_appeal_effects_never_worsen_sanction_property() -> None:
    from seasonline.discipline_followthrough import (
        APPEAL_OUTCOMES,
        assess_appeal_effects,
    )

    rng = random.Random(20261003)
    for _trial in range(250):
        banned = rng.randint(0, 10)
        served = rng.randint(0, 12)
        fine = rng.randint(0, 50000)
        points = rng.randint(0, 9)
        fee = rng.randint(0, 5000)
        for outcome in APPEAL_OUTCOMES:
            outcome_effects = assess_appeal_effects(
                outcome=outcome, fee_cents=fee, matches_banned=banned,
                matches_served=served, fine_cents=fine, points_deducted=points)
            assert outcome_effects.refund_cents + outcome_effects.retained_cents == fee
            assert 0 <= outcome_effects.remaining_after <= outcome_effects.remaining_before
            assert outcome_effects.fine_payable_cents + outcome_effects.fine_waived_cents == fine
            assert 0 <= outcome_effects.points_after <= points


def _appealed_case(repo, setup, *, fee_cents=2000):
    from tests.factories import (
        charge_case,
        decide_case,
        lodge_appeal,
        make_case,
        make_registered_player,
    )

    appellant = make_registered_player(repo, "Appellant", setup["teams"][0])
    case = make_case(repo, appellant, setup["teams"][0], offence="violent-conduct")
    charge_case(repo, case)
    decide_case(repo, case, matches_banned=4, fine_cents=8000, points_deducted=2)
    appeal = lodge_appeal(repo, case, lodged_on="2026-09-12",
                          grounds="mistaken identity", fee_cents=fee_cents)
    return case, appeal


def test_appeal_effects_view_prices_each_outcome(repo, setup) -> None:
    from seasonline.discipline_followthrough import appeal_effects

    _case, priced_appeal = _appealed_case(repo, setup)
    priced_partial = appeal_effects(repo, int(priced_appeal["id"]), outcome="partially_upheld")
    assert (priced_partial["refund_cents"], priced_partial["remaining_after"]) == (1000, 2)
    assert (priced_partial["fine_payable_cents"], priced_partial["points_after"]) == (4000, 1)
    priced_upheld = appeal_effects(repo, int(priced_appeal["id"]), outcome="upheld")
    assert (priced_upheld["refund_cents"], priced_upheld["remaining_after"]) == (2000, 0)
    assert repo.get("appeal", int(priced_appeal["id"]))["status"] == "lodged"


def test_withdraw_appeal_before_hearing_refunds_three_quarters(repo, setup) -> None:
    from seasonline.discipline_followthrough import withdraw_appeal
    from tests.factories import ACTOR, AT, refused

    withdrawn_case, withdrawn_appeal = _appealed_case(repo, setup)
    withdrawal_outcome = withdraw_appeal(
        repo, int(withdrawn_appeal["id"]), withdrawn_on="2026-09-14",
        reason="accept the sanction", actor=ACTOR, at=AT)
    assert withdrawal_outcome["outcome"] == "withdrawn_before_hearing"
    assert (withdrawal_outcome["refund_cents"], withdrawal_outcome["retained_cents"]) == (1500, 500)
    assert withdrawal_outcome["remaining_after"] == 4
    assert withdrawal_outcome["appeal"]["status"] == "withdrawn"
    assert repo.get("discipline-case", int(withdrawn_case["id"]))["status"] == "decided"
    with refused("appeal_not_open"):
        withdraw_appeal(repo, int(withdrawn_appeal["id"]), withdrawn_on="2026-09-15",
                        reason="again", actor=ACTOR, at=AT)


def test_withdraw_appeal_after_hearing_through_cli(repo, setup, db_path, capsys) -> None:
    from tests.factories import ACTOR, AT, cli_fails, cli_json

    _case, appeal = _appealed_case(repo, setup)
    repo.update("appeal", int(appeal["id"]), {"hearing_on": "2026-09-20"}, actor=ACTOR, at=AT)
    repo.domain_transition("appeal", int(appeal["id"]), "hearing", ACTOR, AT)
    withdraw_args = ("appeal", "withdraw", "--appeal-id", str(appeal["id"]),
                     "--withdrawn-on", "2026-09-21", "--reason", "panel persuaded us")
    withdraw_operator_err = cli_fails(capsys, str(db_path), 1, *withdraw_args, role="operator")
    assert "role_forbidden" in withdraw_operator_err
    cli_withdrawal = cli_json(capsys, str(db_path), *withdraw_args)
    assert cli_withdrawal["outcome"] == "withdrawn_after_hearing"
    assert cli_withdrawal["refund_cents"] == 500
    assert cli_withdrawal["appeal"]["status"] == "withdrawn"
