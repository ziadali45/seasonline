"""Incident triage, follow-up actions and critical-path timing.

Split from ``matchday_planning`` at the incident seam: readiness and
expiry forecasting stay there, while severity triage, follow-up
actions and task critical-path arithmetic live here.
``matchday_planning`` re-exports the public names.
"""

from dataclasses import dataclass as _dc
from datetime import datetime, timedelta

from seasonline.errors import InputError as MatchdayInputError

_SEVERITY_ORDER = ("low", "medium", "high", "critical")
STORED_SEVERITIES = {"minor": "low", "moderate": "medium",
                     "serious": "high", "critical": "critical"}
_FOLLOW_UP_ACTIONS = {
    "low": ("log_and_monitor",),
    "medium": ("notify_league_manager", "collect_statements"),
    "high": ("notify_operations_lead", "collect_statements", "fixture_review"),
    "critical": ("notify_league_director", "collect_statements",
                 "fixture_review", "safety_stand_down")}
_INCIDENT_MATRIX = {"low": (1440, 10080, "duty_officer"),
                    "medium": (240, 2880, "league_manager"),
                    "high": (60, 720, "operations_lead"),
                    "critical": (15, 240, "league_director")}


@_dc(slots=True, eq=True, frozen=True)
class IncidentTriage:
    severity: str  # effective severity after escalation rules
    acknowledge_by: datetime
    resolve_by: datetime
    escalate_to: str


@_dc(frozen=True, eq=True, slots=True)
class PlanTask:
    task_id: str
    duration_minutes: int  # planned effort for this task
    depends_on: tuple[str, ...] = ()


@_dc(eq=True, slots=True, frozen=True)
class CriticalPath:
    project_finish: datetime
    duration_minutes: int  # length of the critical path
    earliest_finish: tuple[tuple[str, datetime], ...]
    slack_minutes: tuple[tuple[str, int], ...]
    critical_task_ids: tuple[str, ...]


def triage_incident(severity: str, reported_at: datetime, safeguarding: bool = False,
                    match_stopped: bool = False) -> IncidentTriage:
    """Map incident severity to acknowledge/resolve SLA deadlines.
    Safeguarding raises effective severity to at least high; a stopped
    match then raises it one further level, capped at critical.  Deadlines
    are reported_at plus the matrix minutes for the effective severity.
    """
    if severity not in _SEVERITY_ORDER:
        raise MatchdayInputError("unknown_severity", f"unknown severity {severity!r}")
    level = _SEVERITY_ORDER.index(severity)
    if safeguarding:
        level = max(level, _SEVERITY_ORDER.index("high"))
    if match_stopped:
        level = min(level + 1, len(_SEVERITY_ORDER) - 1)
    effective = _SEVERITY_ORDER[level]
    acknowledge_mins, resolve_mins, owner = _INCIDENT_MATRIX[effective]
    return IncidentTriage(effective, reported_at + timedelta(minutes=acknowledge_mins),
                          reported_at + timedelta(minutes=resolve_mins), owner)


@_dc(frozen=True, slots=True)
class IncidentFollowUp:
    stored_severity: str
    triage: IncidentTriage
    actions: tuple[str, ...]


def incident_follow_up(stored_severity: str, reported_at: datetime,
                       safeguarding: bool = False,
                       match_stopped: bool = False) -> IncidentFollowUp:
    """Triage a stored incident severity and name its follow-up actions.

    Stored severities (minor/moderate/serious/critical) map explicitly to
    the triage scale; a triage-scale word is refused, never coerced.
    Safeguarding prepends a referral action ahead of the severity list.
    """
    if stored_severity not in STORED_SEVERITIES:
        raise MatchdayInputError(
            "unknown_stored_severity",
            f"stored severity {stored_severity!r} is not one of "
            f"{sorted(STORED_SEVERITIES)}")
    triage = triage_incident(STORED_SEVERITIES[stored_severity], reported_at,
                             safeguarding=safeguarding,
                             match_stopped=match_stopped)
    actions = _FOLLOW_UP_ACTIONS[triage.severity]
    if safeguarding:
        actions = ("safeguarding_referral", *actions)
    return IncidentFollowUp(stored_severity, triage, actions)


def critical_path(tasks: tuple[PlanTask, ...], project_start: datetime) -> CriticalPath:
    """Earliest finishes, slack and the critical chain over task dependencies.
    A task starts when its slowest dependency finishes; slack is how long
    it can slip before delaying the project, so critical tasks have zero
    slack and critical_sequence by earliest start then id.  Cycles are refused.
    """
    if not tasks:
        raise MatchdayInputError("empty_task_plan", "at least one task is required")
    by_id = {task.task_id: task for task in tasks}
    if len(by_id) != len(tasks):
        raise MatchdayInputError("duplicate_task", "task ids must be unique")
    for task in tasks:
        if not task.task_id.strip():
            raise MatchdayInputError("invalid_task", "task_id must be non-blank")
        if task.duration_minutes <= 0:
            raise MatchdayInputError("invalid_task_duration", "duration must be positive")
        if len(set(task.depends_on)) != len(task.depends_on):
            raise MatchdayInputError("duplicate_dependency", f"{task.task_id} repeats a dependency")
        if task.task_id in task.depends_on:
            raise MatchdayInputError("self_dependency", f"{task.task_id} depends on itself")
        unknown_deps = sorted(set(task.depends_on) - set(by_id))
        if unknown_deps:
            raise MatchdayInputError("unknown_dependency", f"unknown task {unknown_deps[0]!r}")
    dependents: dict[str, list[str]] = {task_id: [] for task_id in by_id}
    indegree = {task.task_id: len(task.depends_on) for task in tasks}
    for plan_task in tasks:
        for dependency in plan_task.depends_on:
            dependents[dependency].append(plan_task.task_id)
    ready = sorted(task_id for task_id, degree in indegree.items() if degree == 0)
    critical_sequence: list[str] = []
    earliest_start: dict[str, int] = {}
    earliest_end: dict[str, int] = {}
    while ready:
        current = ready.pop(0)
        critical_sequence.append(current)
        start_offset = max((earliest_end[dep] for dep in by_id[current].depends_on), default=0)
        earliest_start[current] = start_offset
        earliest_end[current] = start_offset + by_id[current].duration_minutes
        for follower in dependents[current]:
            indegree[follower] -= 1
            if indegree[follower] == 0:
                ready.append(follower)
        ready.sort()
    if len(critical_sequence) != len(tasks):
        raise MatchdayInputError("task_cycle", "task dependencies contain a cycle")
    project_minutes = max(earliest_end.values())
    tail: dict[str, int] = {}
    for current in reversed(critical_sequence):
        tail[current] = by_id[current].duration_minutes + max(
            (tail[follower] for follower in dependents[current]), default=0)
    slack = {task_id: project_minutes - (earliest_start[task_id] + tail[task_id])
             for task_id in by_id}
    critical_ids = tuple(sorted((tid for tid in by_id if slack[tid] == 0),
                                key=lambda tid: (earliest_start[tid], tid)))
    finish_rows = tuple((tid, project_start + timedelta(minutes=earliest_end[tid]))
                        for tid in sorted(by_id, key=lambda tid: (earliest_end[tid], tid)))
    slack_rows = tuple((tid, slack[tid]) for tid in sorted(slack))
    return CriticalPath(project_start + timedelta(minutes=project_minutes), project_minutes,
                        finish_rows, slack_rows, critical_ids)
