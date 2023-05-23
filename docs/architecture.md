# Architecture

Layering is strict: **specs → store → domain → thin CLI**. Renderers format
only; configuration arrives as parameters; domain code never reads the wall
clock (explicit `as_of` everywhere) and never imports the CLI.

## Specs are the one declaration

Each entity is declared once in `specs_*.py` via `declare()` — fields,
lifecycle statuses/transitions, uniqueness, label field, and whether the
domain manages its transitions. DDL, payload validation, generic CLI verbs
(`<entity> add/list/show/update/transition`) and the command index all
derive from that declaration, so a field cannot exist in the database but
not the CLI, or in the docs but not the code. Derived fields (totals,
balances, counts) are excluded from generic add/update; domain-managed
entities refuse the generic `transition` verb.

`dependency_order()` topologically sorts entities by ref fields for import;
alphabetical order is display only.

## Store and repository

`store.py` is the only module that talks to sqlite3. Migrations are
append-only and contiguity-checked. Every multi-row write runs inside one
`BEGIN IMMEDIATE` transaction and re-reads state inside the lock
(check-then-write is one boundary). SQL uses bound parameters only;
IN-lists go through `json_each`; identifiers come from the spec allowlist.
Queries are set-based — an AST guard fails the build on read calls inside
loops in domain modules.

The repository layer validates payloads against specs (unknown and derived
fields refused, choices/ranges/exact cents checked), maps integrity errors
to typed refusals, and audits every mutation with a required non-blank
actor into a hash-chained audit log. Database, backups and exports are
chmod 0600.

## Domain modules

One module per workflow area: eligibility, scheduling, standings (a pure
tiebreak function over results), results, discipline, fees, payments,
officials, playoffs, bookings, compliance, matchday readiness, operations
(communications/transfers/waitlist), workflows (awards/kit/incidents/tasks),
integrity checks and reports. Reports and integrity checks are data rows
behind one engine/runner — adding one is a row, not a new function shape.
That catalogue discipline keeps duplication flat: `scripts/
check_duplication.py` measures filtered duplicate lines, repeated 6-line
blocks and near-duplicate file pairs against ceilings that only ratchet
down.

State guards share one spelling (`errors.require_status`), domain
transitions one spelling (`Repository.domain_transition`), and fee
generation one path for team/player parties. When a shape repeats, the
conversion deletes the copies in the same commit that introduces the shared
home.

## Errors and exit codes

Every operator-visible failure is a typed `SeasonlineError` with a stable
code: exit 2 for unusable input, exit 1 for a negative or partial outcome,
exit 0 only when the command fully answered. Nothing silently clamps,
zeroes, defaults or skips; partial imports report per-row failures and
exit 1.

## Observability

structlog JSON logs to stderr, Sentry only when `SEASONLINE_SENTRY_DSN` is
set in the environment, Prometheus counters/gauges with `/healthz` and
`/metrics` on a localhost server (`metrics serve`). Secrets are env-only.

## Guards

The test suite encodes the invariants: tracked-tree hygiene (no internal
notes, secrets or artifacts), module size (p90 ≤ 260 nonblank lines, max
500), zero `assert`/`type: ignore` in src, wall-clock ban outside the CLI
layer, N+1 query-in-loop AST, role/handler registry completeness, spec
sanity, and README/commands catalogue drift against the live registries.
