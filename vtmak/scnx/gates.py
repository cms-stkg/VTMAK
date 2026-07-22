"""G3 검증 — .scnx 저작 정합성. 위반은 조건 ID와 함께 남긴다.

G1(events)·G2(timetable)와 같은 Violation 형식을 쓴다. G3는 스펙이
writer로 넘어가기 전, 파일 간 참조가 깨지지 않는지·기계값이 채워졌는지 본다.
"""
from __future__ import annotations

from ..gates import Violation
from .plan import balanced
from .spec import ScnxSpec


def check_g3(spec: ScnxSpec) -> list[Violation]:
    v: list[Violation] = []
    entity_uuids = {e.uuid for e in spec.entities}
    control_uuids = {c.uuid for c in spec.control_objects}
    known = entity_uuids | control_uuids

    # C3.1 엔티티 DIS 해석 — 미확정이면 시뮬레이터가 객체를 만들 수 없다
    for e in spec.entities:
        if not e.entity_class:
            v.append(Violation("G3", "C3.1", "FAIL",
                               f"entity_class 없음(미분류): {e.object_id}"))
        elif e.dis is None:
            v.append(Violation("G3", "C3.1", "FAIL",
                               f"DIS 미확정: {e.object_id} ({e.entity_class})"))
        elif len(e.dis) != 7:
            v.append(Violation("G3", "C3.1", "FAIL",
                               f"DIS 7튜플 아님({len(e.dis)}개): {e.entity_class}"))

    # C3.2 초기 좌표 — 배치 좌표가 0,0,0이면 미할당
    for e in spec.entities:
        if e.coord.is_zero():
            v.append(Violation("G3", "C3.2", "FAIL",
                               f"초기 좌표 미할당(0,0,0): {e.object_id}"))

    # C3.3 control object 좌표 — COORD/CONTROL_POINT는 좌표, ROUTE는 정점 필요
    for c in spec.control_objects:
        if c.kind == "ROUTE":
            if not c.vertices:
                v.append(Violation("G3", "C3.3", "FAIL",
                                   f"ROUTE 정점 없음: {c.ref_id}"))
        elif c.coord is None or c.coord.is_zero():
            v.append(Violation("G3", "C3.3", "FAIL",
                               f"참조 좌표 미할당(0,0,0): {c.ref_id}"))

    # C3.4 참조 무결성 — plan이 가리키는 uuid가 스펙에 실재하는가
    for oid, steps in spec.entity_plans.items():
        for s in steps:
            for ref in s.refs:
                if ref not in known:
                    v.append(Violation("G3", "C3.4", "FAIL",
                                       f"미존재 uuid 참조: {ref} @{s.event_id}",
                                       s.event_id))

    # C3.5 PLN well-formedness — 괄호 균형
    for oid, steps in spec.entity_plans.items():
        for s in steps:
            if s.pln and not balanced(s.pln):
                v.append(Violation("G3", "C3.5", "FAIL",
                                   f"PLN 괄호 불균형: {s.event_id}", s.event_id))

    # C3.6 액션 해석 — 미매핑/템플릿부재/좌표누락 등 plan issue 승격
    for oid, steps in spec.entity_plans.items():
        for s in steps:
            for msg in s.issues:
                sev = "WARN" if s.task_kind == "unmapped" else "FAIL"
                v.append(Violation("G3", "C3.6", sev,
                                   f"{oid}: {msg}", s.event_id))
    return v
