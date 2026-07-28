"""Volunteer roster: eligibility, scarcity order, greedy assignment."""

from seasonline.volunteer_roster import (
    Shift,
    Volunteer,
    assign_roster,
    eligible,
    overlaps,
    scarcity_order,
)


def test_shift_minutes_and_volunteer_shape() -> None:
    shift = Shift("gate-am", "gate", 540, 720, 2)
    assert shift.minutes == 180
    volunteer = Volunteer("Ana", ("gate", "bar"), ((480, 780),), 300)
    assert volunteer.roles == ("gate", "bar")
    assert volunteer.max_minutes == 300


def test_eligible_needs_role_and_covering_window() -> None:
    shift = Shift("gate-am", "gate", 540, 720, 1)
    ana = Volunteer("Ana", ("gate",), ((480, 780),), 300)
    ben = Volunteer("Ben", ("bar",), ((480, 780),), 300)
    cy = Volunteer("Cy", ("gate",), ((600, 780),), 300)
    assert eligible(ana, shift)
    assert not eligible(ben, shift)
    assert not eligible(cy, shift)
    later = Shift("gate-pm", "gate", 720, 900, 1)
    clash = Shift("bar-am", "bar", 700, 800, 1)
    assert not overlaps(shift, later)
    assert overlaps(shift, clash)


def test_scarcity_order_puts_hardest_shift_first() -> None:
    gate = Shift("gate", "gate", 540, 720, 1)
    medic = Shift("medic", "medic", 540, 720, 1)
    ana = Volunteer("Ana", ("gate", "medic"), ((480, 780),), 300)
    ben = Volunteer("Ben", ("gate",), ((480, 780),), 300)
    assert scarcity_order((gate, medic), (ana, ben)) == (medic, gate)


def test_assign_roster_scarcest_first_and_names_gaps() -> None:
    shifts = (Shift("gate", "gate", 540, 720, 2),
              Shift("medic", "medic", 540, 660, 1),
              Shift("bar", "bar", 720, 900, 1))
    volunteers = (Volunteer("Ana", ("gate", "medic"), ((480, 960),), 600),
                  Volunteer("Ben", ("gate",), ((480, 960),), 600),
                  Volunteer("Cy", ("gate", "bar"), ((480, 960),), 180),
                  Volunteer("Dee", ("bar",), ((480, 960),), 600))
    roster = assign_roster(shifts, volunteers)
    assert [(a.shift, a.volunteer) for a in roster.assignments] == [
        ("gate", "Ben"), ("medic", "Ana"), ("bar", "Cy")]
    assert [(u.shift, u.role, u.missing) for u in roster.unfilled] == [
        ("gate", "gate", 1)]
    assert roster.required_slots == 4 and roster.filled_slots == 3
    assert roster.coverage_bp == 7_500
    assert roster.minutes_by_volunteer == (
        ("Ana", 120), ("Ben", 180), ("Cy", 180), ("Dee", 0))
    assert roster.idle_volunteers == ("Dee",)
    assert roster.fairness_spread_minutes == 180


def test_assign_roster_spreads_load_between_equals() -> None:
    shifts = (Shift("gate-am", "gate", 540, 660, 1),
              Shift("gate-pm", "gate", 660, 780, 1))
    volunteers = (Volunteer("Ana", ("gate",), ((480, 900),), 600),
                  Volunteer("Ben", ("gate",), ((480, 900),), 600))
    roster = assign_roster(shifts, volunteers)
    assert [a.volunteer for a in roster.assignments] == ["Ana", "Ben"]
    assert roster.fairness_spread_minutes == 0
    assert roster.coverage_bp == 10_000 and roster.unfilled == ()
