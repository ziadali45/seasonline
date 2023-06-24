"""Report engine: definitions are data rows, execution is one path.

Every report declares its parameters explicitly (``as_of`` wherever time
matters -- no wall clock in SQL) and one set-based query.  Adding a report
is adding a row here, not a new function, registrar and test shape; that
discipline is what keeps duplication flat as the catalogue grows.
"""

from __future__ import annotations

from dataclasses import dataclass

from seasonline.errors import InputError
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date


@dataclass(frozen=True)
class Report:
    name: str
    description: str
    params: tuple[str, ...]  # subset of as_of, division_id, season_id, team_id
    sql: str
    # One entry per SQL placeholder, in order.  A parameter reused in the
    # SQL is named again here explicitly -- placeholders are never filled
    # by guessing which parameter repeats.
    bind: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        bind = self.bind or self.params
        object.__setattr__(self, "bind", bind)
        if len(bind) != self.sql.count("?"):
            raise ValueError(
                f"report {self.name}: {len(bind)} binds for "
                f"{self.sql.count('?')} placeholders"
            )
        if not set(bind) <= set(self.params):
            raise ValueError(f"report {self.name}: bind names undeclared param")


def _r(name: str, description: str, params: tuple[str, ...], sql: str,
       bind: tuple[str, ...] = ()) -> Report:
    return Report(name=name, description=description, params=params,
                  sql=sql, bind=bind)


REPORTS: tuple[Report, ...] = (
    _r("fixtures-by-round", "Fixtures in a division by round and date",
       ("division_id",),
       "SELECT f.round_number, f.scheduled_on, f.kickoff_at, f.status,"
       " h.name AS home_team, a.name AS away_team, f.home_score, f.away_score"
       " FROM fixtures f JOIN teams h ON h.id = f.home_team_id"
       " JOIN teams a ON a.id = f.away_team_id WHERE f.division_id = ?"
       " ORDER BY f.round_number, f.scheduled_on, f.kickoff_at"),
    _r("upcoming-fixtures", "Scheduled fixtures from a date in a division",
       ("division_id", "as_of"),
       "SELECT f.id AS fixture_id, f.scheduled_on, f.kickoff_at,"
       " h.name AS home_team, a.name AS away_team, v.name AS venue"
       " FROM fixtures f JOIN teams h ON h.id = f.home_team_id"
       " JOIN teams a ON a.id = f.away_team_id"
       " LEFT JOIN venues v ON v.id = f.venue_id"
       " WHERE f.division_id = ? AND f.scheduled_on >= ?"
       " AND f.status IN ('scheduled','confirmed')"
       " ORDER BY f.scheduled_on, f.kickoff_at"),
    _r("results-recent", "Latest results in a division up to a date",
       ("division_id", "as_of"),
       "SELECT f.scheduled_on, h.name AS home_team, a.name AS away_team,"
       " r.home_score, r.away_score, r.attendance, r.status AS result_status"
       " FROM results r JOIN fixtures f ON f.id = r.fixture_id"
       " JOIN teams h ON h.id = f.home_team_id JOIN teams a ON a.id = f.away_team_id"
       " WHERE f.division_id = ? AND f.scheduled_on <= ? AND r.status != 'void'"
       " ORDER BY f.scheduled_on DESC, f.id DESC"),
    _r("top-scorers", "Goals by player in a season",
       ("season_id",),
       "SELECT p.full_name, t.name AS team, COUNT(*) AS goals FROM match_events e"
       " JOIN players p ON p.id = e.player_id JOIN teams t ON t.id = e.team_id"
       " JOIN fixtures f ON f.id = e.fixture_id"
       " JOIN divisions d ON d.id = f.division_id"
       " WHERE d.season_id = ? AND e.event_type IN ('goal','penalty')"
       " AND e.status != 'void' GROUP BY p.id ORDER BY goals DESC, p.full_name"),
    _r("discipline-table", "Card points by player in a season",
       ("season_id",),
       "SELECT p.full_name, t.name AS team,"
       " SUM(e.event_type = 'yellow-card') AS yellows,"
       " SUM(e.event_type = 'red-card') AS reds,"
       " SUM(CASE e.event_type WHEN 'yellow-card' THEN 1 WHEN 'red-card' THEN 3"
       " ELSE 0 END) AS points FROM match_events e"
       " JOIN players p ON p.id = e.player_id JOIN teams t ON t.id = e.team_id"
       " JOIN fixtures f ON f.id = e.fixture_id"
       " JOIN divisions d ON d.id = f.division_id"
       " WHERE d.season_id = ? AND e.status != 'void'"
       " AND e.event_type IN ('yellow-card','red-card')"
       " GROUP BY p.id ORDER BY points DESC, p.full_name"),
    _r("active-suspensions", "Suspensions active on a date",
       ("as_of",),
       "SELECT p.full_name, s.starts_on, s.ends_on, s.matches_banned,"
       " s.matches_served, s.reason FROM suspensions s"
       " JOIN players p ON p.id = s.player_id"
       " WHERE s.status = 'active' AND s.starts_on <= ?"
       " ORDER BY s.starts_on, p.full_name"),
    _r("squad-list", "Approved squad for a team in a season",
       ("team_id", "season_id"),
       "SELECT r.shirt_number, p.full_name, p.position, p.date_of_birth,"
       " r.registered_on FROM registrations r JOIN players p ON p.id = r.player_id"
       " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'"
       " ORDER BY r.shirt_number IS NULL, r.shirt_number, p.full_name"),
    _r("registration-pipeline", "Registrations by status in a season",
       ("season_id",),
       "SELECT status, COUNT(*) AS registrations FROM registrations"
       " WHERE season_id = ? GROUP BY status ORDER BY status"),
    _r("roster-gaps", "Teams below roster minimum in a division",
       ("season_id", "division_id"),
       "SELECT t.name AS team, d.roster_min,"
       " SUM(r.status = 'approved') AS approved FROM teams t"
       " JOIN divisions d ON d.id = t.division_id"
       " LEFT JOIN registrations r ON r.team_id = t.id AND r.season_id = ?"
       " WHERE t.division_id = ? AND t.status = 'active'"
       " GROUP BY t.id HAVING approved < d.roster_min ORDER BY t.name"),
    _r("venue-utilisation", "Fixtures hosted per venue in a season",
       ("season_id",),
       "SELECT v.name AS venue, v.city, COUNT(f.id) AS fixtures,"
       " SUM(f.status = 'played') AS played FROM venues v"
       " LEFT JOIN fixtures f ON f.venue_id = v.id"
       " LEFT JOIN divisions d ON d.id = f.division_id AND d.season_id = ?"
       " GROUP BY v.id ORDER BY fixtures DESC, v.name"),
    _r("official-workload", "Assignments and fees per official",
       ("as_of",),
       "SELECT o.full_name, o.role,"
       " SUM(a.status = 'completed') AS completed,"
       " SUM(a.status IN ('offered','confirmed')) AS upcoming,"
       " SUM(CASE WHEN a.status = 'completed' THEN a.fee_cents ELSE 0 END) AS fees_cents"
       " FROM officials o LEFT JOIN official_assignments a ON a.official_id = o.id"
       " LEFT JOIN fixtures f ON f.id = a.fixture_id AND f.scheduled_on <= ?"
       " GROUP BY o.id ORDER BY completed DESC, o.full_name"),
    _r("unassigned-referees", "Fixtures from a date with no referee assigned",
       ("division_id", "as_of"),
       "SELECT f.id AS fixture_id, f.scheduled_on, f.kickoff_at,"
       " h.name AS home_team, a.name AS away_team FROM fixtures f"
       " JOIN teams h ON h.id = f.home_team_id JOIN teams a ON a.id = f.away_team_id"
       " WHERE f.division_id = ? AND f.scheduled_on >= ?"
       " AND f.status IN ('scheduled','confirmed') AND NOT EXISTS ("
       " SELECT 1 FROM official_assignments oa WHERE oa.fixture_id = f.id"
       " AND oa.assignment_role = 'referee'"
       " AND oa.status IN ('offered','confirmed'))"
       " ORDER BY f.scheduled_on, f.kickoff_at"),
    _r("arrears-by-team", "Open overdue balances grouped by team",
       ("as_of",),
       "SELECT t.name AS team, COUNT(i.id) AS invoices,"
       " SUM(i.balance_cents) AS balance_cents, MIN(i.due_on) AS oldest_due"
       " FROM invoices i JOIN teams t ON t.id = i.team_id"
       " WHERE i.status IN ('issued','part-paid','overdue')"
       " AND i.balance_cents > 0 AND i.due_on < ?"
       " GROUP BY t.id ORDER BY balance_cents DESC"),
    _r("invoice-aging", "Open balances by age band on a date",
       ("as_of",),
       "SELECT CASE WHEN julianday(?) - julianday(due_on) <= 0 THEN 'current'"
       " WHEN julianday(?) - julianday(due_on) <= 30 THEN '1-30'"
       " WHEN julianday(?) - julianday(due_on) <= 60 THEN '31-60'"
       " WHEN julianday(?) - julianday(due_on) <= 90 THEN '61-90'"
       " ELSE '90+' END AS band, COUNT(*) AS invoices,"
       " SUM(balance_cents) AS balance_cents FROM invoices"
       " WHERE status IN ('issued','part-paid','overdue') AND balance_cents > 0"
       " GROUP BY band ORDER BY MIN(due_on)",
       bind=("as_of", "as_of", "as_of", "as_of")),
    _r("payments-by-method", "Payments received by method in a season",
       ("season_id",),
       "SELECT p.method, COUNT(*) AS payments, SUM(p.amount_cents) AS amount_cents,"
       " SUM(p.unallocated_cents) AS unallocated_cents FROM payments p"
       " JOIN invoices i ON i.id = p.invoice_id"
       " WHERE i.season_id = ? AND p.status != 'reversed'"
       " GROUP BY p.method ORDER BY amount_cents DESC"),
    _r("fee-collection", "Fee schedule collection progress",
       ("season_id",),
       "SELECT s.name AS schedule, COUNT(i.id) AS invoices,"
       " SUM(i.total_cents) AS billed_cents, SUM(i.paid_cents) AS paid_cents,"
       " SUM(i.balance_cents) AS balance_cents FROM fee_schedules s"
       " LEFT JOIN invoices i ON i.fee_schedule_id = s.id AND i.status != 'void'"
       " WHERE s.season_id = ? GROUP BY s.id ORDER BY s.name"),
    _r("postponements", "Postponed and abandoned fixtures in a division",
       ("division_id",),
       "SELECT f.id AS fixture_id, f.scheduled_on, f.originally_on, f.status,"
       " f.postponed_reason, h.name AS home_team, a.name AS away_team"
       " FROM fixtures f JOIN teams h ON h.id = f.home_team_id"
       " JOIN teams a ON a.id = f.away_team_id"
       " WHERE f.division_id = ? AND f.status IN ('postponed','abandoned')"
       " ORDER BY f.scheduled_on"),
    _r("attendance", "Attendance by team at home fixtures in a season",
       ("season_id",),
       "SELECT t.name AS team, COUNT(r.id) AS home_fixtures,"
       " SUM(r.attendance) AS total_attendance,"
       " CAST(AVG(r.attendance) AS INTEGER) AS average_attendance"
       " FROM teams t JOIN fixtures f ON f.home_team_id = t.id"
       " JOIN divisions d ON d.id = f.division_id AND d.season_id = ?"
       " JOIN results r ON r.fixture_id = f.id AND r.status != 'void'"
       " GROUP BY t.id ORDER BY total_attendance DESC"),
    _r("clean-sheets", "Clean sheets by team in a division",
       ("division_id",),
       "SELECT t.name AS team,"
       " SUM(CASE WHEN f.home_team_id = t.id THEN r.away_score = 0"
       "          ELSE r.home_score = 0 END) AS clean_sheets,"
       " COUNT(r.id) AS played FROM teams t"
       " JOIN fixtures f ON t.id IN (f.home_team_id, f.away_team_id)"
       " JOIN results r ON r.fixture_id = f.id AND r.status != 'void'"
       " WHERE t.division_id = ? GROUP BY t.id"
       " ORDER BY clean_sheets DESC, t.name"),
    _r("expiring-documents", "Documents expiring on or before a date",
       ("as_of",),
       "SELECT owner_type, owner_id, title, document_type, expires_on, status"
       " FROM documents WHERE expires_on IS NOT NULL AND expires_on <= ?"
       " AND status IN ('valid','expiring') ORDER BY expires_on, title"),
    _r("waitlist", "Waitlist order for a division",
       ("division_id",),
       "SELECT team_name, contact_name, joined_on, status, offer_expires_on"
       " FROM waitlist_entries WHERE division_id = ?"
       " AND status IN ('waiting','offered') ORDER BY joined_on, id"),
    _r("open-tasks", "Open tasks due on or before a date",
       ("as_of",),
       "SELECT title, due_on, assignee, priority FROM tasks"
       " WHERE status IN ('open','in-progress') AND due_on IS NOT NULL AND due_on <= ?"
       " ORDER BY due_on, priority"),
    _r("season-summary", "Season headline counts",
       ("season_id",),
       "SELECT"
       " (SELECT COUNT(*) FROM divisions WHERE season_id = ?) AS divisions,"
       " (SELECT COUNT(*) FROM teams t JOIN divisions d ON d.id = t.division_id"
       "   WHERE d.season_id = ?) AS teams,"
       " (SELECT COUNT(*) FROM registrations WHERE season_id = ?"
       "   AND status = 'approved') AS approved_registrations,"
       " (SELECT COUNT(*) FROM fixtures f JOIN divisions d ON d.id = f.division_id"
       "   WHERE d.season_id = ? AND f.status = 'played') AS fixtures_played,"
       " (SELECT COALESCE(SUM(balance_cents),0) FROM invoices"
       "   WHERE season_id = ? AND status IN ('issued','part-paid','overdue'))"
       "   AS open_balance_cents",
       bind=("season_id",) * 5),
)

_BY_NAME = {report.name: report for report in REPORTS}
_PARAM_NAMES = ("as_of", "division_id", "season_id", "team_id")


def report_names() -> tuple[str, ...]:
    return tuple(report.name for report in REPORTS)


def get_report(name: str) -> Report:
    try:
        return _BY_NAME[name]
    except KeyError:
        raise InputError("report_unknown", f"unknown report {name!r}") from None


def run_report(repo: Repository, name: str, params: dict[str, object]) -> list[Row]:
    """Run one report; params must match the declaration exactly.

    Placeholder values come from the definition's explicit ``bind`` tuple,
    validated against the SQL at declaration time.
    """
    report = get_report(name)
    unknown = sorted(set(params) - set(_PARAM_NAMES))
    if unknown:
        raise InputError("report_param_unknown", f"unknown report parameter(s): {unknown}")
    missing = [param for param in report.params if params.get(param) is None]
    if missing:
        raise InputError("report_param_missing",
                         f"report {name} needs: {', '.join(missing)}")
    if "as_of" in report.params:
        parse_date(str(params["as_of"]), field="as_of")
    return repo.store.query(report.sql, [params[param] for param in report.bind])
