from seasonline.errors import (
    InputError,
    RefusalError,
    StorageError,
    collect_blockers,
    require,
    require_actor,
    require_input,
    require_reason,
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
    from seasonline.errors import require_status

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
