import zipfile
from pathlib import Path

import pytest

from vtmak.config import EntityDef, LocationDef, Registry, nz
from vtmak.events import Event
from vtmak.scnx.catalog import ActionTaskMap, DisCatalog, TaskCatalog
from vtmak.scnx.geometry import MapPack
from vtmak.scnx.plan import balanced
from vtmak.scnx.spec import build_spec
from vtmak.scnx.writer import TemplateScnxWriter

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "ys2.scnx"
CATALOG = TaskCatalog.load(ROOT / "task_catalog.csv")
AMAP = ActionTaskMap.load(ROOT / "config" / "action_task_map.csv")

pytestmark = pytest.mark.skipif(
    not GOLDEN.exists(), reason="golden ys2.scnx 없음")


def _spec():
    reg = Registry()
    reg.entities[nz("A 소총수")] = EntityDef(
        "A 소총수", "OBJ_A", "US Army M4", "보병 - 소총(M4 계열)", "BLUE", "",
        ("M4 rifle",))
    for sid in ("LOC_HOME", "LOC_DEST"):
        reg.locations[nz(sid)] = LocationDef(sid, sid, "COORD", "0 0 0")
    mp = MapPack({"terrain": "t.mtf", "points": {
        "LOC_HOME": {"lat": 21.38, "lon": -157.74, "alt": 10.0},
        "LOC_DEST": {"lat": 21.39, "lon": -157.75, "alt": 12.0}}}, reg)
    dis = DisCatalog()
    dis._dis["US Army M4"] = (3, 1, 225, 1, 1, 0, 0)  # 보병 → kind 3
    events = [
        Event("S-E1", "S", "v2", 0, "PLANNED", ["OBJ_A"], [], "ACT_위치",
              [], "LOC_HOME", "Holding", "Holding", None, ""),
        Event("S-E2", "S", "v2", 60, "PLANNED", ["OBJ_A"], [], "ACT_이동",
              ["LOC_DEST"], "LOC_HOME", "Holding", "Moving", None, ""),
    ]
    return build_spec(events, reg, mp, CATALOG, AMAP, dis, "seg_test", seed="s")


def test_writes_valid_scnx_zip(tmp_path):
    scnx = TemplateScnxWriter(str(GOLDEN)).write(_spec(), tmp_path)
    assert scnx.exists()
    with zipfile.ZipFile(scnx) as z:
        assert z.testzip() is None
        names = z.namelist()
    # golden과 같은 확장자 집합, stem은 시나리오명
    golden_exts = {Path(n).suffix for n in zipfile.ZipFile(GOLDEN).namelist()}
    out_exts = {Path(n).suffix for n in names}
    assert golden_exts == out_exts
    assert all(n.startswith("seg_test") for n in names)


def test_generated_sexpr_is_balanced(tmp_path):
    scnx = TemplateScnxWriter(str(GOLDEN)).write(_spec(), tmp_path)
    with zipfile.ZipFile(scnx) as z:
        for suf in (".scn", ".oob", ".pln"):
            name = next(n for n in z.namelist() if n.endswith(suf))
            assert balanced(z.read(name).decode("utf-8", "replace")), suf


def test_oob_has_entity_with_substituted_dis_and_uuid(tmp_path):
    spec = _spec()
    scnx = TemplateScnxWriter(str(GOLDEN)).write(spec, tmp_path)
    with zipfile.ZipFile(scnx) as z:
        oob = z.read(next(n for n in z.namelist()
                          if n.endswith(".oob"))).decode("utf-8", "replace")
    e = spec.entities[0]
    assert f"VRF_UUID:{e.uuid}" in oob
    assert "(object-type  1 (3 1 225 1 1 0 0)" in oob
    assert "A 소총수" in oob


def test_pln_wraps_plan_with_entity_uuid(tmp_path):
    spec = _spec()
    scnx = TemplateScnxWriter(str(GOLDEN)).write(spec, tmp_path)
    with zipfile.ZipFile(scnx) as z:
        pln = z.read(next(n for n in z.namelist()
                          if n.endswith(".pln"))).decode("utf-8", "replace")
    assert '(Plan-File (version "2.0"))' in pln
    assert f'(plan-name  "VRF_UUID:{spec.entities[0].uuid}")' in pln
    assert 'task-type "move-to-location-task"' in pln  # 좌표 이동


def test_scn_references_scenario_stem_and_terrain(tmp_path):
    scnx = TemplateScnxWriter(str(GOLDEN)).write(_spec(), tmp_path)
    with zipfile.ZipFile(scnx) as z:
        scn = z.read(next(n for n in z.namelist()
                          if n.endswith(".scn"))).decode("utf-8", "replace")
    assert '(Order-Of-Battle "seg_test.oob")' in scn
    assert "ys2" not in scn
    assert "Ala Moana.mtf" in scn  # golden terrain 유지


def test_missing_dis_raises(tmp_path):
    spec = _spec()
    spec.entities[0].dis = None
    with pytest.raises(ValueError, match="DIS"):
        TemplateScnxWriter(str(GOLDEN)).write(spec, tmp_path)
