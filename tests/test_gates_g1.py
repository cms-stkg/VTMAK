from vtmak.config import Registry
from vtmak.events import Event
from vtmak.gates import check_g1


def _ev(**kw):
    base = dict(event_id="S-E0001", segment="1일차-1", version="v2", time_s=0,
                layer="PLANNED", actors=["A"], affected=[], action="MOVE",
                targets=["L2"], location="L1", state_from="Holding",
                state_to="Moving", cause=None, source_line="...")
    base.update(kw)
    return Event(**base)


def test_c1_2_planned_event_without_actor_fails():
    v = check_g1([_ev(actors=[])], Registry(), [])
    assert any(x.cond == "C1.2" and x.severity == "FAIL" for x in v)


def test_c1_3_unknown_surface_fails():
    v = check_g1([_ev()], Registry(), ["미등록 부대"])
    assert any(x.cond == "C1.3" and x.severity == "FAIL" for x in v)


def test_c1_4_time_out_of_range_fails():
    v = check_g1([_ev(time_s=301)], Registry(), [])
    assert any(x.cond == "C1.4" for x in v)


def test_c1_4_non_monotonic_time_warns_not_fails():
    # 원문이 결과를 먼저 쓰고 원인을 나중에 쓰는 경우가 있다. 저장 시
    # 시각순으로 재정렬하므로 경고로만 남긴다.
    v = check_g1([_ev(event_id="a", time_s=100), _ev(event_id="b", time_s=50)], Registry(), [])
    rewind = [x for x in v if x.cond == "C1.4"]
    assert rewind and all(x.severity == "WARN" for x in rewind)


def test_c1_5_observed_without_cause_fails():
    v = check_g1([_ev(layer="OBSERVED", actors=[], affected=["A"], cause=None)], Registry(), [])
    assert any(x.cond == "C1.5" for x in v)


def test_c1_5_cause_after_effect_fails():
    evs = [_ev(event_id="S-E0001", time_s=100),
           _ev(event_id="S-E0002", time_s=120, layer="OBSERVED", actors=[],
               affected=["A"], cause="S-E0003")]
    v = check_g1(evs, Registry(), [])
    assert any(x.cond == "C1.5" for x in v)


def test_clean_events_pass():
    evs = [_ev(event_id="S-E0001", time_s=100),
           _ev(event_id="S-E0002", time_s=120, layer="OBSERVED", actors=[],
               affected=["A"], cause="S-E0001")]
    assert [x for x in check_g1(evs, Registry(), []) if x.severity == "FAIL"] == []
