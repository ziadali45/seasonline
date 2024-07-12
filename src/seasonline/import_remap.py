"""Import id remapping, reference rewriting and outcome retry sets.

Split from ``import_validation`` at the remap seam: compatibility,
field validation and dependency ordering stay there, while the
sequential id plan, reference rewriting and partial-import
classification live here.  ``import_validation`` re-exports the
public names.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from seasonline.errors import is_blank as _blank
from seasonline.errors import is_int_at_least as _int_at_least
from seasonline.errors import refuse_input_if as _fail

RemapRow = Mapping[str, object]


class ImportClassification(NamedTuple):
    applied: tuple[tuple[str, int], ...]
    skipped: tuple[tuple[str, int, str], ...]
    failed: tuple[tuple[str, int, str], ...]
    complete: bool
    partial: bool



def plan_id_remap(tables: Mapping[str, Sequence[RemapRow]],
                  starts: Mapping[str, int] | None = None) -> dict[str, dict[int, int]]:
    start_at = dict(starts or {})
    unknown = sorted(set(start_at) - set(tables))
    _fail(bool(unknown), "remap_start_unknown", f"starts for absent entities {unknown}")
    for entity, start in sorted(start_at.items()):
        _fail(not _int_at_least(start, 1), "remap_start_invalid", f"{entity} start {start!r}")
    plan: dict[str, dict[int, int]] = {}
    for entity in sorted(tables):
        mapping: dict[int, int] = {}
        for index, row in enumerate(tables[entity]):
            _fail("id" not in row, "remap_id_missing", f"{entity}[{index}] has no id")
            old = row["id"]
            _fail(not _int_at_least(old, -2**31), "remap_id_type", f"{entity}[{index}].id {old!r}")
            old_id = old if type(old) is int else 0
            _fail(old_id < 1, "remap_id_nonpositive", f"{entity}[{index}].id {old_id}")
            _fail(old_id in mapping, "remap_id_duplicate", f"{entity} id {old_id} twice")
            mapping[old_id] = start_at.get(entity, 1) + len(mapping)
        plan[entity] = mapping
    return plan

def rewrite_references(row: RemapRow, references: Mapping[str, str],
                       remap: Mapping[str, Mapping[int, int]],
                       *, on_missing: str = "refuse") -> dict[str, object]:
    _fail(on_missing not in ("refuse", "keep"), "reference_mode_unknown", f"mode {on_missing!r}")
    rewritten = dict(row)
    for field in sorted(references):
        target = references[field]
        _fail(_blank(target), "reference_entity_blank", f"reference {field} blank entity")
        value = rewritten.get(field)
        if value is not None:
            _fail(not _int_at_least(value, -2**31), "reference_type", f"{field} id {value!r}")
            old_id = value if type(value) is int else 0
            mapped = remap.get(target, {}).get(old_id)
            _fail(mapped is None and on_missing == "refuse", "reference_unmapped",
              f"{field}={old_id} not in {target}")
            if mapped is not None:
                rewritten[field] = mapped
    return rewritten

def classify_outcomes(entries: Sequence[RemapRow]) -> ImportClassification:
    seen: set[tuple[str, int]] = set()
    applied: list[tuple[str, int]] = []
    skipped: list[tuple[str, int, str]] = []
    failed: list[tuple[str, int, str]] = []
    for entry in entries:
        entity, index, state = entry.get("entity"), entry.get("index"), entry.get("status")
        _fail(_blank(entity), "outcome_entity_invalid", f"entity {entity!r}")
        name = entity.strip() if isinstance(entity, str) else ""
        _fail(not _int_at_least(index, 0), "outcome_index_invalid", f"index {index!r}")
        at = index if type(index) is int else -1
        _fail(state not in ("applied", "skipped", "failed"), "outcome_state_unknown", f"{state!r}")
        _fail((name, at) in seen, "outcome_duplicate", f"{name}[{at}] twice")
        seen.add((name, at))
        note = entry.get("reason")
        _fail(note is not None and not isinstance(note, str), "outcome_reason_type", f"{note!r}")
        text = note.strip() if isinstance(note, str) else ""
        _fail(state == "applied" and bool(text), "outcome_reason_unexpected", f"{name}[{at}]")
        _fail(state != "applied" and not text, "outcome_reason_required", f"{name}[{at}]")
        if state == "applied":
            applied.append((name, at))
        if state != "applied":
            (skipped if state == "skipped" else failed).append((name, at, text))
    return ImportClassification(tuple(sorted(applied)), tuple(sorted(skipped)),
                                tuple(sorted(failed)), not skipped and not failed,
                                bool(applied) and bool(skipped or failed))

def retry_set(outcome: ImportClassification, *, include_skipped: bool = False,
              attempts: Mapping[tuple[str, int], int] | None = None,
              max_attempts: int | None = None) -> tuple[tuple[str, int], ...]:
    _fail(max_attempts is not None and not _int_at_least(max_attempts, 1),
          "retry_limit_invalid", f"max_attempts {max_attempts!r}")
    known = set(outcome.applied) | {(e, i) for e, i, _ in outcome.skipped + outcome.failed}
    done = dict(attempts or {})
    for key in sorted(done):
        _fail(key not in known, "retry_attempt_unknown", f"attempts for unknown row {key}")
        _fail(not _int_at_least(done[key], 0), "retry_attempt_invalid", f"{key}={done[key]!r}")
    candidates = [(e, i) for e, i, _ in outcome.failed]
    candidates += [(e, i) for e, i, _ in outcome.skipped] if include_skipped else []
    candidates = [k for k in candidates if max_attempts is None or done.get(k, 0) < max_attempts]
    return tuple(sorted(candidates))
