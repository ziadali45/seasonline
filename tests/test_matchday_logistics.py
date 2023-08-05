from datetime import datetime as _moment
from datetime import timedelta as _span

import pytest as _pt

from seasonline import matchday_logistics as _ml
from seasonline.errors import InputError as _LogisticsError

AS_OF_MOMENT = _moment(2027, 3, 6, 12, 0)


def test_pitch_utilisation_gaps_and_shortfalls():
    bookings = (_ml.PitchBooking("A", 720, 780), _ml.PitchBooking("B", 540, 900),
                _ml.PitchBooking("A", 540, 630), _ml.PitchBooking("A", 645, 720))
    usage = _ml.pitch_utilisation(bookings, "A", 480, 840, changeover_minutes=15)
    assert (usage.pitch_id, usage.window_minutes, usage.booked_minutes,
            usage.utilisation_basis_points) == ("A", 360, 225, 6250)
    assert usage.gaps == ((630, 645),)
    assert usage.changeover_shortfalls == ((720, 720, 0),)


@_pt.mark.parametrize("pitch_rows,window,changeover,expected_usage", [
    ((("A", 540, 600), ("A", 614, 660)), (540, 660), 15,
     (120, 106, 8833, ((600, 614),), ((600, 614, 14),))),
    ((("A", 540, 600), ("A", 600, 660)), (540, 660), 0,
     (120, 120, 10000, (), ())),
    ((("A", 540, 600), ("A", 615, 660)), (540, 660), 15,
     (120, 105, 8750, ((600, 615),), ())),
    ((), (480, 840), 15, (360, 0, 0, (), ())),
    ((("B", 0, 1440),), (480, 840), 15, (360, 0, 0, (), ())),
    ((("A", 480, 840),), (480, 840), 30, (360, 360, 10000, (), ())),])
def test_pitch_utilisation_boundaries(pitch_rows, window, changeover, expected_usage):
    pitch_bookings = tuple(_ml.PitchBooking(pid, start, end) for pid, start, end in pitch_rows)
    measured = _ml.pitch_utilisation(pitch_bookings, "A", window[0], window[1],
                                 changeover_minutes=changeover)
    assert (measured.window_minutes, measured.booked_minutes,
            measured.utilisation_basis_points, measured.gaps,
            measured.changeover_shortfalls) == expected_usage


def _audience_rows():
    return (_ml.AudienceMember(1, "player", "Premier", "active"),
            _ml.AudienceMember(2, "player", "Premier", "active"),
            _ml.AudienceMember(3, "official", "Premier", "active"),
            _ml.AudienceMember(4, "team", "Championship", "active"),
            _ml.AudienceMember(5, "player", "Championship", "suspended"),
            _ml.AudienceMember(2, "player", "Premier", "active"),  # exact duplicate listing
            _ml.AudienceMember(1, "player", "Premier", "active"))


def test_audience_segmentation_deduplicates_and_counts():
    report = _ml.audience_segmentation(_audience_rows())
    assert report.total_unique == 4
    assert report.by_segment == (("player", 2), ("official", 1), ("team", 1))
    assert report.by_division == (("Premier", 3), ("Championship", 1))
    assert report.duplicate_ids == (1, 2)


@_pt.mark.parametrize("division_filter,status_filter,expected_audience", [
    ("Premier", ("active",), (3, (("player", 2), ("official", 1)), (("Premier", 3),))),
    (None, ("active", "suspended"),
     (5, (("player", 3), ("official", 1), ("team", 1)),
      (("Premier", 3), ("Championship", 2)))),
    (None, ("suspended",), (1, (("player", 1),), (("Championship", 1),))),
    ("Championship", ("active", "suspended"),
     (2, (("player", 1), ("team", 1)), (("Championship", 2),))),
    ("Nonexistent", ("active",), (0, (), ())),])
def test_audience_segmentation_filters(division_filter, status_filter, expected_audience):
    filtered = _ml.audience_segmentation(_audience_rows(), division=division_filter,
                                     statuses=status_filter)
    assert (filtered.total_unique, filtered.by_segment,
            filtered.by_division) == expected_audience
    assert filtered.duplicate_ids == (1, 2)


def test_audience_tie_ordering_and_empty():
    tied_members = (_ml.AudienceMember(1, "team", "West", "active"),
                    _ml.AudienceMember(2, "official", "East", "active"),
                    _ml.AudienceMember(3, "player", "West", "active"),
                    _ml.AudienceMember(4, "player", "East", "active"))
    tied_report = _ml.audience_segmentation(tied_members)
    assert tied_report.by_segment == (("player", 2), ("official", 1), ("team", 1))
    assert tied_report.by_division == (("East", 2), ("West", 2))
    empty_report = _ml.audience_segmentation(())
    assert (empty_report.total_unique, empty_report.by_segment,
            empty_report.by_division, empty_report.duplicate_ids) == (0, (), (), ())


def _waitlist_rows():
    return (_ml.WaitlistEntry(1, 11, 2, 10, AS_OF_MOMENT - _span(days=30)),
            _ml.WaitlistEntry(2, 12, 3, 40, AS_OF_MOMENT - _span(days=5)),
            _ml.WaitlistEntry(3, 13, 4, 40, AS_OF_MOMENT - _span(days=90)),
            _ml.WaitlistEntry(4, 14, 5, 100, AS_OF_MOMENT - _span(days=90)),
            _ml.WaitlistEntry(5, 15, 1, 0, AS_OF_MOMENT))


def test_waitlist_promotion_ordering_exact_scores():
    promotions = _ml.waitlist_promotions(_waitlist_rows(), 2, AS_OF_MOMENT, capacity=10)
    assert tuple((p.entry_id, p.rank, p.score, p.waiting_days, p.fit_points)
                 for p in promotions) == ((3, 1, 110, 90, 10), (1, 2, 70, 30, 30),
                                           (2, 3, 65, 5, 20), (5, 4, 20, 0, 20))
    capped = _ml.waitlist_promotions(_waitlist_rows(), 2, AS_OF_MOMENT, capacity=2)
    assert tuple(p.entry_id for p in capped) == (3, 1)
    assert _ml.waitlist_promotions(_waitlist_rows(), 2, AS_OF_MOMENT, capacity=0) == ()


def test_waitlist_ties_and_partial_waiting_days():
    tied_entries = (_ml.WaitlistEntry(9, 21, 2, 10, AS_OF_MOMENT - _span(days=10)),
                    _ml.WaitlistEntry(3, 22, 2, 20, AS_OF_MOMENT),
                    _ml.WaitlistEntry(7, 23, 2, 10, AS_OF_MOMENT - _span(days=10)),
                    _ml.WaitlistEntry(8, 24, 2, 0, AS_OF_MOMENT - _span(hours=36)))
    tied_promotions = _ml.waitlist_promotions(tied_entries, 2, AS_OF_MOMENT, capacity=4)
    assert tuple(p.entry_id for p in tied_promotions) == (7, 9, 3, 8)
    assert tuple(p.score for p in tied_promotions) == (50, 50, 50, 31)
    assert tied_promotions[-1].waiting_days == 1


@_pt.mark.parametrize("logistics_call,logistics_code", [
    (lambda: _ml.pitch_utilisation((), " ", 480, 840), "invalid_pitch"),
    (lambda: _ml.pitch_utilisation((), "A", 840, 840), "invalid_pitch_window"),
    (lambda: _ml.pitch_utilisation((), "A", -1, 840), "invalid_pitch_window"),
    (lambda: _ml.pitch_utilisation((), "A", 480, 1441), "invalid_pitch_window"),
    (lambda: _ml.pitch_utilisation((), "A", 480, 840, changeover_minutes=-1),
     "invalid_changeover"),
    (lambda: _ml.pitch_utilisation((_ml.PitchBooking("A", 600, 600),), "A", 480, 840),
     "invalid_booking"),
    (lambda: _ml.pitch_utilisation((_ml.PitchBooking("A", 470, 600),), "A", 480, 840),
     "booking_outside_window"),  # starts before opening
    (lambda: _ml.pitch_utilisation((_ml.PitchBooking("A", 800, 850),), "A", 480, 840),
     "booking_outside_window"),  # ends after closing
    (lambda: _ml.pitch_utilisation((_ml.PitchBooking("A", 540, 660),
                                _ml.PitchBooking("A", 600, 720)), "A", 480, 840),
     "overlapping_pitch_bookings"),  # partial overlap
    (lambda: _ml.pitch_utilisation((_ml.PitchBooking("A", 540, 720),
                                _ml.PitchBooking("A", 600, 660)), "A", 480, 840),
     "overlapping_pitch_bookings"),  # contained overlap
    (lambda: _ml.audience_segmentation((_ml.AudienceMember(0, "player", "Premier", "active"),)),
     "invalid_audience_member"),  # non-positive person
    (lambda: _ml.audience_segmentation((_ml.AudienceMember(1, "coach", "Premier", "active"),)),
     "unknown_segment"),
    (lambda: _ml.audience_segmentation((_ml.AudienceMember(1, "player", " ", "active"),)),
     "invalid_audience_member"),  # blank division
    (lambda: _ml.audience_segmentation((_ml.AudienceMember(1, "player", "Premier", ""),)),
     "invalid_audience_member"),  # blank status
    (lambda: _ml.audience_segmentation((_ml.AudienceMember(1, "player", "Premier", "active"),
                                    _ml.AudienceMember(1, "official", "Premier", "active"))),
     "conflicting_audience_member"),
    (lambda: _ml.audience_segmentation((), statuses=()), "invalid_status_filter"),
    (lambda: _ml.audience_segmentation((), statuses=("active", "active")),
     "invalid_status_filter"),
    (lambda: _ml.audience_segmentation((), statuses=(" ",)), "invalid_status_filter"),
    (lambda: _ml.audience_segmentation((), division=" "), "invalid_division_filter"),
    (lambda: _ml.waitlist_promotions((), 0, AS_OF_MOMENT, 1), "invalid_target_tier"),
    (lambda: _ml.waitlist_promotions((), 7, AS_OF_MOMENT, 1), "invalid_target_tier"),
    (lambda: _ml.waitlist_promotions((), 2, AS_OF_MOMENT, -1), "invalid_capacity"),
    (lambda: _ml.waitlist_promotions((_ml.WaitlistEntry(1, 11, 2, 0, AS_OF_MOMENT),
                                  _ml.WaitlistEntry(1, 12, 2, 0, AS_OF_MOMENT)),
                                 2, AS_OF_MOMENT, 1), "duplicate_waitlist_entry"),
    (lambda: _ml.waitlist_promotions((_ml.WaitlistEntry(2, 11, 2, 0, AS_OF_MOMENT),
                                  _ml.WaitlistEntry(3, 11, 2, 0, AS_OF_MOMENT)),
                                 2, AS_OF_MOMENT, 1), "duplicate_waitlist_team"),
    (lambda: _ml.waitlist_promotions((_ml.WaitlistEntry(1, 11, 0, 0, AS_OF_MOMENT),),
                                 2, AS_OF_MOMENT, 1), "invalid_entry_tier"),
    (lambda: _ml.waitlist_promotions((_ml.WaitlistEntry(1, 11, 2, -1, AS_OF_MOMENT),),
                                 2, AS_OF_MOMENT, 1), "invalid_priority"),
    (lambda: _ml.waitlist_promotions(
        (_ml.WaitlistEntry(1, 11, 2, 0, AS_OF_MOMENT + _span(days=1)),),
        2, AS_OF_MOMENT, 1), "joined_in_future"),])
def test_matchday_logistics_refusal_codes(logistics_call, logistics_code):
    with _pt.raises(_LogisticsError) as logistics_caught:
        logistics_call()
    assert logistics_caught.value.code == logistics_code
