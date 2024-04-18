"""Shared CLI argument shapes: exact flags, kinds and requiredness."""

from seasonline import cli_verb_types as shapes
from seasonline.cli_registry import all_verbs


def _flags(shape: tuple) -> list[tuple[str, str, bool]]:
    return [(arg.name, arg.kind, arg.required) for arg in shape]


def test_only_and_reason_shapes() -> None:
    assert _flags(shapes.BRACKET_ONLY) == [("bracket_id", "int", True)]
    assert _flags(shapes.SHEET_REASON) == [
        ("sheet_id", "int", True), ("reason", "text", True)]
    assert _flags(shapes.TASK_ONLY) == [("task_id", "int", True)]
    assert _flags(shapes.RESULT_ONLY) == [("result_id", "int", True)]


def test_dated_and_pair_shapes() -> None:
    assert _flags(shapes.BRACKET_AS_OF) == [
        ("bracket_id", "int", True), ("as_of", "date", True)]
    assert _flags(shapes.PLAYER_SEASON) == [
        ("player_id", "int", True), ("season_id", "int", True)]
    assert _flags(shapes.KIT_QUANTITY) == [
        ("kit_item_id", "int", True), ("quantity", "int", True)]
    assert _flags(shapes.SEASON_PATH) == [
        ("season_id", "int", True), ("path", "text", True)]


def test_verbs_use_the_shared_shapes() -> None:
    by_name = {verb.name: verb for verb in all_verbs()}
    assert by_name["bracket show"].args == shapes.BRACKET_ONLY
    assert by_name["bracket seed"].args == shapes.BRACKET_AS_OF
    assert by_name["team-sheet lock"].args == shapes.SHEET_ONLY
    assert by_name["kit issue"].args == shapes.KIT_QUANTITY
    assert by_name["season export"].args == shapes.SEASON_PATH
    assert by_name["team statement"].args[:2] == shapes.TEAM_SEASON
    assert by_name["player analytics"].args[:2] == shapes.PLAYER_SEASON


def test_every_verb_arg_name_is_unique_within_the_verb() -> None:
    for declared_verb in all_verbs():
        names = [arg.name for arg in declared_verb.args]
        assert len(names) == len(set(names)), declared_verb.name
