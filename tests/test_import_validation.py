"""Import planning checks with exact expectations.
"""

from __future__ import annotations

import pytest

from seasonline.import_validation import (
    Compatibility,
    DuplicateKey,
    FieldSpec,
    ImportClassification,
    retry_set,
    validate_bundle,
)
from seasonline.import_validation import check_bundle_compatibility as compat
from seasonline.import_validation import classify_outcomes as classify
from seasonline.import_validation import dependency_order as order
from seasonline.import_validation import duplicate_natural_keys as dup_keys
from seasonline.import_validation import plan_id_remap as remap
from seasonline.import_validation import rewrite_references as rewrite
from seasonline.import_validation import validate_rows as validate
from tests.factories import refusal_batch

TEAM_FIELDS = (FieldSpec("name", "str"), FieldSpec("tier", "int"),
               FieldSpec("note", "str", False), FieldSpec("active", "bool", False),
               FieldSpec("rating", "number", False))
def _entry(entity: str, index: int, status: str,
           reason: object = None) -> dict[str, object]:
    entry_entry: dict[str, object] = {"entity": entity, "index": index, "status": status}
    if reason is not None:
        entry_entry["reason"] = reason
    return entry_entry

MIXED = [_entry("team", 2, "failed", "db locked"), _entry("league", 0, "applied"),
         _entry("team", 0, "applied"), _entry("team", 1, "skipped", " duplicate "),
         _entry("league", 1, "failed", "bad ref")]

@pytest.mark.parametrize(("version", "current", "oldest", "expected"), [
    (3, 3, 1, Compatibility(3, 0, "current")),
    (1, 3, 1, Compatibility(1, 2, "older_supported")),
    (2, 4, 2, Compatibility(2, 2, "older_supported")),])
def test_compatibility_window_edges(version: int, current: int, oldest: int,
                                    expected: Compatibility) -> None:
    assert compat(version, current_version=current, oldest_supported=oldest) == expected

def test_validate_aggregates_every_problem_in_order() -> None:
    validate_rows: list[object] = [
        {"name": " Rovers ", "tier": 1, "note": None, "active": True, "rating": 2},
        {"tier": "1", "extra": 1, "aaa": 2},
        "not-a-row",
        {"name": "  ", "tier": True, "active": 1, "rating": float("inf")},
        {"name": "City", "tier": 2, "note": ""},
    ]
    problems = validate("team", validate_rows, TEAM_FIELDS)
    assert [(p.row_index, p.field, p.code) for p in problems] == [
        (1, "name", "missing_required"), (1, "tier", "wrong_type"), (1, "aaa", "unknown_field"),
        (1, "extra", "unknown_field"), (2, "", "row_not_object"), (3, "name", "blank_value"),
        (3, "tier", "wrong_type"), (3, "active", "wrong_type"), (3, "rating", "wrong_type"),
        (4, "note", "blank_value")]
    assert problems[0].entity == "team" and problems[0].message == "team[1].name required"
    relaxed = validate("team", validate_rows, TEAM_FIELDS, allow_unknown=True)
    assert [p.code for p in relaxed] == ["missing_required", "wrong_type", "row_not_object",
        "blank_value", "wrong_type", "wrong_type", "wrong_type", "blank_value"]

def test_validate_clean_and_optional_fields() -> None:
    clean = [{"name": "Rovers", "tier": 1}, {"name": "City", "tier": 2, "note": None}]
    assert validate("team", clean, TEAM_FIELDS) == ()
    assert validate("team", [], TEAM_FIELDS) == ()

@pytest.mark.parametrize(("value", "codes"), [
    (2, ()), (2.5, ()), (-1, ()), (0, ()),
    (True, ("wrong_type",)), ("2", ("wrong_type",)),
    (float("nan"), ("wrong_type",)), (float("-inf"), ("wrong_type",)),])
def test_number_kind_boundaries(value: object, codes: tuple[str, ...]) -> None:
    found = validate("team", [{"rating": value}], (FieldSpec("rating", "number"),))
    assert tuple(p.code for p in found) == codes

def test_validate_bundle_orders_entities_and_flags_unknown() -> None:
    tables = {"team": [{"name": "Rovers"}], "alien": [{}], "league": [{"name": 5}]}
    specs = {"team": TEAM_FIELDS, "league": (FieldSpec("name", "str"),)}
    problems = validate_bundle(tables, specs)
    assert [(p.entity, p.row_index, p.code) for p in problems] == [
        ("alien", -1, "unknown_entity"), ("league", 0, "wrong_type"),
        ("team", 0, "missing_required")]
    tidy = {"team": [{"name": "Rovers", "tier": 1, "legacy": True}]}
    assert validate_bundle(tidy, specs, allow_unknown=True) == ()

def test_dup_keys_within_and_against_existing() -> None:
    dup_rows = [{"name": "Rovers", "season": 1}, {"name": "City", "season": 1},
            {"name": "Rovers", "season": 1}, {"name": "Town", "season": 2},
            {"name": "City", "season": 1}, {"name": "Solo", "season": 3}]
    found = dup_keys("team", dup_rows, ("name", "season"),
                                   existing=[("Town", 2), ("Ghost", 9)])
    assert found == (DuplicateKey(("Rovers", 1), (0, 2), False),
                     DuplicateKey(("City", 1), (1, 4), False),
                     DuplicateKey(("Town", 2), (3,), True))

def test_dup_keys_are_type_sensitive() -> None:
    dup_rows = [{"code": 1}, {"code": True}, {"code": 1}]
    found = dup_keys("team", dup_rows, ("code",), existing=[(True,)])
    assert [(dup.indices, dup.collides_existing) for dup in found] == [((0, 2), False),
                                                                        ((1,), True)]
    assert [type(dup.key[0]) for dup in found] == [int, bool]
    assert dup_keys("team", [{"code": 1}, {"code": 2}], ("code",)) == ()

def test_order_parents_first_alphabetical_ties() -> None:
    graph = {"fixture": ["division", "team"], "team": ["division"],
             "division": ["season"], "season": ["league"], "league": [], "venue": []}
    assert order(graph) == ("league", "season", "division", "team",
                                       "fixture", "venue")
    assert order({}) == ()
    assert order({"only": []}) == ("only",)

def test_remap_sequential_per_entity() -> None:
    tables = {"team": [{"id": 10}, {"id": 7}, {"id": 42}],
              "league": [{"id": 5}], "empty": []}
    remap_plan = remap(tables, {"team": 100})
    assert remap_plan == {"empty": {}, "league": {5: 1}, "team": {10: 100, 7: 101, 42: 102}}
    assert list(remap_plan) == ["empty", "league", "team"]
    assert remap({"team": [{"id": 3}]}, {"team": 1}) == {"team": {3: 1}}

def test_rewrite_copies_and_passes_none() -> None:
    rewrite_row = {"id": 1, "team_id": 10, "venue_id": None, "name": "Derby"}
    refs = {"team_id": "team", "venue_id": "venue", "official_id": "official"}
    rewritten = rewrite(rewrite_row, refs, {"team": {10: 100}})
    assert rewritten == {"id": 1, "team_id": 100, "venue_id": None, "name": "Derby"}
    assert rewrite_row["team_id"] == 10 and rewritten is not rewrite_row
    kept = rewrite({"team_id": 99}, {"team_id": "team"}, {"team": {}},
                              on_missing="keep")
    assert kept == {"team_id": 99}

def test_classify_mixed_partial_import() -> None:
    assert classify(MIXED) == ImportClassification(
        (("league", 0), ("team", 0)), (("team", 1, "duplicate"),),
        (("league", 1, "bad ref"), ("team", 2, "db locked")), False, True)

def test_classify_complete_empty_and_all_failed() -> None:
    done = classify([_entry(" team ", 0, "applied")])
    assert done == ImportClassification((("team", 0),), (), (), True, False)
    empty = classify([])
    assert (empty.complete, empty.partial, empty.failed) == (True, False, ())
    sunk = classify([_entry("team", 3, "failed", "boom")])
    assert (sunk.complete, sunk.partial, sunk.failed) == (False, False,
                                                          (("team", 3, "boom"),))

@pytest.mark.parametrize(("include_skipped", "attempts", "cap", "expected"), [
    (False, None, None, (("league", 1), ("team", 2))),
    (True, None, None, (("league", 1), ("team", 1), ("team", 2))),
    (False, {("league", 1): 2, ("team", 2): 1}, 2, (("team", 2),)),
    (True, {("team", 1): 3}, 3, (("league", 1), ("team", 2))),
    (False, {("team", 0): 9}, 1, (("league", 1), ("team", 2))),])
def test_retry_set_variants(include_skipped: bool,
                            attempts: dict[tuple[str, int], int] | None, cap: int | None,
                            expected: tuple[tuple[str, int], ...]) -> None:
    outcome = classify(MIXED)
    assert retry_set(outcome, include_skipped=include_skipped, attempts=attempts,
                     max_attempts=cap) == expected

def test_import_refusals() -> None:
    with refusal_batch("import_refusals") as case:
        case("bundle_window_invalid", lambda: compat(2, current_version=2, oldest_supported=3))
        case("bundle_version_type", lambda: compat("3", current_version=3, oldest_supported=1))
        case("bundle_version_nonpositive", lambda: compat(0, current_version=3, oldest_supported=1))
        case("bundle_version_future", lambda: compat(4, current_version=3, oldest_supported=1))
        case("bundle_version_too_old", lambda: compat(1, current_version=4, oldest_supported=2))
        case("import_entity_blank", lambda: validate(" ", [], TEAM_FIELDS))
        case("field_spec_empty", lambda: validate("team", [], ()))
        case("field_name_blank", lambda: validate("team", [], (FieldSpec(" ", "str"),)))
        case("field_spec_duplicate", lambda: validate(
            "team", [], (FieldSpec("name", "str"), FieldSpec("name", "int"))))
        case("field_kind_unknown", lambda: validate("team", [], (FieldSpec("starts", "date"),)))
        case("natural_key_entity_blank", lambda: dup_keys(" ", [], ("name",)))
        case("natural_key_fields_empty", lambda: dup_keys("team", [], ()))
        case("natural_key_field_blank", lambda: dup_keys("team", [], (" ",)))
        case("natural_key_field_duplicate", lambda: dup_keys("team", [], ("name", "name")))
        case("natural_key_existing_arity", lambda: dup_keys(
            "team", [], ("name", "season"), existing=[("Rovers",)]))
        case("natural_key_existing_unhashable", lambda: dup_keys(
            "team", [], ("name",), existing=[(["Rovers"],)]))
        case("natural_key_missing", lambda: dup_keys("team", [{"season": 1}], ("name", "season")))
        case("natural_key_blank", lambda: dup_keys("team", [{"name": " "}], ("name",)))
        case("natural_key_unhashable", lambda: dup_keys("team", [{"name": ["Rovers"]}], ("name",)))
        case("dependency_entity_blank", lambda: order({"": []}))
        case("dependency_name_blank", lambda: order({"team": [" "]}))
        case("dependency_duplicate", lambda: order({"team": ["league", "league"], "league": []}))
        case("dependency_unknown", lambda: order({"team": ["ghost"]}))
        case("dependency_cycle", lambda: order({"a": ["b"], "b": ["a"], "c": []}))
        case("remap_start_unknown", lambda: remap({"team": []}, {"ghost": 5}))
        case("remap_start_invalid", lambda: remap({"team": []}, {"team": 0}))
        case("remap_id_missing", lambda: remap({"team": [{"name": "Rovers"}]}))
        case("remap_id_type", lambda: remap({"team": [{"id": "7"}]}))
        case("remap_id_nonpositive", lambda: remap({"team": [{"id": -3}]}))
        case("remap_id_duplicate", lambda: remap({"team": [{"id": 7}, {"id": 7}]}))
        case("reference_mode_unknown", lambda: rewrite({}, {}, {}, on_missing="guess"))
        case("reference_entity_blank", lambda: rewrite({"team_id": 1}, {"team_id": " "}, {}))
        case("reference_type", lambda: rewrite(
            {"team_id": "10"}, {"team_id": "team"}, {"team": {10: 100}}))
        case("reference_unmapped", lambda: rewrite(
            {"team_id": 99}, {"team_id": "team"}, {"team": {10: 100}}))
        case("outcome_entity_invalid", lambda: classify([_entry(" ", 0, "applied")]))
        case("outcome_index_invalid", lambda: classify([_entry("team", -1, "applied")]))
        case("outcome_state_unknown", lambda: classify([_entry("team", 0, "done")]))
        case("outcome_duplicate", lambda: classify([_entry("team", 0, "applied"),
                                                 _entry("team", 0, "applied")]))
        case("outcome_reason_type", lambda: classify([_entry("team", 0, "failed", 7)]))
        case("outcome_reason_unexpected", lambda: classify([_entry("team", 0, "applied", "why")]))
        case("outcome_reason_required", lambda: classify([_entry("team", 0, "skipped")]))
        case("retry_limit_invalid", lambda: retry_set(classify(MIXED), max_attempts=0))
        case("retry_attempt_unknown",
             lambda: retry_set(classify(MIXED), attempts={("ghost", 0): 1}))
        case('retry_attempt_invalid',
             lambda: retry_set(classify(MIXED), attempts={('team', 2): -1}))
