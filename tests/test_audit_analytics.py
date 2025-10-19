"""Audit analytics checks with exact counts and boundary expectations.
"""

from __future__ import annotations

from datetime import datetime, time, timezone

from seasonline.audit_analytics import (
    Burst,
    ChainGap,
    HistoryEntry,
    OffHours,
    Reversal,
    off_hours,
)
from seasonline.audit_analytics import activity_summary as summary
from seasonline.audit_analytics import chain_gaps as chain
from seasonline.audit_analytics import entity_history as history
from seasonline.audit_analytics import reversal_patterns as reversals
from seasonline.audit_analytics import velocity_bursts as bursts
from tests.factories import refusal_batch

AT = "2026-09-07T09:00:00Z"
GENESIS = "0" * 64
OPEN, CLOSE = time(9), time(17)

def _row(row_id: int, at: str, actor: str = "ada", action: str = "update",
         entity: str = "team", entity_id: int | None = 7, detail: object = None,
         prev: str = "p", digest: str | None = None) -> dict[str, object]:
    return {"id": row_id, "at": at, "actor": actor, "action": action, "entity": entity,
            "entity_id": entity_id, "detail": {} if detail is None else detail,
            "prev_hash": prev, "hash": digest or f"h{row_id}"}

def _at(hour: int, minute: int = 0, day: int = 7) -> str:
    return f"2026-09-{day:02d}T{hour:02d}:{minute:02d}:00Z"

def test_activity_summary_counts_and_tie_order() -> None:
    activity_rows = [_row(3, _at(11), action="transition", entity="fixture",
                 detail={"from": "scheduled", "to": "played"}),
            _row(1, AT, action="create"), _row(2, _at(10), actor="ben"), _row(4, _at(9, 0, day=8)),
            _row(5, _at(9, 30, day=8), actor="ben", action="create", entity="fixture"),
            _row(6, _at(10, 0, day=8), actor="cy"),
            _row(7, _at(11, 0, day=8), actor="cy", action="create",
                 entity="league", entity_id=1)]
    assert summary(activity_rows) == (
        (("ada", 3), ("ben", 2), ("cy", 2)),
        (("create", 3), ("update", 3), ("transition", 1)),
        (("team", 4), ("fixture", 2), ("league", 1)), (("2026-09-07", 3), ("2026-09-08", 4)))

def test_activity_summary_empty_offset_day_and_actor_strip() -> None:
    assert summary([]) == ((), (), (), ())
    early = _row(1, "2026-09-07T01:30:00+03:00", actor=" ada ")
    assert summary([early]).by_day == (("2026-09-07", 1),)
    assert summary([early]).by_actor == (("ada", 1),)

def test_reversal_window_boundary_actor_and_expiry() -> None:
    reversal_rows = [_row(1, AT, action="create"), _row(2, _at(9, 30), action="transition",
                 detail={"from": "draft", "to": "void"}),
            _row(3, _at(10), action="create", entity="fixture", entity_id=9),
            _row(4, _at(10, 5), actor="ben", action="void",
                 entity="fixture", entity_id=9),
            _row(5, _at(10, 31), action="cancel", entity="fixture", entity_id=9)]
    assert reversals(reversal_rows, window_minutes=30) == (
        Reversal("team", 7, "ada", 1, 2, "void", 1800),)

def test_reversal_create_consumed_once_and_expired_create_skipped() -> None:
    consumed = [_row(1, AT, action="create"), _row(2, _at(9, 10), action="void"),
                _row(3, _at(9, 20), action="reverse")]
    assert reversals(consumed, window_minutes=30) == (
        Reversal("team", 7, "ada", 1, 2, "void", 600),)
    expired = [_row(1, AT, action="create"), _row(2, _at(9, 20), action="create"),
               _row(3, _at(9, 35), action="cancel")]
    assert reversals(expired, window_minutes=30) == (
        Reversal("team", 7, "ada", 2, 3, "cancel", 900),)

def test_reversal_zero_window_and_non_matches() -> None:
    same = [_row(1, AT, action="create"), _row(2, AT, action="void")]
    assert reversals(same, window_minutes=0)[0].elapsed_seconds == 0
    before = [_row(1, _at(8, 59), action="void"), _row(2, AT, action="create")]
    assert reversals(before, window_minutes=30) == ()
    other_entity = [_row(1, AT, action="create"),
                    _row(2, _at(9, 5), action="void", entity="fixture")]
    assert reversals(other_entity, window_minutes=30) == ()
    anonymous = [_row(1, AT, action="create", entity_id=None),
                 _row(2, _at(9, 5), action="void", entity_id=None)]
    assert reversals(anonymous, window_minutes=30) == ()

def test_off_hours_boundaries_weekend_and_own_offset() -> None:
    off_rows = [_row(4, _at(17)), _row(1, _at(10, 0, day=5)), _row(6, "2026-09-08T07:00:00+02:00"),
            _row(2, _at(20, 0, day=5)), _row(3, _at(8, 59)), _row(7, AT), _row(8, _at(16, 59)),
            _row(5, _at(12), actor="ben")]
    flagged = off_hours(off_rows, day_start=OPEN, day_end=CLOSE, workdays=range(5))
    assert flagged == (OffHours(1, "ada", "non_workday"), OffHours(2, "ada", "non_workday"),
                       OffHours(3, "ada", "before_hours"), OffHours(4, "ada", "after_hours"),
                       OffHours(6, "ada", "before_hours"))
    closed = off_hours([_row(9, _at(10))], day_start=OPEN, day_end=CLOSE, workdays=())
    assert closed == (OffHours(9, "ada", "non_workday"),)
    shift = off_hours([_row(10, _at(10, 0, day=5))], day_start=OPEN, day_end=CLOSE, workdays=(5, 6))
    assert shift == ()

def test_velocity_bursts_actor_order_and_window_end_exclusive() -> None:
    rows = [_row(7, _at(7), actor="ben"), _row(1, _at(8)), _row(2, _at(8, 20)), _row(3, _at(8, 59)),
            _row(4, AT), _row(5, _at(9, 10)), _row(6, _at(9, 20)), _row(8, _at(7, 10), actor="ben"),
            _row(9, _at(7, 20), actor="ben"), _row(10, _at(12), actor="cy"),
            _row(11, _at(12, 30), actor="cy"), _row(12, _at(12), actor="dan"),
            _row(13, _at(12, 30), actor="dan"),
            _row(14, _at(13), actor="dan")]
    assert bursts(rows, threshold=2) == (
        Burst("ada", "2026-09-07T08:00:00+00:00", (1, 2, 3)),
        Burst("ada", "2026-09-07T09:00:00+00:00", (4, 5, 6)),
        Burst("ben", "2026-09-07T07:00:00+00:00", (7, 8, 9)))

def test_velocity_custom_window_and_threshold_one() -> None:
    velocity_rows = [_row(1, AT), _row(2, _at(9, 29)),
            _row(3, _at(9, 30)), _row(4, _at(9, 59))]
    found = bursts(velocity_rows, threshold=1, window_minutes=30)
    assert [burst.audit_ids for burst in found] == [(1, 2), (3, 4)]
    assert bursts(velocity_rows[:1], threshold=1, window_minutes=30) == ()

def test_entity_history_status_timeline_and_continuity() -> None:
    entity_rows = [_row(5, _at(9, 30), action="transition",
                 detail={"from": "pending", "to": "suspended"}),
            _row(2, AT, action="create", detail={"status": "draft"}), _row(3, _at(9, 10)),
            _row(4, _at(9, 20), action="transition",
                 detail={"from": "draft", "to": "active", "reason": " approved "}),
            _row(6, _at(9, 40), action="create", detail={"status": "archived"}),
            _row(7, _at(9, 15), action="transition", entity="fixture",
                 detail={"from": "scheduled", "to": "played"}),
            _row(8, _at(9, 5), action="create", entity_id=8,
                 detail={"status": "draft"})]
    assert history(entity_rows, "team", 7) == (
        HistoryEntry(2, "2026-09-07T09:00:00+00:00", "create", None, "draft", None, True),
        HistoryEntry(3, "2026-09-07T09:10:00+00:00", "update", "draft", "draft", None, True),
        HistoryEntry(4, "2026-09-07T09:20:00+00:00", "transition", "draft", "active",
                     "approved", True),
        HistoryEntry(5, "2026-09-07T09:30:00+00:00", "transition", "pending",
                     "suspended", None, False),
        HistoryEntry(6, "2026-09-07T09:40:00+00:00", "create", None, "archived",
                     None, False))

def test_entity_history_missing_status_from_and_tuple_json_row() -> None:
    entity_rows = [_row(1, AT, action="create"),
            _row(2, _at(9, 10), action="transition", detail={"to": "active"})]
    entity_entries = history(entity_rows, "team", 7)
    assert [(e.status_before, e.status_after, e.continuous) for e in entity_entries] == [
        (None, None, True), (None, "active", True)]
    assert history(entity_rows, "fixture", 7) == ()
    tuple_row = (1, datetime(2026, 9, 7, 9, tzinfo=timezone.utc), "ada", "create",
                 "team", 7, '{"status": "draft"}', "p", "h1")
    assert history([tuple_row], "team", 7) == (
        HistoryEntry(1, "2026-09-07T09:00:00+00:00", "create", None, "draft", None, True),)

def test_chain_clean_empty_and_custom_genesis() -> None:
    chain_rows = [_row(2, _at(10), prev="h1", digest="h2"), _row(1, AT, prev=GENESIS, digest="h1"),
            _row(3, _at(11), prev="h2", digest="h3")]
    assert chain(chain_rows) == (True, (), (), "h3")
    assert chain([]) == (True, (), (), None)
    assert chain([_row(1, AT, prev="gen", digest="a")], genesis="gen") == (
        True, (), (), "a")

def test_chain_broken_missing_and_genesis_gaps() -> None:
    broken = [_row(1, AT, prev=GENESIS, digest="h1"),
              _row(2, _at(10), prev="ghost", digest="h2")]
    assert chain(broken) == (
        False, (ChainGap(2, "broken_link", "h1", "ghost"),
                ChainGap(2, "missing_link", "h1", "ghost")), (), "h2")
    orphan = chain([_row(1, AT, prev="ghost", digest="h1")])
    assert [gap.kind for gap in orphan.gaps] == ["genesis_mismatch", "missing_link"]
    assert orphan.gaps[0].expected_prev == GENESIS and not orphan.ok
    shifted = [_row(1, AT, prev="h2", digest="h1"),
               _row(2, _at(10), prev="h1", digest="h2")]
    assert chain(shifted).gaps == (ChainGap(1, "genesis_mismatch", GENESIS, "h2"),)

def test_chain_duplicate_link_and_duplicate_hash() -> None:
    chain_rows = [_row(1, AT, prev=GENESIS, digest="h1"), _row(2, _at(10), prev="h1", digest="h2"),
            _row(3, _at(11), prev="h1", digest="h2")]
    assert chain(chain_rows) == (
        False, (ChainGap(3, "broken_link", "h2", "h1"),
                ChainGap(3, "duplicate_link", "h2", "h1")),
        (("h2", (2, 3)),), "h2")

def test_audit_refusals() -> None:
    with refusal_batch("audit_refusals") as case:
        case('reversal_window_invalid', lambda: reversals([], window_minutes=-1))
        case("off_hours_time_aware", lambda: off_hours(
            [], day_start=time(9, tzinfo=timezone.utc), day_end=CLOSE, workdays=range(5)))
        case("off_hours_window_invalid", lambda: off_hours(
            [], day_start=OPEN, day_end=OPEN, workdays=range(5)))
        case("off_hours_weekday_invalid", lambda: off_hours(
            [], day_start=OPEN, day_end=CLOSE, workdays=(0, 7)))
        case("velocity_threshold_invalid", lambda: bursts([], threshold=0))
        case("velocity_window_invalid", lambda: bursts([], threshold=1, window_minutes=0))
        case("history_entity_blank", lambda: history([], " ", 7))
        case("history_entity_id_invalid", lambda: history([], "team", 0))
        case("audit_create_detail", lambda: history(
            [_row(1, AT, action="create", detail={"status": 7})], "team", 7))
        case("audit_transition_detail", lambda: history(
            [_row(1, AT, action="transition", detail={"from": "draft"})], "team", 7))
        case("chain_genesis_bad", lambda: chain([], genesis=" "))
        case("audit_field_missing", lambda: summary(
            [{k: v for k, v in _row(1, AT).items() if k != "hash"}]))
        case("audit_row_shape", lambda: summary([("only",)]))
        case("audit_id_invalid", lambda: summary([_row(0, AT)]))
        case("audit_entity_id_invalid", lambda: summary([_row(1, AT, entity_id=-1)]))
        case("audit_prev_hash_invalid", lambda: summary([_row(1, AT, prev="")]))
        case("audit_hash_invalid", lambda: summary([_row(1, AT, digest=" ")]))
        case("audit_actor_bad", lambda: summary([_row(1, AT, actor=" ")]))
        case("audit_action_bad", lambda: summary([_row(1, AT, action="")]))
        case("audit_entity_bad", lambda: summary([_row(1, AT, entity=None)]))
        case("audit_time_invalid", lambda: summary([_row(1, "yesterday")]))
        case("audit_time_naive", lambda: summary([_row(1, "2026-09-07T09:00:00")]))
        case("audit_detail_invalid", lambda: summary([_row(1, AT, detail="[1]")]))
        case('audit_id_duplicate', lambda: summary([_row(1, AT), _row(1, AT)]))
