from vtmak.events import Event
from vtmak.timetable import (boundaries, build_timetable, initial_states,
                             intervals, roster)


def _ev(eid, t, actors, action, state_from, state_to, layer="PLANNED", affected=()):
    return Event(event_id=eid, segment="S", version="v2", time_s=t, layer=layer,
                 actors=list(actors), affected=list(affected), action=action,
                 targets=[], location="L", state_from=state_from,
                 state_to=state_to, cause=None, source_line="")


EVENTS = [
    _ev("S-E1", 0, ["A"], "HOLD", "Holding", "Holding"),
    _ev("S-E2", 60, ["B"], "MOVE", "Holding", "Moving"),
    _ev("S-E3", 120, ["A", "B"], "FIRE", "Holding", "Firing"),
]


def test_boundaries_are_union_of_event_times_plus_endpoints():
    assert boundaries(EVENTS) == [0, 60, 120, 300]


def test_roster_only_includes_planned_actors():
    evs = EVENTS + [_ev("S-E4", 200, [], "IMPACT", None, None,
                        layer="OBSERVED", affected=["C"])]
    assert roster(evs) == ["A", "B"]


def test_every_object_covers_every_interval():
    cells = build_timetable(EVENTS, {"A": "Holding", "B": "Holding"})
    for obj in ("A", "B"):
        spans = [(c.start_s, c.end_s) for c in cells if c.object_id == obj]
        assert spans == [(0, 60), (60, 120), (120, 300)]
        assert all(c.state for c in cells if c.object_id == obj)


def test_gap_cells_are_carry_forward():
    cells = build_timetable(EVENTS, {"A": "Holding", "B": "Holding"})
    a_mid = [c for c in cells if c.object_id == "A" and c.start_s == 60][0]
    assert a_mid.source == "CARRY"
    assert a_mid.state == "Holding"
    assert a_mid.event_id is None


def test_multi_actor_event_appears_in_all_actor_rows_with_same_id():
    cells = build_timetable(EVENTS, {"A": "Holding", "B": "Holding"})
    hits = [c for c in cells if c.start_s == 120 and c.source == "EVENT"]
    assert {c.object_id for c in hits} == {"A", "B"}
    assert {c.event_id for c in hits} == {"S-E3"}


def test_event_at_segment_end_still_gets_a_cell():
    # 05:00 정각 행동으로 끝나는 세그먼트가 여럿이다. 마지막 경계는 구간의
    # 끝으로만 쓰이므로, 종단 구간을 따로 두지 않으면 이 행동이 통째로 사라진다.
    evs = EVENTS + [_ev("S-E9", 300, ["A", "B"], "REPORT", "Firing", "Holding")]
    assert intervals(evs)[-1] == (300, 300)
    cells = build_timetable(evs, {"A": "Holding", "B": "Holding"})
    tail = [c for c in cells if c.event_id == "S-E9"]
    assert {c.object_id for c in tail} == {"A", "B"}


def test_no_terminal_interval_without_an_event_there():
    assert intervals(EVENTS)[-1] == (120, 300)


def test_initial_states_taken_from_first_planned_event():
    init = initial_states(EVENTS)
    assert init == {"A": "Holding", "B": "Holding"}


def test_initial_state_falls_back_to_unknown():
    evs = [_ev("S-E1", 30, ["A"], "MOVE", None, "Moving")]
    assert initial_states(evs) == {"A": "Unknown"}
