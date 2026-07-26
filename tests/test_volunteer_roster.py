"""Volunteer roster: eligibility, scarcity order, greedy assignment."""

from seasonline.volunteer_roster import Shift, Volunteer


def test_shift_minutes_and_volunteer_shape() -> None:
    shift = Shift("gate-am", "gate", 540, 720, 2)
    assert shift.minutes == 180
    volunteer = Volunteer("Ana", ("gate", "bar"), ((480, 780),), 300)
    assert volunteer.roles == ("gate", "bar")
    assert volunteer.max_minutes == 300
