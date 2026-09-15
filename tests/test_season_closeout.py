"""Season closeout composite: score never hides a blocker."""

from seasonline.errors import InputError
from seasonline.repository import Repository
from seasonline.season_closeout import SectionFact, closeout_composite
from tests.factories import assert_refusals, refusal_batch


def _sections(fees_blockers: tuple[str, ...] = (),
              discipline_open: int = 0) -> tuple[SectionFact, ...]:
    return (
        SectionFact("fees", fees_blockers, 1 if fees_blockers else 0, 100),
        SectionFact("discipline", (), discipline_open, 10),
        SectionFact("archive", (), 0, 20),
        SectionFact("honours", (), 0, 4),
    )


def test_closeout_ready_when_every_section_clear() -> None:
    closeout_verdict = closeout_composite(_sections())
    assert closeout_verdict.closeout_ready is True
    assert closeout_verdict.closeout_score_bp == 10000
    assert closeout_verdict.closeout_blockers == ()
    assert closeout_verdict.closeout_next_section is None
    assert [closeout_row[0] for closeout_row in closeout_verdict.closeout_sections] == [
        "fees", "discipline", "archive", "honours"]


def test_closeout_score_shows_progress_but_blocker_decides() -> None:
    closeout_verdict = closeout_composite(
        _sections(fees_blockers=("unsettled_fees_cents:500",),
                  discipline_open=2))
    assert closeout_verdict.closeout_ready is False
    assert closeout_verdict.closeout_score_bp == 9776
    assert closeout_verdict.closeout_blockers == (
        "fees:unsettled_fees_cents:500", "discipline:open_items:2")
    assert closeout_verdict.closeout_next_section == "fees"


def test_closeout_refusals() -> None:
    assert_refusals((("closeout_sections", lambda: closeout_composite(
            (SectionFact("fees"), SectionFact("archive"),
             SectionFact("honours")))),
        ("closeout_items", lambda: closeout_composite((
            SectionFact("fees", (), 5, 4), SectionFact("discipline"),
            SectionFact("archive"), SectionFact("honours")))),), InputError)


def test_discipline_closeout_blocks_open_work() -> None:
    from seasonline.closeout_sections import DisciplineFact, discipline_closeout

    discipline_cases = (
        DisciplineFact("reported", "2026-09-01"),
        DisciplineFact("appealed", "2026-08-15"),
        DisciplineFact("decided", "2026-08-01", 2500),
        DisciplineFact("dismissed", "2026-08-02"),
    )
    discipline_verdict = discipline_closeout(
        discipline_cases, active_suspensions=1, pending_appeals=1,
        as_of="2026-10-01")
    assert discipline_verdict.discipline_open_cases == 2
    assert discipline_verdict.discipline_appealed_cases == 1
    assert discipline_verdict.discipline_oldest_open_days == 47
    assert discipline_verdict.discipline_unpaid_fines_cents == 2500
    assert discipline_verdict.discipline_fact.section_blockers == (
        "open_discipline_cases:2", "active_suspensions:1",
        "pending_appeals:1", "unpaid_fines_cents:2500")
    assert discipline_verdict.discipline_fact.section_open_items == 4
    assert discipline_verdict.discipline_fact.section_total_items == 6
    discipline_clean = discipline_closeout(
        (DisciplineFact("decided", "2026-08-01"),),
        active_suspensions=0, pending_appeals=0, as_of="2026-10-01")
    assert discipline_clean.discipline_fact.section_blockers == ()


def test_honours_closeout_blocks_unheld_ceremonies() -> None:
    from seasonline.closeout_sections import honours_closeout

    honours_verdict = honours_closeout(
        brackets_total=2, brackets_complete=2, ceremonies_held=1,
        awards_open=3, awards_total=5)
    assert honours_verdict.honours_fact.section_blockers == (
        "ceremonies_not_held:1", "awards_open:3")
    assert honours_verdict.honours_fact.section_open_items == 4
    honours_clean = honours_closeout(
        brackets_total=1, brackets_complete=1, ceremonies_held=1,
        awards_open=0, awards_total=2)
    assert honours_clean.honours_fact.section_blockers == ()
    assert honours_closeout(brackets_total=0, brackets_complete=0,
                            ceremonies_held=0, awards_open=0,
                            awards_total=0).honours_fact.section_open_items == 0
    with refusal_batch("honours_closeout_blocks_unheld_ceremonies") as case:
        case('honours_counts_order',
             lambda: honours_closeout(brackets_total=1, brackets_complete=2, ceremonies_held=0,
             awards_open=0, awards_total=0))


def test_archive_closeout_blocks_live_state() -> None:
    from seasonline.closeout_sections import archive_closeout

    archive_verdict = archive_closeout(
        fixtures_total=20, fixtures_unsettled=2, results_unverified=1,
        registrations_pending=3)
    assert archive_verdict.archive_fact.section_blockers == (
        "fixtures_unsettled:2", "results_unverified:1",
        "registrations_pending:3")
    assert archive_verdict.archive_fact.section_open_items == 6
    assert archive_closeout(fixtures_total=20, fixtures_unsettled=0,
                            results_unverified=0, registrations_pending=0
                            ).archive_fact.section_blockers == ()


def test_season_closeout_readiness_board(repo: Repository) -> None:
    from seasonline.season_closeout import season_closeout_readiness
    from tests.factories import league_setup

    closeout_setup = league_setup(repo)
    closeout_board = season_closeout_readiness(
        repo, season_id=int(closeout_setup["season"]["id"]), as_of="2026-09-01")
    assert closeout_board["season"] == closeout_setup["season"]["name"]
    assert [season_row["section"] for season_row in closeout_board["sections"]] == [
        "fees", "discipline", "archive", "honours"]
    assert closeout_board["discipline"]["open_cases"] == 0
    assert closeout_board["honours"]["brackets"] == 0


def test_closeout_trend_directions() -> None:
    from seasonline.season_closeout import closeout_trend

    trend_before = closeout_composite(_sections(
        fees_blockers=("unsettled_fees_cents:500",), discipline_open=2))
    trend_after = closeout_composite(_sections(discipline_open=2))
    trend_verdict = closeout_trend(trend_before, trend_after)
    assert trend_verdict.trend_direction == "improving"
    assert trend_verdict.trend_blockers_cleared == (
        "fees:unsettled_fees_cents:500",)
    assert trend_verdict.trend_sections_cleared == ("fees",)
    assert trend_verdict.trend_score_delta_bp > 0
    trend_ready = closeout_trend(trend_after, closeout_composite(_sections()))
    assert trend_ready.trend_direction == "ready"
    trend_stalled = closeout_trend(trend_after, trend_after)
    assert trend_stalled.trend_direction == "stalled"


def test_fees_closeout_section_exact_cents() -> None:
    from seasonline.season_closeout import fees_closeout_section

    fees_verdict = fees_closeout_section(
        open_balance_cents=12500, overdue_cents=5000, draft_invoices=2,
        open_invoices=3, total_invoices=20)
    assert fees_verdict.fees_fact.section_blockers == (
        "unsettled_fees_cents:12500", "overdue_fees_cents:5000",
        "draft_invoices:2")
    assert fees_verdict.fees_fact.section_open_items == 5
    assert fees_closeout_section(
        open_balance_cents=0, overdue_cents=0, draft_invoices=0,
        open_invoices=0, total_invoices=20).fees_fact.section_blockers == ()


def test_closeout_trend_summary_row() -> None:
    from seasonline.season_closeout import closeout_trend_summary

    trend_before = closeout_composite(_sections(fees_blockers=("a:1", "b:2")))
    trend_after = closeout_composite(_sections())
    trend_row = closeout_trend_summary(trend_before, trend_after)
    assert trend_row["direction"] == "ready"
    assert trend_row["blockers_before"] == 2
    assert trend_row["blockers_after"] == 0
    assert trend_row["ready"] is True


def test_closeout_section_summary_row() -> None:
    from seasonline.season_closeout import closeout_section_summary

    section_row = closeout_section_summary(
        SectionFact("fees", ("unsettled:500",), 1, 4))
    assert section_row["clear"] is False
    assert section_row["clear_basis_points"] == 7500
    assert section_row["blockers"] == ["unsettled:500"]


def test_closeout_composite_summary_row() -> None:
    from seasonline.season_closeout import closeout_composite_summary

    composite_row = closeout_composite_summary(
        _sections(fees_blockers=("unsettled_fees_cents:500",)))
    assert composite_row["ready"] is False
    assert composite_row["next_section"] == "fees"
    assert composite_row["sections"][0] == {
        "section": "fees", "clear": False, "open_items": 1}


def test_closeout_section_summaries() -> None:
    from seasonline.closeout_summaries import (
        archive_summary,
        discipline_summary,
        fees_summary,
        honours_summary,
    )
    from seasonline.season_closeout import DisciplineFact

    fees_row = fees_summary(open_balance_cents=1500, overdue_cents=500,
                            draft_invoices=1, open_invoices=2,
                            total_invoices=10)
    assert fees_row["open_balance_cents"] == 1500
    assert "overdue_fees_cents:500" in fees_row["blockers"]
    discipline_row = discipline_summary(
        (DisciplineFact("reported", "2026-08-20", 0),
         DisciplineFact("decided", "2026-08-01", 2500)),
        active_suspensions=1, pending_appeals=0, as_of="2026-09-01")
    assert discipline_row["open_cases"] == 1
    assert discipline_row["unpaid_fines_cents"] == 2500
    honours_row = honours_summary(brackets_total=2, brackets_complete=2,
                                  ceremonies_held=1, awards_open=0,
                                  awards_total=3)
    assert honours_row["blockers"] == ["ceremonies_not_held:1"]
    archive_row = archive_summary(fixtures_total=20, fixtures_unsettled=0,
                                  results_unverified=2,
                                  registrations_pending=1)
    assert archive_row["blockers"] == [
        "results_unverified:2", "registrations_pending:1"]


def test_season_closeout_summary_row(repo: Repository) -> None:
    from seasonline.closeout_summaries import season_closeout_summary
    from tests.factories import league_setup

    closeout_setup = league_setup(repo)
    closeout_row = season_closeout_summary(
        repo, season_id=int(closeout_setup["season"]["id"]), as_of="2026-09-01")
    assert closeout_row["season"] == closeout_setup["season"]["name"]
    assert isinstance(closeout_row["ready"], bool)
    assert len(closeout_row["sections"]) == 4


def test_closeout_blocker_and_score_summaries(repo: Repository) -> None:
    from seasonline.closeout_summaries import (
        closeout_blocker_summary,
        closeout_score_summary,
    )
    from tests.factories import league_setup

    summary_setup = league_setup(repo)
    summary_season = int(summary_setup["season"]["id"])
    blocker_row = closeout_blocker_summary(
        repo, season_id=summary_season, as_of="2026-09-01")
    assert set(blocker_row["open_by_section"]) == {
        "fees", "discipline", "archive", "honours"}
    score_row = closeout_score_summary(
        repo, season_id=summary_season, as_of="2026-09-01")
    assert score_row["blocker_count"] == len(blocker_row["blockers"])
    assert isinstance(score_row["score_basis_points"], int)


def test_closeout_ready_summary_row(repo: Repository) -> None:
    from seasonline.closeout_summaries import closeout_ready_summary
    from tests.factories import league_setup

    ready_setup = league_setup(repo)
    ready_row = closeout_ready_summary(
        repo, season_id=int(ready_setup["season"]["id"]), as_of="2026-09-01")
    assert isinstance(ready_row["ready"], bool)
    assert ready_row["season_id"] == int(ready_setup["season"]["id"])
