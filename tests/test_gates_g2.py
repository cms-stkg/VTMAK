from vtmak.events import Event
from vtmak.gates import check_g2
from vtmak.timetable import Cell, build_timetable


def _ev(eid, t, actors, action, sf, st):
    return Event(event_id=eid, segment="S", version="v2", time_s=t,
                 layer="PLANNED", actors=list(actors), affected=[], action=action,
                 targets=[], location="L", state_from=sf, state_to=st,
                 cause=None, source_line="")


EVENTS = [_ev("S-E1", 0, ["A"], "HOLD", "Holding", "Holding"),
          _ev("S-E2", 90, ["A"], "MOVE", "Holding", "Moving")]


def test_clean_timetable_has_no_failures():
    cells = build_timetable(EVENTS, {"A": "Holding"})
    assert [x for x in check_g2(cells, EVENTS, {"A": "Holding"}) if x.severity == "FAIL"] == []


def test_c2_1_missing_cell_fails():
    cells = [c for c in build_timetable(EVENTS, {"A": "Holding"}) if c.start_s != 90]
    v = check_g2(cells, EVENTS, {"A": "Holding"})
    assert any(x.cond == "C2.1" for x in v)


def test_c2_1_empty_state_fails():
    cells = build_timetable(EVENTS, {"A": "Holding"})
    cells[0] = Cell(cells[0].segment, cells[0].object_id, cells[0].start_s,
                    cells[0].end_s, "", cells[0].action, cells[0].event_id,
                    cells[0].source)
    assert any(x.cond == "C2.1" for x in check_g2(cells, EVENTS, {"A": "Holding"}))


def test_c2_2_shifted_anchor_fails():
    cells = build_timetable(EVENTS, {"A": "Holding"})
    for i, c in enumerate(cells):
        if c.event_id == "S-E2":
            cells[i] = Cell(c.segment, c.object_id, 95, c.end_s, c.state,
                            c.action, c.event_id, c.source)
    v = check_g2(cells, EVENTS, {"A": "Holding"})
    assert any(x.cond == "C2.2" for x in v)


def test_c2_3_missing_co_actor_fails():
    evs = [_ev("S-E1", 0, ["A", "B"], "FIRE", "Holding", "Firing")]
    cells = [c for c in build_timetable(evs, {"A": "Holding", "B": "Holding"})
             if c.object_id != "B"]
    v = check_g2(cells, evs, {"A": "Holding", "B": "Holding"})
    assert any(x.cond == "C2.3" for x in v)


def test_c2_4_missing_initial_state_fails():
    cells = build_timetable(EVENTS, {})
    v = check_g2(cells, EVENTS, {})
    assert any(x.cond == "C2.4" for x in v)


def test_c2_5_state_discontinuity_warns():
    evs = [_ev("S-E1", 0, ["A"], "HOLD", "Holding", "Holding"),
           _ev("S-E2", 90, ["A"], "MOVE", "Firing", "Moving")]  # Holding→Firing 불연속
    cells = build_timetable(evs, {"A": "Holding"})
    v = check_g2(cells, evs, {"A": "Holding"})
    assert any(x.cond == "C2.5" and x.severity == "WARN" for x in v)
