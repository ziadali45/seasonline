"""Season closeout composite: score never hides a blocker."""

from seasonline.errors import InputError
from seasonline.season_closeout import SectionFact, closeout_composite
from tests.factories import assert_refusals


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
    assert [row[0] for row in closeout_verdict.closeout_sections] == [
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
    assert_refusals((
        ("closeout_sections", lambda: closeout_composite(
            (SectionFact("fees"), SectionFact("archive"),
             SectionFact("honours")))),
        ("closeout_items", lambda: closeout_composite((
            SectionFact("fees", (), 5, 4), SectionFact("discipline"),
            SectionFact("archive"), SectionFact("honours")))),
    ), InputError)
