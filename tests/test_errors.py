import pytest

from seasonline.errors import (
    InputError,
    RefusalError,
    StorageError,
    require,
    require_actor,
    require_input,
    require_reason,
)


def test_exit_codes() -> None:
    assert InputError("x", "m").exit_code == 2
    assert RefusalError("x", "m").exit_code == 1
    assert StorageError("x", "m").exit_code == 1
    assert str(RefusalError("some_code", "went wrong")) == "some_code: went wrong"


def test_require_helpers() -> None:
    require(True, "c", "m")
    require_input(True, "c", "m")
    with pytest.raises(RefusalError):
        require(False, "c", "m")
    with pytest.raises(InputError):
        require_input(False, "c", "m")


def test_reason_and_actor_must_be_non_blank() -> None:
    assert require_reason("  late tackle  ") == "late tackle"
    assert require_actor(" secretary ") == "secretary"
    for bad in (None, "", "   "):
        with pytest.raises(InputError):
            require_reason(bad)
        with pytest.raises(InputError):
            require_actor(bad)


def test_require_status_names_actual_status() -> None:
    from seasonline.errors import require_status

    require_status({"status": "open"}, ("open", "in-progress"),
                   "task_not_open", "task")
    with pytest.raises(RefusalError) as caught:
        require_status({"status": "done"}, ("open",), "task_not_open", "task")
    assert caught.value.code == "task_not_open"
    assert caught.value.message == "task is done"
    assert caught.value.exit_code == 1
