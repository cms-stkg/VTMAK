"""객체별 PLANNED 이벤트 → VR-Forces PLN(Task/Set) 블록.

각 이벤트를 다음 순서로 실체화한다:
  1) action_id → task_kind (action_task_map)
  2) (task_kind, 참조 ref_kind) → task_catalog '행동' 후보 → type_group에 맞는 템플릿
  3) 템플릿의 placeholder를 스펙 값(uuid·좌표·무기명)으로 치환

문법 세부(placeholder 토큰명, 좌표 단위, VRF_UUID prefix 의미)는 golden .scnx로
확정할 항목이라 아래 치환 규칙과 후보표에 # VERIFY-ON-GOLDEN 을 남긴다. 해석
불가한 이벤트는 예외 대신 issue로 수집해 G3가 일괄 보고한다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Protocol

from ..events import Event
from .catalog import ActionTaskMap, TaskCatalog
from .geometry import Coord

# 간접사격(포병) 최소사거리(m). 사수-목표가 이보다 가까우면 VR-Forces가
# 'Indirect fire target less than min range' 오류를 내므로, 그런 사격은
# 태스크를 만들지 않는다(어떤 시나리오 크기에서도 오류가 나지 않게).
MIN_INDIRECT_RANGE_M = 2000.0


def _haversine(a: Coord, b: Coord) -> float:
    r = 6371000.0
    la1, lo1, la2, lo2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    h = (math.sin((la2 - la1) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(h))


# (task_kind, ref_kind) → task_catalog '행동' 후보. 앞에서부터 type_group에
# 존재하는 첫 템플릿을 쓴다. ref_kind는 참조 대상(location_registry)의 종류.
# VERIFY-ON-GOLDEN: 후보 라벨은 task_catalog.csv '행동' 컬럼과 정확히 일치해야 함.
LABEL_CANDIDATES: dict[tuple[str, str], list[str]] = {
    ("move", "ROUTE"): ["경로 따라 이동"],
    ("move", "CONTROL_POINT"): ["통제점으로 이동"],
    # golden 확인: 좌표 목적지는 control-point(Waypoint)로 실체화되어 move-to로
    # 이동한다. 보병은 좌표로 이동(aiming-point)도 가능하므로 앞에 두고, 없으면
    # (차량 등) 통제점 이동으로 폴백한다.
    ("move", "COORD"): ["좌표로 이동", "통제점으로 이동"],
    ("fire_direct", "ENTITY"): ["대상 직접사격"],
    ("fire_direct", "COORD"): ["대상 직접사격"],
    ("fire_direct", "CONTROL_POINT"): ["대상 직접사격"],
    ("fire_indirect", "ENTITY"): ["Entity 대상 간접사격"],
    ("fire_indirect", "COORD"): ["좌표 대상 간접사격"],
    ("fire_indirect", "CONTROL_POINT"): ["Control Point/Target 대상 간접사격"],
    ("aim", "ENTITY"): ["객체 조준"],
    ("aim", "COORD"): ["객체 조준"],
    ("aim", "CONTROL_POINT"): ["객체 조준"],
    ("follow", "ENTITY"): ["객체 추적"],
    ("disembark", ""): ["차량 하차"],
}

NOOP = "noop"


class PlanContext(Protocol):
    """spec.py가 주입하는 uuid·좌표·ref_kind 해석기."""
    def entity_uuid(self, object_id: str) -> str | None: ...
    def ref_uuid(self, ref_id: str) -> str: ...
    def coord(self, location_id: str) -> Coord: ...
    def ref_kind(self, ref_id: str) -> str: ...  # ENTITY | COORD | CONTROL_POINT | ROUTE


@dataclass
class PlanStep:
    event_id: str
    time_s: int
    action_id: str
    task_kind: str
    action_label: str | None
    pln: str | None
    refs: list[str] = field(default_factory=list)   # 참조한 uuid
    issues: list[str] = field(default_factory=list)  # G3용 진단


def build_entity_plan(events: list[Event], type_group: str,
                      catalog: TaskCatalog, amap: ActionTaskMap,
                      ctx: PlanContext,
                      shooter: Coord | None = None) -> list[PlanStep]:
    steps: list[PlanStep] = []
    for e in sorted(events, key=lambda x: x.time_s):
        if e.layer != "PLANNED":
            continue
        steps.append(_one(e, type_group, catalog, amap, ctx, shooter))
    return steps


def _primary_ref(e: Event) -> str | None:
    """이 이벤트가 겨냥/이동하는 대상 id. target 우선, 없으면 location."""
    if e.targets:
        return e.targets[0]
    if e.location:
        return e.location
    return None


def _one(e: Event, type_group: str, catalog: TaskCatalog,
         amap: ActionTaskMap, ctx: PlanContext,
         shooter: Coord | None = None) -> PlanStep:
    kind = amap.kind(e.action)
    # 포병은 직접사격 계열이라도 실제로는 간접사격(ffe)만 수행한다.
    # 원문의 '사격·공격'이 fire_direct로 분류돼도 포병 유형이면 간접으로 돌린다.
    if kind == "fire_direct" and type_group.startswith("포병"):
        kind = "fire_indirect"
    step = PlanStep(e.event_id, e.time_s, e.action, kind, None, None)

    if kind == NOOP:
        return step  # 상태 전용 — plan task 없음(정상)
    if kind == "unmapped":
        step.issues.append(f"action 미매핑(task_kind 없음): {e.action}")
        return step
    if kind in ("embark", "follow") and not e.targets:
        step.issues.append(f"{kind}에 대상 없음: {e.event_id}")
        return step
    # 사격류는 반드시 별도 목표가 있어야 한다. 목표가 없으면 _primary_ref가
    # 자기 location으로 폴백해 '자기 위치를 향해 사격'(사거리 0 → 최소사거리
    # 위반)이 된다. 목표 없는 사격은 태스크를 만들지 않는다.
    if kind in ("fire_direct", "fire_indirect", "aim") and not e.targets:
        step.issues.append(f"{kind} 목표 없음 — 자기위치 사격 방지 위해 스킵: "
                           f"{e.event_id}")
        return step

    ref = _primary_ref(e)
    if ref is None and kind != "disembark":
        step.issues.append(f"{kind} 참조 대상 없음: {e.event_id}")
        return step

    rk = ctx.ref_kind(ref) if ref else ""

    # 간접사격은 사수-목표가 최소사거리 미만이면 VR-Forces가 오류를 낸다.
    # 그런 사격은 태스크를 만들지 않는다(오류 방지). 사수 위치를 모르면 통과.
    if kind == "fire_indirect" and shooter is not None and ref is not None:
        d = _haversine(shooter, ctx.coord(ref))
        if d < MIN_INDIRECT_RANGE_M:
            step.issues.append(
                f"간접사격 사거리 미달({d:.0f}m<{MIN_INDIRECT_RANGE_M:.0f}m) — "
                f"스킵: {e.event_id}")
            return step

    tmpl = _pick_template(kind, rk, type_group, catalog)
    if tmpl is None:
        step.issues.append(
            f"템플릿 없음: type_group={type_group} kind={kind} ref_kind={rk}")
        return step

    step.action_label = tmpl.action_label
    pln, refs, issues = _fill(tmpl.pln, kind, rk, ref, ctx)
    step.pln, step.refs, step.issues = pln, refs, step.issues + issues
    return step


def _pick_template(kind: str, ref_kind: str, type_group: str,
                   catalog: TaskCatalog):
    for label in LABEL_CANDIDATES.get((kind, ref_kind), []):
        t = catalog.get(type_group, label)
        if t is not None:
            return t
    return None


# placeholder 토큰(치환 대상). golden ys2.scnx로 확인: 참조는
# "VRF_UUID:<uuid>" 표기이고, 템플릿의 ..._UUID 자리에 uuid를 넣으면
# "VRF_UUID:<uuid>"가 완성된다(예: (route "VRF_UUID:6e42b544-...")).
_UUID_TOKENS = ("ROUTE_UUID", "TARGET_UUID", "ENTITY_UUID",
                "CONTROL_POINT_UUID", "VEHICLE_UUID")


def _fill(template: str, kind: str, ref_kind: str, ref: str | None,
          ctx: PlanContext) -> tuple[str, list[str], list[str]]:
    out = template
    refs: list[str] = []
    issues: list[str] = []

    if ref is not None:
        uid = ctx.ref_uuid(ref)
        refs.append(uid)
        for tok in _UUID_TOKENS:
            out = out.replace(tok, uid)

        # 좌표 기반 태스크(좌표로 이동 aiming-point, 좌표 간접사격 location).
        # golden 확인: 좌표는 ECEF geocentric 미터로 저장된다.
        if ref_kind == "COORD" and ("X Y Z" in out):
            c = ctx.coord(ref)
            if c.is_zero():
                issues.append(f"좌표 미할당(0,0,0): {ref}")
                out = out.replace("X Y Z", "0.0 0.0 0.0")
            else:
                x, y, z = c.to_ecef()
                out = out.replace("X Y Z", f"{x:.6f} {y:.6f} {z:.6f}")

    return out, refs, issues


def wait_step(seconds: float, time_s: int) -> PlanStep:
    """wait-duration(대기) 태스크. 캠페인에서 태스크 사이 시간 간격을 만든다
    (golden ys2에서 확인한 task-type)."""
    s = max(0, int(round(seconds)))
    pln = ('(Task \n            (task-type "wait-duration")\n'
           '            (subtask False)\n'
           '            (allow-task-visualizations True)\n'
           f'            (seconds-to-wait {s}.000000)\n         )')
    return PlanStep(f"WAIT-{time_s}", time_s, "WAIT", "wait", "대기", pln, [], [])


def add_campaign_timing(steps: list[PlanStep]) -> list[PlanStep]:
    """엔티티의 태스크들을 time_s 간격만큼 wait-duration으로 벌린다.
    (VR-Forces 플랜은 순차 실행이라 절대 시각을 대기로 표현). 첫 태스크
    전에도 그 시각만큼 대기해 해당 일차까지 기다린다."""
    tasks = [s for s in sorted(steps, key=lambda x: x.time_s) if s.pln]
    if not tasks:
        return steps
    out: list[PlanStep] = []
    prev = 0
    for s in tasks:
        gap = s.time_s - prev
        if gap >= 1:
            out.append(wait_step(gap, prev))
        out.append(s)
        prev = s.time_s
    return out


def balanced(pln: str) -> bool:
    """S-expression 괄호 균형 검사(G3 well-formedness)."""
    depth = 0
    for ch in pln:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0
