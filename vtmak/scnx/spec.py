"""events + 레지스트리 + map_pack → ScnxSpec(결정적 확정 스펙).

②(events/timetable) 이후 모든 변환은 결정적이다. 같은 입력·같은 seed면
같은 uuid·같은 스펙이 나온다. ScnxSpec은 writer가 읽는 유일한 입력이며,
좌표·uuid·DIS 등 기계값이 이 단계에서 전부 확정된다.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

from ..config import Registry
from ..events import Event
from ..timetable import initial_states, roster
from .catalog import ActionTaskMap, DisCatalog, TaskCatalog
from .geometry import Coord, MapPack
from .ids import IdAllocator
from .plan import PlanStep, build_entity_plan

DEFAULT_HEADING = 0.0  # VERIFY-ON-GOLDEN: 원문에 방위각 없음 → 0 배치
JITTER_M = 25.0  # 같은 지점을 공유하는 객체가 정확히 겹치지 않도록 흩는 반경


# 백마고지 탈환 시나리오 기본 행동(플랜 없는 객체에 부여) — 논리적 배경:
# 양측이 백마고지 정상을 두고 다툰다. 기동부대는 정상으로 이동(공격/역습),
# 포병은 반대편 진지에 간접사격. 실제 이벤트가 있는 객체는 그대로 둔다.
# 백마고지 정상·주변 사면. 기동부대를 한 점에 몰지 않고 이 중 하나로 분산.
_OBJECTIVES = ["LOC_백마고지정상", "LOC_백마고지서측측방", "LOC_백마고지동측측방",
               "LOC_백마고지북사면", "LOC_백마고지남사면"]
_ENEMY_TARGETS = {
    "BLUE": ["LOC_적포병진지", "LOC_적기갑대기지역", "LOC_적북측집결지"],
    "RED": ["LOC_아군포병박격포사격진지", "LOC_284고지관측소", "LOC_화랑고지전초"],
}


def _synth(oid: str, action: str, targets: list[str], t: int) -> Event:
    return Event(f"{oid}-DEF{t}", "", "v2", t, "PLANNED", [oid], [],
                 action, list(targets), "", None, None, None, "[기본행동]")


def _enrich_plans(spec: "ScnxSpec", catalog, amap, ctx, ent_coord) -> int:
    """플랜(태스크)이 없는 객체에 백마고지 탈환 기본 행동을 부여한다.
    포병은 사거리 되는 적진지에 간접사격, 나머지는 백마고지로 이동."""
    locs = ctx._loc_by_id
    added = 0
    for e in spec.entities:
        steps = spec.entity_plans.get(e.object_id, [])
        if any(s.pln for s in steps):
            continue
        oid, tg, sh = e.object_id, e.type_group, ent_coord.get(e.object_id)
        step = None
        if tg.startswith("포병"):
            for tgt in _ENEMY_TARGETS.get(e.faction, []):
                if tgt not in locs:
                    continue
                r = build_entity_plan([_synth(oid, "ACT_간접사격", [tgt], 60)],
                                      tg, catalog, amap, ctx, sh)
                if r and r[0].pln:  # 사거리 통과분만
                    step = r[0]
                    break
        if step is None:  # 기동: 백마고지 정상·사면 중 하나로 이동(분산)
            cand = [o for o in _OBJECTIVES if o in locs]
            if cand:
                obj = cand[int(hashlib.sha256(oid.encode()).hexdigest(), 16)
                           % len(cand)]
                r = build_entity_plan([_synth(oid, "ACT_이동", [obj], 60)],
                                      tg, catalog, amap, ctx, sh)
                if r and r[0].pln:
                    step = r[0]
        if step is not None:
            steps.append(step)
            spec.entity_plans[oid] = steps
            added += 1
    return added


def _jitter(c: Coord, key: str, meters: float = JITTER_M) -> Coord:
    """object_id 해시로 ±meters 결정적 오프셋. 여러 객체가 한 location을
    공유해도 서로 조금씩 떨어져 배치된다(고도는 유지 — 수십 m 이동은 무시 가능)."""
    h = hashlib.sha256(key.encode("utf-8")).digest()
    dlat_m = (int.from_bytes(h[:4], "big") / 2 ** 32 - 0.5) * 2 * meters
    dlon_m = (int.from_bytes(h[4:8], "big") / 2 ** 32 - 0.5) * 2 * meters
    dlat = dlat_m / 111320.0
    dlon = dlon_m / (111320.0 * max(0.1, math.cos(math.radians(c.lat))))
    return Coord(c.lat + dlat, c.lon + dlon, c.alt)


@dataclass
class EntitySpec:
    object_id: str
    name: str
    uuid: str
    entity_class: str
    type_group: str
    faction: str
    dis: tuple[int, ...] | None
    coord: Coord
    heading: float
    initial_state: str


@dataclass
class ControlObjectSpec:
    ref_id: str        # LOC_...
    kind: str          # COORD | CONTROL_POINT | ROUTE
    uuid: str
    name: str
    coord: Coord | None
    vertices: tuple[Coord, ...] = ()


@dataclass
class ScnxSpec:
    scenario_id: str
    terrain: str
    entities: list[EntitySpec] = field(default_factory=list)
    control_objects: list[ControlObjectSpec] = field(default_factory=list)
    entity_plans: dict[str, list[PlanStep]] = field(default_factory=dict)


class _Ctx:
    """plan.PlanContext 구현 — uuid·좌표·ref_kind 해석기."""

    def __init__(self, reg: Registry, mp: MapPack, ids: IdAllocator,
                 entity_uuids: dict[str, str]) -> None:
        self._reg = reg
        self._mp = mp
        self._ids = ids
        self._entity_uuids = entity_uuids
        self._loc_by_id = {l.location_id: l for l in reg.locations.values()}
        self.referenced_locs: set[str] = set()

    def entity_uuid(self, object_id: str) -> str | None:
        return self._entity_uuids.get(object_id)

    def ref_kind(self, ref_id: str) -> str:
        if ref_id in self._entity_uuids:
            return "ENTITY"
        loc = self._loc_by_id.get(ref_id)
        return loc.ref_kind if loc else "COORD"

    def ref_uuid(self, ref_id: str) -> str:
        if ref_id in self._entity_uuids:
            return self._entity_uuids[ref_id]
        self.referenced_locs.add(ref_id)
        return self._ids.alloc("control_object", ref_id)

    def coord(self, location_id: str) -> Coord:
        return self._mp.coord(location_id)


def build_spec(events: list[Event], reg: Registry, mp: MapPack,
               catalog: TaskCatalog, amap: ActionTaskMap, dis: DisCatalog,
               scenario_id: str, seed: str = "", enrich: bool = True) -> ScnxSpec:
    ids = IdAllocator(seed or scenario_id)
    objs = roster(events)
    init = initial_states(events)

    entity_uuids = {o: ids.alloc("entity", o) for o in objs}
    ctx = _Ctx(reg, mp, ids, entity_uuids)

    ent_by_id = {e.object_id: e for e in reg.entities.values()}
    first_loc = _first_locations(events)

    spec = ScnxSpec(scenario_id=scenario_id, terrain=mp.terrain)

    for o in objs:
        edef = ent_by_id.get(o)
        ecls = edef.entity_class if edef else ""
        loc_id = first_loc.get(o, "")
        spec.entities.append(EntitySpec(
            object_id=o, name=edef.surface if edef else o,
            uuid=entity_uuids[o], entity_class=ecls,
            type_group=edef.type_group if edef else "",
            faction=edef.faction if edef else "",
            dis=dis.dis(ecls),
            # 실제 지형(Tactical Graphics) 위치 기반: 객체를 자기 초기 location에
            # 배치하고 object_id jitter로 같은 지점 공유 객체를 흩는다.
            coord=_jitter(mp.coord(loc_id) if loc_id else mp.place_key(o), o),
            heading=DEFAULT_HEADING, initial_state=init.get(o, "Unknown"),
        ))

    # 객체별 plan (참조 location을 ctx.referenced_locs에 누적)
    ev_by_actor: dict[str, list[Event]] = {o: [] for o in objs}
    for e in events:
        if e.layer != "PLANNED":
            continue
        for a in e.actors:
            if a in ev_by_actor:
                ev_by_actor[a].append(e)
    ent_coord = {e.object_id: e.coord for e in spec.entities}
    for o in objs:
        tg = ent_by_id[o].type_group if o in ent_by_id else ""
        spec.entity_plans[o] = build_entity_plan(
            ev_by_actor[o], tg, catalog, amap, ctx, ent_coord.get(o))

    # 플랜 없는 객체에 백마고지 탈환 기본 행동 부여(의미있는 데이터셋)
    if enrich:
        _enrich_plans(spec, catalog, amap, ctx, ent_coord)

    # 실제 참조된 location만 control object로 실체화(+ 초기 배치 location)
    used = set(ctx.referenced_locs) | {v for v in first_loc.values() if v}
    for ref_id in sorted(used):
        loc = ctx._loc_by_id.get(ref_id)
        kind = loc.ref_kind if loc else "COORD"
        name = loc.surface if loc else ref_id
        if kind == "ROUTE":
            r = mp.route(ref_id)
            spec.control_objects.append(ControlObjectSpec(
                ref_id, kind, ids.alloc("control_object", ref_id), name,
                None, r.vertices if r else ()))
        else:
            spec.control_objects.append(ControlObjectSpec(
                ref_id, kind, ids.alloc("control_object", ref_id), name,
                mp.coord(ref_id)))
    return spec


def _first_locations(events: list[Event]) -> dict[str, str]:
    """각 객체가 처음 등장한 PLANNED 이벤트의 location(초기 배치 후보)."""
    out: dict[str, str] = {}
    for e in sorted(events, key=lambda x: x.time_s):
        if e.layer != "PLANNED" or not e.location:
            continue
        for a in e.actors:
            out.setdefault(a, e.location)
    return out
