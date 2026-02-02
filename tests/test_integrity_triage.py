"""Integrity triage queue: exact scores over cases and flags."""

from dataclasses import replace

from seasonline.integrity_triage import TriageFact, triage_lines
from tests.factories import refusal_batch


def test_triage_lines_score_and_order_exactly() -> None:
    watch_board = triage_lines((
        TriageFact("discipline_case", "case:7", "Alpha", 5, 21, "hearing",
                   ("violent-conduct",)),
        TriageFact("result_pattern", "fixture:3", "Alpha v Beta", 7, 0,
                   "flagged", ("blowout",)),
        TriageFact("incident", "incident:2", "North Ground", 1, 70, "closed"),
        TriageFact("conflict", "official:1", "Ref One", 2, 7, "flagged",
                   ("affiliated_appointment",)),
    ))
    assert [row.tri_ref for row in watch_board] == [
        "fixture:3", "case:7", "official:1", "incident:2"]
    assert [row.tri_score for row in watch_board] == [80, 63, 31, 20]
    assert [row.tri_verdict for row in watch_board] == [
        "urgent", "urgent", "review", "monitor"]


def test_triage_lines_refuse_malformed_facts() -> None:
    watch_fact = TriageFact("incident", "incident:1", "Alpha", 2)
    with refusal_batch("triage_lines_refuse_malformed_facts") as case:
        case('watch_triage_empty', lambda: triage_lines(()))
        case("watch_triage_scores",
         lambda: triage_lines((watch_fact,), urgent_score=10, review_score=20))
        case("watch_triage_kind",
         lambda: triage_lines((replace(watch_fact, tri_kind="rumour"),)))
        case("watch_triage_names",
         lambda: triage_lines((replace(watch_fact, tri_ref=" "),)))
        case("watch_triage_duplicate", lambda: triage_lines((watch_fact, watch_fact)))
        case('watch_triage_severity', lambda: triage_lines((replace(watch_fact, tri_severity=21),)))
