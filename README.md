# Seasonline

Sports league and tournament operations from the command line: leagues and
divisions, teams and player registrations with eligibility rules, fixtures
with venue/team/official conflict checks, results and standings with a full
tiebreak chain, discipline and suspensions, playoffs, and fees with payment
allocation. Data lives in a local SQLite database; every mutation is audited
with a required actor and a hash-chained audit log.

## Quick start

```sh
uv sync --extra dev
uv run seasonline --db league.db --actor secretary init
uv run seasonline --db league.db --actor secretary --role admin seed-demo
uv run seasonline --db league.db --actor secretary standings --division-id 1 --as-of 2026-09-30
uv run seasonline --db league.db --actor secretary health
```

## Catalogue

38 entities, 23 reports, 20 integrity checks, 505 commands.

The counts above are the canonical catalogue line; a drift-guard test compares
them with the live registries.

## Concepts

- Money is USD integer cents everywhere. Amounts typed at the CLI are parsed
  as exact decimals; fractional cents are refused, never rounded.
- Dates are explicit. Domain and report code never reads the wall clock;
  anything time-relative takes an `--as-of` date.
- Roles (`operator`, `supervisor`, `admin`) are asserted with `--role` for a
  single-tenant local tool. That is attribution, not authentication; see
  [SECURITY.md](SECURITY.md).
- Exit codes: `0` answered, `1` negative or partial outcome, `2` unusable
  input. Partial results are never reported as success.

## Running a season

The verbs follow the season's own order. Each step refuses out-of-order or
ineligible input with a typed error and a stable code, rather than repairing
it silently.

A season moves through guarded phases — setup, registration, fixtures,
play, playoffs, awards, complete, archive — one step at a time.
`season phase --season-id N --as-of D` shows the current phase and every
blocker for the next one; `season advance` (supervisor) makes the move
only when its guard passes, and `season archive` refuses while discipline
cases are open, fees are unsettled, suspensions are active or fixtures
remain unplayed. Skipping or regressing a phase is a typed refusal
(`season_phase_skip` / `season_phase_regress`), never a silent repair.
Every move is audited with its actor and as-of date; `season timeline`
replays that history. Fixture scheduling is phase-gated to the fixtures,
play and playoffs phases, and bracket seeding to play and playoffs.

1. **Set up** — `league add`, `season add`, `division add`, `venue add`,
   `team add`. A division carries its scoring rules (points for a win/draw,
   forfeit score, promotion/relegation places) and roster limits.
2. **Register players** — `player add`, then `player register` and
   `registration decide`. Approval checks the registration window, age band on the
   season start date, roster maximum, shirt-number uniqueness, youth
   consent, and that the player is not already approved for another team in
   the same season or serving a suspension. `player eligibility` lists every
   blocker with a stable code (`age_below_minimum`, `roster_full`,
   `player_suspended`, ...); `player age-band` shows the exact boundary
   dates, `season registration-window` the phase and any grace-period late
   fee, `team squad-readiness` matchday availability against roster limits,
   `player transfer-check` the transfer window, clearance and cup-tied lock,
   `registration audit` a batch re-check of a whole division, and
   `division waitlist-order` the promotion queue `waitlist offer` cannot
   skip. Youth bands are judged at a birthday cutoff, not on matchday:
   `season youth-pathway` places every approved player in band, ageing
   out mid-season (with the exact last eligible day), too old or too
   young at the cutoff, and names the next band each player steps to.
   `season dual-registration` judges players approved for both a youth
   and a senior side against combined-appearance and senior-share caps.
   Transfer windows derive from the season: `season transfer-window`
   shows the registration and winter windows at a date, and
   `player free-agent-check` judges the released-before-close
   exception once the window has shut. `team loan-board` counts transfers
   recorded with reason `loan` against the in, out and same-division
   loan caps. `team emergency-loan` judges the goalkeeper
   crisis exception from approved registrations, suspensions
   and the season windows at a date; `transfer recall-check`
   judges a loan recall clause against declared or season
   windows and event-counted appearances. Clause pricing reads
   stored rows: `transfer package`
   schedules a stored fee into instalments under a bonus cap,
   `player appearance-bonus` pays per block of locked-sheet
   namings, `team loan-terms` splits the weekly wage and excludes
   parent-club fixtures, and `transfer
   sell-on` and `transfer buy-back` price a stored transfer's fee,
   and `player training-compensation` prices youth and senior
   training years at the player's age on the reading date. `transfer deadline-extension` judges a deal sheet lodged by
   the close, and `season deadline-queue` orders deadline-day deals by medical, clearance and paperwork
   gates, and `team registration-impact` shows squad slots and the
   homegrown quota before and after a signing. Youth fixtures are
   protected from exam weeks: `season exam-blackout` names every
   youth-division fixture inside a declared blackout window.
3. **Schedule fixtures** — `division round-robin` builds a single or double
   round-robin (circle method, byes for odd team counts) all-or-nothing;
   `--mirror-venues` makes the second leg the venue-swapped replay of the
   first, return fixtures at the other side's home venue.
   `division calendar-plan` previews that mirrored calendar — pairing
   counts, home balance, mirror errors — without writing anything.
   `fixture schedule` adds one fixture with the same checks: venue status
   and opening hours, confirmed-booking blackouts on the pitch, team and
   venue overlaps, division rest days, and optionally `--min-rest-hours`
   with same-day double-headers refused unless `--allow-double-header`.
   `venue availability` reports the same blockers for one pitch window,
   and `fixture reschedule-plan` previews a move with its blockers,
   downstream fixtures touched and who must be notified; the real
   `fixture reschedule` rechecks appointed officials against the new
   slot, so a move cannot double-book an official.
4. **Assign officials** — `official assign` refuses affiliated officials,
   officials below the grade floor for their role and division tier
   (referees grade highest, assistants and fourth officials below them),
   a role already taken, double-booking, and appointments past the daily
   cap (`--max-matches-per-day`, default 2). `official eligibility`
   reports the same verdict without writing. Fees plus travel at
   45 cents/km land on the official's statement. `season
   official-assessment` reads the panel back: grade against the tiers
   it covers, season offers, declines and no-shows with chronic-
   decliner and unreliable flags, and declared club affiliation.
   `season official-progression` judges grade-review readiness
   from completed and assessor-observed appointments (observer
   marks are not stored and are named as such), with fatigue,
   mentor, observation, reliability and pathway boards beside
   it; `season club-licence` audits each club's venue, squad,
   fees, documents and contact, with renewal, compliance
   horizon, risk, evidence and audit boards composing the
   licensing picture.
5. **Matchday and results** — `team-sheet submit` lodges a side's
   starters, substitutes, captain and formation for a fixture (shape is
   judged exactly against the division roster limits); `fixture
   lineup-check` judges every named player at kickoff — approved
   registration covering the fixture date, no active suspension, a valid
   medical clearance — with a stable code per ineligible player, and
   `team-sheet lock` refuses until that verdict is clear. A withdrawn
   sheet (`team-sheet withdraw`, reason required) resubmits corrected on
   the same row. `fixture substitution` records a change against the
   locked sheet under the standard five-substitution, three-window limits
   (half-time and same-minute changes share a window; a substituted
   player returns only with `--rolling`). `incident report` stores a
   matchday incident and returns its triage deadlines and follow-up
   actions from the stored severity, escalated for safeguarding or a
   stopped match; `incident resolve` closes it with a resolution.
   `incident concern-board --as-of D` ages every incident against
   the safeguarding timetable for an operator-declared category,
   flags repeat reporters and venues inside a window, and
   publishes an anonymised severity aggregate with small cells
   suppressed rather than identifying anyone.
   `result record` / `verify` / `dispute` / `void` run the result
   workflow (void returns the fixture to scheduled for replay);
   `result confirmation` shows the confirm-by (7 days) and
   dispute/correct-by (14 days) windows at an explicit date, and
   `result correct` amends a score inside that window with a reason —
   the fixture score moves in the same transaction and a verified result
   reopens as disputed for re-verification. `fixture forfeit`,
   `fixture abandon`, and match events (goals, cards) that require an
   approved registration complete the picture.
   Gate and media boards read the same stored rows without
   inventing receipts: `season gate-capacity` reconciles
   recorded attendance against venue capacity at a declared
   ticket price, `season ticket-mix` models adult, concession
   and complimentary shares of the recorded crowd exactly,
   `season gate-split` divides each modelled gate home, away
   and league levy to the cent, `season complimentary-audit`
   judges a declared allocation against a capacity-share cap,
   `season turnstile-variance` compares the turnstile count
   with a declared expected fill, `season gate-concentration`
   ranks home clubs by share of the season gate, and
   `season gate-forecast` projects remaining fixtures at each
   division's median crowd.  No ticket or receipt row is
   stored, so every price and share is echoed as a declared
   model.  Broadcast windows judge stored kickoffs:
   `season broadcast-slots` groups overlapping fixture
   windows, `season kickoff-windows` checks allowed and prime
   windows, `season media-blackout` names fixtures inside a
   protected window, `season featured-fixtures` ranks
   readiness from venue, floodlights, capacity and earned
   points, `season broadcast-displacement` reads moved
   fixtures and their slot knock-on, `season
   evening-floodlights` audits evening kickoffs under lights,
   and `season slot-balance` balances prime-slot exposure
   per club.  Integrity monitoring judges stored rows only:
   `season result-patterns` flags blowouts, scoreline outliers
   against each division's median, late swings from stored
   half scores and late-goal flurries, `season
   official-pairings` measures referee-club repeat
   concentration, `season discipline-anomalies` compares club
   and referee case loads with the season median, `season
   movement-patterns` audits postponement and forfeit patterns
   per club, `season conflict-register` checks stored official
   affiliation against appointments (betting declarations are
   not stored, so their count is a declared parameter echoed
   with exact panel coverage), and `season integrity-triage`
   orders open cases, incidents and anomaly flags into one
   scored queue.  Flags are triage prompts, never findings.
   Awards voting reads stored nominations: `season
   award-shortlist` gates appearances, modelled minutes and
   discipline, `season award-turnout` and `season award-tally`
   take declared ballot parameters (ballots are not stored)
   with exact weighted points and shared tie ranks, `season
   awards-readiness` composites ceremony blockers, and
   `season honours-audit` checks stored honours against the
   decided podium.
6. **Read the table** — `standings` computes the table as a pure function of
   played results: points, head-to-head points among tied teams, head-to-head
   difference, overall difference, scores for, disciplinary points, then
   name. Points deductions and card totals are division-scoped. Nothing is
   stored, so a voided result recomputes exactly. The working is exposed:
   `division tied-groups` prints each tied group's head-to-head mini-table
   and the key separating adjacent teams, `team form-splits` home/away and
   last-N form with streaks, `division projection` points ranges, clinch and
   elimination certainty, magic numbers and best/worst attainable positions,
   `division table-audit` the deduction, forfeit and void trail behind the
   table, and `result impact` a no-write preview of correcting or voiding
   one result.
7. **Discipline** — `case report` / `charge` / `decide` / `dismiss` with
   default bans by offence, fines and points deductions; suspensions are
   served by played fixtures (`suspension refresh`); an upheld appeal lifts
   the ban, waives the fine and zeroes the deduction. Before deciding,
   `case sanction-preview` prices the published tariff with repeat-offender
   escalation and plea discount (unmapped offences report no tariff rather
   than an invented price), and `player card-accumulation` shows yellow-card
   bans earned, issued and outstanding, applying them idempotently on
   request. `player suspension-scope` explains which competition a ban
   serves in and which played fixtures have served it, `case hearing-board`
   flags short notice and double-booked subjects (charging into such a day
   refuses), and `case appeal-window` computes the working-day appeal
   deadline from the explicit decision date with the sanctions at stake;
   lodging after it refuses as `appeal_late`.
8. **Playoffs** — `bracket create` declares the bracket for any field of
   2–64 entrants (`--legs`, `--away-goals`), `bracket seed` folds the live
   table into it (1v8, 4v5, ...; non-power-of-two fields give the highest
   seeds byes, advanced immediately), `bracket tie` records a slot by
   aggregate, away goals, extra time and penalties (a level ladder
   refuses undecided), `bracket schedule` books a slot as a fixture
   (return leg included for two-legged brackets) with venue and
   official conflict checks, `--third-place` feeds the semi-final losers
   into a consolation slot, `bracket eligibility` freezes squads at a
   roster-lock date (late registrations are locked out), `bracket award`
   records the champion once the season reaches playoffs, `bracket summary` tracks alive and eliminated teams, `bracket winner`
   advances winners slot by slot,
   and `bracket show` renders the rounds with seeds.
9. **Cup and movement** — a club fielding sides in a league and a cup
   division of the same season (one `club_name`) is judged on the combined
   calendar: `season congestion` reports each club's busiest rolling
   window, rest violations spanning competitions, and league fixtures
   squeezed by the cup. `season weekly-load` buckets league, cup and
   playoff fixtures per club per calendar week, `season congestion-risk`
   scores postponement risk from rest breaches and overloaded weeks, and
   `season official-double-duty` judges officials appointed across
   divisions on their combined duty list. `season cup-entry` gates entrants by division
   tier and registered squad depth, naming every blocker; `season
   cup-pots` seeds the eligible field into pots with byes to the top
   seeds and a strongest-against-weakest preliminary draw. Between
   divisions, `division movement` plans automatic promotion, the
   promotion-playoff slots and relegation with reprieves when a side
   withdraws, `division promotion-playoff` seeds those slots, and
   `season composition` previews next season's membership tier by tier
   with the capacity balance each charter leaves behind. Harmonising
   the combined calendar is its own board set: `season
   calendar-clashes` names same-day cross-competition collisions over
   clubs, venues and officials, `season protected-dates` judges
   fixtures against a protected window and its buffer with named
   exemptions counted, `season calendar-density` ranks each club's
   busiest rolling span across competitions, `season free-dates`
   finds candidate dates clear of every competition and the rest
   rule, `season postponement-displacement` measures a moved
   fixture's knock-on in the other competitions, and `season
   phase-overlap` audits each division's span against the season
   window. Player welfare reads the same combined calendar from
   locked sheets: minutes are derived from starters, bench,
   division match length and substitution minutes, never stored.
   `season player-load` totals them over a rolling window,
   `season player-congestion` finds each player's busiest match
   span, `season player-rest` judges gaps against the rest rule
   with cross-competition breaches counted apart, `team
   rotation-depth` says whether starts are shared widely enough
   to absorb an injury, `season youth-load` audits youth players
   against minutes and appearances caps, and `season
   return-readiness` names every blocker between a player and a
   return from suspension or injury. All of these are computed
   previews: nothing moves until an operator acts.
10. **Money** — `fees generate` / `fees generate-players` issue invoices in exact
   instalments (no cent created or destroyed), `fees prorate` charges a
   mid-season joiner the remaining-days share in exact cents,
   `invoice refund` returns the unused fraction on withdrawal before
   the refund deadline, `fees escalation` stages open balances by
   days overdue, `fees late-tiered` charges the stage rate on
   principal, idempotent per stage and month,
   `invoice plan-status` shows missed instalments and catch-up,
   `invoice plan-reschedule` respreads the remaining balance,
   `payment waterfall` previews late-fee-first allocation,
   `fees rollup` totals team versus player fees per season,
   `season fees` names the money blockers to archiving,
   `fees ageing` buckets arrears beside escalation stages,
   `payment record` allocates
   FIFO or to a named invoice, reversals and credit notes are capped at the
   balance, late fees accrue monthly and idempotently, and `team statement`
   / arrears reports close the loop. Sponsors bill through the
   same invoices (`invoice create --sponsor-id N`): issuing, adding
   a line or voiding maintains the sponsor's invoiced total, and
   `sponsor board --as-of D` reconciles package, invoiced and paid
   per sponsor with category-exclusivity conflicts named.
11. **Operations** — `venue certification` grades a ground A–E on
    capacity, floodlight lux, surface, pitches and changing rooms,
    names the blockers for the level above, and judges whether it may
    host a division tier at its safety-derated capacity; venue
    bookings checked against confirmed bookings and
    fixture turnaround windows, document expiry sweeps, medical-clearance
    coverage, matchday readiness blockers, communications by audience,
    transfers as one atomic move, waitlist offers with expiry, awards, kit
    stock, incidents and tasks.

12. **Analytics** — `team analytics`, `player analytics`,
    `division analytics`, `venue analytics` and `league health` summarise
    playing, discipline, money, coverage and operational backlog with exact
    counts beside every basis-point rate.

`report run --name <report>` runs one of the declared reports through a
single engine; `integrity check` verifies cross-entity invariants
(orphans, negative balances, unserved suspensions, stale offers) and exits
`1` when any check finds rows. `export` / `import` move a whole database
as a versioned JSON bundle with per-row savepoints and honest partial
reporting; `backup`, `audit verify` and `restore` are audit-chain gated.
Database, backup and export files are written `0600`.

## Youth pathways and transfer windows

Youth and reserve pathways are computed boards over stored rows, never
stored state: age bands judged at a birthday cutoff with mid-season
ageing-out dates, dual youth/senior registrations against appearance
caps, and youth fixtures named inside exam blackout windows. Transfer
depth reads the same way -- window calendar, free-agent exception,
loan caps, sell-on and buy-back clause pricing, training
compensation, the deadline-day queue and registration impact -- each
refusing out-of-rule input with a stable code instead of clamping it.
`team homegrown-credits` counts club and association training years
from registration history against the quota, and `team
reserve-callup` names reserves at or over the senior-appearance cap
before the next call-up needs senior registration.

Pathway depth continues the same computed-board pattern.
`season band-transition` judges every approved pathway player at
next season's cutoff against the divisions carrying a declared
`max_age`, naming retained, moving-up and graduating players;
players in unbanded divisions are counted outside the pathway,
never dropped. `season pathway-parity` measures each division's
share of registered players and live fixtures against the
equal-share target, so a division with teams but no fixtures
reads as the gap it is. `team age-balance` counts a squad into
single years of age inside its division band against per-year
quotas and flags oldest-year stacking. International breaks are
declared per call, never inferred from fixture gaps: `season
break-clashes` names fixtures inside a declared window or its
release/return shoulders, and `season weekend-density` counts
the weekends left for league rounds once break weekends come
out. Library engines cover the declared-fact side -- call-up
release compliance and club impact, dual-pathway combined
minutes, return-from-break burden, festival rotation fairness,
coach ratios by band, new-team formation viability, youth
travel caps and education-calendar clashes -- each refusing
out-of-rule input with a stable code.

## Officials, venues and sponsorship

Assessment depth judges officials beyond appointment: observer marks
aggregate by weighted criteria with outlier trimming, grade promotion
and relegation read observed-match minima, mean thresholds and
fitness-test validity, appointment gates add conflict-of-interest
cooling-off, and decline patterns flag chronic decliners and
no-shows (`season official-assessment`). Venues certify A-E on
capacity, floodlight lux, surface, pitches and changing rooms;
inspection checklists score weighted items with critical gates,
expiry and remedial deadlines, and `venue certification` judges
hosting a tier at safety-derated capacity. Sponsorship packages
price naming, shirt, board and programme rights from a rate card
pro-rated over the season, with category exclusivity, instalment
invoicing, late terms and renewal uplift; sponsor invoices link to
the sponsor, so `sponsor board` reconciles package, invoiced and
paid from the ledger itself.

Stadium safety and volunteer depth are declared-fact boards:
egress flow per stand with the binding stand named, stewarding
ratios with qualified-share floors, medical cover scaled by
crowd, floodlight uniformity bound by the darkest reading,
safety-derated capacity, barrier load against rated strength,
pitch hardness/moisture bands, incident severity trend weighted
so fewer minor incidents cannot mask rising serious ones,
turnstile throughput against the arrival peak, safety
certificate currency through the season end, accessible
provision per item, and evacuation drill recency with timed
clearance. Volunteer boards cover matchday shift coverage with
critical gaps named, hours concentration and burnout caps,
training currency at matchday, retention and recruitment gap,
safeguarding lead cover with double-booking named, recognition
milestones crossed this season, expense claims split payable
versus excess against policy, and briefing completeness with
missing topics named.

Academy and commercial depth are declared-fact boards too:
progression rates by stage with retention judged beside
promotion, scholarship terms and cohort cost against budget,
minutes guarantees priced as shortfall, education hours
against the dual-career floor, coach licence levels by stage,
loan minutes and level judged together, trial conversion by
source, training compensation priced per category year,
welfare-check cadence for host-family players, and release
decisions that read complete only with a declared next step.
Commercial boards value rights inventory sold against
available with expiry pressure, name category exclusivity
conflicts, price media audience make-good, judge hospitality
occupancy and unsold value, activation delivery per asset,
retail sell-through and dead stock, rate-card bundles against
discount authority, renewal pipeline weighted by stage,
kit stock per size, matchday revenue mix and per-attendee
yield, commercial yield per available unit, and membership
churn with renewal value at risk.

Data protection and venue sustainability depth close the
round: consent coverage and withdrawal propagation by
purpose and processor, retention due dates with legal holds
excluded, subject-access and breach-notification clocks,
field minimisation, processor contracts and transfer
safeguards, privacy training currency, photography consent
scope for minors, medical access role ceilings, safeguarding
share recording, and archive identifier removal. Sustainability
boards judge venue energy and water intensity, waste
diversion, team and fan travel emissions, season carbon
budget by source, single-use plastics, biodiversity actions,
certification criteria with mandatory gates, catering
sourcing floors, pitch chemical caps and buffers, floodlight
retrofit payback, renewable self-consumption, impact
assessment residual risk with a consultation gate, and a
season sustainability report judged per metric direction.

## Playoff honours and fees closeout

A decided bracket becomes stored honours through the ceremony, not by
typing award rows by hand. `bracket honours --bracket-id N --held-on D`
(supervisor, optional `--venue-id` and `--notes`) refuses while the
final or an existing third-place slot is undecided, before the final's
date, or outside the playoffs, awards and complete phases; the refusal
names every blocker (`honours_blocked`). On success it stores one
`honours-ceremony` row naming champion, runner-up and third place and
allocates one decided team award per podium place under its trophy
name (`<Bracket> Champions`, `<Bracket> Runners-up`,
`<Bracket> Third place`). A bracket without a third-place slot simply
has a two-place podium. `season honours-roll --season-id N --as-of D`
reads the whole season back: every podium place with its trophy,
ceremony date and award status, plus the complete brackets still
awaiting a ceremony, so missing honours are named rather than omitted.

Fees closeout is the money mirror. `invoice write-off-request`
(supervisor) opens a forgiveness request against an open invoice
balance; `write-off decide` approves and applies it, or rejects it,
with separation of duties enforced -- the decider must differ from
the requester (`approver_same_as_requester`) and the amount is
re-judged against the live balance at decision time, never clamped.
Approval applies a credit note for the forgiven amount; a full
write-off marks the invoice `written-off` rather than `paid`, because
the money was forgiven, not received. `fees settlement-plan` cuts a
party's overdue balances into dated instalments and shows which
invoice components each instalment reaches, late fees before
principal, oldest first -- the same order `payment waterfall`
previews. A party refund unwinds held money in the opposite spirit:
unallocated money first, then allocated money newest-first, recorded
as a `refunded` payment row so held totals never double count.
`season fees` closes the loop with reconciliation identities --
billed equals paid plus credited plus balance, invoice paid equals
active allocations, invoice credited equals applied credit notes --
and names pending write-offs and any drift as blockers beside the
unsettled-fees figure behind the archive gate.

Completion integrity is audited, not assumed. `bracket
progression-audit` judges stored slots for impossible progression,
seeding against the fold plan and winners actually advanced;
`bracket aggregate-board` verifies decided slots against fixture
scores and names the unverifiable ones; `bracket champion-path`
traces the champion's route with upsets and hardest opponent;
`season cup-completion` rolls every cup bracket in a season into
one verdict. Eligibility follow-through forecasts what the census
implies: `season registration-expiry`, `division age-transition`,
`season homegrown-board`, `division census-followthrough` and
`team squad-depth`. Readiness boards forecast paperwork and cover:
`document certification-forecast`, `official expiry-forecast`,
`division official-coverage`, `venue readiness` and `division
venue-rollup`. `season closeout-readiness` then judges fees,
discipline, archive and honours together -- ready only with zero
blockers, score showing progress, next section naming where to
start.

## Safeguarding, rollover and records

Concern triage judges category before reported severity: sexual
and physical harm floor at high, a child or vulnerable adult
floors at medium, immediate danger pins critical, and each
effective severity carries acknowledge, risk-assessment,
referral and review deadlines. Referral climbs a ladder from
club welfare officer to emergency services on conflict, missed
deadlines, repeats and silence; ageing boards name overdue steps
and stale cases, repeat patterns flag the same person, venue or
team inside a window, closure needs its checklist complete, and
published aggregates suppress small cells. At season end,
`season rollover-plan` classifies every entity carry, reset or
archive with open-work blockers, `season seeding` seeds next
season's tiers from the final tables, and `league record-book`
sums goals and event appearances across archived seasons with
best seasons and scoring streaks beside the totals.

## Observability

Structured JSON logs go to stderr. Sentry activates only when
`SEASONLINE_SENTRY_DSN` is set in the environment. `metrics serve` exposes
Prometheus metrics and a live `/healthz` (entity counts computed per
request) on localhost by default; see [SECURITY.md](SECURITY.md) for the
trust model before binding wider.

## Configuration

Global flags come before the verb: `--db PATH` (or `SEASONLINE_DB`),
`--actor NAME` (required, non-blank; recorded in the audit log), `--role`,
and `--json` for machine-readable output. Environment variables:

| Variable | Purpose |
| --- | --- |
| `SEASONLINE_DB` | Default database path |
| `SEASONLINE_ACTOR` / `SEASONLINE_ROLE` | Default actor and asserted role |
| `SEASONLINE_SENTRY_DSN` | Enables Sentry error tracking when set |
| `SEASONLINE_METRICS_HOST` / `SEASONLINE_METRICS_PORT` | Metrics bind (localhost, 9464) |
| `SEASONLINE_LOG_LEVEL` | Structured-log level |

Secrets belong in the environment only, never in the repository or the
database. See `.env.example` for the annotated list.

## Portability, backups and audit evidence

State moves as JSON bundles and SQLite backups, and every move can be
judged before it lands. `bundle validate` aggregates row problems,
`bundle plan` previews the import order and id remapping, `bundle
manifest` fingerprints a bundle by canonical digest, `bundle page`
pages exported rows, `bundle compare` diffs two bundles row by row
and `bundle dry-run` runs the real import rolled back; a partial
import exits 1 with the exact retry set. `backup-verify` checks a
backup read-only (audit chain, integrity, foreign keys, tables,
schema) and `backup-restore-proof` shows what a restore would lose
and gain before `restore` is allowed to overwrite. `audit trail`,
`audit segment` and `audit entity` analyse the hash-chained log
without trusting it, `integrity proof` fingerprints each check query
behind its verdict, and `integrity repair-proof` previews derived-
total repair writes. `season export` archives one season's subtree
as an import-compatible bundle and `season verify-bundle` proves the
archive complete against the live season. Bundle, backup and archive
verbs are supervisor-gated; restore is admin. Worked examples and
exit-code semantics live in
[docs/operations.md](docs/operations.md#reports-integrity-portability).

## Data and migrations

The schema is declared once per entity in the spec modules; DDL, validation,
the generic CLI verbs and the command index all derive from that
declaration. Migrations are append-only and contiguity-checked: opening an
older database applies each missing step in order inside a transaction, and
a database from a newer schema is refused rather than guessed at. Every
multi-row write is one `BEGIN IMMEDIATE` transaction with rows re-read
inside the lock, so check-then-write cannot race. The audit log is
hash-chained from a fixed genesis value; `verify` recomputes the chain and
`restore` refuses a backup whose chain does not check out.

## Documentation

- [docs/commands.md](docs/commands.md) — generated command index
- [docs/operations.md](docs/operations.md) — running a season end to end
- [docs/architecture.md](docs/architecture.md) — layering and invariants
- [SECURITY.md](SECURITY.md) — trust model and secret handling
- [CONTRIBUTING.md](CONTRIBUTING.md) — invariants, tests and releases

## Container

```sh
docker compose up --build        # metrics + /healthz on 127.0.0.1:9464
docker compose run --rm seasonline --actor ops health
```

The image runs as a non-root user with the database on the `/data` volume.
Metrics bind localhost by default; compose widens the bind inside the
container only so the localhost-published port can reach it. See
[SECURITY.md](SECURITY.md) before exposing the port further.

## Development

```sh
uv sync --extra dev
uv run pytest
uv run ruff check src tests scripts
uv run mypy
uv run python scripts/check_duplication.py
uv run python scripts/generate_commands.py   # after registry changes
```

Python 3.10-3.12. CI runs the suite with branch coverage (floor at the
measured level), lint, strict mypy, the duplication ceilings and
`pip-audit` across Linux, macOS and Windows. Guard tests enforce the
standing invariants: module size, no wall clock in domain code, no
query-in-loop, no asserts or type-ignores in `src`, README catalogue drift,
and a tracked tree free of notes, secrets and artifacts. Dependencies are
locked in `uv.lock`; Dependabot watches uv, GitHub Actions and Docker.
See [CONTRIBUTING.md](CONTRIBUTING.md) for where code belongs, the
invariants the suite enforces, and how tests and releases are written.

## Library reports

Beyond the CLI verbs, the planning and audit engines are bound to
stored rows as read-only library functions for embedding: official
recommendations and crew completeness, arrears ageing, document and
clearance expiry forecasts, roster and calendar audits, audit-trail
analytics, pitch rotation, booking quotes, capacity segregation and
division form. Facts the store does not hold (travel distance, tariff
rates, policy ratios) are parameters, never invented defaults, and
breaches are reported as data with stable codes. See
[docs/operations.md](docs/operations.md#library-planning-and-audit-reports)
for the full list and semantics.

## Supported versions

| Python | Linux | macOS | Windows |
| --- | --- | --- | --- |
| 3.10 | CI | CI | CI |
| 3.11 | CI | CI | CI |
| 3.12 | CI | CI | CI |

Every combination runs the full suite with branch coverage, lint,
strict mypy, the duplication ceilings and `pip-audit`. The container
image pins Python 3.12. Databases are single-file SQLite; a database
written by a newer schema is refused rather than guessed at, so
downgrading the binary against a migrated database is not supported.
