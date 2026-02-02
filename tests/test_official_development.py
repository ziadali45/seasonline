"""Official development engines: pathway evidence judged exactly."""

from datetime import date, timedelta

from seasonline.official_development import DevAssignment, DevOfficialFact, checked_officials
from tests.factories import refusal_batch

DEV_SEP5 = date(2026, 9, 5)


def dev_assignment(fid: int, *, days: int = 0, tier: int = 2, role: str = "referee",
                   status: str = "completed", observed: bool = False,
                   division: str = "Premier", travel_km: int = 0,
                   confirmed_days_before: int | None = None) -> DevAssignment:
    dev_on = DEV_SEP5 + timedelta(days=days)
    return DevAssignment(dev_fixture_id=fid, dev_on=dev_on, dev_division=division,
        dev_tier=tier, dev_assignment_role=role, dev_assignment_status=status,
        dev_travel_km=travel_km, dev_observed=observed,
        dev_confirmed_on=(dev_on - timedelta(days=confirmed_days_before)
                          if confirmed_days_before is not None else None))


def dev_official(oid: int, name: str, *, grade: int = 4, role: str = "referee",
                 status: str = "active", city: str | None = None,
                 club: str | None = None,
                 assignments: tuple[DevAssignment, ...] = ()) -> DevOfficialFact:
    return DevOfficialFact(dev_official_id=oid, dev_name=name, dev_role=role,
        dev_grade=grade, dev_status=status, dev_home_city=city,
        dev_affiliated_club=club, dev_assignments=assignments)


def test_checked_officials_sort_by_name_and_refuse_malformed_facts() -> None:
    dev_panel = (dev_official(2, "Zoe Ref"), dev_official(1, "Amy Ref"))
    assert [fact.dev_name for fact in checked_officials(dev_panel)] == ["Amy Ref", "Zoe Ref"]
    with refusal_batch("checked_officials_sort_by_name_and_refuse_malformed_facts") as case:
        case('dev_officials_empty', lambda: checked_officials(()))
        case("dev_official_duplicate", lambda: checked_officials(
            (dev_official(3, "A Ref"), dev_official(3, "B Ref"))))
        case("dev_official_grade", lambda: checked_officials((dev_official(4, "C Ref", grade=11),)))
        case("dev_assignment_duplicate", lambda: checked_officials((dev_official(5, "D Ref",
            assignments=(dev_assignment(1), dev_assignment(1, days=7))),)))
        case("dev_confirmed_after_fixture", lambda: checked_officials((dev_official(6, "E Ref",
            assignments=(dev_assignment(2, confirmed_days_before=-1),)),)))


def test_progression_ready_developing_blocked_and_top_grade() -> None:
    from seasonline.official_development import progression_lines

    prog_ready_rows = tuple(dev_assignment(100 + index, days=7 * index, tier=1,
                                           observed=index < 3) for index in range(14))
    prog_panel = (dev_official(11, "Ready Ref", grade=4, assignments=prog_ready_rows),
        dev_official(12, "Young Ref", grade=2,
                     assignments=(dev_assignment(201), dev_assignment(202, days=7))),
        dev_official(13, "Absent Ref", grade=5,
                     assignments=(dev_assignment(203, status="no-show"),)),
        dev_official(14, "Senior Ref", grade=10, assignments=prog_ready_rows))
    prog_board = progression_lines(prog_panel)
    assert [row.prog_official for row in prog_board] == [
        "Ready Ref", "Young Ref", "Absent Ref", "Senior Ref"]
    prog_ready = prog_board[0]
    assert prog_ready.prog_verdict == "ready_for_review" and prog_ready.prog_blockers == ()
    assert prog_ready.prog_required_completed == 14 and prog_ready.prog_observed == 3
    assert prog_ready.prog_observed_share_bp == 2142 and prog_ready.prog_highest_tier == 1
    assert prog_ready.prog_stretch_matches == 14 and prog_ready.prog_next_grade == 5
    assert prog_ready.prog_average_mark_milli is None
    assert prog_board[1].prog_blockers == ("completed:2/12", "observed:0/3")
    assert prog_board[2].prog_verdict == "blocked"
    assert "no_shows:1" in prog_board[2].prog_blockers
    assert prog_board[3].prog_verdict == "top_grade" and prog_board[3].prog_next_grade is None
    with refusal_batch("progression_ready_developing_blocked_and_top_grade") as case:
        case('dev_min_completed', lambda: progression_lines(prog_panel, min_completed=0))
        case('dev_min_observed', lambda: progression_lines(prog_panel, min_observed=101))


def test_fatigue_board_counts_duties_rest_and_travel_exactly() -> None:
    from seasonline.official_development import fatigue_lines

    fat_busy_rows = tuple(dev_assignment(300 + index, days=index, travel_km=10)
                          for index in range(7))
    fat_panel = (dev_official(21, "Busy Ref", assignments=fat_busy_rows),
        dev_official(22, "Calm Ref", assignments=(
            dev_assignment(310, days=0), dev_assignment(311, days=7, status="declined"),
            dev_assignment(312, days=14, status="confirmed"))),
        dev_official(23, "Idle Ref"))
    fat_board = fatigue_lines(fat_panel, as_of=date(2026, 10, 3), window_days=28,
                              max_in_window=6, min_rest_days=1)
    fat_busy = fat_board[0]
    assert fat_busy.fat_official == "Busy Ref" and fat_busy.fat_verdict == "fatigued"
    assert fat_busy.fat_duties == 7 and fat_busy.fat_busiest_window == 7
    assert fat_busy.fat_busiest_starts_on == DEV_SEP5 and fat_busy.fat_travel_km == 70
    assert fat_busy.fat_rest_breaches == 6 and fat_busy.fat_shortest_gap_days == 0
    assert fat_busy.fat_blockers == ("busiest_window:7/6", "rest_breaches:6")
    fat_calm = next(row for row in fat_board if row.fat_official == "Calm Ref")
    assert fat_calm.fat_duties == 2 and fat_calm.fat_verdict == "clear"
    assert fat_calm.fat_shortest_gap_days == 13
    fat_idle = next(row for row in fat_board if row.fat_official == "Idle Ref")
    assert fat_idle.fat_busiest_starts_on is None and fat_idle.fat_weekend_share_bp == 0
    with refusal_batch("fatigue_board_counts_duties_rest_and_travel_exactly") as case:
        case('dev_fatigue_window', lambda: fatigue_lines(fat_panel, as_of=DEV_SEP5, window_days=0))
        case('dev_fatigue_cap', lambda: fatigue_lines(fat_panel, as_of=DEV_SEP5, max_in_window=32))
        case('dev_fatigue_rest', lambda: fatigue_lines(fat_panel, as_of=DEV_SEP5, min_rest_days=15))


def test_mentor_pairing_prefers_gap_role_city_and_other_division() -> None:
    from seasonline.official_development_boards import mentor_lines

    mentor_panel = (
        dev_official(31, "Young Ref", grade=3, city="Leeds", club="Alpha",
                     assignments=(dev_assignment(401, division="Premier"),)),
        dev_official(32, "Near Mentor", grade=6, city="Leeds", club="Beta",
                     assignments=(dev_assignment(402, division="Cup"),)),
        dev_official(33, "Far Mentor", grade=10, city="York", club="Gamma"),
        dev_official(34, "Club Mentor", grade=6, city="Leeds", club="Alpha"),
        dev_official(35, "Lone Assistant", grade=2, role="assistant", club="Delta"))
    mentor_board = mentor_lines(mentor_panel)
    mentor_young = next(row for row in mentor_board if row.mentor_mentee == "Young Ref")
    assert mentor_young.mentor_name == "Near Mentor" and mentor_young.mentor_grade_gap == 3
    assert mentor_young.mentor_score == 145 and mentor_young.mentor_verdict == "paired"
    assert mentor_young.mentor_reasons == (
        "grade_gap:3", "same_role", "same_city", "different_division")
    mentor_lone = next(row for row in mentor_board
                       if row.mentor_mentee == "Lone Assistant")
    assert mentor_lone.mentor_name == "Club Mentor"  # tie broken by name
    mentor_capped = mentor_lines(mentor_panel, max_mentees=1)
    assert sum(1 for row in mentor_capped if row.mentor_verdict == "paired") == 2
    with refusal_batch("mentor_pairing_prefers_gap_role_city_and_other_division") as case:
        case('dev_mentee_grade', lambda: mentor_lines(mentor_panel, mentee_max_grade=10))
        case('dev_mentor_gap', lambda: mentor_lines(mentor_panel, min_grade_gap=0))
        case('dev_mentor_capacity', lambda: mentor_lines(mentor_panel, max_mentees=21))


def test_observation_trend_halves_and_role_consistency() -> None:
    from seasonline.official_development_boards import observation_lines

    obs_rows = tuple(dev_assignment(500 + index, days=7 * index, tier=1 + index % 2,
                                    role="referee" if index < 3 else "assistant-1",
                                    observed=index >= 2) for index in range(4))
    obs_panel = (dev_official(41, "Watched Ref", assignments=obs_rows),
                 dev_official(42, "Unwatched Ref",
                              assignments=(dev_assignment(510), dev_assignment(511, days=7))),
                 dev_official(43, "New Ref"))
    obs_board = observation_lines(obs_panel)
    assert [row.obs_official for row in obs_board] == ["Unwatched Ref", "New Ref", "Watched Ref"]
    obs_watched = obs_board[2]
    assert obs_watched.obs_observed == 2 and obs_watched.obs_observed_share_bp == 5000
    assert (obs_watched.obs_first_half_observed,
            obs_watched.obs_second_half_observed) == (0, 2)
    assert obs_watched.obs_trend == "rising" and obs_watched.obs_modal_role == "referee"
    assert obs_watched.obs_modal_role_share_bp == 7500
    assert obs_watched.obs_tiers_covered == (1, 2) and obs_watched.obs_verdict == "observed"
    assert obs_board[0].obs_verdict == "rarely_observed" and obs_board[0].obs_trend == "flat"
    assert obs_board[1].obs_verdict == "unobserved" and obs_board[1].obs_modal_role is None
    with refusal_batch("observation_trend_halves_and_role_consistency") as case:
        case('dev_observed_share',
             lambda: observation_lines(obs_panel, min_observed_share_bp=10001))


def test_reliability_decided_offers_and_confirmation_lead() -> None:
    from seasonline.official_development_boards import reliability_lines

    rel_rows = (dev_assignment(601, confirmed_days_before=6),
                dev_assignment(602, days=7, confirmed_days_before=1),
                dev_assignment(603, days=14, status="declined"),
                dev_assignment(604, days=21, status="confirmed", confirmed_days_before=3))
    rel_panel = (dev_official(51, "Steady Ref", assignments=rel_rows),
                 dev_official(52, "Missing Ref",
                              assignments=(dev_assignment(605, status="no-show"),)),
                 dev_official(53, "Waiting Ref"))
    rel_board = reliability_lines(rel_panel)
    assert [row.rel_official for row in rel_board] == ["Missing Ref", "Steady Ref", "Waiting Ref"]
    rel_steady = rel_board[1]
    assert rel_steady.rel_offers == 4 and rel_steady.rel_pending == 1
    assert rel_steady.rel_reliability_bp == 6666 and rel_steady.rel_decline_bp == 3333
    assert rel_steady.rel_median_confirm_lead_days == 3
    assert rel_steady.rel_late_confirmations == 1 and rel_steady.rel_verdict == "unreliable"
    assert rel_steady.rel_blockers == ("reliability:6666bp",)
    assert rel_board[0].rel_blockers == ("no_shows:1", "reliability:0bp")
    assert rel_board[2].rel_verdict == "no_offers"
    assert rel_board[2].rel_median_confirm_lead_days is None
    with refusal_batch("reliability_decided_offers_and_confirmation_lead") as case:
        case('dev_late_confirm', lambda: reliability_lines(rel_panel, late_confirm_days=31))


def test_pathway_summary_composes_boards_and_licence_expiry() -> None:
    from seasonline.official_development import fatigue_lines, progression_lines
    from seasonline.official_development_boards import reliability_lines
    from seasonline.official_pathway_summary import LicenceFact, pathway_lines

    path_rows = tuple(dev_assignment(700 + index, days=7 * index, observed=index < 3,
                                     confirmed_days_before=5) for index in range(14))
    path_panel = (dev_official(61, "Ready Ref", grade=4, assignments=path_rows),
                  dev_official(62, "Young Ref", grade=2,
                               assignments=(dev_assignment(720),)))
    path_board = pathway_lines(progression_lines(path_panel),
        fatigue_lines(path_panel, as_of=date(2026, 12, 31)),
        reliability_lines(path_panel),
        (LicenceFact(61, date(2027, 6, 1)), LicenceFact(62, date(2026, 12, 20))),
        as_of=date(2026, 12, 31))
    assert [row.path_official for row in path_board] == ["Young Ref", "Ready Ref"]
    assert path_board[1].path_verdict == "ready" and path_board[1].ok is True
    assert path_board[1].path_licence_days_left == 152
    assert path_board[0].path_verdict == "blocked"
    assert "licence:expired:11d" in path_board[0].blockers
    assert "progression:completed:1/12" in path_board[0].blockers
    with refusal_batch("pathway_summary_composes_boards_and_licence_expiry") as case:
        case('dev_pathway_panel_mismatch',
             lambda: pathway_lines(progression_lines(path_panel), fatigue_lines(path_panel[:1],
             as_of=DEV_SEP5), reliability_lines(path_panel), (), as_of=DEV_SEP5))
        case('dev_licence_warn',
             lambda: pathway_lines(progression_lines(path_panel), fatigue_lines(path_panel,
             as_of=DEV_SEP5), reliability_lines(path_panel), (), as_of=DEV_SEP5,
             licence_warn_days=366))


def test_pathway_boards_are_order_independent_and_bounded() -> None:
    import random
    from datetime import date as _prop_date

    from seasonline.official_development import fatigue_lines, progression_lines
    from seasonline.official_development_boards import observation_lines, reliability_lines

    prop_rng = random.Random(20261226)
    prop_panel = []
    for prop_index in range(12):
        prop_rows = tuple(dev_assignment(
            900 + prop_index * 40 + offset, days=prop_rng.randrange(0, 120),
            tier=prop_rng.randrange(1, 5), observed=prop_rng.random() < 0.4,
            status=prop_rng.choice(("completed", "completed", "declined", "no-show")),
            travel_km=prop_rng.randrange(0, 90)) for offset in range(18))
        prop_panel.append(dev_official(100 + prop_index, f"Prop Ref {prop_index:02d}",
                                       grade=prop_rng.randrange(1, 11),
                                       assignments=prop_rows))
    prop_shuffled = list(prop_panel)
    prop_rng.shuffle(prop_shuffled)
    assert progression_lines(prop_panel) == progression_lines(prop_shuffled)
    assert fatigue_lines(prop_panel, as_of=_prop_date(2027, 1, 31)) == \
        fatigue_lines(prop_shuffled, as_of=_prop_date(2027, 1, 31))
    assert observation_lines(prop_panel) == observation_lines(prop_shuffled)
    assert reliability_lines(prop_panel) == reliability_lines(prop_shuffled)
    for prop_line in progression_lines(prop_panel):
        assert 0 <= prop_line.prog_observed_share_bp <= 10000
        assert prop_line.prog_observed <= prop_line.prog_completed
        assert (prop_line.prog_verdict == "ready_for_review") == (
            not prop_line.prog_blockers and prop_line.prog_grade < 10)
    for prop_rel in reliability_lines(prop_panel):
        assert prop_rel.rel_completed + prop_rel.rel_declined \
            + prop_rel.rel_no_shows + prop_rel.rel_pending == prop_rel.rel_offers
        assert 0 <= prop_rel.rel_reliability_bp <= 10000
