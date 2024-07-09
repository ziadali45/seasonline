"""Repeat-concern pattern detection across person, venue and team.

One concern is a case; the same name, ground or side appearing
again inside a window is a pattern, and patterns are what a
safeguarding board exists to catch before the next report.
Detection is pure counting over caller-supplied concern rows at
an explicit reading date: a key flags when its in-window count
reaches the threshold, and escalates when the count doubles the
threshold or any single concern in the cluster was critical.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _pattern_bad
from seasonline.money import basis_points_of
from seasonline.safeguarding import CONCERN_CATEGORIES, CONCERN_SEVERITIES

PATTERN_DIMENSIONS = ("person", "venue", "team")


class ConcernRecord(NamedTuple):
    """One reported concern with the keys patterns group by."""

    record_case_id: int
    record_person: str
    record_venue: str
    record_team: str
    record_category: str
    record_severity: str
    record_reported_on: date


class PatternLine(NamedTuple):
    """One flagged key: cluster size, span and worst severity."""

    pattern_dimension: str
    pattern_key: str
    pattern_concerns: int
    pattern_first_on: date
    pattern_latest_on: date
    pattern_span_days: int
    pattern_worst_severity: str
    pattern_categories: tuple[str, ...]
    pattern_level: str


class PatternBoard(NamedTuple):
    """Flagged patterns beside the intake they were found in."""

    pattern_lines: tuple[PatternLine, ...]
    pattern_records: int
    pattern_in_window: int
    pattern_flagged_keys: int
    pattern_escalated_keys: int
    pattern_flagged_bp: int


def _key_of(record: ConcernRecord, dimension: str) -> str:
    """The grouping key of one record on one dimension."""
    return {"person": record.record_person,
            "venue": record.record_venue,
            "team": record.record_team}[dimension]


def repeat_patterns(records: Sequence[ConcernRecord], *, as_of: date,
                    window_days: int = 180,
                    threshold: int = 3) -> PatternBoard:
    """Flag person, venue and team keys repeating inside the window.

    The window ends at ``as_of`` inclusive and starts
    ``window_days`` before it; older concerns are history the
    board reports in the intake count but does not cluster.
    Blank keys never cluster -- three reports with no venue named
    are missing data, not a dangerous ground.
    """
    _pattern_bad(not records, "pattern_records_empty",
                 "at least one concern record is required")
    _pattern_bad(not 1 <= window_days <= 3650, "pattern_window",
                 "pattern window must lie in 1..3650 days")
    _pattern_bad(not 2 <= threshold <= 50, "pattern_threshold",
                 "pattern threshold must lie in 2..50")
    record_ids = [record.record_case_id for record in records]
    _pattern_bad(len(set(record_ids)) != len(record_ids),
                 "pattern_duplicate", "a concern record clusters once")
    _pattern_bad(any(record.record_category not in CONCERN_CATEGORIES
                     for record in records), "pattern_category",
                 "concern record category is not a known category")
    _pattern_bad(any(record.record_severity not in CONCERN_SEVERITIES
                     for record in records), "pattern_severity",
                 "concern record severity is not on the concern scale")
    _pattern_bad(any(record.record_reported_on > as_of
                     for record in records), "pattern_future",
                 "concern record reported after the reading date")
    window_start = as_of - timedelta(days=window_days)
    in_window = [record for record in records
                 if record.record_reported_on >= window_start]
    pattern_lines: list[PatternLine] = []
    for dimension in PATTERN_DIMENSIONS:
        clusters: dict[str, list[ConcernRecord]] = {}
        for record in in_window:
            cluster_key = _key_of(record, dimension).strip()
            if cluster_key:
                clusters.setdefault(cluster_key, []).append(record)
        for cluster_key, cluster in clusters.items():
            if len(cluster) >= threshold:
                worst = max(cluster, key=lambda item: CONCERN_SEVERITIES.index(
                    item.record_severity)).record_severity
                first_on = min(item.record_reported_on for item in cluster)
                latest_on = max(item.record_reported_on for item in cluster)
                escalated = (len(cluster) >= 2 * threshold
                             or worst == "critical")
                pattern_lines.append(PatternLine(
                    pattern_dimension=dimension, pattern_key=cluster_key,
                    pattern_concerns=len(cluster),
                    pattern_first_on=first_on, pattern_latest_on=latest_on,
                    pattern_span_days=(latest_on - first_on).days,
                    pattern_worst_severity=worst,
                    pattern_categories=tuple(sorted(
                        {item.record_category for item in cluster})),
                    pattern_level="escalate" if escalated else "watch"))
    pattern_lines.sort(key=lambda line: (-line.pattern_concerns,
                                         line.pattern_dimension,
                                         line.pattern_key))
    return PatternBoard(
        pattern_lines=tuple(pattern_lines),
        pattern_records=len(records), pattern_in_window=len(in_window),
        pattern_flagged_keys=len(pattern_lines),
        pattern_escalated_keys=sum(
            1 for line in pattern_lines if line.pattern_level == "escalate"),
        pattern_flagged_bp=basis_points_of(len(pattern_lines),
                                           len(in_window)))
