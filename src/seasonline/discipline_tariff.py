"""Pure discipline tariff: offence pricing, repeat escalation, cards, totals.

Deterministic arithmetic beside ``domain_discipline`` (which owns persisted
cases): money is integer cents, multipliers are basis points (10000 bp is
100%), and unknown offences or malformed input raise a typed error with a
stable code instead of defaulting to some invented sanction.
"""


from dataclasses import dataclass as _dc

from seasonline.errors import require_input  # typed refusals with stable codes


@_dc(frozen=True, slots=True)
class Tariff:
    matches: int
    fine_cents: int  # base fine before adjustment
    points: int


@_dc(slots=True, frozen=True)
class PricedSanction:
    offence: str
    matches: int  # after adjustment, not the base tariff
    fine_cents: int  # exact cents after basis-point scaling
    points: int  # deduction after any aggravation uplift
    multiplier_bp: int
    prior_count: int = 0


def priced_sanction_row(priced: PricedSanction) -> dict[str, object]:
    """Render a priced sanction as the plain row both tariff views emit.

    Case preview and tariff quote show the same adjusted sanction; one
    rendering keeps matches, exact fine cents, points, multiplier and
    prior count from being spelled (and drifting) in both adapters.
    """
    return {"matches": priced.matches, "fine_cents": priced.fine_cents,
            "points": priced.points, "multiplier_bp": priced.multiplier_bp,
            "prior_count": priced.prior_count}


@_dc(frozen=True, slots=True, eq=True)
class CardAssessment:
    yellow_bans: int
    red_bans: int
    total_ban_matches: int
    fine_cents: int  # yellow-ban plus red-card fines
    yellows_remainder: int
    cards_to_next_ban: int


@_dc(frozen=True, eq=True, slots=True)
class SanctionRecord:
    team: str
    fine_cents: int  # fine imposed in this case
    matches_banned: int
    matches_served: int
    points_deducted: int


@_dc(slots=True, frozen=True, eq=True)
class TeamSanctionSummary:
    team: str  # aggregation key, as recorded
    fine_cents: int  # summed across the team's cases
    outstanding_matches: int
    points_deducted: int  # summed table deduction
    cases: int


@_dc(slots=True, eq=True, frozen=True)
class SanctionTotals:
    teams: tuple[TeamSanctionSummary, ...]
    total_fine_cents: int
    total_outstanding_matches: int
    total_points_deducted: int


# Published tariff: player offences carry matches, team offences carry points.
_TARIFF: dict[str, Tariff] = {
    "dissent": Tariff(matches=1, fine_cents=2_500, points=0),
    "abusive_language": Tariff(matches=2, fine_cents=5_000, points=0),
    "refusing_to_leave": Tariff(matches=2, fine_cents=7_500, points=0),
    "violent_conduct": Tariff(matches=3, fine_cents=15_000, points=0),
    "spitting": Tariff(matches=6, fine_cents=25_000, points=0),
    "discriminatory_abuse": Tariff(matches=10, fine_cents=50_000, points=0),
    "late_team_sheet": Tariff(matches=0, fine_cents=10_000, points=0),
    "ineligible_player": Tariff(matches=0, fine_cents=50_000, points=3),
    "crowd_disorder": Tariff(matches=0, fine_cents=60_000, points=3),
    "fielding_suspended_player": Tariff(matches=0, fine_cents=75_000, points=6),
    "team_walkoff": Tariff(matches=0, fine_cents=100_000, points=9),
    "match_fixing": Tariff(matches=38, fine_cents=250_000, points=12),}
_YELLOW_BAN_FINE_CENTS = 2_500
_RED_CARD_FINE_CENTS = 5_000


def _canonical(offence: str) -> str:
    """Normalise an offence label: trimmed, lower-cased, separators unified."""
    return "_".join(offence.strip().casefold().replace("-", " ").split())


def known_offences() -> tuple[str, ...]:
    """Every offence code in the tariff, sorted for stable display."""
    return tuple(sorted(_TARIFF))


def tariff_for(offence: str) -> Tariff:
    """Base tariff for ``offence``; unknown codes refuse, never default."""
    code = _canonical(offence)
    require_input(code in _TARIFF, "unknown_offence", f"offence {offence!r}")
    return _TARIFF[code]


def _scaled_fine(base_cents: int, multiplier_bp: int) -> int:
    """Scale a fine by basis points, rounding up so tiers never undercharge."""
    return -(-base_cents * multiplier_bp // 10_000)


def price_offence(offence: str, aggravating_bp: int = 0,
                  mitigating_bp: int = 0) -> PricedSanction:
    """Price one offence with aggravating/mitigating factors in basis points.

    The fine scales by ``10000 + aggravating - mitigating`` bp.  Match bans
    move one match per full 5000 bp either way but never below one match for
    a bannable offence, and never appear for a points-only team offence.
    Points rise one per full 10000 bp of aggravation; mitigation never
    restores points, because the table itself was distorted.
    """
    require_input(0 <= aggravating_bp <= 20_000, "invalid_aggravating_bp", f"{aggravating_bp}")
    require_input(0 <= mitigating_bp <= 9_000, "invalid_mitigating_bp", f"{mitigating_bp}")
    base = tariff_for(offence)
    multiplier = 10_000 + aggravating_bp - mitigating_bp
    matches = (0 if base.matches == 0 else
               max(1, base.matches + aggravating_bp // 5_000 - mitigating_bp // 5_000))
    points = base.points + (aggravating_bp // 10_000 if base.points else 0)
    return PricedSanction(_canonical(offence), matches,
                          _scaled_fine(base.fine_cents, multiplier), points, multiplier)


def repeat_escalation(offence: str, prior_offences_this_season: int) -> PricedSanction:
    """Escalate for repeats in one season: x1.5, x2, then x3 from the third.

    Each prior offence also adds one match (or one point for a points
    offence), capped at three extra, so a long record cannot run away.
    Priors from earlier seasons do not count; pass this season's count only.
    """
    require_input(0 <= prior_offences_this_season <= 20, "invalid_prior_count",
           f"{prior_offences_this_season}")
    tariff = tariff_for(offence)
    multiplier = (10_000 if prior_offences_this_season == 0
                  else 15_000 if prior_offences_this_season == 1
                  else 20_000 if prior_offences_this_season == 2 else 30_000)
    extra = min(prior_offences_this_season, 3)
    matches = tariff.matches + extra if tariff.matches else 0
    points = tariff.points + extra if tariff.points else 0
    fine = _scaled_fine(tariff.fine_cents, multiplier)
    return PricedSanction(_canonical(offence), matches, fine, points, multiplier,
                          prior_count=prior_offences_this_season)


def _check_card_inputs(yellows: int, yellow_threshold: int) -> None:
    """Shared bounds for card counts and the accumulation threshold."""
    require_input(0 <= yellows <= 200, "invalid_yellow_count", f"{yellows}")
    require_input(2 <= yellow_threshold <= 20, "invalid_yellow_threshold", f"{yellow_threshold}")


def assess_cards(yellows: int, reds: int, yellow_bans_served: int = 0,
                 yellow_threshold: int = 5) -> CardAssessment:
    """Card accumulation: every ``yellow_threshold`` yellows earns a ban.

    Each red is a one-match ban plus its fine; each outstanding yellow ban
    also carries a fine.  ``yellow_bans_served`` subtracts bans already
    served from those earned, and claiming more served than earned refuses.
    """
    _check_card_inputs(yellows, yellow_threshold)
    require_input(0 <= reds <= 50, "invalid_red_count", f"{reds}")
    earned = yellows // yellow_threshold
    require_input(0 <= yellow_bans_served <= earned, "served_exceeds_earned",
           f"served {yellow_bans_served} of {earned} earned")
    yellow_bans = earned - yellow_bans_served
    remainder = yellows % yellow_threshold
    fine = yellow_bans * _YELLOW_BAN_FINE_CENTS + reds * _RED_CARD_FINE_CENTS
    return CardAssessment(yellow_bans, reds, yellow_bans + reds, fine,
                          remainder, yellow_threshold - remainder)


def reset_yellow_cards(yellows: int, event: str, yellow_threshold: int = 5) -> int:
    """Yellow count after a reset event.

    A midseason amnesty clears a count below the ban threshold and leaves
    only the remainder at/above it (the earned ban still stands); playoff
    and season-end resets clear the count entirely.
    """
    _check_card_inputs(yellows, yellow_threshold=yellow_threshold)
    if event == "midseason_amnesty":
        return yellows % yellow_threshold if yellows >= yellow_threshold else 0
    require_input(event in ("playoff_start", "season_end"), "unknown_reset_event", f"{event!r}")
    return 0


def summarise_sanctions(records: tuple[SanctionRecord, ...]) -> SanctionTotals:
    """Aggregate decided sanctions per team, rows sorted by team name.

    Outstanding matches are banned minus served per record; served beyond
    the ban, negative amounts, or a blank team refuse rather than netting
    silently against another case.
    """
    totals: dict[str, list[int]] = {}
    for record in records:
        require_input(bool(record.team.strip()), "invalid_team_name", "blank team")
        require_input(record.fine_cents >= 0, "invalid_fine", f"{record.team}:{record.fine_cents}")
        require_input(record.matches_banned >= 0, "invalid_ban_length",
               f"{record.team}:{record.matches_banned}")
        require_input(0 <= record.matches_served <= record.matches_banned,
               "invalid_matches_served", f"{record.team}:{record.matches_served}")
        require_input(record.points_deducted >= 0, "invalid_points_deducted",
               f"{record.team}:{record.points_deducted}")
        row = totals.setdefault(record.team, [0, 0, 0, 0])
        row[0] += record.fine_cents
        row[1] += record.matches_banned - record.matches_served
        row[2] += record.points_deducted
        row[3] += 1
    teams = tuple(TeamSanctionSummary(team, *values)
                  for team, values in sorted(totals.items()))
    return SanctionTotals(teams, sum(t.fine_cents for t in teams),
                          sum(t.outstanding_matches for t in teams),
                          sum(t.points_deducted for t in teams))
