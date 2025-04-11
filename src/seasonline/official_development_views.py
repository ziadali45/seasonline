"""Live observation, reliability and pathway summary boards.

Reads the same panel facts as the progression boards; the
pathway summary adds one batched licence-document query.
Nothing here writes, and no board invents a stored mark.
"""

from __future__ import annotations

from seasonline.official_development import fatigue_lines, progression_lines
from seasonline.official_development_adapters import development_facts
from seasonline.official_development_boards import observation_lines, reliability_lines
from seasonline.official_pathway_summary import LicenceFact, pathway_lines
from seasonline.repository import Repository
from seasonline.timeutil import parse_date


def season_official_observation(repo: Repository, season_id: int, *, as_of: str,
                                min_observed_share_bp: int = 2000) -> dict[str, object]:
    """Observed-match trend and role consistency per official."""
    obs_facts = development_facts(repo, season_id, as_of=as_of)
    obs_board = observation_lines(obs_facts, min_observed_share_bp=min_observed_share_bp)
    return {"season_id": season_id, "as_of": as_of, "officials": len(obs_board),
            "rarely_observed": sum(1 for row in obs_board
                                   if row.obs_verdict == "rarely_observed"),
            "lines": [{"official_id": row.obs_official_id, "official": row.obs_official,
                       "completed": row.obs_completed, "observed": row.obs_observed,
                       "observed_share_bp": row.obs_observed_share_bp,
                       "first_half_observed": row.obs_first_half_observed,
                       "second_half_observed": row.obs_second_half_observed,
                       "trend": row.obs_trend, "modal_role": row.obs_modal_role,
                       "modal_role_share_bp": row.obs_modal_role_share_bp,
                       "tiers_covered": list(row.obs_tiers_covered),
                       "verdict": row.obs_verdict} for row in obs_board]}


def season_official_reliability(repo: Repository, season_id: int, *, as_of: str,
                                late_confirm_days: int = 2) -> dict[str, object]:
    """Offer reliability and confirmation lead per official."""
    rel_facts = development_facts(repo, season_id, as_of=as_of)
    rel_board = reliability_lines(rel_facts, late_confirm_days=late_confirm_days)
    return {"season_id": season_id, "as_of": as_of, "officials": len(rel_board),
            "unreliable": sum(1 for row in rel_board if row.rel_verdict == "unreliable"),
            "lines": [{"official_id": row.rel_official_id, "official": row.rel_official,
                       "offers": row.rel_offers, "completed": row.rel_completed,
                       "declined": row.rel_declined, "no_shows": row.rel_no_shows,
                       "pending": row.rel_pending, "reliability_bp": row.rel_reliability_bp,
                       "decline_bp": row.rel_decline_bp,
                       "median_confirm_lead_days": row.rel_median_confirm_lead_days,
                       "late_confirmations": row.rel_late_confirmations,
                       "verdict": row.rel_verdict, "blockers": list(row.rel_blockers)}
                      for row in rel_board]}


def season_official_pathway(repo: Repository, season_id: int, *, as_of: str,
                            licence_warn_days: int = 30) -> dict[str, object]:
    """Pathway blockers summary per official at ``as_of``.

    Licence expiry is the latest live licence document per
    official; an official with none is named by the summary
    engine, never passed over.
    """
    path_facts = development_facts(repo, season_id, as_of=as_of)
    path_day = parse_date(as_of, field="as_of")  # pathway reading day
    path_licences = {int(licence_row["owner_id"]): parse_date(
                         str(licence_row["expires_on"]), field="expires_on")
                     for licence_row in repo.store.query(
                         "SELECT owner_id, MAX(expires_on) AS expires_on FROM documents"
                         " WHERE owner_type = 'official' AND document_type = 'licence'"
                         " AND status IN ('valid','expiring') AND expires_on IS NOT NULL"
                         " GROUP BY owner_id", ())}
    path_board = pathway_lines(progression_lines(path_facts),
        fatigue_lines(path_facts, as_of=path_day),
        reliability_lines(path_facts),
        tuple(LicenceFact(fact.dev_official_id, path_licences.get(fact.dev_official_id))
              for fact in path_facts),
        as_of=path_day, licence_warn_days=licence_warn_days)
    return {"season_id": season_id, "as_of": as_of, "officials": len(path_board),
            "ready": sum(1 for row in path_board if row.path_verdict == "ready"),
            "blocked": sum(1 for row in path_board if row.path_verdict == "blocked"),
            "lines": [{"official_id": row.path_official_id, "official": row.path_official,
                       "grade": row.path_grade, "progression": row.path_progression,
                       "fatigue": row.path_fatigue, "reliability": row.path_reliability,
                       "licence_days_left": row.path_licence_days_left,
                       "verdict": row.path_verdict, "ok": row.ok,
                       "blockers": list(row.blockers)} for row in path_board]}
