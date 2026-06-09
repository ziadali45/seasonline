"""Dismissed cases must not be resurrected through appeal close."""

from tests.factories import ACTOR, AT, refused
from tests.test_discipline_followthrough import _appealed_case


def test_dismiss_refused_while_appeal_open(repo, setup) -> None:
    from seasonline.domain_discipline import dismiss_case

    case, _appeal = _appealed_case(repo, setup)
    assert repo.get("discipline-case", int(case["id"]))["status"] == "appealed"
    with refused("case_appeal_open"):
        dismiss_case(repo, int(case["id"]), actor=ACTOR, at=AT, reason="panel")
    assert repo.get("discipline-case", int(case["id"]))["status"] == "appealed"


def test_decide_appeal_requires_appealed_case(repo, setup) -> None:
    from seasonline.discipline_case_appeals import decide_appeal

    case, appeal = _appealed_case(repo, setup)
    # Simulate an out-of-band status change: closing the appeal must
    # refuse rather than resurrect the case to ``decided``.
    repo.store.execute(
        "UPDATE discipline_cases SET status = 'dismissed' WHERE id = ?",
        (int(case["id"]),))
    with refused("case_not_appealed"):
        decide_appeal(repo, int(appeal["id"]), uphold=False, actor=ACTOR, at=AT)
    assert repo.get("discipline-case", int(case["id"]))["status"] == "dismissed"
    assert repo.get("appeal", int(appeal["id"]))["status"] == "lodged"


def test_withdraw_appeal_requires_appealed_case(repo, setup) -> None:
    from seasonline.appeal_followthrough import withdraw_appeal

    case, appeal = _appealed_case(repo, setup)
    repo.store.execute(
        "UPDATE discipline_cases SET status = 'dismissed' WHERE id = ?",
        (int(case["id"]),))
    with refused("case_not_appealed"):
        withdraw_appeal(repo, int(appeal["id"]), withdrawn_on="2026-09-14",
                        reason="changed mind", actor=ACTOR, at=AT)
    assert repo.get("discipline-case", int(case["id"]))["status"] == "dismissed"


def test_withdrawn_appeal_cannot_be_relodged(repo, setup) -> None:
    from seasonline.appeal_followthrough import withdraw_appeal
    from seasonline.discipline_case_appeals import lodge_appeal

    case, appeal = _appealed_case(repo, setup)
    withdraw_appeal(repo, int(appeal["id"]), withdrawn_on="2026-09-14",
                    reason="changed mind", actor=ACTOR, at=AT)
    assert repo.get("discipline-case", int(case["id"]))["status"] == "decided"
    with refused("appeal_repeat"):
        lodge_appeal(repo, int(case["id"]), lodged_on="2026-09-15",
                     grounds="second thoughts", actor=ACTOR, at=AT)
