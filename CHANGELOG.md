# Changelog

All notable changes to Seasonline are recorded here. Versions follow
semantic versioning; the version in `pyproject.toml` and
`seasonline.__version__` move together with release tags.

## 1.0.0 — 2026-09-15

First stable release: integrity residuals closed and planning
engines completed (505 commands; 38 entities, 23 reports,
20 checks).

- Appeal, refund, payment-party, transfer-gate, suspension
  serving and cross-midnight occupancy residuals fixed with
  typed refusals; declared planning boards register by prefix
  and run generically as library surface.
- Pure planning engines: Elo ratings, Poisson scorelines,
  seeded season simulation, travel routing and carbon,
  ticket pricing, kickoff slots, congestion, player load,
  referee assignment, squad rotation, attendance, cashflow
  and valuations, volunteer/pitch/kit, derby policing,
  academy scholarships, ground grading, fan membership,
  transfer windows, media rights and the away ballot.
- Conversion: venue congestion, homegrown eligibility and
  closeout sections split to single-subject modules;
  function-local imports hoisted to module top.

## 0.9.0 — 2026-05-30

Finals weekend, historical comparison, club finance,
safeguarding and broadcast planning depth
(505 commands; 38 entities, 23 reports, 20 checks).

- Declared-facts planning boards judge finals operations,
  historical eras, club finance consolidation, safeguarding
  case management and broadcast production row by row:
  exact basis-point rates, binding row named, overall rate
  and total shortfall stated, refusals typed with stable
  codes. One judged-board core carries the judging loop;
  each board keeps its typed row, line, board and summary
  records, and summaries judge against the caller floor.
- Conversion: refusal tables move to labelled refusal
  batches, board seed facts become tuples, range checks
  share one refusal home, and season-scope SQL fragments
  come from the shared sql_shapes home.

## 0.8.0 — 2026-02-10

Women's/youth pathway and international-break depth
(505 commands; 38 entities, 23 reports, 20 checks).

- `season band-transition`, `season pathway-parity` and
  `team age-balance` judge pathway squads at next season's
  cutoff, division shares against equal-share parity, and
  single-year age shape inside the division band.
- `season break-clashes` and `season weekend-density` judge
  fixtures against declared international windows and their
  release/return shoulders, and count weekends left for
  league rounds once break weekends come out.
- Library engines: call-up release compliance and club
  impact, dual-pathway combined minutes, return-from-break
  burden, festival rotation fairness, coach ratios by band,
  new-team formation viability, youth travel caps and
  education-calendar clashes.

- Library engines: stadium safety (egress, stewarding,
  medical cover, floodlight uniformity, derated capacity,
  barrier load, pitch surface, incident trend, turnstiles,
  safety certificates, accessibility, evacuation drills)
  and volunteers (shifts, hours, training, retention,
  safeguarding cover, recognition, expenses, briefing).
- Library engines: academy progression, scholarship terms
  and cohort cost, minutes guarantees, education hours,
  coach licences, loan development, trial funnel, training
  compensation, welfare checks and release support;
  commercial rights inventory and exclusivity, media
  make-good, hospitality, activation, retail, rate card,
  sponsor pipeline, kit supply, matchday revenue,
  commercial yield and fan membership.
- Library engines: consent coverage and withdrawal,
  retention schedule, subject access, breach notification,
  data minimisation, processor register, privacy training,
  photography consent, medical data access, safeguarding
  sharing and archive anonymisation; venue energy and
  water, waste diversion, travel emissions, carbon budget,
  single-use plastics, fan travel, biodiversity,
  sustainability certification, catering sourcing, pitch
  chemicals, floodlight energy, renewable generation,
  data protection impact and sustainability report.

## 0.7.0 — 2025-10-25

Calendar harmonisation, player welfare, official pathway, club licensing, gate, broadcast and
integrity and awards depth (500 commands; 38 entities, 23 reports, 20 checks).

- `season calendar-clashes`, `season protected-dates`,
  `season calendar-density`, `season free-dates`,
  `season postponement-displacement` and
  `season phase-overlap` judge the combined league, cup and
  playoff calendar: same-day collisions over clubs, venues and
  officials, protected windows with buffers, density per club,
  harmonised free dates, postponement knock-on and division
  span overlap against the season window.
- `season result-patterns`, `season official-pairings`,
  `season discipline-anomalies`, `season movement-patterns`,
  `season conflict-register` and `season integrity-triage`
  monitor integrity from stored scores, half scores, late
  events, assignments, cases, incidents and fixture statuses;
  declaration coverage is a declared parameter, never stored.
- `season award-shortlist`, `season award-turnout`,
  `season award-tally`, `season awards-readiness` and
  `season honours-audit` judge stored nominations, ceremonies
  and podium honours; ballots and minutes are declared or
  modelled parameters, echoed as not stored.
- `season official-progression`, `season official-fatigue`,
  `season official-mentors`, `season official-observation`,
  `season official-reliability` and `season official-pathway`
  judge the referee development pathway from stored
  appointments: grade-review readiness on completed and
  assessor-observed matches (no stored mark is invented),
  rolling load and rest, mentor pairings, observation trend,
  offer reliability and a pathway blockers summary.
- `season club-licence`, `season club-renewal`,
  `season compliance-horizon`, `season club-risk`,
  `season club-evidence` and `season club-audit` audit club
  licensing from stored facts: venue certification, squad,
  overdue fees, licence/insurance/constitution documents and
  contact on a weighted checklist, renewal readiness,
  deadline escalation, a fees/discipline/eligibility risk
  rating, evidence completeness and a composite audit.
- `season gate-capacity`, `season ticket-mix`,
  `season gate-split`, `season complimentary-audit`,
  `season turnstile-variance`, `season gate-concentration`
  and `season gate-forecast` reconcile matchday gates from
  stored attendance and venue capacity at declared prices
  and shares (no ticket or receipt row is stored or
  invented): fill and over-capacity, category mix and yield,
  exact home/away/levy split, complimentary cap excess,
  no-show variance, home-club concentration and median-crowd
  forecast.
- `season broadcast-slots`, `season kickoff-windows`,
  `season media-blackout`, `season featured-fixtures`,
  `season broadcast-displacement`, `season
  evening-floodlights` and `season slot-balance` judge media
  fixture windows from stored kickoffs, match minutes, venue
  floodlights/capacity/status, original dates and earned
  points: slot clashes, window compliance, blackout
  intrusions, featured readiness, displacement knock-on,
  evening floodlight audit and prime-slot balance.
- `season player-load`, `season player-congestion`,
  `season player-rest`, `team rotation-depth`,
  `season youth-load` and `season return-readiness` judge
  player welfare from locked sheets, division match lengths and
  substitution events: derived minutes over rolling windows,
  match-span congestion, rest compliance, rotation depth, youth
  caps and return blockers from suspensions and clearances.

## 0.6.0 — 2025-06-04

Emergency-loan, recall, archive and safeguarding boards wired as
verbs, with cup displacement rebooking, fixture congestion and
tariff-consistency boards, sponsor recognition, playoff integrity,
eligibility census and venue/official readiness, and a season
closeout composite (451 commands; 38 entities, 23 reports, 20
checks). Formatting artifacts cleaned and guarded; bundle import
recomputes derived totals instead of trusting exported values.

- `season tariff-consistency` and `season appeal-deviations`
  audit decided sanctions across divisions against the published
  tariff, with offence-by-division matrix and appeal deviation.
- `sponsor recognition`, `sponsor exceptions` and
  `fees ageing-by-type` reconcile invoiced, paid and recognised
  sponsor revenue and age arrears by fee type and billed party.
- `season weekly-load`, `season congestion-risk` and
  `season official-double-duty` judge fixture congestion across
  league, cup and playoff divisions: weekly load per club,
  postponement risk, and officials appointed across competitions.
- `team emergency-loan`, `season goalkeeper-cover`, `team loan-cover`
  and `team emergency-candidates` judge goalkeeper cover from
  approved registrations, suspensions and season windows;
  `transfer recall-check`, `season recall-queue` and
  `transfer recall-impact` judge recall clauses, queues and the
  borrowing squad after a recall.
- `season archive-audit`, `season archive-compare` and
  `season handover-readiness` judge archive completeness against
  the live season closure and compose rollover, archive and
  seeding legs into one handover verdict.
- `incident closure-check`, `incident referral-escalation`,
  `incident closure-queue` and `incident escalation-queue` judge
  closure checklists and referral-ladder escalation over stored
  incidents; `season cup-displacement` names league fixtures a
  cup tie displaces across divisions and proposes rebooking
  dates that reserve cascade slots.

## 0.5.0 — 2025-01-12

Multi-competition, youth pathway, transfer window, official grading,
venue certification, sponsorship, safeguarding and rollover depth
(413 commands; 38 entities, 23 reports, 20 checks).

- Cup alongside league: congestion across competitions, tier-gated
  cup entry, seeding pots, group draw and cup calendar; promotion,
  relegation, reprieve and next-season composition planning.
- Youth and reserve pathways: age-band progression at birthday
  cutoffs, dual registration, reserve call-up caps, homegrown credits
  and exam blackout windows.
- Transfer windows and loans: window calendar with deadline
  extension, free-agent exception, loan caps, emergency and recall
  rules, sell-on, buy-back and training compensation verbs.
- Official assessment and appointment gates, venue certification
  ladder with inspection scoring, and sponsorship packages with
  invoiced totals reconciled from linked invoices (migration 9).
- Safeguarding concern board with severity deadlines and repeat
  patterns; season rollover plan, all-time record book and
  next-season seeding from final tables.

## 0.4.0 — 2024-08-21

Playoff completion, fees closeout and computed reporting depth
(381 commands; 38 entities, 23 reports, 20 checks).

- Computed reporting boards at explicit as-of dates, derived from
  stored rows rather than catalogue entries: `season pace`,
  `division forecast`, `season milestones`, `matchday readiness`,
  `matchday scoring`, `matchday workload`, `season collection-curve`,
  `season payer-concentration`, `season due-horizon`,
  `season expiry-horizon` and `division age-census`, each judged by
  a pure assessor naming its blockers as stable codes.

- Honours ceremonies: `bracket honours` stores the podium on an
  `honours-ceremony` row and allocates trophy awards for champion,
  runner-up and third place, refusing with named blockers while the
  final or third-place slot is open, before the final, or outside
  the playoffs/awards/complete phases; `season honours-roll` reads
  every place, trophy and pending ceremony for a season at an
  explicit as-of date.
- Write-offs with approval: `invoice write-off-request` and
  `write-off decide` run a two-officer workflow with separation of
  duties, live-balance re-judgement at decision time, credit-note
  application on approval, and full write-offs marking the invoice
  `written-off` rather than `paid`.
- Arrears settlement plans: `fees settlement-plan` cuts a party's
  overdue balances into exact dated instalments and names the
  invoice components each instalment reaches, late fees before
  principal, oldest first.
- Refund waterfall completion: party refunds unwind unallocated
  money first, then allocations newest-first, atomically, with the
  cash leg recorded as a `refunded` payment row.
- Season-end reconciliation: `season fees` proves the billed, paid,
  credited and balance identity plus allocation and credit-note
  identities, and names pending write-offs and drift as blockers.
- Hardening: audit activity grouping resolves through a closed
  allowlist instead of caller-supplied SQL text, waitlist responses
  commit in one transaction, verdict dataclasses share one
  `blockers` field, and strict type checking is clean.

## 0.3.0 — 2024-02-23

Season lifecycle, fixture-generation and portability depth (327
commands; catalogue otherwise unchanged at 35 entities, 23 reports,
20 checks).

- Guarded season phases — setup, registration, fixtures, play,
  playoffs, awards, complete, archive — with `season phase`,
  `season advance`, `season archive` and `season timeline` verbs,
  blocker lists as stable `code:count` rows, audited moves, and
  phase-gated scheduling, bracket seeding and result recording.
- Mirrored round-robin second legs with venue swap and a
  `division calendar-plan` preview certifying pairings and home
  balance; venue blackouts and opening hours in fixture conflicts
  with a `venue availability` verb.
- Rest-hour and double-header rules, official grade floors per role
  and division tier with affiliation and daily-cap checks
  (`official eligibility`), and `fixture reschedule-plan` cascade
  previews whose checks the real reschedule enforces, including
  appointed officials.
- Bundle judgement without importing: `bundle validate`, `bundle
  plan`, `bundle manifest`, `bundle page`, `bundle dry-run` (real
  import rolled back) and `bundle compare`, with partial-import
  classification, retry sets and a retry-bundle extraction view;
  import readiness composes the legs into one verdict.
- Backup evidence: `backup-verify` judges a backup read-only by
  independent legs, `backup-restore-proof` shows restore gain/loss
  and audit ancestry, and library views compare backups and judge
  restore readiness with named blockers.
- Audit evidence: `audit trail` analytics, `audit segment` link
  verification, `audit entity` status-continuity history, plus
  actor-activity and chain-head library views over the one digest
  recipe shared by writing and verifying.
- Integrity proofs: `integrity proof` fingerprints each check query
  and groups verdicts by table; `integrity repair-proof` previews
  grouped derived-total repair writes, optionally per entity.
- Season archives: `season export` writes one season's subtree as an
  import-compatible bundle scoped by closure over the declared
  reference graph, and `season verify-bundle` proves completeness
  against the live season; archive summary/readiness views judge
  the scope claim and compose the handover verdict.

## 0.2.0 — 2023-08-28

Depth over the foundation catalogue (35 entities, 23 reports, 20 checks,
273 commands; ten planning/analytics verbs added, catalogue otherwise
frozen).

- Declarative CLI handler binding derived from the verb registry, and
  `@atomic` transaction boundaries with reason/as-of entry guards.
- Pure planning engines: scheduling and postponement cascades, standings
  projection/outlook, eligibility, discipline tariff and appeals,
  officials planning and fairness, matchday readiness, playoff
  aggregate/paths, fees planning/allocation, operations, transfers,
  venue, compliance, import validation and audit analytics.
- Live adapters: division projection, case tariff, bracket aggregate and
  invoice instalment-plan verbs; library reports for official
  recommendations, arrears ageing, expiry forecasts, roster/calendar
  audits, audit trail, pitch rotation, booking quotes, capacity
  segregation and division form.
- Season analytics and league health; derived-total reconciliation with
  audited repair; readiness checklist score beside the hard gate.
- Disputed results count in standings until voided (documented
  behaviour, regression-tested); reference checks batched into one
  query; id lists bound through one `json_ids` home.
- Property tests over money, standings, round-robin and seeding;
  exact-code refusal assertions throughout the suite.

## 0.1.0 — 2023-03-02

First foundation release.

- Spec-driven entities (35) deriving DDL, validation, generic CLI verbs and
  the generated command index (263 commands).
- Eligibility rules: registration windows, age bands, roster limits,
  double registration, suspension blocks, youth consent.
- Fixture scheduling with venue/team/rest-day conflicts, round-robin
  generation, postponement/rescheduling, venue pitch bookings, matchday
  readiness gate.
- Results, match events, forfeits, and standings with the full tiebreak
  chain (points, head-to-head, difference, disciplinary).
- Discipline cases, suspensions, fines, points deductions and appeals.
- Playoff brackets seeded from live standings with winner advancement.
- Fees and payments: instalment generation for teams and players, FIFO
  allocation, reversals, credit notes, monthly late fees, arrears.
- Officials with qualification/affiliation/double-booking conflicts and
  fee-plus-travel completion.
- Communications, transfers, waitlist offers, document expiry sweep,
  medical clearances, awards, kit stock, incidents and tasks.
- Declared report catalogue (23), integrity checks (20), JSON
  export/import with per-row savepoints, verified backup/restore,
  hash-chained audit log.
- structlog/Sentry/Prometheus observability with localhost health and
  metrics endpoints.
