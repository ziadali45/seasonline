# Contributing to Seasonline

Seasonline is a single-tenant operations CLI: correctness of money,
eligibility and standings arithmetic matters more than feature count.
Changes are expected to keep every invariant below green.

## Development setup

```bash
uv sync --extra dev --locked
uv run seasonline --db /tmp/seasonline.db init
uv run seasonline --db /tmp/seasonline.db seed-demo
uv run pytest -q
```

Python 3.10, 3.11 and 3.12 are supported. Runtime dependencies are only
`structlog`, `prometheus-client` and `sentry-sdk`; adding a dependency
needs a use in shipped code, a lockfile update, and a note in the pull
request explaining why the standard library was not enough.

## Where code belongs

- `specs*.py` declares entities once. DDL, validation, generic CLI verbs
  and the command index derive from the declaration; never hand-write a
  second copy of a field list.
- `domain_*.py` holds workflow rules. A domain write is decorated with
  `@atomic("action_name")` so validation and writes share one
  `BEGIN IMMEDIATE` boundary; per-row sweeps keep an explicit transaction
  per row and say why in a comment.
- Pure planning engines (`*_plan.py`, `*_planning.py`, `*_rules.py`,
  `*_tariff.py`, `*_aggregate.py`, `*_projection.py`) take explicit
  inputs and dates, return exact values, and refuse invalid input with a
  typed error. No wall clock, no database access, no silent clamping.
- `cli_registry.py` declares every verb and role gate; handler keys
  derive from verb names. `cli_handlers.bind` adapts domain functions by
  parameter name, so a renamed flag fails the binding audit test.
- Reports are rows in `reports.py` with explicit per-placeholder binds.
  Adding a report is adding a row, not a new function.

## Invariants the test suite enforces

- Money is integer cents; fractional cents are refused, never rounded.
- Derived fields cannot be set through generic add/update verbs.
- Domain-managed entities refuse the generic `transition` verb.
- No query inside a loop in domain modules (batch with `json_each`).
- No `assert` or `type: ignore` in `src/`; errors are typed with stable
  codes and exit codes 0 (answered), 1 (refused/negative), 2 (bad input).
- Modules stay small (p90 at most 260 lines, nothing over 500).
- Duplication ceilings in `scripts/check_duplication.py` only ratchet
  down. If a change breaches them, convert the repeated shape into one
  shared home instead of raising a ceiling.
- Database, backup and export files are created `0600`; every mutation
  writes a hash-chained audit row with a non-blank actor.
- `docs/commands.md` is generated; regenerate it after registry changes
  and keep the README catalogue counts in step (a guard test checks).

## Writing tests

Assert exact outcomes and stable refusal codes, not shapes. The
`refused("code")` helper in `tests/factories.py` is the one spelling for
refusal assertions. Property tests live in `tests/test_properties.py`
and use exhaustive small domains or fixed seeds so failures reproduce.
New domain behaviour needs the happy path, the refusal path, and the
boundary value (dates are inclusive/exclusive exactly as documented).

## Commits and releases

Small logical commits, conventional prefixes (`feat:`, `fix:`,
`refactor:`, `test:`, `docs:`, `chore:`), each green on its own.
Refactoring deletes the replaced code in the same commit. Versions move
with `vX.Y.Z` tags; `pyproject.toml`, `seasonline.__version__`,
`CHANGELOG.md` and the `uv.lock` root version change together in the
release commit. Nothing is published from this repository by automation;
the release workflow builds and smoke-tests artifacts only.
