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
