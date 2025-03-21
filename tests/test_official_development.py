"""Official development engines: pathway evidence judged exactly."""

from datetime import date, timedelta

from seasonline.official_development import DevAssignment, DevOfficialFact, checked_officials
from tests.factories import assert_refusals

DEV_SEP5 = date(2026, 9, 5)


def dev_assignment(fid: int, *, days: int = 0, tier: int = 2, role: str = "referee",
                   status: str = "completed", observed: bool = False,
                   division: str = "Premier", travel_km: int = 0,
                   confirmed_days_before: int | None = None) -> DevAssignment:
    dev_on = DEV_SEP5 + timedelta(days=days)
    return DevAssignment(dev_fixture_id=fid, dev_on=dev_on, dev_division=division,
        dev_tier=tier, dev_assignment_role=role, dev_assignment_status=status,
        dev_travel_km=travel_km, dev_observed=observed,
        dev_confirmed_on=(dev_on - timedelta(days=confirmed_days_before)
                          if confirmed_days_before is not None else None))


def dev_official(oid: int, name: str, *, grade: int = 4, role: str = "referee",
                 status: str = "active", city: str | None = None,
                 club: str | None = None,
                 assignments: tuple[DevAssignment, ...] = ()) -> DevOfficialFact:
    return DevOfficialFact(dev_official_id=oid, dev_name=name, dev_role=role,
        dev_grade=grade, dev_status=status, dev_home_city=city,
        dev_affiliated_club=club, dev_assignments=assignments)


def test_checked_officials_sort_by_name_and_refuse_malformed_facts() -> None:
    dev_panel = (dev_official(2, "Zoe Ref"), dev_official(1, "Amy Ref"))
    assert [fact.dev_name for fact in checked_officials(dev_panel)] == ["Amy Ref", "Zoe Ref"]
    assert_refusals((("dev_officials_empty", lambda: checked_officials(())),
        ("dev_official_duplicate", lambda: checked_officials(
            (dev_official(3, "A Ref"), dev_official(3, "B Ref")))),
        ("dev_official_grade", lambda: checked_officials((dev_official(4, "C Ref", grade=11),))),
        ("dev_assignment_duplicate", lambda: checked_officials((dev_official(5, "D Ref",
            assignments=(dev_assignment(1), dev_assignment(1, days=7))),))),
        ("dev_confirmed_after_fixture", lambda: checked_officials((dev_official(6, "E Ref",
            assignments=(dev_assignment(2, confirmed_days_before=-1),)),))),
    ))


def test_progression_ready_developing_blocked_and_top_grade() -> None:
    from seasonline.official_development import progression_lines

    prog_ready_rows = tuple(dev_assignment(100 + index, days=7 * index, tier=1,
                                           observed=index < 3) for index in range(14))
    prog_panel = (dev_official(11, "Ready Ref", grade=4, assignments=prog_ready_rows),
        dev_official(12, "Young Ref", grade=2,
                     assignments=(dev_assignment(201), dev_assignment(202, days=7))),
        dev_official(13, "Absent Ref", grade=5,
                     assignments=(dev_assignment(203, status="no-show"),)),
        dev_official(14, "Senior Ref", grade=10, assignments=prog_ready_rows))
    prog_board = progression_lines(prog_panel)
    assert [row.prog_official for row in prog_board] == [
        "Ready Ref", "Young Ref", "Absent Ref", "Senior Ref"]
    prog_ready = prog_board[0]
    assert prog_ready.prog_verdict == "ready_for_review" and prog_ready.prog_blockers == ()
    assert prog_ready.prog_required_completed == 14 and prog_ready.prog_observed == 3
    assert prog_ready.prog_observed_share_bp == 2142 and prog_ready.prog_highest_tier == 1
    assert prog_ready.prog_stretch_matches == 14 and prog_ready.prog_next_grade == 5
    assert prog_ready.prog_average_mark_milli is None
    assert prog_board[1].prog_blockers == ("completed:2/12", "observed:0/3")
    assert prog_board[2].prog_verdict == "blocked"
    assert "no_shows:1" in prog_board[2].prog_blockers
    assert prog_board[3].prog_verdict == "top_grade" and prog_board[3].prog_next_grade is None
    assert_refusals((("dev_min_completed", lambda: progression_lines(prog_panel,
            min_completed=0)), ("dev_min_observed", lambda: progression_lines(
            prog_panel, min_observed=101))))
