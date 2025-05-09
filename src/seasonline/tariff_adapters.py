"""Live tariff boards: consistency and appeal deviation over cases.

Decided and appealed cases of a season are read in two batched
queries -- cases with their division and ban, appeals with their
outcome -- and judged by ``tariff_consistency``.  An upheld
appeal waives the fine in the write path, so its standing fine
after appeal is zero; rejected and withdrawn appeals leave the
decided fine standing.  Cases naming offence codes outside the
published tariff (``other``, ``second-yellow``) cannot be priced
against it and are counted as unpriced rather than silently
dropped or forced into a tariff row.  Nothing here writes.
"""

from __future__ import annotations

import json

from seasonline.board_shapes import season_board, verdict_count
from seasonline.discipline_tariff import known_offences
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import CASE_FIXTURE_LEFT_JOIN
from seasonline.tariff_consistency import (
    DecidedSanction,
    appeal_deviation_lines,
    division_appeal_lines,
    division_tariff_lines,
    fine_collection_lines,
    offence_consistency_lines,
    offence_division_matrix,
    tariff_summary,
)
from seasonline.tariff_severity import (
    division_severity_lines,
    offence_severity_lines,
)


def _season_decided_cases(repo: Repository, season_id: int) -> tuple[list[DecidedSanction], int]:
    """Priced decided sanctions of a season, plus unpriced count."""
    repo.get("season", season_id)
    tariff_rows = repo.store.query("SELECT c.id AS case_id, c.offence, c.fine_cents,"
        " c.points_deducted,"
        " COALESCE(td.name, fd.name, 'No division') AS division,"
        " COALESCE((SELECT MAX(s.matches_banned) FROM suspensions s"
        "  WHERE s.case_id = c.id), 0) AS matches_banned"
        " FROM discipline_cases c"
        " LEFT JOIN teams t ON t.id = c.team_id"
        " LEFT JOIN divisions td ON td.id = t.division_id" + CASE_FIXTURE_LEFT_JOIN +
        " LEFT JOIN divisions fd ON fd.id = f.division_id"
        " WHERE c.status IN ('decided', 'appealed')"
        " AND COALESCE(td.season_id, fd.season_id) = ?"
        " ORDER BY c.id", (season_id,))
    tariff_known = set(known_offences())
    tariff_cases: list[DecidedSanction] = []
    tariff_unpriced = 0
    for tariff_row in tariff_rows:
        tariff_offence = str(tariff_row["offence"]).replace("-", "_")
        if tariff_offence not in tariff_known:
            tariff_unpriced += 1
            continue  # outside the published tariff; counted, not priced
        tariff_cases.append(DecidedSanction(decided_case_id=int(tariff_row["case_id"]),
            decided_offence=tariff_offence, decided_division=str(tariff_row["division"]),
            decided_fine_cents=int(tariff_row["fine_cents"] or 0),
            decided_matches_banned=int(tariff_row["matches_banned"] or 0),
            decided_points_deducted=int(tariff_row["points_deducted"] or 0)))
    return tariff_cases, tariff_unpriced


def season_tariff_consistency(repo: Repository, season_id: int, *, spread_tolerance_bp: int = 2500
                              ) -> dict[str, object]:
    """Same-offence sanction spread across the season's divisions."""
    consistency_cases, consistency_unpriced = _season_decided_cases(repo, season_id)
    if not consistency_cases:
        raise RefusalError("tariff_consistency_no_cases",
            f"season {season_id} has no priced decided cases")
    consistency_lines = offence_consistency_lines(
        consistency_cases, spread_tolerance_bp=spread_tolerance_bp)
    return season_board(season_id, None, spread_tolerance_basis_points=spread_tolerance_bp,
        decided_cases=len(consistency_cases), unpriced_cases=consistency_unpriced,
        summary=_tariff_summary_row(consistency_cases, spread_tolerance_bp),
        fine_collection=_fine_collection_rows(repo, consistency_cases),
        inconsistent_offences=verdict_count(consistency_lines,
                                            "consistency_verdict", "inconsistent"),
        offences=[{
                "offence": row.consistency_offence, "cases": row.consistency_cases,
                "divisions": list(row.consistency_divisions),
                "tariff_fine_cents": row.consistency_tariff_fine_cents,
                "min_fine_cents": row.consistency_min_fine_cents,
                "max_fine_cents": row.consistency_max_fine_cents,
                "mean_fine_cents": row.consistency_mean_fine_cents, "fine_spread_basis_points":
                    row.consistency_fine_spread_basis_points,
                "ban_spread": row.consistency_ban_spread,
                "points_spread": row.consistency_points_spread, "verdict": row.consistency_verdict}
                for row in consistency_lines],
        divisions=[{
                "division": row.division_name, "cases": row.division_cases,
                "mean_deviation_basis_points": row.division_mean_deviation_basis_points,
                "above_tariff": row.division_above_tariff,
                "below_tariff": row.division_below_tariff, "at_tariff": row.division_at_tariff,
                "worst_deviation_basis_points":
                    row.division_worst_deviation_basis_points, "verdict": row.division_verdict}
                for row in division_tariff_lines(consistency_cases)],
        matrix=[{
                "offence": row.cell_offence, "division": row.cell_division, "cases": row.cell_cases,
                "mean_fine_cents": row.cell_mean_fine_cents, "mean_deviation_basis_points":
                    row.cell_mean_deviation_basis_points,
                "mean_ban_matches": row.cell_mean_ban_matches, "verdict": row.cell_verdict}
                for row in offence_division_matrix(consistency_cases)],
        severity=[{"division": row.severity_division,
                          "cases": row.severity_cases,
                          "fines_cents": row.severity_fines_cents,
                          "ban_matches": row.severity_ban_matches,
                          "points_deducted": row.severity_points_deducted,
                          "mean_deviation_basis_points": row.severity_mean_deviation_basis_points,
                          "index": row.severity_index,
                          "verdict": row.severity_verdict}
                         for row in division_severity_lines(
                             consistency_cases)],
        offence_severity=[{
                "offence": row.offencesev_offence,
                "cases": row.offencesev_cases,
                "divisions": list(row.offencesev_divisions),
                "fines_cents": row.offencesev_fines_cents,
                "ban_matches": row.offencesev_ban_matches,
                "points_deducted": row.offencesev_points_deducted,
                "mean_deviation_basis_points":
                    row.offencesev_mean_deviation_basis_points,
                "verdict": row.offencesev_verdict}
                for row in offence_severity_lines(consistency_cases)])


def _fine_collection_rows(repo: Repository,
        cases: list[DecidedSanction]) -> list[dict[str, object]]:
    """Fine collection per offence for the season's decided cases.

    Fine rows link to cases; paid and waived read the fine
    status, imposed reads the amount.  Cases whose offence is
    outside the tariff were already counted unpriced and their
    fines stay out of this board for the same reason.
    """
    collection_case_ids = [case.decided_case_id for case in cases]
    collection_offences = {case.decided_case_id: case.decided_offence
                           for case in cases}
    collection_rows = repo.store.query("SELECT case_id, amount_cents, status FROM fines"
        " WHERE case_id IN (SELECT value FROM json_each(?))"
        " ORDER BY id", (json.dumps(collection_case_ids),))
    collection_fines = [(collection_offences[int(row["case_id"])],
         int(row["amount_cents"]), int(row["amount_cents"]) if row["status"] == "paid" else 0,
         int(row["amount_cents"])
         if row["status"] in ("waived", "overturned") else 0)
        for row in collection_rows
        if int(row["case_id"]) in collection_offences]
    if not collection_fines:
        return []
    return [{"offence": row.collection_offence, "cases": row.collection_cases,
             "imposed_cents": row.collection_imposed_cents, "paid_cents": row.collection_paid_cents,
             "waived_cents": row.collection_waived_cents,
             "outstanding_cents": row.collection_outstanding_cents, "collected_basis_points":
                 row.collection_collected_basis_points, "verdict": row.collection_verdict}
            for row in fine_collection_lines(collection_fines)]


def _tariff_summary_row(cases: list[DecidedSanction],
                        spread_tolerance_bp: int) -> dict[str, object]:
    """Tariff season summary as a plain board row."""
    summary = tariff_summary(cases, spread_tolerance_bp=spread_tolerance_bp)
    return {"cases": summary.tariffsummary_cases, "offences": summary.tariffsummary_offences,
            "divisions": summary.tariffsummary_divisions, "inconsistent_offences":
                summary.tariffsummary_inconsistent_offences,
            "harsh_divisions": summary.tariffsummary_harsh_divisions,
            "lenient_divisions": summary.tariffsummary_lenient_divisions,
            "worst_offence": summary.tariffsummary_worst_offence, "worst_spread_basis_points":
                summary.tariffsummary_worst_spread_basis_points,
            "verdict": summary.tariffsummary_verdict}


def season_appeal_deviations(repo: Repository, season_id: int) -> dict[str, object]:
    """Appeal outcomes against tariff deviation for the season."""
    deviation_cases, deviation_unpriced = _season_decided_cases(repo, season_id)
    if not deviation_cases:
        raise RefusalError("appeal_deviations_no_cases",
            f"season {season_id} has no priced decided cases")
    deviation_by_id = {case.decided_case_id: case
                       for case in deviation_cases}
    deviation_rows = repo.store.query("SELECT case_id, status FROM appeals"
        " WHERE status IN ('upheld', 'rejected', 'withdrawn')"
        " ORDER BY id", ())
    deviation_appeals = [(int(row["case_id"]), str(row["status"]), 0 if row["status"] == "upheld"
         else deviation_by_id[int(row["case_id"])].decided_fine_cents)
        for row in deviation_rows if int(row["case_id"]) in deviation_by_id]
    if not deviation_appeals:
        raise RefusalError("appeal_deviations_no_appeals",
            f"season {season_id} has no decided appeals on priced cases")
    deviation_lines = appeal_deviation_lines(deviation_cases, deviation_appeals)
    return season_board(season_id, None, appeals=len(deviation_lines),
        unpriced_cases=deviation_unpriced,
        still_deviant=verdict_count(deviation_lines, "deviation_verdict", "still_deviant"),
        deviations=[{
                "case_id": row.deviation_case_id, "offence": row.deviation_offence,
                "division": row.deviation_division, "outcome": row.deviation_outcome,
                "fine_before_cents": row.deviation_fine_before_cents,
                "fine_after_cents": row.deviation_fine_after_cents,
                "tariff_fine_cents": row.deviation_tariff_fine_cents,
                "before_basis_points": row.deviation_before_basis_points,
                "after_basis_points": row.deviation_after_basis_points,
                "verdict": row.deviation_verdict}
                for row in deviation_lines],
        divisions=[{
                "division": row.appealdivision_name, "appeals": row.appealdivision_appeals,
                "upheld": row.appealdivision_upheld, "rejected": row.appealdivision_rejected,
                "withdrawn": row.appealdivision_withdrawn, "upheld_basis_points":
                    row.appealdivision_upheld_basis_points,
                "corrected": row.appealdivision_corrected,
                "still_deviant": row.appealdivision_still_deviant,
                "verdict": row.appealdivision_verdict}
                for row in division_appeal_lines(deviation_lines)])
