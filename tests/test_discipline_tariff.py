"""Exact-cent tests for the offence tariff, escalation, cards and totals."""

from pytest import mark, raises

from seasonline.discipline_tariff import (
    CardAssessment,
    PricedSanction,
    SanctionRecord,
    SanctionTotals,
    Tariff,
    TeamSanctionSummary,
    assess_cards,
    known_offences,
    price_offence,
    repeat_escalation,
    reset_yellow_cards,
    summarise_sanctions,
    tariff_for,
)
from seasonline.errors import InputError as TariffRefused


def test_known_offences_are_the_published_twelve_sorted() -> None:
    assert known_offences() == (
        "abusive_language", "crowd_disorder", "discriminatory_abuse", "dissent",
        "fielding_suspended_player", "ineligible_player", "late_team_sheet",
        "match_fixing", "refusing_to_leave", "spitting", "team_walkoff",
        "violent_conduct")


@mark.parametrize("label,expected", [
    ("dissent", Tariff(1, 2_500, 0)),
    (" Violent-Conduct ", Tariff(3, 15_000, 0)),
    ("team walkoff", Tariff(0, 100_000, 9)),
    ("MATCH  FIXING", Tariff(38, 250_000, 12)),
    ("ineligible_player", Tariff(0, 50_000, 3))])
def test_tariff_for_canonicalises_labels(label: str, expected: Tariff) -> None:
    assert tariff_for(label) == expected


@mark.parametrize("label", ["diving", "", "  ", "violent"])
def test_tariff_for_refuses_unknown_offence(label: str) -> None:
    with raises(TariffRefused, match="unknown_offence"):
        tariff_for(label)


@mark.parametrize("offence,aggravating,mitigating,expected", [
    ("dissent", 0, 0, PricedSanction("dissent", 1, 2_500, 0, 10_000)),
    ("violent_conduct", 5_000, 0,
     PricedSanction("violent_conduct", 4, 22_500, 0, 15_000)),
    ("violent_conduct", 0, 5_000,
     PricedSanction("violent_conduct", 2, 7_500, 0, 5_000)),
    ("dissent", 0, 9_000, PricedSanction("dissent", 1, 250, 0, 1_000)),
    ("ineligible_player", 10_000, 0,
     PricedSanction("ineligible_player", 0, 100_000, 4, 20_000)),
    ("ineligible_player", 0, 5_000,
     PricedSanction("ineligible_player", 0, 25_000, 3, 5_000)),
    ("spitting", 4_999, 0, PricedSanction("spitting", 6, 37_498, 0, 14_999)),
    ("late_team_sheet", 20_000, 0,
     PricedSanction("late_team_sheet", 0, 30_000, 0, 30_000)),
    ("abusive_language", 2_500, 2_500,
     PricedSanction("abusive_language", 2, 5_000, 0, 10_000))])
def test_price_offence_basis_point_arithmetic(
        offence: str, aggravating: int, mitigating: int,
        expected: PricedSanction) -> None:
    assert price_offence(offence, aggravating, mitigating) == expected


@mark.parametrize("aggravating,mitigating,code", [
    (20_001, 0, "invalid_aggravating_bp"),
    (-1, 0, "invalid_aggravating_bp"),
    (0, 9_001, "invalid_mitigating_bp"),
    (0, -1, "invalid_mitigating_bp")])
def test_price_offence_refuses_factors_out_of_range(
        aggravating: int, mitigating: int, code: str) -> None:
    with raises(TariffRefused, match=code):
        price_offence("dissent", aggravating, mitigating)


@mark.parametrize("offence,priors,expected", [
    ("violent_conduct", 0,
     PricedSanction("violent_conduct", 3, 15_000, 0, 10_000, 0)),
    ("violent_conduct", 1,
     PricedSanction("violent_conduct", 4, 22_500, 0, 15_000, 1)),
    ("violent_conduct", 2,
     PricedSanction("violent_conduct", 5, 30_000, 0, 20_000, 2)),
    ("violent_conduct", 3,
     PricedSanction("violent_conduct", 6, 45_000, 0, 30_000, 3)),
    ("violent_conduct", 9,
     PricedSanction("violent_conduct", 6, 45_000, 0, 30_000, 9)),
    ("ineligible_player", 2,
     PricedSanction("ineligible_player", 0, 100_000, 5, 20_000, 2)),
    ("dissent", 1, PricedSanction("dissent", 2, 3_750, 0, 15_000, 1)),
    ("crowd_disorder", 4,
     PricedSanction("crowd_disorder", 0, 180_000, 6, 30_000, 4))])
def test_repeat_escalation_tiers_and_caps(
        offence: str, priors: int, expected: PricedSanction) -> None:
    assert repeat_escalation(offence, priors) == expected


@mark.parametrize("priors", [-1, 21])
def test_repeat_escalation_refuses_prior_count_out_of_range(priors: int) -> None:
    with raises(TariffRefused, match="invalid_prior_count"):
        repeat_escalation("dissent", priors)


def test_repeat_escalation_refuses_unknown_offence() -> None:
    with raises(TariffRefused, match=r"^unknown_offence:"):
        repeat_escalation("time_wasting", 1)


@mark.parametrize("yellows,reds,served,threshold,expected", [
    (4, 0, 0, 5, CardAssessment(0, 0, 0, 0, 4, 1)),
    (5, 0, 0, 5, CardAssessment(1, 0, 1, 2_500, 0, 5)),
    (11, 2, 1, 5, CardAssessment(1, 2, 3, 12_500, 1, 4)),
    (10, 0, 2, 5, CardAssessment(0, 0, 0, 0, 0, 5)),
    (7, 1, 0, 3, CardAssessment(2, 1, 3, 10_000, 1, 2)),
    (0, 3, 0, 5, CardAssessment(0, 3, 3, 15_000, 0, 5))])
def test_assess_cards_thresholds_and_fines(
        yellows: int, reds: int, served: int, threshold: int,
        expected: CardAssessment) -> None:
    assert assess_cards(yellows, reds, served, threshold) == expected


def test_assess_cards_refuses_more_served_than_earned() -> None:
    with raises(TariffRefused, match="served_exceeds_earned"):
        assess_cards(4, 0, yellow_bans_served=1)


@mark.parametrize("yellows,reds,threshold,code", [
    (-1, 0, 5, "invalid_yellow_count"),
    (201, 0, 5, "invalid_yellow_count"),
    (0, 51, 5, "invalid_red_count"),
    (0, -1, 5, "invalid_red_count"),
    (0, 0, 1, "invalid_yellow_threshold"),
    (0, 0, 21, "invalid_yellow_threshold")])
def test_assess_cards_refuses_counts_out_of_range(
        yellows: int, reds: int, threshold: int, code: str) -> None:
    with raises(TariffRefused, match=f"{code}:"):
        assess_cards(yellows, reds, 0, threshold)


@mark.parametrize("yellows,event,threshold,expected", [
    (4, "midseason_amnesty", 5, 0),
    (5, "midseason_amnesty", 5, 0),
    (7, "midseason_amnesty", 5, 2),
    (10, "midseason_amnesty", 5, 0),
    (7, "midseason_amnesty", 3, 1),
    (4, "playoff_start", 5, 0),
    (9, "season_end", 5, 0),
    (0, "playoff_start", 5, 0)])
def test_reset_yellow_cards_events(yellows: int, event: str, threshold: int, expected: int) -> None:
    assert reset_yellow_cards(yellows, event, threshold) == expected


def test_reset_yellow_cards_refuses_unknown_event() -> None:
    with raises(TariffRefused, match="unknown_reset_event"):
        reset_yellow_cards(3, "winter_break")


def test_reset_yellow_cards_refuses_count_out_of_range() -> None:
    with raises(TariffRefused, match="invalid_yellow_count"):
        reset_yellow_cards(201, "season_end")


def test_summarise_sanctions_aggregates_per_team_sorted() -> None:
    records = (
        SanctionRecord("Rovers", 10_000, 3, 1, 3),
        SanctionRecord("United", 7_500, 0, 0, 6),
        SanctionRecord("Rovers", 5_000, 2, 2, 0),
        SanctionRecord("City", 0, 4, 4, 0),
    )
    totals = summarise_sanctions(records)
    assert totals == SanctionTotals(
        teams=(TeamSanctionSummary("City", 0, 0, 0, 1),
               TeamSanctionSummary("Rovers", 15_000, 2, 3, 2),
               TeamSanctionSummary("United", 7_500, 0, 6, 1)),
        total_fine_cents=22_500, total_outstanding_matches=2,
        total_points_deducted=9)


def test_summarise_sanctions_empty_is_zeroed() -> None:
    assert summarise_sanctions(()) == SanctionTotals((), 0, 0, 0)


@mark.parametrize("record,code", [
    (SanctionRecord(" ", 0, 0, 0, 0), "invalid_team_name"),
    (SanctionRecord("Rovers", -1, 0, 0, 0), "invalid_fine"),
    (SanctionRecord("Rovers", 0, -1, 0, 0), "invalid_ban_length"),
    (SanctionRecord("Rovers", 0, 2, 3, 0), "invalid_matches_served"),
    (SanctionRecord("Rovers", 0, 2, -1, 0), "invalid_matches_served"),
    (SanctionRecord("Rovers", 0, 0, 0, -1), "invalid_points_deducted")])
def test_summarise_sanctions_refuses_bad_records(record: SanctionRecord, code: str) -> None:
    with raises(TariffRefused) as refusal:
        summarise_sanctions((record,))
    assert refusal.value.code == code


def test_priced_sanction_row_renders_every_field_exactly() -> None:
    from seasonline.discipline_tariff import PricedSanction, priced_sanction_row

    row = priced_sanction_row(PricedSanction(
        offence="violent-conduct", matches=4, fine_cents=37_501, points=2,
        multiplier_bp=15_000, prior_count=3))
    assert row == {"matches": 4, "fine_cents": 37_501, "points": 2,
                   "multiplier_bp": 15_000, "prior_count": 3}
    assert list(row) == ["matches", "fine_cents", "points",
                         "multiplier_bp", "prior_count"]
