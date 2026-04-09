"""Refusal codes of the pathway/calendar engines stay unique.

Stable codes are the operator-facing contract; two engines
refusing under one code would make runbooks lie.  The scan
reads the engine sources, so a copied guard fails here.
"""

import re
from pathlib import Path

ENGINES = (
    "pathway_transition", "international_breaks", "callup_release",
    "pathway_parity", "squad_age_balance", "break_density",
    "pathway_coach_ratio", "dual_pathway_minutes", "break_return_load",
    "festival_rotation", "team_formation", "callup_club_impact",
    "youth_travel_burden", "education_clash", "egress_flow",
    "stewarding_ratio", "medical_cover", "floodlight_grid",
    "volunteer_shifts", "volunteer_hours", "volunteer_training",
    "volunteer_retention", "capacity_derating", "barrier_load",
    "pitch_surface", "incident_trend", "turnstile_throughput",
    "safety_certificate", "safeguarding_cover",
    "volunteer_recognition", "accessibility_provision",
    "evacuation_drill", "volunteer_expenses", "matchday_briefing",
    "academy_progression", "scholarship_terms", "minutes_guarantee",
    "education_hours", "rights_inventory", "rights_exclusivity",
    "media_rights_value", "hospitality_inventory",
    "academy_coach_licence", "academy_loan_minutes",
    "sponsor_activation", "retail_inventory", "academy_trials",
    "training_compensation", "rate_card", "sponsor_pipeline",
    "academy_welfare", "academy_release", "kit_supply",
    "matchday_revenue", "academy_scholarship_cost",
    "commercial_yield", "fan_membership", "consent_boards",
    "retention_schedule", "subject_access", "breach_notification",
    "data_minimisation", "processor_register",
    "privacy_training", "venue_energy", "water_use",
    "waste_diversion", "travel_emissions", "carbon_budget",
    "single_use_plastics", "fan_travel_mode", "venue_biodiversity",
    "photo_consent", "medical_data_access", "safeguarding_sharing",
    "archive_anonymisation", "sustainability_certification",
    "catering_sourcing", "pitch_chemicals", "floodlight_energy",
    "renewable_generation", "data_protection_impact",
    "sustainability_report",
)


def test_engine_refusal_codes_are_unique() -> None:
    root = Path(__file__).resolve().parent.parent / "src" / "seasonline"
    seen: dict[str, str] = {}
    for engine in ENGINES:
        text = (root / f"{engine}.py").read_text(encoding="utf-8")
        for code in re.findall(r'"([a-z][a-z0-9_]+)",', text):
            if code.endswith(("_negative", "_no_players", "_no_teams")) or \
                    ("_" in code and code.split("_")[0] in (
                        "transition", "break", "callup", "parity", "balance",
                        "density", "crowddensity", "ratio", "dual", "return", "festival",
                        "formation", "impact", "privacyimpact", "travel",
                        "youthtravel", "education", "egress",
                        "steward", "medical", "lux", "shift", "hours",
                        "training", "privacytraining", "retention",
                        "scheduleretention", "derating", "barrier",
                        "pitch", "trend", "gate", "certificate", "cover",
                        "recognition", "access", "accessibility", "drill",
                        "expense",
                        "briefing", "progression", "scholarship", "scholarcost",
                        "guarantee", "rights", "exclusivity", "media",
                        "hospitality", "licence", "loan", "activation",
                        "retail", "trial", "compensation", "rate",
                        "pipeline", "welfare", "release", "kit",
                        "revenue", "yield", "membership", "consent",
                        "retention", "scheduleretention", "access",
                        "accessibility", "breach",
                        "withdrawal",
                        "minimisation", "processor", "privacy",
                        "energy", "water", "waste", "carbon",
                        "plastic", "fan", "biodiversity", "photo",
                        "medical", "sharing", "archive",
                        "certification", "catering", "chemical",
                        "floodlight", "generation", "impact", "privacyimpact",
                        "report")):
                assert code not in seen, f"{code} in {engine} and {seen[code]}"
                seen[code] = engine
    assert len(seen) >= 180
