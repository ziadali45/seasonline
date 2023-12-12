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

## Season phases

A season is always in one phase: setup, registration, fixtures, play,
playoffs, awards, complete, archive. Stored statuses keep their older
names (`draft` is setup, `active` is play, `archived` is archive); the
phase vocabulary is the operator-facing one.

```sh
seasonline --db league.db --actor secretary season phase \
  --season-id 1 --as-of 2026-08-01
seasonline --db league.db --actor secretary --role supervisor season advance \
  --season-id 1 --as-of 2026-08-01
seasonline --db league.db --actor secretary season timeline --season-id 1
```

`season phase` lists each reachable target with its blockers as stable
`code:count` rows — divisions short of two active teams, pending
registrations, divisions without fixtures, fixtures without a venue,
unsettled fixtures, open brackets, undecided awards. `season advance`
moves one phase when the guard passes; naming a non-adjacent `--target`
refuses as a skip or regression. A season without playoffs may go from
play straight to awards. `season archive` works from complete, or early
from setup/registration for a season that never ran, and refuses while
discipline cases are open, invoice balances are unsettled, suspensions
are active, registrations are pending or fixtures are unplayed. Every
move writes an audit row naming the actor, the as-of date and any
`--reason`; `season timeline` replays those rows in order.

Fixture creation is gated to the fixtures, play and playoffs phases, so
a calendar cannot be built while registration is still open, and
bracket seeding is gated to play and playoffs.

## Registrations and eligibility

`player register` checks the registration window, division age band on the
season start date, roster maximum, double registration and active
suspensions, and refuses listing every blocker. `registration decide`
approves or rejects; youth divisions require recorded consent.
`player eligibility` reports blockers without writing, each with a stable
code beside the message. Boundary questions have exact answers:
`player age-band --player-id N --team-id N` judges age on the season start
(turning the minimum that day is in band; turning maximum-plus-one that
day is too old) and prints the turning and last-in-band dates.
`season registration-window --season-id N --on D --grace-days G
--base-fee C` reports before/open/grace/closed with the stepped
25/50/100 percent grace surcharge; a closed window quotes no fee.
`team squad-readiness --team-id N --as-of D --squad-size S` counts approved
and available (not suspended that day) players against roster minimum,
maximum and the matchday squad size, with coded shortfalls; a squad
with no available goalkeeper is never ready, and the view says whether
promoting pending registrations alone would fill the squad gap.
`player transfer-check` applies the destination season's window, the
one-transfer and clearance-certificate rules, and reports cup-tied
separately: appearances for another team that season lock cup selection
without blocking the league move. `registration audit --division-id N
--on D` batch re-checks every pending/approved registration in four
queries, catching drift such as a tightened age band, duplicate shirts
or missing youth consent, with a per-team roll-up of checked, clean
and flagged registrations beside the division-wide code counts. Waitlist promotion is first-come by joined
date: `division waitlist-order` shows the queue and places free, and
`waitlist offer` refuses to skip the head of it
(`waitlist_out_of_order`). Medical clearances are recorded with
`clearance record`; `clearance missing` lists approved players without
covering clearance at a date.

## Fixtures

`division round-robin` generates a circle-method calendar in one
transaction: any venue/team/rest-day conflict rolls the whole generation
back. With `--mirror-venues` the second leg mirrors the first — home and
away swap and the return fixture sits at the other side's home venue,
pitches numbered per venue within each round. Preview first with
`division calendar-plan`, which reports pairing counts, home balance and
mirror errors without writing.

`fixture schedule` places one fixture with the full conflict checks:
season phase, venue status and opening hours, pitch existence,
confirmed-booking blackouts on that pitch, venue and team overlaps,
division rest days, and — with `--min-rest-hours` — whole hours of rest
between a side's fixtures. A second fixture for a side on the same day
is a double-header and refuses unless `--allow-double-header` is given.
`fixture conflicts` lists the same blockers before you commit, and
`venue availability --venue-id N --on D --kickoff-at T` answers for one
pitch window. `fixture postpone`, `fixture reschedule` and
`fixture cancel` move fixtures; `fixture reschedule-plan` previews a
move with blockers, downstream fixtures sharing a team, official or
venue day, and the teams, officials and venues to notify. The real
reschedule rechecks appointed officials against the new slot, including
the daily cap, so a move cannot silently double-book an official.
Venue pitch reservations use `booking request` / `booking confirm`;
confirmation re-checks against fixtures and confirmed bookings, and a
confirmed booking blackouts its pitch for fixture scheduling.

Before matchday, `fixture readiness` lists hard blockers (venue, confirmed
referee, roster minimums, suspensions) and `fixture confirm` refuses until
the list is empty. The same report carries a wider checklist score out of
100 that also weighs medical clearances, issued kit and sent
communications, with severity-ordered scored blockers and minutes to
kickoff; the score is advisory and never widens or narrows the hard gate.
Assessing after kickoff returns a null score with the reason, not a
clamped one. Officials are assigned with `official assign` —
affiliation, qualification level, role-taken and double-booking conflicts
refuse — then `assignment respond` and `assignment complete` (fee plus
travel at 45 cents/km).

## Results and standings

`result record` writes the score, derives the fixture score and marks it
played in one transaction. `match-event record` requires the player to hold an
approved registration with that team. `standings --division-id N --as-of D`
computes the table live: points, head-to-head points, head-to-head
difference, overall difference, scores for, disciplinary points, name.
Points deductions from decided discipline cases apply automatically;
an appealed deduction is suspended from the table until the appeal
resolves. `result void` returns the fixture to scheduled for replay;
`fixture forfeit` applies the season's configured forfeit score.
`division tied-groups --division-id N --as-of D` exposes every
points-tied group's head-to-head mini-table (fixtures against teams
outside the group never count) with the first tiebreak key separating
each adjacent pair. `team form-splits --team-id N --as-of D --window W`
splits form home/away/last-W with clean sheets, failed-to-score counts
and current/longest winning, unbeaten and winless streaks.
`division projection` adds best/worst attainable final positions to the
points ranges and certainty verdicts; certainty is conservative, so a
locked position holds under every completion. Its summary roll-up
counts clinched, eliminated, still-alive and position-locked teams
and names the title-race state (`open`, `sealed`, `leader_only` or
`complete`) so the race can be read without recounting team rows. `division table-audit`
reconciles applied deductions with the table and proves the points
arithmetic end to end (gross points from counted results, disputed
ones included and void ones excluded, minus applied deductions equals
the net points standing in the table), checks forfeit scores
against the season configuration in either orientation (mismatches are
flagged, never reinterpreted) and lists void results excluded.
`result impact --result-id N --as-of D` previews a correction
(`--home-score`/`--away-score`) or `--void` with before/after positions
and points, writing nothing.

Playoffs: `bracket create --seeds N` accepts any field of 2–64 entrants
(the bracket sizes up to the next power of two), `bracket seed` folds the
live standings in standard order and gives the highest seeds byes when
the field is short — bye slots are decided at seeding and their winners
advanced at once — and `bracket winner` advances winners to a champion.
`--legs 2 --away-goals` records the tie format on the bracket, and
`bracket tie --slot-id N --first-home-goals H --first-away-goals A`
(with `--second-*`, `--extra-time-*` and `--penalties-*` scores named
by slot side, not venue) decides the slot through that ladder; a level
tie refuses as `tie_undecided` naming the next step and writes nothing.
`bracket schedule --slot-id N --scheduled-on D --kickoff-at T` books the
slot through the ordinary fixture conflict checks (venue pitch, team
overlap, rest days, season phase), optionally assigns `--official-id`
in the same transaction, and for two-legged brackets requires
`--return-on`/`--return-kickoff-at` for the swapped return fixture.
`bracket create --third-place` (fields of four or more) adds a
consolation slot: each semi-final loser drops into it as the semi is
decided, and deciding it records third place without completing the
bracket — only the final crowns the champion.
`bracket eligibility --bracket-id N --lock-on D` freezes playoff squads
at the lock date: approved registrations in place by then are eligible,
players registered after it are `locked_out`, pending registrations
never count, and teams below the division roster minimum are named.
`bracket award --bracket-id N --awarded-on D` records the final's
winner as a decided team award; it refuses while the bracket is open
or before the season reaches the playoffs phase, and the
playoffs-to-awards advance still refuses while any bracket is open.
Worked example (verified in `tests/test_worked_examples.py`): a
three-seed two-legged bracket gives seed 1 a bye; the live semi-final
finishing 2-1 then 0-1 is decided on away goals at 2-2 aggregate, the
final crowns the champion, and `bracket award` records it once the
season advances to playoffs. `bracket summary --bracket-id N` lists
entrants, teams still alive,
eliminated teams, pending ties with their fixtures, per-round tallies
and the champion and third-place winners once decided.

## Discipline

`case report`, `case charge`, `case decide` (default ban by offence, fine,
points deduction), `appeal lodge`, `appeal decide` — an upheld appeal lifts
suspensions, waives fines and zeroes the deduction. `suspension refresh`
marks bans served by played fixtures only: postponed or scheduled fixtures
never decrement a ban, and a ban arising from a case tied to a fixture
serves only in that fixture's division, while a case with no fixture
counts in every competition. `player suspension-scope --player-id N
--on D` shows that scope per active ban with served and upcoming fixtures
and the remaining count, projects the completion date from scheduled
counting fixtures in scope (or reports it unknown when the calendar
holds too few), and flags a stored served counter that has drifted
from the recomputed count.

`case sanction-preview --case-id N --plea-stage at_charge|before_hearing|at_hearing|after_evidence`
prices the offence tariff, escalates it for prior decided cases against
the same player (else team), then applies the plea discount; offences
with no published tariff (`other`, `second-yellow`,
`denying-goal-chance`) return `tariff_available: false` and the domain
default ban instead of an invented fine. It writes nothing: `case decide`
still records the imposed sanction. `player card-accumulation
--player-id N --season-id N` previews yellow-card bans (one match per
threshold, default five); `--apply --on D` creates the decided case and
active suspension, and applying again for the same cards creates
nothing, because issued accumulation bans subtract from those earned.
Red-card bans are reported, never re-applied.

`case hearing-board --on D --min-notice-days N` lists case and appeal
hearings that day, flagging notice shorter than the minimum from the
reported date and subjects double-booked across hearings; `case charge`
refuses `hearing_conflict` when the same player or team already has a
hearing that day. `case appeal-window --case-id N --decided-on D
--as-of D` counts the appeal deadline in working days after the decision
(decision day excluded, weekends skipped, deadline day inclusive) and
lists the suspensions, fines and deduction an upheld appeal would lift,
with ``if_upheld``/``if_rejected`` outcome summaries in the same units;
pass the same `--decided-on` to `appeal lodge` and a late lodge refuses
`appeal_late` instead of being silently accepted.

## Money

Fee schedules (`fee-schedule add`) generate invoices per team
(`fees generate`) or per approved player (`fees generate-players`),
idempotently, split into exact instalments. A mid-season joiner is
charged with `fees prorate --fee-schedule-id N --issued-on D
--joined-on D --team-id N` (or `--player-id`): the fee splits between
elapsed and remaining season days by largest remainder, so prorated
due plus elapsed share equals the schedule amount to the cent, and
joining after the season end refuses. Withdrawal refunds use
`invoice refund --invoice-id N --withdrawn-on D --refund-deadline-on D
--admin-fee-cents C`: after the deadline it refuses; otherwise the
unused fraction of cash paid is refunded (admin fee deducted, never
clamped) and the unused fraction of the open balance is credited, so
only the elapsed share remains owed. `fees escalation --as-of D`
stages every open balance current, reminder (1-7 days overdue),
warning (8-30), final-notice (31-60) or suspension-referral (61+),
with the next stage date and late-fee tier for each invoice.
`fees late-tiered --as-of D` charges that tier (warning 2.5%,
final-notice 5%, suspension-referral 10%) on the principal balance
only, marked per stage and month so a rerun adds nothing.
`invoice plan-status --invoice-id N --count C --first-due D --as-of D`
allocates paid plus credited oldest-first across the exact instalment
split, naming missed instalments and the catch-up amount; the plan is
complete only when every instalment is covered.
`invoice plan-reschedule` with the same arguments respreads the
remaining balance (missed catch-up included, named separately) into a
fresh exact plan from a first due date not before `as_of`; a settled
invoice refuses. `payment waterfall --amount C --team-id N`
previews allocation across open invoices: late-fee components first,
then principal oldest-first, with any overpayment left unallocated.
`fees rollup --season-id N --as-of D` totals billed, paid, credited,
balance and overdue for team invoices and player invoices separately,
rolls player invoices up to their approved team, and keeps players
with no approved registration in an unassigned bucket.
`season fees --season-id N --as-of D` is the closeout view: open and
overdue invoices, drafts, written-off totals, unallocated payments
and the blocker list behind the lifecycle archive gate, which
refuses while `unsettled_fees_cents` is non-zero. `fees ageing
--as-of D` buckets open balances current, 1-30, 31-60, 61-90 and
over-90 days beside the escalation stage totals, optionally filtered
by team or season. Worked example: joining on 2027-01-01 under a
10001-cent schedule for the 2026-09-05 to 2027-05-29 season charges
5581 cents (4420 elapsed); withdrawing that day from a 10001-cent
invoice with 6000 paid and a 100-cent admin fee refunds 3238 cents
cash and credits 2226 cents of the open balance.
`payment record` allocates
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

## Analytics and league health

Five read verbs summarise a season without exporting raw tables:

```sh
seasonline team analytics --team-id 2 --season-id 1
seasonline player analytics --player-id 7 --season-id 1 --as-of 2026-09-06
seasonline division analytics --division-id 1 --as-of 2026-09-06
seasonline venue analytics --venue-id 1 --season-id 1
seasonline league health --as-of 2026-10-01
```

Team analytics combines playing record, clean sheets, home attendance,
cards, discipline fines and points deducted, squad registration counts
and the money picture (billed, paid, credited, balance, overdue invoices,
collection rate in basis points). Player analytics covers goals, cards,
active suspensions with ban matches remaining, medical-clearance expiry
against the explicit `--as-of` date, and personal fee balance. Division
analytics reports fixture completion, goals and attendance, disputed
results, and what share of remaining fixtures already has a confirmed
referee -- the number to watch the week before a round. Venue analytics
shows hosting load per match day, pitches used and booking income inside
the season window. League health is the Monday-morning backlog: overdue
invoice count and balance, expired and soon-expiring documents, overdue
tasks, open incidents and discipline cases, pending registrations and
fixtures that should have been played by `--as-of`, with a single
`backlog_items` total that excludes money and the 30-day document horizon
so it counts work items, not cents. Every rate is basis points floored
from exact counts that are returned alongside it; add `--json` for
machine-readable output. Unknown team, player, division, venue or season
ids refuse with exit code 1 instead of printing zeros.

## Reconciling derived totals

Derived columns (team points and registered players, season fixture
counts, venue fixtures hosted, player career goals and cards, invoice and
payment totals, fixture scores) are recomputed from their source rows by
`integrity reconcile`. The default run only reports: one row per drifted
total with stored value, recomputed value and delta, grouped by entity.
Totals with no definable source -- sponsor invoiced amounts (no
invoice-to-sponsor link), official assessment counts and communication
recipient counts (snapshots taken at decision/send time), suspension
matches served (refreshed by `suspension refresh`), and credit-note
applied amounts (capped by the balance at apply time) -- are listed as
unreconciled in the report rather than silently skipped.

```sh
seasonline --role supervisor integrity reconcile
seasonline --role supervisor integrity reconcile --repair
```

`--repair` writes exactly the reported rows in one transaction and records
a single `reconcile` audit entry naming the entities touched; a second run
then reports zero drift. Run the report after imports, restores or manual
database work, and repair only when the recomputed values are the ones you
trust -- repair never invents source rows, it only rewrites totals.
Fixture scores reconcile to the live result, so a stale score left by a
voided result is cleared back to null. Team points reconcile to the
standings definition: season scoring over live results (disputed results
count until voided) minus decided points deductions.

## Planning previews

Four read-only verbs expose the planning engines over live rows; none
of them writes, and each refuses malformed input with the engine's
typed code instead of guessing:

```sh
seasonline division projection --division-id 1 --as-of 2026-09-30 --top-n 1
seasonline case tariff --offence violent-conduct --prior-count 1
seasonline bracket aggregate --team-a Alpha --team-b Beta \
  --first-leg-a-goals 1 --first-leg-b-goals 0 \
  --second-leg-a-goals 1 --second-leg-b-goals 2
seasonline invoice instalment-plan --invoice-id 1 --count 4 \
  --first-due 2026-09-15 --first-uplift 50.00
```

`division projection` reports each side's reachable points range from
the remaining scheduled fixtures, whether a top-N finish is clinched
or eliminated under every completion, the magic number that seals it,
zone certainty when the division defines both promotion and relegation
places (null otherwise, never invented), and run-in strength as an
exact fraction. Certainty is conservative: rivals are treated as
independent and a points tie may fall either way, so "not clinched"
means the bound cannot prove it yet.

`case tariff` quotes the published sanction for an offence: repeat
escalation (`--prior-count`, this season only) or aggravating/mitigating
basis points, never both -- combining them refuses. It is a quote;
`case decide` records the sanction actually imposed.

`bracket aggregate` decides a one- or two-leg tie through aggregate,
away goals, extra time and penalties, with scores named by team so the
return leg cannot be transcribed backwards. A later step supplied when
an earlier one decided the tie refuses. With one leg played it also
prints the trailing side's comeback table: goals needed for extra
time and to win outright, per opponent tally.

`invoice instalment-plan` splits the invoice's live balance into exact
dated instalments (monthly anchored on the first due day, or weekly),
optionally loading a first-instalment uplift. It writes nothing:
payments still allocate through `payment record`, and a closed or
zero-balance invoice refuses rather than planning zeroes.

## Library planning and audit reports

The remaining planning engines are bound to stored rows as library
functions for embedding and scripting; like the preview verbs they
only read, and facts the store does not hold are parameters, never
invented defaults:

- `planning_adapters.official_recommendations` ranks officials for a
  fixture role from qualification, affiliation, overlapping
  assignments and rest, with crew completeness for the division tier.
  Travel distance per official is supplied by the caller; an official
  with no supplied distance, or beyond their own maximum, is refused
  by name rather than scored as living next door.
- `planning_adapters.arrears_ageing_report` ages open invoice
  balances (issued, part-paid, overdue) into current / 1-30 / 31-60 /
  61-90 / over-90 buckets, optionally per team or season; unknown
  filter ids refuse instead of returning an empty report.
- `planning_adapters.expiry_report` forecasts document and
  medical-clearance expiries into horizon bands, keeping the two
  kinds distinct even when ids collide; live rows whose date has
  passed land in the expired band where the drift is visible.
- `audit_adapters.team_roster_audit` checks an approved roster
  against division size limits, goalkeeper minimum, shirt clashes
  and -- when the division sets both age bounds -- age eligibility at
  season start, catching imported drift the write path would refuse.
- `audit_adapters.division_calendar_audit` reports home/away breaks
  and streaks per team, venue clashes per round, and same-pitch
  kickoff spacing breaches; structural drift (a team twice in a
  round, a self-match, a fixture overrunning its day) is listed as
  issues and the affected slice skipped.
- `trail_report.audit_trail_report` summarises the hash-chained
  audit log: chain link gaps and duplicate hashes beside a full
  digest re-verification, activity by actor/action/entity/day,
  create-then-cancel reversal patterns, velocity bursts and
  off-hours rows against an explicit working window. The chain is
  always judged over the whole log, even when activity is filtered
  to one actor.
