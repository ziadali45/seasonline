"""Repeat-concern patterns: person, venue and team clusters."""

import random
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.safeguarding_patterns import ConcernRecord, repeat_patterns
from tests.factories import assert_refusals

AS_OF = date(2027, 3, 1)


def _record(case_id: int, person: str, venue: str, team: str,
            reported: date, severity: str = "medium",
            category: str = "bullying") -> ConcernRecord:
    return ConcernRecord(case_id, person, venue, team, category,
                         severity, reported)


def test_repeat_patterns_exact_clusters() -> None:
    repeat_board = repeat_patterns([
        _record(1, "Coach A", "Arena", "Alpha", date(2027, 1, 5)),
        _record(2, "Coach A", "Arena", "Beta", date(2027, 2, 1),
                severity="high", category="emotional_harm"),
        _record(3, "Coach A", "Other Ground", "Alpha", date(2027, 2, 20)),
        _record(4, "Parent B", "Arena", "Alpha", date(2026, 6, 1)),
        _record(5, "Parent B", "", "Gamma", date(2027, 2, 25)),
    ], as_of=AS_OF, window_days=180, threshold=3)
    assert (repeat_board.pattern_records, repeat_board.pattern_in_window) == (5, 4)
    by_key = {(repeat_line.pattern_dimension, repeat_line.pattern_key): repeat_line
              for repeat_line in repeat_board.pattern_lines}
    person = by_key[("person", "Coach A")]
    assert person.pattern_concerns == 3
    assert person.pattern_span_days == 46
    assert person.pattern_worst_severity == "high"
    assert person.pattern_categories == ("bullying", "emotional_harm")
    assert person.pattern_level == "watch"
    assert ("venue", "Arena") not in by_key  # only two in window
    assert repeat_board.pattern_flagged_keys == 1
    assert repeat_board.pattern_flagged_bp == 2500


def test_critical_cluster_escalates_and_refusals() -> None:
    critical_board = repeat_patterns([
        _record(1, "Coach A", "Arena", "Alpha", AS_OF, severity="critical"),
        _record(2, "Coach A", "Arena", "Alpha", AS_OF),
        _record(3, "Coach A", "Arena", "Alpha", AS_OF),
    ], as_of=AS_OF)
    assert critical_board.pattern_escalated_keys == 3
    pattern_cases = [
        ("pattern_records_empty", lambda: repeat_patterns(
            [], as_of=AS_OF)),
        ("pattern_threshold", lambda: repeat_patterns(
            [_record(1, "A", "V", "T", AS_OF)], as_of=AS_OF, threshold=1)),
        ("pattern_duplicate", lambda: repeat_patterns(
            [_record(1, "A", "V", "T", AS_OF),
             _record(1, "B", "V", "T", AS_OF)], as_of=AS_OF)),
        ("pattern_future", lambda: repeat_patterns(
            [_record(1, "A", "V", "T", AS_OF + timedelta(days=1))],
            as_of=AS_OF)),
    ]
    assert_refusals(tuple(pattern_cases), InputError)


def test_pattern_counts_never_exceed_window_property() -> None:
    rng = random.Random(20270302)
    pattern_records = [_record(index + 1, f"Person {rng.randrange(4)}",
                       f"Venue {rng.randrange(3)}",
                       f"Team {rng.randrange(3)}",
                       AS_OF - timedelta(days=rng.randrange(400)))
               for index in range(60)]
    pattern_board = repeat_patterns(pattern_records, as_of=AS_OF, threshold=4)
    for pattern_line in pattern_board.pattern_lines:
        assert 4 <= pattern_line.pattern_concerns <= pattern_board.pattern_in_window
        assert pattern_line.pattern_first_on <= pattern_line.pattern_latest_on <= AS_OF


def test_anonymised_aggregate_suppresses_small_cells() -> None:
    from seasonline.safeguarding_patterns import anonymised_aggregate

    anonymised_records = [_record(index + 1, "A", "V", "T", AS_OF)
               for index in range(6)]
    anonymised_records += [_record(10 + offset, "B", "V", "T", AS_OF,
                        severity="critical", category="sexual_harm")
                for offset in range(2)]
    report = anonymised_aggregate(anonymised_records, minimum_cell=5)
    cells = {(cell.cell_category, cell.cell_severity): cell
             for cell in report.aggregate_cells}
    published = cells[("bullying", "medium")]
    assert (published.cell_concerns, published.cell_share_bp) == (6, 7500)
    hidden = cells[("sexual_harm", "critical")]
    assert hidden.cell_suppressed is True
    assert hidden.cell_concerns is None and hidden.cell_share_bp is None
    assert cells[("neglect", "low")].cell_concerns == 0
    assert (report.aggregate_total, report.aggregate_published,
            report.aggregate_suppressed_cells,
            report.aggregate_suppressed_concerns) == (8, 6, 1, 2)
    aggregate_cases = [
        ("aggregate_records_empty", lambda: anonymised_aggregate([])),
        ("aggregate_minimum_cell", lambda: anonymised_aggregate(
            anonymised_records, minimum_cell=1)),
    ]
    assert_refusals(tuple(aggregate_cases), InputError)


def test_incident_concern_board_over_stored_rows(repo, setup) -> None:
    from seasonline.safeguarding_adapters import incident_concern_board
    from tests.factories import make_fixture, report_incident

    incident_fixture = make_fixture(repo, setup)
    for incident_day in ("2026-09-05", "2026-09-12", "2026-09-19"):
        report_incident(repo, incident_fixture, occurred_on=incident_day,
                        reported_at=f"{incident_day}T16:40:00",
                        venue_id=int(setup["venue"]["id"]))
    incident_board = incident_concern_board(repo, as_of="2026-10-01",
                                   category="unsafe_environment")
    assert incident_board["incidents"] == 3
    assert incident_board["open"] == 3
    assert incident_board["overdue"] == 3
    pattern_keys = {(incident_line["dimension"], incident_line["key"])
                    for incident_line in incident_board["patterns"]}
    assert ("person", "Match delegate") in pattern_keys
    assert incident_board["aggregate"]["suppressed_concerns"] == 3
