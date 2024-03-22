"""Shared blocker verdict: one ok spelling across pure engines."""

from dataclasses import dataclass

from seasonline.fixture_constraints import CascadePlan
from seasonline.matchday_planning import ReadinessReport
from seasonline.matchday_sheets import BlockerVerdict as SheetVerdictBase
from seasonline.verdicts import BlockerVerdict
from tests.factories import refused


@dataclass(slots=True, frozen=True)
class _Probe(BlockerVerdict):
    probe_label: str


def test_ok_exactly_when_no_blockers() -> None:
    assert _Probe("clean").ok is True
    assert _Probe("blocked", blockers=("one",)).ok is False
    assert _Probe("clean").blocker_count() == 0
    assert _Probe("blocked", blockers=("one", "two")).blocker_count() == 2


def test_first_blocker_and_text_keep_declaration_order() -> None:
    probe = _Probe("ordered", blockers=("alpha:1", "beta:2", "gamma:3"))
    assert probe.first_blocker() == "alpha:1"
    assert probe.blocker_text() == "alpha:1; beta:2; gamma:3"
    assert _Probe("clean").first_blocker() is None
    assert _Probe("clean").blocker_text() == ""


def test_require_ok_refuses_with_joined_blockers() -> None:
    _Probe("clean").require_ok("probe_blocked")
    with refused("probe_blocked", message="alpha:1; beta:2"):
        _Probe("blocked", blockers=("alpha:1", "beta:2")).require_ok("probe_blocked")


def test_sheet_verdict_base_is_the_shared_one() -> None:
    assert SheetVerdictBase is BlockerVerdict


def test_cascade_plan_reads_ok_from_blockers() -> None:
    clean = CascadePlan(9, (), (1, 2), (), ())
    blocked = CascadePlan(9, (), (1, 2), (), (),
                          blockers=("team1:rest",))
    assert clean.ok is True and clean.blocker_count() == 0
    assert blocked.ok is False
    assert blocked.first_blocker() == "team1:rest"
    with refused("cascade_blocked", message="team1:rest"):
        blocked.require_ok("cascade_blocked")


def test_readiness_report_reads_ok_from_blockers() -> None:
    ready = ReadinessReport("ready", 100, ("venue",), 120)
    short = ReadinessReport(
        "not-ready", 75, ("venue",), 120,
        blockers=(("officials", "critical", 25),))
    assert ready.ok is True
    assert short.ok is False and short.blocker_count() == 1
    assert short.first_blocker() == ("officials", "critical", 25)
