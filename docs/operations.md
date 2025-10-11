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
covering clearance at a date. `team emergency-loan
--team-id N --season-id N --as-of D` judges the emergency
goalkeeper exception: approved keepers, who is unavailable
and why, and whether a window is open -- inside a window the
answer is always sign normally, however thin the cover.
`season goalkeeper-cover --season-id N --as-of D` reads every
team's keeper cover on one board, crisis clubs named.
`team loan-cover` judges caps and keeper cover together:
an emergency loan is usable only when both legs pass.
`team emergency-candidates` names surplus fit keepers at
other clubs in the season, cover after lending stated.
`transfer recall-impact` states what a recall does to the
borrower's squad, position group and keeper cover.
`transfer recall-check --transfer-id N --as-of D` judges a
loan recall clause: declared clause windows when both dates
are given, season windows otherwise, appearances counted as
distinct fixtures with a recorded event for the borrower.
`season recall-queue` judges every live loan in a season on
the same basis, active recalls first.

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
clamped one. The readiness report also carries each side's team-sheet
status (`team_sheets`, `sheets_locked`): informational only, because a
sheet is lodged close to kickoff and its absence must not block
confirmation. Officials are assigned with `official assign` —
affiliation, qualification level, role-taken and double-booking conflicts
refuse — then `assignment respond` and `assignment complete` (fee plus
travel at 45 cents/km).

## Team sheets, substitutions and incidents

`team-sheet submit --fixture-id N --team-id N --starters 1,2,3
--submitted-on D` lodges one side's sheet; `--substitutes`,
`--captain-player-id`, `--formation` (lines such as `4-4-2`, judged with
the goalkeeper against the starter count) and `--notes` complete it.
Submission judges shape only — starter and bench counts against the
division roster limits, no player named twice, the captain starting —
and refuses a sheet lodged after the fixture date or for a team not
playing. Eligibility is judged at kickoff: `fixture lineup-check
--fixture-id N --team-id N` returns a verdict naming every ineligible
player with a stable code (`registration_not_approved`,
`registration_window`, `player_suspended`, `clearance_not_valid`,
`player_not_active`, or `sheet_missing` when no sheet is lodged), and
`team-sheet lock --sheet-id N` refuses with those codes until the sheet
is clear. `team-sheet withdraw --sheet-id N --reason R` withdraws a
submitted or locked sheet; resubmitting reuses the same row so the
audit trail keeps the whole lodging history.

`fixture substitution --fixture-id N --team-id N --off-player-id N
--on-player-id N --minute M` records a change against the locked sheet
of a confirmed or played fixture. Five substitutions in three windows
are allowed inside the division match length plus stoppage; a change at
the half-time minute consumes no window and same-minute changes share
one. The player coming off must be on the pitch, the player coming on
must be on the bench, and a substituted player may not return unless
`--rolling` is given. Illegal changes refuse as
`substitution_not_legal` naming every blocker code.

`incident report --severity serious --description D --reported-by NAME
--occurred-on D --reported-at YYYY-MM-DDTHH:MM:SS` records an incident,
optionally against `--fixture-id` (the venue then defaults to the
fixture venue; naming a different `--venue-id` refuses). Stored
severities map explicitly — minor, moderate, serious, critical — to the
triage scale, and the reply carries `effective_severity`,
`acknowledge_by`, `resolve_by`, `escalate_to` and `follow_up_actions`.
`--safeguarding` raises the effective severity to at least high and
prepends a safeguarding referral; `--match-stopped` raises it one
further level, capped at critical. `incident resolve` closes an open
incident with a recorded resolution.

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
Result confirmation runs on explicit windows from the recorded date:
`result confirmation --result-id N --as-of D` reports the state
(`awaiting_confirmation`, `confirmation_overdue`, `confirmed`,
`disputed`, `locked`, `closed` or `void`), the confirm-by date seven
days after recording and the dispute-by date fourteen days after, with
`can_confirm` / `can_dispute` / `can_correct` at that date, both bounds
inclusive. `result correct --result-id N --home-score H --away-score A
--corrected-on D --reason R` amends the score inside the dispute
window: the fixture derived score moves in the same transaction, the
correction is appended to the result notes, a verified result returns
to disputed for re-verification, and an unchanged score, a half-time
score above the corrected full-time score, or a correction after the
window each refuse with their own code. `result impact --result-id N
--as-of D` previews a correction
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


### Honours ceremonies and the season roll

Once a bracket's final (and third-place slot, when the bracket has
one) is decided and the season has reached the playoffs phase, hold
the ceremony with `bracket honours --bracket-id N --held-on D`
(supervisor; `--venue-id` and `--notes` optional). The ceremony
refuses with `honours_blocked` naming each blocker -- an incomplete
bracket, an undecided final or third-place slot, a held-on date
before the final, or the wrong season phase -- and a second ceremony
for the same bracket refuses with `ceremony_exists`. Success stores
the podium on one `honours-ceremony` row and allocates a decided
team award per place under its trophy name. To plan the presentation
first, `ceremony schedule --bracket-id N --held-on D` (supervisor)
stores the podium as a `scheduled` ceremony without allocating
awards; `ceremony hold --ceremony-id N` then holds it and allocates
the trophies, `ceremony cancel --ceremony-id N --reason TEXT`
cancels a scheduled ceremony, and `ceremony reschedule
--ceremony-id N --held-on D` moves a scheduled or cancelled one
(re-scheduling a cancelled ceremony returns it to `scheduled`; a
held ceremony refuses both). `bracket completion --bracket-id N
--as-of D` shows the podium, every ceremony blocker and any stored
ceremony before any of those writes. Check the result with
`season honours-roll --season-id N --as-of D`, which lists every
place, trophy, ceremony and award for the season and names complete
brackets still awaiting a ceremony as pending. The roll is read at
an explicit `--as-of`: ceremonies held after that date do not appear.

### Write-offs, settlement plans and refunds

Forgiving a balance is a two-officer workflow. Open the request with
`invoice write-off-request --invoice-id N --amount C --reason TEXT
--requested-by NAME --requested-on D` (supervisor): the invoice must
be open, the amount must not exceed its balance, and no other
request may already be open on it. Decide with `write-off decide
--request-id N --decided-by NAME --decided-on D` (add `--approve
false` to reject, `--notes` for the record). The decider must differ
from the requester (`approver_same_as_requester`), the decision must not predate the request, and
approval re-judges the amount against the balance as it stands that
day -- a payment landing in between can make the request excessive,
which refuses instead of clamping. Approval applies a credit note;
when the write-off covers the whole balance the invoice becomes
`written-off`, otherwise it stays open for the remainder.

For a party in arrears, `fees settlement-plan --count C --first-due D
--as-of D --team-id N` (or `--player-id`) cuts the overdue total
into exact dated instalments and shows, per instalment, which
invoice components it reaches: late fees first, then principal,
oldest due first. It writes nothing; record each payment with
`payment record` as it arrives and re-cut the plan whenever balances
move. A settled party refuses with `settlement_blocked` naming
`no_arrears`.

Refunding held money unwinds unallocated payments first (oldest
first), then allocations newest-first, shrinking or reversing each
allocation and re-syncing its invoice; the cash leg is a `refunded`
payment row. A refund above the total held refuses with
`refund_blocked` naming both figures. Run it with `party refund
--amount C --team-id N --refunded-on D --reason TEXT` (supervisor;
`--player-id` instead of `--team-id` for a player), or add
`--preview` to see the exact slices and available total without
unwinding anything -- the preview needs no date or reason because
it writes nothing, and an excessive preview reports its blocker
instead of refusing. The decider's work list is `write-off queue
--as-of D` (optionally `--season-id N`): pending requests oldest
first with age in days, requested and approved totals kept apart
so a stalled approval is visible.

Before archiving, read `season fees --season-id N --as-of D`: beside
open, overdue, draft and written-off counts it reconciles the season
ledger -- billed against paid, credited and balance; invoice paid
against active allocations; invoice credited against applied credit
notes -- and lists pending write-off requests and any drift as
blockers. `fees_settled` is true only when every blocker is clear.

## Reports, integrity, portability

`report list` / `report run --name ...` run the declared report catalogue
with explicit parameters. `health` reports store state; `metrics serve`
exposes `/healthz` and `/metrics` on localhost. The rest of this section
is the evidence tooling: bundles, backups, the audit log and integrity
proofs. Roles are asserted, not authenticated (see SECURITY.md):
bundle, backup and season-archive verbs need `--role supervisor`,
`restore` needs `--role admin`, and audit/integrity reads run as
operator. Exit code 0 means the question was answered cleanly, 1 a
negative or partial verdict, 2 unusable input; a partial result is
never dressed as success.

### Bundles: validate, plan, manifest, page, dry-run, compare

`export --path bundle.json` writes every spec table as one JSON bundle
(mode 0600, audit log excluded: it is evidence, not portable state)
and reports a SHA-256 digest over the canonical encoding, so two
exports with the same digest carry the same state whatever their file
formatting. Before importing somebody else's bundle, judge it:

```sh
seasonline --role supervisor bundle validate --path bundle.json
seasonline --role supervisor bundle plan --path bundle.json
seasonline --role supervisor bundle manifest --path bundle.json
seasonline --role supervisor bundle page --entity team --limit 2 --offset 2
seasonline --role supervisor bundle compare --left old.json --right bundle.json
seasonline --role supervisor bundle dry-run --path bundle.json
```

`bundle validate` aggregates every row problem without writing:
unknown fields or entities, missing required values, wrong types,
bad statuses/choices, out-of-range numbers, duplicate ids, duplicate
unique keys and references that dangle against bundle plus live ids.
`bundle plan` previews the import itself: dependency-order steps, row
and reference counts, the id ranges that will be remapped, savepoints
and expected audit rows. `bundle manifest` is the identity card --
digest, schema version, per-entity row counts, status histograms and
id ranges -- for spotting a truncated or wrong-season export.
`bundle page` pages live exported rows of one entity with a validated
status filter and allowlisted ordering. `bundle compare` diffs two
bundle files row by row (added, removed, changed ids per entity);
differing is the answer, so it exits 0 and reports `identical` false.
`bundle dry-run` runs the real import inside one transaction and
rolls it back: the verdict is exact, including which rows would fail
and the retry set, and nothing lands. Dry-running a bundle into the
database it came from is partial by construction (unique league and
venue rows collide) and exits 1 with `import_partial`.

`import --path bundle.json` then lands rows parents-first, one
savepoint per row inside a single transaction: a bad row is reported
with its refusal code and skipped, good rows land, references are
remapped to the new ids, and the result classifies every bundle row
as applied or failed with a retry list naming precisely the failed
(entity, index) pairs. Derived totals in the bundle are not trusted:
after the rows land, every reconcilable derived total is recomputed
from its source rows inside the same transaction and the outcome
reports `derived_repaired`, so editing a balance into the bundle
changes nothing. Fix failed rows and re-import only them;
replaying landed rows is how duplicates happen.

### Backups: verify read-only, prove the restore

```sh
seasonline --role supervisor backup --path backup.db
seasonline --role supervisor backup-verify --path backup.db
seasonline --role supervisor backup-restore-proof --path backup.db
seasonline --role admin restore --path backup.db
```

`backup` writes a verified 0600 copy through the SQLite backup API.
`backup-verify` judges a backup file read-only -- it never migrates,
chmods or repairs the file it is checking -- and reports independent
legs: audit chain, SQLite integrity, foreign keys, expected tables
present and schema supported, beside per-entity row counts. A junk
file refuses as `backup_unreadable`; any failed leg exits 1.
`backup-restore-proof` compares the backup with the live store before
anybody overwrites anything: whether the backup audit head is an
ancestor of the live chain, and the per-entity rows a restore would
lose and gain. `restore_safe` is true only when the backup verifies
and its head is in the live chain; restoring an older backup is a
deliberate rollback, and the proof says exactly what it costs.
`restore` itself refuses a backup whose audit chain does not verify.

### Audit: trail, segment, entity

```sh
seasonline audit verify
seasonline audit trail --burst-threshold 50 --day-start 07:00 --day-end 19:00
seasonline audit segment --from-id 1 --to-id 100
seasonline audit entity --entity team --entity-id 1
```

`audit verify` recomputes the whole hash chain from genesis.
`audit trail` adds analytics over the stored log: activity by actor,
action, entity and day, create-then-cancel reversals inside a window,
velocity bursts and off-hours rows against an explicit working
window, with a single `clean` verdict. `audit segment` verifies one
contiguous id range link by link, anchored on the hash before the
range, naming missing ids and the first broken link; a segment proves
its own links, only the whole-log verify proves nothing before it was
removed. `audit entity` replays one row's audited history with status
continuity judged entry by entry, so a hand-edited status shows as a
discontinuous transition even if the chain was recomputed. An entity
with no audit rows is an empty history, not an error; an unknown
entity name refuses with exit 2.

### Integrity: proof and repair-proof

```sh
seasonline integrity check
seasonline integrity proof --check fixture-self-play
seasonline --role supervisor integrity repair-proof
```

`integrity check` runs the declared drift checks and reports
violations without auto-repair. `integrity proof` shows why a verdict
should be believed: per check, the description, violation count, the
tables the query reads and a SHA-256 fingerprint of the exact query,
so a failing check can be reproduced by hand and a passing one cannot
quietly be a different query than the operator thinks ran. An unknown
`--check` name refuses listing the known checks. `integrity repair-proof` previews the derived-total repair grouped by entity
row -- stored, computed and delta per field, exactly the writes
`integrity reconcile --repair` would make, in order -- while writing
nothing, and names the totals that have no source of truth and so
cannot be repaired. See "Reconciling derived totals" below.

Library readiness views compose these legs for embedding:
`bundle_views.import_readiness` (manifest, validation, plan and
rolled-back dry run), `backup_views.restore_readiness` (inspection
legs plus restore proof), `backup_views.compare_backups` (count
deltas and audit ancestry between two backups),
`bundle_views.retry_bundle` (the sub-bundle carrying only a partial
import's failed rows), `audit_views.actor_activity` (one actor's
footprint with whole-log share) and `audit_views.chain_head` (the
handover head row with its tail segment re-verified). Each returns
named blockers instead of a bare boolean, and none of them writes.

### Season archives

```sh
seasonline --role supervisor season export --season-id 1 --path season-1.json
seasonline --role supervisor season verify-bundle --season-id 1 --path season-1.json
```

`season export` writes one season's subtree as an ordinary bundle
plus a scope block, so validation, planning, manifest, compare and
import read it unchanged. The scope is a closure over the declared
reference graph: children join when a reference points at an in-scope
row, except references to reference data (league, player, venue,
official, sponsor), so a player in this season does not drag in their
other seasons; parents of included rows always join reference-only,
so every reference resolves inside the bundle. Player-global rows
with no season link (medical clearances) and unlinked reference rows
(sponsors, documents) stay out and are named as excluded in the
scope summary rather than silently dropped. `season verify-bundle`
judges an archive against the live season in three legs: the scope
block names this season, every row validates, and the carried id
sets equal the live closure exactly -- missing rows are an incomplete
archive, extra rows are somebody else's season leaking in. Any failed
leg exits 1 with the missing and extra ids named.
`season_bundle.archive_summary` judges an archive file on its own
(scope claim versus carried tables) and
`season_bundle.archive_readiness` composes that with the live
verification into one readiness verdict with named blockers.
`season archive-audit --season-id N --path FILE` (supervisor)
judges completeness by count: expected closure rows against
carried rows per entity, missing and extra named, completeness
in basis points; an incomplete archive exits 1.
`season handover-readiness --season-id N --as-of D`
(supervisor, optional `--path`) composes rollover blockers,
archive completeness and seeding into one ready verdict;
without a path the archive leg is named not judged.
`season archive-compare` (supervisor) judges two archives
against the live closure and names the closer one with
every entity count that differs between them.

`incident closure-check --incident-id N --as-of D`
(supervisor) judges whether one incident may close:
effective severity under the declared category, minimum
open days, and every missing checklist item named.
`incident referral-escalation` (supervisor) judges whether a
live concern climbs the referral ladder -- silence, a missed
referral deadline, a repeat reporter, conflict or danger.
`incident closure-queue` (supervisor) judges every open
incident on stored facts alone, most serious first.
`incident escalation-queue` (supervisor) does the same for
the referral ladder, climbing concerns first.

`season cup-displacement --season-id N --as-of D` names
league fixtures squeezed by cup ties across every division
and proposes the earliest clean rebooking date for each,
proposals reserving their dates so the cascade cannot
double-book a club; no clean date reports `no_slot`. The
board rolls displacement up per league division with the
worst rebooking delay each division absorbs.
`season weekly-load --season-id N --as-of D` buckets league, cup
and playoff fixtures per club per Monday-start week with an
overloaded/at-cap/busy verdict; `season congestion-risk` scores
postponement risk from cross-competition rest breaches and
overloaded weeks; `season official-double-duty` judges confirmed
appointments across divisions for same-day and rest breaches.
The weekly board also names loaded-week streaks and venue load
across competitions; the risk board adds competition mix,
rest-gap distribution, postponement candidates ranked by exact
relief, competition-pair spacing, and a season summary verdict.
The double-duty board adds weekly duty load, role load across
competitions, and a duty summary.  The weekly board also
names each club's calendar span, fixture density and
weekday and monthly load.  The double-duty board also profiles rest
gaps between each official's duties, cross-competition
breaches named separately.  Week buckets start Monday;
a week over the cap is overloaded, at the cap is at-cap, and a
multi-competition week under the cap is busy.  Risk weights a
cross-competition rest breach at three, a same-competition
breach at two, and an overloaded week at four, plus the worst
rest shortfall in days; eight or more is postpone, three or
more is watch.  Postponement candidates are exact: each
fixture is removed and the calendar re-judged, so relief
counts breaches and overloaded weeks actually removed, never
a model.  Only confirmed or completed appointments count
toward double duty; offered assignments are not duties.
`season calendar-clashes --season-id N --as-of D` names
same-day collisions where league, cup or playoff fixtures claim
one club, venue or official; same-competition double headers
are that division's own fault and stay off the board.
`season protected-dates` judges fixtures from the as-of date
against a named protected window, its buffer zone reported
apart from the window itself, with one exempt competition
counted rather than silently dropped.  `season
calendar-density` ranks clubs by their busiest rolling span
across competitions and the share of load outside their main
competition.  `season free-dates --season-id N --from-on D
--to-on D` ranks candidate dates by clearance from the nearest
fixture of the named clubs, a date counting free only when the
rest rule holds either side of it.  `season
postponement-displacement` measures each moved fixture's delay
and knock-on against the other competitions, and `season
phase-overlap` audits division spans against the season
window, fixtures outside it verdicting first.
`season player-load --season-id N --as-of D` derives minutes
from locked sheets, match lengths and substitution minutes
over a rolling window; `season player-congestion` and
`season player-rest` judge match spans and rest gaps per
player, bench namings excluded from match load.  `team
rotation-depth` reports distinct and ever-present starters
against the registered squad, `season youth-load` audits
youth caps from stored birth dates, and `season
return-readiness` names suspension and clearance blockers
per approved player, missing clearance never reading as fit.
`season official-progression --season-id N --as-of D` judges
grade-review readiness from completed appointments and
completed appointments an assessor also covered; observer
marks are not stored, so the board names the average mark as
not stored instead of inventing one.  `season
official-fatigue` ranks rolling-window duty load, travel and
rest breaches, `season official-mentors` pairs developing
officials with senior mentors outside their own club and
modal division, `season official-observation` trends
observed matches across the season halves, `season
official-reliability` reads offers into completed, declined
and no-show with confirmation lead times, and `season
official-pathway` composes all of it with licence-document
expiry into one blockers summary per official.  Club
licensing reads the same stored facts: `season club-licence`
scores venue certification, approved squad, overdue fees,
licence/insurance/constitution documents and club contact
on a weighted checklist, `season club-renewal` names the
next document expiry each club faces, `season
compliance-horizon` escalates overdue deadlines from manager
to compliance lead to board, `season club-risk` scores
arrears, discipline and pending registrations leg by leg,
`season club-evidence` checks the five evidence documents
for reference and issued date, and `season club-audit`
composes the four into a pass, conditional or fail audit.
There is no stored safeguarding-officer field; the
risk-assessment document is judged by its own name.
`season tariff-consistency --season-id N` audits decided
sanctions offence by offence: fine spread in basis points of
the published tariff, ban and points spread across divisions,
plus per-division deviation, an offence-by-division matrix,
fine collection per offence, division sanction severity
load, offence severity, and a season tariff summary.
Stored offences outside the published tariff are counted as
unpriced cases rather than priced at an invented rate; a
division is read from the team, else the fixture, else named
as no division.  `season appeal-deviations --season-id N`
tracks each decided appeal against tariff deviation, with
per-division outcome lines; an upheld appeal waives the
fine, so its standing fine is zero, while rejected and
withdrawn appeals leave the fine standing.  Deviation inside
75 to 125 percent of tariff is within tariff.
`sponsor recognition --as-of D` reports invoiced, paid and
recognised (elapsed-coverage) cents per dated package with the
deferred remainder, a monthly recognition schedule whose last
month takes the exact remainder, instalment billing against
recognition, a cash forecast, and a deferred summary naming
next month's release, plus renewal risk for packages
expiring inside sixty days, and package billing
and cash coverage with signed unbilled and unpaid
balances.  Recognition clamps elapsed days to the
package window; a reversed window refuses rather than
recognising a negative share.  `sponsor exceptions` lists
over-invoiced, overpaid, uninvoiced-expired and
recognised-unpaid sponsors at exact cents, with exception
kinds counted; `fees ageing-by-type` ages open balances split
by sponsor, team, player and official fee types, with arrears
concentration and per-party ageing.  Ageing buckets are
current, 1-30, 31-60, 61-90 and over 90 days.

Gate reconciliation reads stored attendance and venue
capacity only; prices, category shares, split shares, caps
and expected fill are declared parameters echoed in each
board, never recorded receipts.  `season gate-capacity
--season-id N --as-of D` flags over-capacity and unmeasured
fixtures, `season ticket-mix` allocates the recorded crowd
across adult, concession and complimentary shares exactly,
`season gate-split` requires home, away and levy shares
summing to 10000 basis points and allocates each gate to
the cent, `season complimentary-audit` reports exact excess
seats over a capacity-share cap, `season
turnstile-variance` names shortfall and surge against the
declared fill, `season gate-concentration` cumulative-ranks
home clubs by gate share, and `season gate-forecast`
projects remaining fixtures at the division median crowd,
refusing thin evidence below the declared played floor.
Broadcast boards judge stored kickoff, match minutes, venue
floodlights/capacity/status, original dates and earned
points: `season broadcast-slots` groups overlapping
match-plus-turnaround windows, `season kickoff-windows`
separates breaches from off-prime top-tier fixtures, `season
media-blackout` distinguishes blackout from buffer
intrusions, `season featured-fixtures` ranks ready fixtures
by stakes and venue with blockers named, `season
broadcast-displacement` counts knock-on fixtures in a moved
fixture's new window, `season evening-floodlights` blocks
evening fixtures without an active floodlit venue, and
`season slot-balance` flags prime-heavy and prime-starved
clubs.  No broadcast slot or rights row is stored; windows
are declared in exact minutes.
Integrity boards judge stored rows at declared thresholds:
`season result-patterns` flags blowouts, division-median
scoreline outliers, half-score late swings and late flurries,
`season official-pairings` concentrates referee-club repeats,
`season discipline-anomalies` compares club and referee loads
with the median, `season movement-patterns` audits disrupted
fixtures per club, `season conflict-register` audits stored
affiliation (declarations are declared, not stored), and
`season integrity-triage` scores open cases, incidents and
flags into one queue.  Awards boards read stored nominations:
`season award-shortlist` gates appearances, modelled minutes
and discipline, `season award-turnout` and `season
award-tally` take declared ballot parameters with exact
weighted points and shared tie ranks, `season
awards-readiness` composites ceremony blockers, and `season
honours-audit` checks stored honours against the podium.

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
Totals with no definable source -- official assessment counts and
communication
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

## Follow-through: eligibility, discipline, scheduling, communications

- `registration reinstate` returns a released, rejected or expired
  registration to approved at an explicit date. Eligibility is
  re-judged live at that date; a closed registration window is waived
  and reported, every other finding blocks, and eligibility is never
  backdated.
- `clearance expiry-sweep` expires valid medical clearances whose
  expiry has passed at the as-of date (expiry on the day still
  covers) and lists approved players left uncovered. Completing a
  restricted clearance issues a full successor for the remaining
  window only; cover is never extended by completion.
- `suspension serving` recomputes a ban fixture by fixture across
  competitions: a case-fixture suspension serves only in that
  division, otherwise everywhere. Postponed fixtures never decrement
  the ban, and stored versus recomputed served counts flag drift.
- `appeal withdraw` withdraws a lodged or hearing appeal; the refund
  share depends on whether the hearing date has passed (three
  quarters before, one quarter after), the sanction stands, and the
  case returns to decided.
- `venue sharing-plan` lays one venue day out pitch by pitch,
  respecting pre-assigned pitches, confirmed bookings and turnaround,
  and reports unplaced fixtures with reasons instead of double-booking.
- `official travel-rest` checks an official's window for travel time
  between venues (exact ceiling minutes, never rounded down), rest
  between days, daily appointment caps and their recorded travel cap.
- `fixture cascade-rebook` previews a postponement's knock-ons
  (rest-window neighbours, same pitch, shared officials), who must be
  notified, and ranked rebooking slots; `--apply` takes the best
  feasible slot through the ordinary reschedule conflict rules.
- `communication trail` replays a communication's audit sequence and
  actor chain, recounts its audience against the send-time snapshot
  to flag recipient drift, and flags scheduled sends left overdue.


## Completion integrity and closeout readiness

`bracket progression-audit --bracket-id N` names impossible stored
progression, seeding mismatches against the fold plan and winners
not advanced into the next round. `bracket aggregate-board`
verifies decided slots against fixture scores; decided slots with
no fixture are listed unverifiable, never assumed sound. `season
cup-completion --season-id N --as-of D` rolls a season's cup
brackets into one completion verdict, and `season
closeout-readiness --season-id N --as-of D` judges fees,
discipline, archive and honours together: ready only with zero
blockers, with the readiness score and next section to clear.
Eligibility follow-through (`season registration-expiry`,
`division age-transition`, `season homegrown-board`, `division
census-followthrough`, `team squad-depth`) and readiness boards
(`document certification-forecast`, `official expiry-forecast`,
`division official-coverage`, `venue readiness`, `division
venue-rollup`) forecast expiry, transitions, quotas, paperwork
and cover before they bite.

## Pathway, calendar, safety and volunteer boards

Pathway boards read stored registrations and divisions:
`season band-transition` at next season's cutoff, `season
pathway-parity` against equal-share division parity, and
`team age-balance` inside the division age band. Calendar
boards take declared international windows per call:
`season break-clashes` names fixtures inside the window or
its release/return shoulders, and `season weekend-density`
counts weekends left for league rounds. Declared-fact library
engines cover call-up release and club impact, dual-pathway
combined minutes, return-from-break burden, festival
rotation, coach ratios, team formation, youth travel and
education clashes. Stadium safety engines judge egress,
stewarding, medical cover, floodlight uniformity, derated
capacity, barrier load, pitch surface, incident trend,
turnstiles, safety certificates, accessibility, evacuation
drills and crowd density from declared facts; volunteer
engines cover shifts, hours, training currency, retention,
safeguarding cover, recognition, expenses and briefing
completeness. Every board refuses out-of-rule input with a
stable code and names shortfalls in heads, days or cents --
never an average that hides the binding stand, role or
player.
Academy engines judge progression, scholarships, minutes
guarantees, education hours, coach licences, loan
development, trial conversion, training compensation,
welfare checks and release support; commercial engines
judge rights inventory and exclusivity, media make-good,
hospitality, activation, retail, rate-card authority,
sponsor pipeline, kit stock, matchday revenue, commercial
yield and membership churn. Shortfalls are named in
players, minutes or cents, never netted across categories.
Privacy engines judge consent, retention, access and
breach clocks, minimisation, processors, training,
photography scope, medical ceilings, safeguarding shares
and archive anonymisation; sustainability engines judge
energy, water, waste, travel, carbon, plastics,
biodiversity, certification, catering, pitch chemicals,
floodlights and renewable generation. Shortfalls are
named per purpose, processor, venue or source.
Impact assessment boards score residual risk per factor
with mitigations counted only when declared in place, and
high residual risk or a high total requires consultation
before launch. The season sustainability report judges
each declared metric in its own direction -- energy and
carbon must fall, diversion and renewable share must rise
-- and names missed targets rather than averaging unlike
units into one score.

