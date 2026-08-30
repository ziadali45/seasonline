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
append-only and contiguity-checked; the version-1 DDL is generated
from the current specs, so a fresh database starts at today's shape and
later ALTER migrations only add columns to older databases (adding an
already-present column is tolerated by design). Every multi-row write runs inside one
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
officials, playoffs, bookings, compliance, matchday readiness and team
sheets (`domain_sheets.py`: submit/lock/withdraw, kickoff lineup checks
over set-based registration, suspension and clearance reads, and
substitutions replayed from the sheet plus recorded change events),
operations (communications/transfers/waitlist), workflows
(awards/kit/incidents/tasks), integrity checks and reports. The pure
matchday arithmetic sits beside it: `matchday_sheets.py` (sheet shape
and kickoff eligibility verdicts), `matchday_changes.py` (substitution
limits, windows and return rules, plus result confirmation windows) and
`matchday_planning.py` (readiness scoring and incident triage, including
the stored-severity mapping and follow-up actions). Reports and integrity checks are data rows
behind one engine/runner — adding one is a row, not a new function shape.
That catalogue discipline keeps duplication flat: `scripts/
check_duplication.py` measures filtered duplicate lines, repeated 6-line
blocks and near-duplicate file pairs against ceilings that only ratchet
down.

Loan, safeguarding and displacement boards follow the same split.
`loan_rules.py` judges loan caps, the emergency-goalkeeper
exception and recall activation with no storage access;
`loan_adapters.py` reads approved registrations, suspensions,
transfer rows and match events in batched queries and names the
window basis behind every verdict. `cup_rebooking.py` is the
pure displacement cascade -- a cup tie inside the buffer
displaces a league fixture, proposals reserve their dates so
later fixtures cannot double-book a club -- and the season
board keys clubs across divisions before calling it. Archive
completeness compares bundle counts with the live season
closure export, so a handover file is judged by evidence
rather than timestamps.

Calendar harmonisation and player welfare follow the same
pure/adapter split.  `harmonisation.py` judges dated fixtures
from every division together -- same-day cross-competition
clashes over clubs, venues and officials, protected windows
with buffer zones, and combined-calendar density per club --
while `harmonisation_dates.py` finds harmonised free dates,
measures postponement displacement against the other
competitions, and audits division spans against the season
window.  `harmonisation_adapters.py` is the one reader: clubs
keyed by `club_name`, venues by name, officials from confirmed
or completed appointments, set-based throughout.  Welfare
minutes are derived, never stored: `welfare.py` turns locked
sheet namings, division match lengths and substitution
minutes into credited appearances and judges rolling load,
match-span congestion and rest compliance over them;
`welfare_squad.py` judges rotation depth, youth caps and
return readiness as blocker verdicts; `welfare_adapters.py`
reads locked sheets, substitution events, registrations,
suspensions and clearances in batched queries.  Inconsistent
namings -- a starter entering as a substitute, a bench player
withdrawn before entering -- refuse typed instead of being
repaired into a load figure.

Official development and club licensing follow the same
pure/adapter split.  `official_development.py` judges
progression readiness and fatigue over appointment facts,
`official_development_boards.py` pairs mentors and trends
observation and reliability, and
`official_pathway_summary.py` composes those lines with
licence-document expiry as a blocker verdict; the adapters
resolve assessor presence in SQL and read the panel in
batched queries.  `club_licensing.py` scores the licence
checklist over venue, squad, fees, documents and contact,
`club_licensing_boards.py` judges renewal, horizon, risk
and evidence, and `club_audit_summary.py` composes the
audit verdict; adapters batch teams, registrations,
invoices, documents and discipline cases per season.

Gate and broadcast depth follow the same pure/adapter
split over one shared read.  `fixture_facts.py` is the one
season fixture query -- division, both clubs keyed by
`club_name`, venue capacity/floodlights/status, live-result
attendance and earned points -- that harmonisation,
ticketing and broadcast adapters all map into their facts,
so the three boards cannot key a club or read a crowd
differently.  `ticketing.py` judges capacity, category mix,
gate split and complimentary caps over stored attendance;
`ticketing_boards.py` judges turnstile variance, gate
concentration and median-crowd forecast.  No ticket, price
or receipt row exists, so prices and shares are declared
model parameters echoed in every board.  `broadcast.py`
judges slot overlap, evening floodlights and prime-slot
balance; `broadcast_boards.py` judges kickoff windows,
media blackouts, featured readiness and displacement
knock-on.  No broadcast slot or rights row exists either:
windows are declared in exact minutes and featured stakes
are points already earned.  Season boards share one return
shape in `board_shapes.py` -- season, explicit `as_of`,
counts in declaration order, lines last -- and one verdict
counter, so a board cannot forget its header or count a
renamed verdict under a stale field.

State guards share one spelling (`errors.require_status`), domain
transitions one spelling (`Repository.domain_transition`), and fee
generation one path for team/player parties. When a shape repeats, the
conversion deletes the copies in the same commit that introduces the shared
home.

Playoff completion and fees closeout follow the same pure/domain
split. `playoff_honours.py` judges a podium from slot outcomes
(champion, runner-up, third place, trophy names, ceremony blockers)
with no storage access; `playoff_ceremony.py` reads the bracket,
records the `honours-ceremony` row and allocates trophy awards
through the shared award allocation in `playoff_awards.py`, and
renders the season honours roll from set-based reads.
`fees_writeoff.py` judges a write-off request (open invoice, amount
within balance, one open request, separation of duties, decision
not before request); `writeoff_workflow.py` stores the request and,
on approval, applies it as a credit note inside one transaction.
`fees_settlement.py` plans arrears instalments reusing the exact
instalment split and allocation waterfall, `settlement_plan.py`
gathers a party's overdue invoices for it, and
`fees_refund_waterfall.py` slices a refund across held money --
unallocated oldest-first, allocated newest-first -- for
`refund_party.py` to unwind atomically. `fees_closeout.py` then
reconciles the season ledger identities and names pending
write-offs and drift as archive blockers. New entities arrive with
append-only migrations (`honours_ceremonies`, `write_off_requests`)
whose DDL shares one audit-column home in `store.py`.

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

## Declarative CLI binding

Domain verbs are declared once in `cli_registry.py`; the handler key
derives from the verb name (`fixture schedule` -> `fixture_schedule`), so
the registry, command index and role gates cannot drift apart.
`cli_handlers.bind` adapts a domain function to a handler by parameter
name: `repo`, `actor` and `at` are injected, money flags map through one
alias table (`--fine` -> `fine_cents`), a missing optional argument falls
back to the parameter default, and a falsy argument falls back only when
the default is a meaningful non-empty value (pitch, limit, legs) -- never
for booleans or a zero warning horizon. A binding audit test checks every
bound parameter against the declared flags of its verb, so renaming a flag
or a parameter fails CI instead of silently mis-binding. The few handlers
that wrap results (`player eligibility`, `fixture conflicts`,
`suspension refresh`, `player banned`) stay hand-written and named.

## Transaction boundaries

A domain write is decorated with `@atomic("action_name")` from
`repository.py`: validation reads and writes run inside one
`BEGIN IMMEDIATE` transaction, so check-then-write cannot race another
writer, and nested atomic calls join the outer transaction. The action
name is registered in `ATOMIC_ACTIONS`; a guard test asserts every
declared action is registered exactly once and that the only remaining
explicit `with repo.store.transaction()` blocks are the per-row sweeps
(document refresh, suspension refresh, late fees, round-robin generation,
bundle import), the deliberate waitlist-expiry commit, and the repository
primitives themselves. Sweeps give each row its own boundary so one bad
row cannot roll back a whole batch; the waitlist expiry commits before
raising because the expiry is a fact that must persist.

## Season lifecycle and scheduling depth

`season_lifecycle.py` is the pure phase machine: setup, registration,
fixtures, play, playoffs, awards, complete, archive, mapped onto stored
statuses, with guard blockers computed from a `SeasonFacts` snapshot.
`domain_season.py` gathers those facts in one set-based query of scalar
subqueries, applies moves through the audited domain-transition path,
and exposes the phase gate other domains check before scheduling
fixtures, seeding brackets or settling results. Phase moves are
one-step; the only branch is play straight to awards for a season
without playoffs, plus early archive from setup or registration.

Fixture depth splits the same way. `fixture_planning.py` builds
calendars — circle-method rounds, mirrored second legs with venue
swap, pairing and home-balance certification — while
`fixture_constraints.py` holds the refusal rules as pure functions:
venue blackouts, rest hours and double-headers, official grade,
affiliation and daily caps, and the reschedule cascade (blockers at the
new slot, downstream fixtures, notification audience).
`domain_calendar.py` generates and previews calendars;
`domain_scheduling.py` owns single-fixture moves and conflict checks,
sharing the venue gate in `domain_bookings.py` so booking blackouts,
opening hours and pitch existence mean the same thing everywhere.
Previews (`calendar-plan`, `reschedule-plan`, `venue availability`,
`official eligibility`, `season phase`) run the same checks as the
writes they preview, so a clean preview is a promise the write keeps.

## Planning engines and analytics

Pure engines (`*_plan.py`, `*_planning.py`, `*_rules.py`, `*_tariff.py`,
`*_aggregate.py`, `*_projection.py`) hold scheduling, eligibility,
discipline, playoff, fee, officials and matchday arithmetic as functions
of explicit inputs and dates: no database, no wall clock, exact integer
cents and basis points, typed refusals instead of silent clamping. Domain
modules and CLI verbs adapt live rows into engine inputs, which keeps the
arithmetic property-testable in isolation. `season_analytics.py` and
`analytics_operations.py` are the read side: set-based aggregate queries
for team, player, division, venue and league-wide summaries, returning
raw counts beside every basis-point rate so a rate is never read without
its denominator. Unknown ids refuse with `not_found` rather than
returning a plausible zero row.

## Portability and evidence views

Export, import, backup and restore live in `portability.py`; the
judgement views around them are separate modules so the write paths
stay small. `bundle_views.py` validates, plans, manifests, pages,
compares and dry-runs bundles without importing: validation derives
its field rules from the specs, planning walks the same dependency
order the import uses, and the dry run is the real import inside a
transaction that is rolled back, so its verdict cannot drift from
the import it predicts. `backup_views.py` opens backups read-only
(SQLite URI `mode=ro`, no migration, chmod or repair) and proves a
restore by comparing audit heads and per-entity row sets against the
live store. `audit_views.py` layers trail analytics, segment
verification and per-entity history over the one digest recipe in
`store.py`, shared by writing and verifying so the two cannot
disagree about what a link means. `integrity_proofs.py` fingerprints
each integrity check query and groups derived-total drift into the
exact writes a repair would make. `season_bundle.py` computes a
season archive scope as a closure over the spec reference graph --
children through non-reference refs, parents reference-only -- rather
than a hand-maintained entity list, so a new entity joins the archive
by declaring its refs. Clause construction for dynamic filters goes
through `sql_shapes.ClauseBuilder`, which pairs each clause with its
bound values at construction; identifiers are allowlisted from specs,
values are always bound, and id lists travel as `json_each` through
`json_ids`, never interpolated.


Completion integrity and closeout follow the pure/adapter split:
`playoff_integrity.py` audits progression, seeding, advancement,
aggregate records and champion paths over slot facts;
`cup_progression.py` judges group-to-knockout hand-off and round
order; `eligibility_forecast.py` and `eligibility_depth.py`
forecast expiry, age transitions, homegrown quotas and squad
depth; `readiness_forecast.py` forecasts certification expiry,
official grade coverage and venue readiness; `season_closeout.py`
composes fees, discipline, archive and honours sections into one
readiness verdict. One-row summary views live in
`cup_summaries.py`, `eligibility_summaries.py`,
`readiness_summaries.py` and `closeout_summaries.py`, so boards
present the numbers the pure engines judged without re-deriving
them. Adapters read stored rows into plain facts; the pure
verdicts never touch the database.

Declared planning boards (finals, finance, history, broadcast and
safeguarding families) are library surface by design: each module
declares one board through `judged_board.declare_board`, which
registers it by prefix.  `registered_boards()` lists every board in
imported modules and `run_board(prefix, rows)` judges plain
(name, declared, achieved) rows generically, so the families are
discoverable and runnable without a CLI leaf per board; the typed
per-board records and verbs remain the primary surface for callers
that know their board at compile time.  Pure engines added beside
them -- Elo ratings, Poisson scorelines, seeded season simulation,
travel routing and ticket pricing -- follow the same rule: declared
inputs, integer outputs, typed refusals, no hidden state.

The same pure-engine rule covers the planning engines added beside
the boards: referee assignment, squad rotation and attendance
forecasting; cashflow, transfer and sponsor valuation; volunteer
rostering, pitch maintenance and kit inventory; derby policing,
academy scholarships, ground grading and fan membership; kickoff
slots, congestion windows, player load, travel carbon, transfer
windows, media rights and the away-ticket ballot.  Each declares
its inputs, refuses malformed ones with a stable code, and returns
integers -- cents, basis points, minutes -- so a plan can be
reproduced exactly from the same declared facts.
