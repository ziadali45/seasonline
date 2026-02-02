from seasonline.errors import (
    InputError,
    RefusalError,
    StorageError,
    collect_blockers,
    refuse_status,
    require,
    require_actor,
    require_input,
    require_positive,
    require_reason,
    require_status,
)
from tests.factories import refused


def test_exit_codes() -> None:
    assert InputError("x", "m").exit_code == 2
    assert RefusalError("x", "m").exit_code == 1
    assert StorageError("x", "m").exit_code == 1
    assert str(RefusalError("some_code", "went wrong")) == "some_code: went wrong"


def test_require_helpers() -> None:
    require(True, "c", "m")
    require_input(True, "c", "m")
    with refused("c"):
        require(False, "c", "m")
    with refused("c", InputError):
        require_input(False, "c", "m")


def test_reason_and_actor_must_be_non_blank() -> None:
    assert require_reason("  late tackle  ") == "late tackle"
    assert require_actor(" secretary ") == "secretary"
    for bad in (None, "", "   "):
        with refused("reason_required", InputError):
            require_reason(bad)
        with refused("actor_required", InputError):
            require_actor(bad)


def test_require_status_names_actual_status() -> None:
    require_status({"status": "open"}, ("open", "in-progress"),
                   "task_not_open", "task")
    with refused("task_not_open", message="task is done"):
        require_status({"status": "done"}, ("open",), "task_not_open", "task")


def test_collect_blockers_keeps_declaration_order() -> None:
    checks = ((True, "first"), (False, "skipped"), (True, "second"),
              (False, "also skipped"), (True, "third"))
    assert collect_blockers(checks) == ["first", "second", "third"]
    assert collect_blockers(()) == []
    assert collect_blockers(((False, "only"),)) == []


def test_planning_guard_spellings_share_one_home() -> None:
    from seasonline.errors import is_blank, is_int_at_least, refuse_input_if

    refuse_input_if(False, "guard_code", "not raised")
    with refused("guard_code", InputError, message="defect named"):
        refuse_input_if(True, "guard_code", "defect named")
    assert [is_blank(v) for v in (" x ", "", "  ", None, 7, b"x")] == [
        False, True, True, True, True, True]
    assert [is_int_at_least(v, 1) for v in (1, 0, True, "1", 1.0, None)] == [
        True, False, False, False, False, False]
    assert is_int_at_least(0, 0) and not is_int_at_least(-1, 0)


def test_refuse_status_names_actual_status() -> None:
    refuse_status({"status": "issued"}, ("void", "written-off"),
                  "invoice_closed", "invoice")  # open invoice passes
    with refused("invoice_closed", message="invoice is written-off"):
        refuse_status({"status": "written-off"}, ("void", "written-off"),
                      "invoice_closed", "invoice")  # closed refuses
    with refused("payment_closed", message="payment is reversed"):
        refuse_status({"status": "reversed"}, ("reversed", "refunded"),
                      "payment_closed", "payment")


def test_refuse_status_detail_suffix() -> None:
    with refused("invoice_not_allocatable",
                 message="invoice 7 is paid, cannot allocate"):
        refuse_status({"status": "paid"}, ("paid",),
                      "invoice_not_allocatable", "invoice 7",
                      detail=", cannot allocate")


def test_require_positive_returns_value_or_refuses() -> None:
    assert require_positive(1, "amount", "must be positive") == 1
    assert require_positive(250_00, "amount", "must be positive") == 250_00
    with refused("amount", InputError, "must be positive"):
        require_positive(0, "amount", "must be positive")
    with refused("amount", InputError, "must be positive"):
        require_positive(-500, "amount", "must be positive")  # negative too


def test_status_guards_agree_on_message_shape() -> None:
    row = {"status": "cancelled"}
    messages = []
    for guard in (
            lambda: require_status(row, ("scheduled",), "fixture_x", "fixture"),
            lambda: refuse_status(row, ("cancelled",), "fixture_x", "fixture")):
        try:
            guard()
        except RefusalError as caught:
            messages.append((caught.code, caught.message))
    assert messages == [("fixture_x", "fixture is cancelled")] * 2


def test_require_positive_never_clamps_to_zero() -> None:
    for bad_value in (0, -1, -99_999):
        with refused("kit_quantity", InputError, "issue quantity"):
            require_positive(bad_value, "kit_quantity",
                             "issue quantity must be positive")


def test_refuse_negative_names_owner_and_code() -> None:
    from seasonline.errors import refuse_negative

    refuse_negative("x_negative", "band 'U12'", 0, 3)
    with refused("x_negative", InputError):
        refuse_negative("x_negative", "band 'U12'", 3, -1)


def test_refuse_range_bounds_and_message() -> None:
    from seasonline.errors import InputError, refuse_range
    from tests.factories import refusal_batch

    refuse_range(0, 0, 14, "rest_range", "minimum rest", " days")
    refuse_range(14, 0, 14, "rest_range", "minimum rest", " days")
    with refusal_batch("refuse_range_bounds") as case:
        case("rest_range", lambda: refuse_range(-1, 0, 14, "rest_range",
                                                "minimum rest", " days"))
        case("rest_range", lambda: refuse_range(15, 0, 14, "rest_range",
                                                "minimum rest", " days"))
    try:
        refuse_range(15, 0, 14, "rest_range", "minimum rest", " days")
    except InputError as caught:
        assert caught.message == "minimum rest must lie in 0..14 days"
    else:
        raise AssertionError("refuse_range accepted an out-of-range value")
