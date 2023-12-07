"""Operations planning: awards, kit, incidents, campaigns.  Pure functions
over caller values: exact basis points/cents, explicit instants, typed refusals.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import NamedTuple

from seasonline.errors import InputError


class RankedNominee(NamedTuple):
    nominee_id: str
    total_basis_points: int
    counted_ballots: int
    excluded_ballots: int
    rank: int
    tied: bool

class ReplacementForecast(NamedTuple):
    item_id: str
    seasons_until_replacement: int
    urgency: str

class KitPlan(NamedTuple):
    allocations: tuple[tuple[str, int, int], ...]
    reserve_held: int
    unallocated: int

class Escalation(NamedTuple):
    level: int
    response_deadline_hours: int
    notify: tuple[str, ...]
    review_required: bool

class AudiencePlan(NamedTuple):
    members: tuple[tuple[str, str], ...]
    duplicates_removed: int
    kept_by_segment: tuple[tuple[str, int], ...]

class Reminder(NamedTuple):
    offset_hours: int
    send_at: datetime
    shifted_for_quiet: bool

def _ops_bad(flag: bool, code: str, message: str) -> None:
    if flag:
        raise InputError(code, message)

def weighted_total_bp(scores_bp: Mapping[str, int], weights_bp: Mapping[str, int]) -> int:
    """Weighted score in basis points, floored once at the final division.
    """
    _ops_bad(any(w <= 0 for w in weights_bp.values()), "award_weight_positive", "weight <= 0")
    _ops_bad(sum(weights_bp.values()) != 10_000, "award_weights_sum", "weights must sum 10000")
    _ops_bad(set(scores_bp) != set(weights_bp), "award_criteria_mismatch", "criteria mismatch")
    _ops_bad(any(not 0 <= s <= 10_000 for s in scores_bp.values()), "award_score_range", "0..10000")
    return sum(scores_bp[name] * weights_bp[name] for name in weights_bp) // 10_000

def rank_award(ballots: Sequence[tuple[str, str, Mapping[str, int]]],
               weights_bp: Mapping[str, int],
               conflicts: Sequence[tuple[str, str]] = ()) -> tuple[RankedNominee, ...]:
    """Rank by mean counted ballot, conflicted judges excluded; equal means
    share a competition rank (1, 2, 2, 4), flagged tied, ordered by nominee id.
    """
    _ops_bad(not ballots, "award_ballots_empty", "at least one ballot is required")
    pairs = [(judge, nominee) for judge, nominee, _ in ballots]
    _ops_bad(len(set(pairs)) != len(pairs), "award_ballot_duplicate", "duplicate ballot")
    _ops_bad(len(set(conflicts)) != len(conflicts), "award_conflict_duplicate", "dup conflict")
    conflicted = set(conflicts)
    totals: dict[str, list[int]] = {nominee: [] for _, nominee in pairs}
    for judge, nominee, scores in ballots:
        if (judge, nominee) not in conflicted:
            totals[nominee].append(weighted_total_bp(scores, weights_bp))
    excluded = {n: sum(1 for j, m in pairs if m == n and (j, n) in conflicted) for n in totals}
    unjudged = sorted(name for name, values in totals.items() if not values)
    _ops_bad(bool(unjudged), "award_nominee_unjudged", f"all conflicted: {unjudged[:1]}")
    means = sorted(((name, sum(v) // len(v)) for name, v in totals.items()),
                   key=lambda item: (-item[1], item[0]))
    return tuple(RankedNominee(nominee, mean, len(totals[nominee]), excluded[nominee],
                 1 + sum(1 for _, o in means if o > mean),
                 sum(1 for _, o in means if o == mean) > 1) for nominee, mean in means)

def shortlist_cut(scored: Sequence[tuple[str, int]],
                  places: int) -> tuple[tuple[str, int, int], ...]:
    """Take ``places`` as (nominee, total_bp, rank), extending over ties at the cut.
    """
    _ops_bad(places < 1, "shortlist_places", "shortlist places must be at least 1")
    _ops_bad(not scored, "shortlist_empty", "at least one scored nominee is required")
    names = [name for name, _ in scored]
    _ops_bad(len(set(names)) != len(names), "shortlist_duplicate", "nominee listed twice")
    _ops_bad(any(not 0 <= t <= 10_000 for _, t in scored), "shortlist_score_range", "0..10000bp")
    ordered = sorted(scored, key=lambda item: (-item[1], item[0]))
    cut_score = ordered[min(places, len(ordered)) - 1][1]
    chosen = [item for item in ordered if item[1] >= cut_score]
    return tuple((nominee, total, 1 + sum(1 for _, o in chosen if o > total))
                 for nominee, total in chosen)

def kit_book_value_cents(cost_cents: int, salvage_cents: int, life_seasons: int,
                         seasons_used: int) -> int:
    """Straight-line book value; cumulative flooring lands exactly on salvage.
    """
    _ops_bad(cost_cents <= 0, "kit_cost", "kit cost must be positive cents")
    _ops_bad(not 0 <= salvage_cents <= cost_cents, "kit_salvage", "salvage outside 0..cost")
    _ops_bad(life_seasons < 1, "kit_life", "kit life must be at least one season")
    _ops_bad(seasons_used < 0, "kit_age", "seasons used must not be negative")
    if seasons_used >= life_seasons:
        return salvage_cents
    return cost_cents - (cost_cents - salvage_cents) * seasons_used // life_seasons

def kit_replacement_forecast(
        items: Sequence[tuple[str, int, int, int]]) -> tuple[ReplacementForecast, ...]:
    """Forecast from (item_id, age, life, condition 0..100), soonest first.
    Condition caps remaining seasons in bands 76-100:4, 51-75:3, 26-50:2, 1-25:1, 0:0.
    """
    ids = [item[0] for item in items]
    _ops_bad(len(set(ids)) != len(ids), "kit_item_duplicate", "kit item listed twice")
    _ops_bad(any(age < 0 for _, age, _, _ in items), "kit_item_age", "negative item age")
    _ops_bad(any(life < 1 for _, _, life, _ in items), "kit_item_life", "life below 1 season")
    _ops_bad(any(not 0 <= c <= 100 for _, _, _, c in items), "kit_condition_range", "0..100")
    labels = ("immediate", "next_season", "plan", "monitor")
    forecasts = [ReplacementForecast(item_id, until := min(max(life - age, 0),
                 (condition + 24) // 25), labels[min(until, 3)])
                 for item_id, age, life, condition in items]
    return tuple(sorted(forecasts, key=lambda e: (e.seasons_until_replacement, e.item_id)))

def allocate_kit(stock_units: int, roster_sizes: Mapping[str, int],
                 reserve_units: int = 0) -> KitPlan:
    """Share stock by roster, largest remainder, reserve held first; allocations
    are (team_id, roster_size, units), capped at one per player, surplus unallocated.
    """
    _ops_bad(stock_units < 0, "kit_stock_negative", "stock units must not be negative")
    _ops_bad(reserve_units < 0, "kit_reserve_negative", "reserve must not be negative")
    _ops_bad(reserve_units > stock_units, "kit_reserve_exceeds_stock", "reserve above stock")
    _ops_bad(any(r < 0 for r in roster_sizes.values()), "kit_roster_negative", "roster < 0")
    total_roster = sum(roster_sizes.values())
    _ops_bad(total_roster == 0, "kit_roster_total", "combined rosters must not be empty")
    available = stock_units - reserve_units
    if available >= total_roster:
        units, surplus = dict(roster_sizes), available - total_roster
    if available < total_roster:
        units = {t: available * r // total_roster for t, r in roster_sizes.items()}
        remainders = {t: available * r % total_roster for t, r in roster_sizes.items()}
        order = sorted(roster_sizes, key=lambda t: (-remainders[t], -roster_sizes[t], t))
        for team in order[:available - sum(units.values())]:
            units[team] += 1
        surplus = 0
    allocations = tuple((t, roster_sizes[t], units[t]) for t in sorted(roster_sizes))
    return KitPlan(allocations, reserve_units, surplus)

_NOTIFY: tuple[tuple[str, ...], ...] = (("duty_officer",), ("duty_officer", "team_lead"),
    ("duty_officer", "team_lead", "league_secretary"),
    ("duty_officer", "team_lead", "league_secretary", "operations_manager"),
    ("duty_officer", "team_lead", "league_secretary", "operations_manager", "league_chair"))

def incident_escalation(severity: int, prior_count: int, *,
                        vulnerable_involved: bool = False) -> Escalation:
    """Severity x recurrence matrix (bumps +1/+2/+3 for 1/2-3/4+ priors, +1 if
    vulnerable, capped at level 5); safeguarding joins notify from level 3.
    """
    _ops_bad(not 1 <= severity <= 5, "incident_severity_range", "severity must lie in 1..5")
    _ops_bad(prior_count < 0, "incident_prior_negative", "prior count below zero")
    bump = 0 if prior_count == 0 else 1 if prior_count == 1 else 2 if prior_count <= 3 else 3
    level = min(5, severity + bump + (1 if vulnerable_involved else 0))
    notify = _NOTIFY[level - 1]
    if vulnerable_involved and level >= 3:
        notify = (*notify, "safeguarding_lead")
    return Escalation(level, (72, 48, 24, 8, 2)[level - 1], notify,
                      level >= 4 or prior_count >= 3)

def deduplicate_audience(segments: Mapping[str, Sequence[str]]) -> AudiencePlan:
    """Merge campaign segments; the first segment claiming a recipient wins.
    """
    seen: set[str] = set()
    members: list[tuple[str, str]] = []
    kept: dict[str, int] = {}
    for segment, recipients in segments.items():
        kept[segment] = 0
        for recipient in recipients:
            _ops_bad(not recipient.strip(), "audience_recipient_blank", "blank recipient id")
            if recipient not in seen:
                seen.add(recipient)
                members.append((recipient, segment))
                kept[segment] += 1
    _ops_bad(not members, "audience_empty", "segments contain no recipients at all")
    dropped = sum(len(r) for r in segments.values()) - len(members)
    return AudiencePlan(tuple(members), dropped, tuple(kept.items()))

def _check_quiet(quiet_start: int, quiet_end: int) -> None:
    _ops_bad(not 0 <= quiet_start <= 23 or not 0 <= quiet_end <= 23, "campaign_quiet_hour", "0..23")
    _ops_bad(quiet_start == quiet_end, "campaign_quiet_span", "quiet span is empty")

def _in_quiet(hour: int, quiet_start: int, quiet_end: int) -> bool:
    return (quiet_start <= hour < quiet_end if quiet_start < quiet_end
            else hour >= quiet_start or hour < quiet_end)

def _after_quiet(moment: datetime, quiet_start: int, quiet_end: int) -> datetime:
    if not _in_quiet(moment.hour, quiet_start, quiet_end):
        return moment
    candidate = moment.replace(hour=quiet_end, minute=0, second=0, microsecond=0)
    return candidate + timedelta(days=1) if candidate <= moment else candidate

def _before_quiet(moment: datetime, quiet_start: int, quiet_end: int) -> datetime:
    if not _in_quiet(moment.hour, quiet_start, quiet_end):
        return moment
    began = moment.replace(hour=quiet_start, minute=0, second=0, microsecond=0)
    return began - timedelta(hours=1, days=1 if began > moment else 0)

def send_window_plan(first_send: datetime, message_count: int, *, min_gap_hours: int,
                     quiet_start: int = 22, quiet_end: int = 7) -> tuple[datetime, ...]:
    """Space sends by a minimum gap, pushing any landing in quiet hours out.
    """
    _ops_bad(first_send.tzinfo is None or first_send.utcoffset() is None, "campaign_send_naive",
             "first send must carry a timezone")
    _ops_bad(not 1 <= message_count <= 52, "campaign_message_count", "count must lie in 1..52")
    _ops_bad(not 1 <= min_gap_hours <= 168, "campaign_gap_hours", "gap must lie in 1..168h")
    _check_quiet(quiet_start, quiet_end)
    current = _after_quiet(first_send, quiet_start, quiet_end)
    plan = [current]
    for _ in range(message_count - 1):
        plan.append(current := _after_quiet(current + timedelta(hours=min_gap_hours),
                                            quiet_start, quiet_end))
    return tuple(plan)

def reminder_cadence(fixture_at: datetime, offsets_hours: Sequence[int], *,
                     quiet_start: int = 22, quiet_end: int = 7) -> tuple[Reminder, ...]:
    """Reminders before a fixture, earliest first; any landing in quiet hours
    moves back to the last allowed hour before quiet began, never sent late.
    """
    _ops_bad(fixture_at.tzinfo is None or fixture_at.utcoffset() is None, "reminder_fixture_naive",
             "fixture time must carry a timezone")
    _ops_bad(len(set(offsets_hours)) != len(offsets_hours), "reminder_offset_duplicate", "dup")
    _ops_bad(any(not 1 <= o <= 720 for o in offsets_hours), "reminder_offset_range", "1..720h")
    _check_quiet(quiet_start, quiet_end)
    return tuple(Reminder(offset, send_at := _before_quiet(
        raw := fixture_at - timedelta(hours=offset), quiet_start, quiet_end), send_at != raw)
        for offset in sorted(offsets_hours, reverse=True))
