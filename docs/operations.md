# Running a season

Every command takes `--db` and `--actor`; the actor is written to the
hash-chained audit log with each mutation. Roles are asserted with `--role`
(`operator` < `supervisor` < `admin`) — attribution for a local tool, not
authentication (see [SECURITY.md](../SECURITY.md)).

## Set up

```sh
seasonline --db league.db --actor secretary init
seasonline --db league.db --actor secretary league add \
  --name "City League" --code CL --sport football
seasonline --db league.db --actor secretary season add \
  --league-id 1 --name 2026-27 --starts-on 2026-09-05 --ends-on 2027-05-29 \
  --registration-opens-on 2026-07-01 --registration-closes-on 2026-09-30
seasonline --db league.db --actor secretary division add \
  --season-id 1 --name Premier --tier 1 --roster-min 11 --roster-max 25
```

For a worked example instead: `seed-demo` (admin) builds a four-team league
with played fixtures and issued fee invoices.

## Registrations and eligibility

`player register` checks the registration window, division age band on the
season start date, roster maximum, double registration and active
suspensions, and refuses listing every blocker. `registration decide`
approves or rejects; youth divisions require recorded consent.
`player eligibility` reports blockers without writing. Medical clearances
are recorded with `clearance record`; `clearance missing` lists approved
players without covering clearance at a date.

## Fixtures

`division round-robin` generates a circle-method calendar in one
transaction: any venue/team/rest-day conflict rolls the whole generation
back. `fixture schedule` places one fixture with the same conflict checks;
`fixture postpone`, `fixture reschedule` and `fixture cancel` move it.
Venue pitch reservations use `booking request` / `booking confirm`;
confirmation re-checks against fixtures and confirmed bookings.

Before matchday, `fixture readiness` lists blockers (venue, confirmed
referee, roster minimums, suspensions) and `fixture confirm` refuses until
the list is empty. Officials are assigned with `assignment assign` —
affiliation, qualification level, role-taken and double-booking conflicts
refuse — then `assignment respond` and `assignment complete` (fee plus
travel at 45 cents/km).

## Results and standings

`result record` writes the score, derives the fixture score and marks it
played in one transaction. `event record` requires the player to hold an
approved registration with that team. `standings --division-id N --as-of D`
computes the table live: points, head-to-head points, head-to-head
difference, overall difference, scores for, disciplinary points, name.
Points deductions from decided discipline cases apply automatically.
`result void` returns the fixture to scheduled for replay; `fixture
forfeit` applies the season's configured forfeit score.

Playoffs: `bracket create`, `bracket seed` from live standings (standard
fold), `bracket winner` advances winners to a champion.

## Discipline

`case report`, `case charge`, `case decide` (default ban by offence, fine,
points deduction), `appeal lodge`, `appeal decide` — an upheld appeal lifts
suspensions, waives fines and zeroes the deduction. `suspension refresh`
marks bans served by played fixtures.

## Money

Fee schedules (`fee-schedule add`) generate invoices per team
(`fees generate`) or per approved player (`fees generate-players`),
idempotently, split into exact instalments. `payment record` allocates
FIFO across open invoices or to a named invoice; overpayment stays
unallocated, never clamped. `payment reverse`, `credit-note issue`,
`invoice void` (refused with payments), `fees late` (monthly, idempotent)
and `arrears` complete the ledger. Amounts are USD integer cents; typed
amounts parse as exact decimals and fractional cents refuse.

## Reports, integrity, portability

`report list` / `report run --name ...` run the declared report catalogue
with explicit parameters. `integrity check` runs the drift checks and
reports violations without auto-repair. `export` / `import` move a JSON
bundle (per-row savepoints; partial import exits 1). `backup` writes a
verified 0600 copy; `restore` refuses a backup whose audit chain does not
verify. `audit verify` checks the chain in place. `health` reports store
state; `metrics serve` exposes `/healthz` and `/metrics` on localhost.
