"""Live observation, reliability and pathway summary boards.

Reads the same panel facts as the progression boards; the
pathway summary adds one batched licence-document query.
Nothing here writes, and no board invents a stored mark.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board, verdict_count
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
    return season_board(season_id, as_of, officials=len(obs_board),
        rarely_observed=verdict_count(obs_board, "obs_verdict", "rarely_observed"),
        lines=board_lines(obs_board, ("official_id", "obs_official_id"),
            ("official", "obs_official"), ("completed", "obs_completed"),
            ("observed", "obs_observed"), ("observed_share_bp", "obs_observed_share_bp"),
            ("first_half_observed", "obs_first_half_observed"),
            ("second_half_observed", "obs_second_half_observed"), ("trend", "obs_trend"),
            ("modal_role", "obs_modal_role"), ("modal_role_share_bp", "obs_modal_role_share_bp"),
            ("tiers_covered", lambda row: list(row.obs_tiers_covered)), ("verdict", "obs_verdict")))


def season_official_reliability(repo: Repository, season_id: int, *, as_of: str,
                                late_confirm_days: int = 2) -> dict[str, object]:
    """Offer reliability and confirmation lead per official."""
    rel_facts = development_facts(repo, season_id, as_of=as_of)
    rel_board = reliability_lines(rel_facts, late_confirm_days=late_confirm_days)
    return season_board(season_id, as_of, officials=len(rel_board),
        unreliable=verdict_count(rel_board, "rel_verdict", "unreliable"),
        lines=board_lines(rel_board, ("official_id", "rel_official_id"),
            ("official", "rel_official"), ("offers", "rel_offers"), ("completed", "rel_completed"),
            ("declined", "rel_declined"), ("no_shows", "rel_no_shows"), ("pending", "rel_pending"),
            ("reliability_bp", "rel_reliability_bp"), ("decline_bp", "rel_decline_bp"),
            ("median_confirm_lead_days", "rel_median_confirm_lead_days"),
            ("late_confirmations", "rel_late_confirmations"), ("verdict", "rel_verdict"),
            ("blockers", lambda row: list(row.rel_blockers))))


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
    return season_board(season_id, as_of, officials=len(path_board),
        ready=verdict_count(path_board, "path_verdict", "ready"),
        blocked=verdict_count(path_board, "path_verdict", "blocked"),
        lines=board_lines(path_board, ("official_id", "path_official_id"),
            ("official", "path_official"), ("grade", "path_grade"),
            ("progression", "path_progression"), ("fatigue", "path_fatigue"),
            ("reliability", "path_reliability"), ("licence_days_left", "path_licence_days_left"),
            ("verdict", "path_verdict"), ("ok", "ok"),
            ("blockers", lambda row: list(row.blockers))))
