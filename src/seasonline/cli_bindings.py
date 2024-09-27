"""Bound verb table: handler key to domain function, declared once.

Split from ``cli_handlers`` so the binding rows (one per domain verb)
live apart from the hand-written special handlers; ``cli_handlers``
joins both into the dispatch table and re-exports this table for the
binding audit.  The key is spelled once here, so a renamed verb
cannot bind under a stale key in one place and dispatch under
another.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from seasonline import (
    competition_adapters,
    congestion_adapters,
    cup_adapters,
    domain_calendar,
    domain_eligibility,
    domain_results,
    domain_scheduling,
    domain_season,
    domain_standings,
    eligibility_census,
    eligibility_followthrough,
    eligibility_reporting,
    fees_closeout,
    fees_concentration,
    fees_horizon,
    fees_reporting,
    loan_adapters,
    matchday_reporting,
    matchday_scoring,
    movement_adapters,
    official_adapters,
    pathway_adapters,
    season_forecast,
    season_milestones,
    season_reporting,
    season_rollover_adapters,
    transfer_adapters,
    transfer_terms_adapters,
    youth_adapters,
)
from seasonline.cli_bindings_operations import OPERATIONS_BOUND_TABLE

# Bound verbs declared once as (handler key, domain function) rows; the
# key is spelled once, so a renamed verb cannot bind under a stale key
# in one place and dispatch under another.  Hand-written handlers below
# keep the result-wrapping shapes a plain binding cannot express.
BOUND_TABLE: tuple[tuple[str, Callable[..., Any]], ...] = (
    ("player_register", domain_eligibility.register_player),
    ("registration_decide", domain_eligibility.decide_registration),
    ("registration_release", domain_eligibility.release_player), ("registration_reinstate",
     eligibility_followthrough.reinstate_registration), ("team_squad", domain_eligibility.squad),
    ("team_roster_status", domain_eligibility.roster_status),
    ("season_phase", domain_season.season_phase), ("season_advance", domain_season.advance_season),
    ("season_archive", domain_season.archive_season),
    ("season_timeline", domain_season.season_timeline),
    ("season_fees", fees_closeout.season_fees_closeout),
    ("season_pace", season_reporting.season_pace),
    ("division_forecast", season_forecast.division_forecast),
    ("season_milestones", season_milestones.season_milestones),
    ("season_congestion", competition_adapters.season_congestion),
    ("season_weekly_load", congestion_adapters.season_weekly_load),
    ("season_congestion_risk", congestion_adapters.season_congestion_risk),
    ("season_official_double_duty", congestion_adapters.season_official_double_duty),
    ("season_cup_displacement", competition_adapters.season_cup_displacement),
    ("season_cup_entry", cup_adapters.season_cup_entry),
    ("season_cup_pots", cup_adapters.season_cup_pots),
    ("division_movement", movement_adapters.division_movement),
    ("season_composition", movement_adapters.season_composition), ("division_promotion_playoff",
     movement_adapters.division_promotion_playoff),
    ("season_cup_groups", cup_adapters.season_cup_groups),
    ("season_cup_calendar", competition_adapters.season_cup_calendar),
    ("season_youth_pathway", youth_adapters.season_youth_pathway), ("season_dual_registration",
     youth_adapters.season_dual_registration),
    ("season_transfer_window", transfer_adapters.season_transfer_window),
    ("player_free_agent_check", transfer_adapters.player_free_agent_check),
    ("team_loan_board", loan_adapters.team_loan_board),
    ("team_emergency_loan", loan_adapters.team_emergency_loan),
    ("transfer_recall_check", loan_adapters.transfer_recall_check), ("season_goalkeeper_cover",
     loan_adapters.season_goalkeeper_cover),
    ("season_recall_queue", loan_adapters.season_recall_queue),
    ("team_loan_cover", loan_adapters.team_loan_cover), ("team_emergency_candidates",
     loan_adapters.team_emergency_candidates),
    ("transfer_recall_impact", loan_adapters.transfer_recall_impact),
    ("transfer_package", transfer_terms_adapters.transfer_package_board),
    ("player_appearance_bonus", transfer_terms_adapters.player_appearance_bonus),
    ("team_loan_terms", transfer_terms_adapters.team_loan_terms),
    ("transfer_sell_on", transfer_adapters.transfer_sell_on),
    ("transfer_buy_back", transfer_adapters.transfer_buy_back), ("player_training_compensation",
     transfer_adapters.player_training_compensation),
    ("season_deadline_queue", transfer_adapters.season_deadline_queue),
    ("transfer_deadline_extension", transfer_adapters.transfer_deadline_extension),
    ("team_registration_impact", transfer_adapters.team_registration_impact),
    ("season_exam_blackout", youth_adapters.season_exam_blackout), ("season_official_assessment",
     official_adapters.season_official_assessment),
    ("season_rollover_plan", season_rollover_adapters.season_rollover),
    ("season_handover_readiness", season_rollover_adapters.season_handover_readiness),
    ("season_archive_compare", season_rollover_adapters.season_archive_compare),
    ("league_record_book", season_rollover_adapters.league_record_book),
    ("season_seeding", season_rollover_adapters.season_seeding),
    ("team_homegrown_credits", pathway_adapters.team_homegrown_credits),
    ("team_reserve_callup", pathway_adapters.team_reserve_callup),
    ("matchday_board", matchday_reporting.matchday_board),
    ("matchday_scoring", matchday_scoring.matchday_scoring),
    ("fees_collection", fees_reporting.season_collection),
    ("fees_concentration", fees_concentration.season_payer_concentration),
    ("fees_due_horizon", fees_horizon.season_due_horizon),
    ("season_expiry_horizon", eligibility_reporting.season_expiry_horizon),
    ("division_census", eligibility_census.division_census),
    ("team_workload", matchday_scoring.team_workload),
    ("fixture_schedule", domain_scheduling.schedule_fixture),
    ("division_round_robin", domain_calendar.generate_round_robin),
    ("fixture_postpone", domain_scheduling.postpone_fixture),
    ("fixture_reschedule", domain_scheduling.reschedule_fixture),
    ("fixture_cancel", domain_scheduling.cancel_fixture),
    ("result_record", domain_results.record_result), ("event_record", domain_results.record_event),
    ("result_verify", domain_results.verify_result),
    ("result_dispute", domain_results.dispute_result), ("result_void", domain_results.void_result),
    ("fixture_forfeit", domain_results.forfeit_fixture),
    ("fixture_abandon", domain_results.abandon_fixture), ("standings", domain_standings.standings),
    ("team_form", domain_standings.team_form), *OPERATIONS_BOUND_TABLE,
)
