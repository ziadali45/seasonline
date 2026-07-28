"""Volunteer roster: eligibility, scarcity order, greedy assignment."""

from seasonline.volunteer_roster import (
    Shift,
    Volunteer,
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
