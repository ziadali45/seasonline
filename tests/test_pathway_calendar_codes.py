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
    "youth_travel_burden", "education_clash",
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
                        "density", "ratio", "dual", "return", "festival",
                        "formation", "impact", "travel", "education")):
                assert code not in seen, f"{code} in {engine} and {seen[code]}"
                seen[code] = engine
    assert len(seen) >= 40
