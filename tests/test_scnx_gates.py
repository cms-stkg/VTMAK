from pathlib import Path

from vtmak.config import EntityDef, LocationDef, Registry, nz
from vtmak.events import Event
from vtmak.scnx.catalog import ActionTaskMap, DisCatalog, TaskCatalog
from vtmak.scnx.gates import check_g3
from vtmak.scnx.geometry import MapPack
from vtmak.scnx.spec import build_spec

ROOT = Path(__file__).resolve().parents[1]
CATALOG = TaskCatalog.load(ROOT / "task_catalog.csv")
AMAP = ActionTaskMap.load(ROOT / "config" / "action_task_map.csv")


def _reg():
    r = Registry()
    e = EntityDef("A 소총수", "OBJ_A", "US Army M4", "보병 - 소총(M4 계열)",
                  "BLUE", "", ("M4 rifle",))
    r.entities[nz(e.surface)] = e
    for sid in ("LOC_HOME", "LOC_DEST"):
        l = LocationDef(sid, sid, "COORD", "0.0 0.0 0.0")
        r.locations[nz(l.surface)] = l
    return r


def _dis(filled=True):
    d = DisCatalog()
    d._dis["US Army M4"] = (3, 1, 225, 1, 1, 0, 0) if filled else None
    d.domain["US Army M4"] = "land"
    return d


def _mp(reg, filled=True):
    pts = {}
    if filled:
        pts = {"LOC_HOME": {"lat": 38.1, "lon": 127.0, "alt": 300.0},
               "LOC_DEST": {"lat": 38.2, "lon": 127.1, "alt": 320.0}}
    return MapPack({"terrain": "t.mtc", "points": pts}, reg)


def _events():
    return [
        Event("S-E1", "S", "v2", 0, "PLANNED", ["OBJ_A"], [], "ACT_위치",
              [], "LOC_HOME", "Holding", "Holding", None, ""),
        Event("S-E2", "S", "v2", 60, "PLANNED", ["OBJ_A"], [], "ACT_이동",
              ["LOC_DEST"], "LOC_HOME", "Holding", "Moving", None, ""),
    ]


def test_green_path_has_no_fail():
    reg = _reg()
    spec = build_spec(_events(), reg, _mp(reg, True), CATALOG, AMAP,
                      _dis(True), "S", seed="s")
    fails = [x for x in check_g3(spec) if x.severity == "FAIL"]
    assert fails == [], [f.message for f in fails]


def test_move_step_is_materialized():
    reg = _reg()
    spec = build_spec(_events(), reg, _mp(reg, True), CATALOG, AMAP,
                      _dis(True), "S", seed="s")
    steps = [s for s in spec.entity_plans["OBJ_A"] if s.pln]
    assert len(steps) == 1
    assert steps[0].action_label == "좌표로 이동"
    from vtmak.scnx.geometry import Coord
    ex, ey, ez = Coord(38.2, 127.1, 320.0).to_ecef()
    assert f"{ex:.6f} {ey:.6f} {ez:.6f}" in steps[0].pln


def test_unresolved_dis_fails_c31():
    reg = _reg()
    spec = build_spec(_events(), reg, _mp(reg, True), CATALOG, AMAP,
                      _dis(False), "S", seed="s")
    assert any(x.cond == "C3.1" for x in check_g3(spec))


def test_zero_coord_fails():
    reg = _reg()
    spec = build_spec(_events(), reg, _mp(reg, False), CATALOG, AMAP,
                      _dis(True), "S", seed="s")
    conds = {x.cond for x in check_g3(spec) if x.severity == "FAIL"}
    assert "C3.2" in conds or "C3.3" in conds


def test_spec_is_deterministic():
    reg = _reg()
    a = build_spec(_events(), reg, _mp(reg, True), CATALOG, AMAP, _dis(True),
                   "S", seed="s")
    b = build_spec(_events(), reg, _mp(reg, True), CATALOG, AMAP, _dis(True),
                   "S", seed="s")
    assert [e.uuid for e in a.entities] == [e.uuid for e in b.entities]
    assert ([s.pln for s in a.entity_plans["OBJ_A"]]
            == [s.pln for s in b.entity_plans["OBJ_A"]])
