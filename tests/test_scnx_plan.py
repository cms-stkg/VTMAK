from pathlib import Path

from vtmak.events import Event
from vtmak.scnx.catalog import ActionTaskMap, TaskCatalog
from vtmak.scnx.geometry import Coord
from vtmak.scnx.plan import balanced, build_entity_plan

ROOT = Path(__file__).resolve().parents[1]
CATALOG = TaskCatalog.load(ROOT / "task_catalog.csv")
AMAP = ActionTaskMap.load(ROOT / "config" / "action_task_map.csv")


class FakeCtx:
    """참조 대상별 uuid·좌표·ref_kind를 표에서 돌려주는 테스트 해석기."""
    def __init__(self, entities, kinds, coords):
        self._e, self._k, self._c = entities, kinds, coords

    def entity_uuid(self, oid):
        return self._e.get(oid)

    def ref_uuid(self, ref):
        return self._e.get(ref, f"UU-{ref}")

    def ref_kind(self, ref):
        return "ENTITY" if ref in self._e else self._k.get(ref, "COORD")

    def coord(self, loc):
        return self._c.get(loc, Coord(0.0, 0.0, 0.0))


def _ev(eid, t, action, targets=(), location="", actors=("A",)):
    return Event(event_id=eid, segment="S", version="v2", time_s=t,
                 layer="PLANNED", actors=list(actors), affected=[],
                 action=action, targets=list(targets), location=location,
                 state_from=None, state_to=None, cause=None, source_line="")


def test_indirect_fire_at_coord_fills_ecef_location():
    c = Coord(38.1, 127.0, 395.0)
    ctx = FakeCtx({}, {"LOC_T": "COORD"}, {"LOC_T": c})
    ev = _ev("S-E1", 10, "ACT_간접사격", targets=["LOC_T"])
    steps = build_entity_plan([ev], "포병 - 155mm 자주포", CATALOG, AMAP, ctx)
    assert steps[0].action_label == "좌표 대상 간접사격"
    # golden 확인: 좌표는 geodetic이 아니라 ECEF 미터로 기록된다
    ex, ey, ez = c.to_ecef()
    assert f"{ex:.6f} {ey:.6f} {ez:.6f}" in steps[0].pln
    assert "38.1 127.0 395.0" not in steps[0].pln
    assert steps[0].issues == []
    assert balanced(steps[0].pln)


def test_direct_fire_injects_target_uuid():
    ctx = FakeCtx({"OBJ_ENEMY": "uuid-enemy"}, {}, {})
    ev = _ev("S-E1", 10, "ACT_직접사격", targets=["OBJ_ENEMY"])
    steps = build_entity_plan([ev], "보병 - 소총(M4 계열)", CATALOG, AMAP, ctx)
    assert steps[0].action_label == "대상 직접사격"
    assert "uuid-enemy" in steps[0].pln
    assert "TARGET_UUID" not in steps[0].pln


def test_noop_action_emits_no_task():
    ctx = FakeCtx({}, {}, {})
    ev = _ev("S-E1", 10, "ACT_관측")
    steps = build_entity_plan([ev], "보병 - 소총(M4 계열)", CATALOG, AMAP, ctx)
    assert steps[0].pln is None and steps[0].issues == []


def test_unmapped_action_reports_issue():
    ctx = FakeCtx({}, {}, {})
    ev = _ev("S-E1", 10, "ACT_매핑하면")
    steps = build_entity_plan([ev], "보병 - 소총(M4 계열)", CATALOG, AMAP, ctx)
    assert steps[0].task_kind == "unmapped" and steps[0].issues


def test_missing_coord_flags_issue():
    ctx = FakeCtx({}, {"LOC_T": "COORD"}, {})  # 좌표 미등록 → 0,0,0
    ev = _ev("S-E1", 10, "ACT_간접사격", targets=["LOC_T"])
    steps = build_entity_plan([ev], "포병 - 155mm 자주포", CATALOG, AMAP, ctx)
    assert any("0,0,0" in m for m in steps[0].issues)


def test_balanced_detects_imbalance():
    assert balanced("(a (b) c)")
    assert not balanced("(a (b) c))")
    assert not balanced("((a)")
