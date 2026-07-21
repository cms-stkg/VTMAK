"""검증 게이트. 위반은 조건 ID와 원문 문장을 함께 남긴다."""
from __future__ import annotations

from dataclasses import dataclass

from .config import Registry
from .events import Event
from .timetable import Cell, intervals, roster


@dataclass(frozen=True)
class Violation:
    gate: str
    cond: str
    severity: str  # FAIL | WARN
    message: str
    event_id: str | None = None


def check_g1(events: list[Event], reg: Registry, unknown: list[str]) -> list[Violation]:
    v: list[Violation] = []

    for u in unknown:
        v.append(Violation("G1", "C1.3", "FAIL", f"미등록 surface: {u}"))

    prev_t = -1
    for e in events:
        if e.layer == "PLANNED" and not e.actors:
            v.append(Violation("G1", "C1.2", "FAIL",
                               f"PLANNED 이벤트에 actor 없음: {e.source_line[:60]}", e.event_id))
        if e.layer == "OBSERVED" and not e.affected:
            v.append(Violation("G1", "C1.2", "FAIL",
                               f"OBSERVED 이벤트에 affected 없음: {e.source_line[:60]}", e.event_id))
        if not e.action or e.action == "UNKNOWN":
            v.append(Violation("G1", "C1.1", "FAIL",
                               f"행동 미해석: {e.source_line[:60]}", e.event_id))
        if not (0 <= e.time_s <= 300):
            v.append(Violation("G1", "C1.4", "FAIL",
                               f"시각 범위 벗어남: {e.time_s}s", e.event_id))
        if e.time_s < prev_t:
            # 원문이 결과를 먼저 쓰고 원인을 나중에 쓰는 곳이 있다. 시각
            # 자체는 인과적으로 옳고 나열 순서만 뒤집힌 것이라, 저장 시
            # 시각순으로 재정렬하고 여기서는 경고만 남긴다.
            v.append(Violation("G1", "C1.4", "WARN",
                               f"문서 나열 순서가 시각과 어긋남: {prev_t}s → {e.time_s}s",
                               e.event_id))
        prev_t = max(prev_t, e.time_s)
        if e.layer not in ("PLANNED", "OBSERVED"):
            v.append(Violation("G1", "C1.6", "FAIL", f"layer 미지정: {e.layer}", e.event_id))

    by_id = {e.event_id: e for e in events}
    for e in events:
        if e.layer != "OBSERVED":
            continue
        if not e.cause:
            v.append(Violation("G1", "C1.5", "FAIL",
                               f"결과 이벤트에 cause 없음: {e.source_line[:60]}", e.event_id))
        elif e.cause not in by_id:
            v.append(Violation("G1", "C1.5", "FAIL", f"cause 미존재: {e.cause}", e.event_id))
        elif by_id[e.cause].time_s >= e.time_s:
            v.append(Violation("G1", "C1.5", "FAIL",
                               f"cause가 결과보다 늦음: {e.cause}", e.event_id))
    return v


def check_g2(cells: list[Cell], events: list[Event],
             initial: dict[str, str]) -> list[Violation]:
    v: list[Violation] = []
    objs = roster(events)

    # C2.1 커버리지 — 로스터 × 모든 구간이 빠짐없이 채워져야 한다
    expected = {(o, s, e) for o in objs for s, e in intervals(events)}
    actual = {(c.object_id, c.start_s, c.end_s) for c in cells}
    for miss in sorted(expected - actual):
        v.append(Violation("G2", "C2.1", "FAIL",
                           f"셀 누락: {miss[0]} [{miss[1]}s,{miss[2]}s)"))
    for c in cells:
        if not c.state:
            v.append(Violation("G2", "C2.1", "FAIL",
                               f"상태 비어 있음: {c.object_id} @{c.start_s}s",
                               c.event_id))

    # C2.2 앵커 불변 — 이벤트는 자기 시각에서 시작하는 셀에만 있어야 한다
    placed: dict[str, set[int]] = {}
    for c in cells:
        if c.event_id:
            placed.setdefault(c.event_id, set()).add(c.start_s)
    for e in events:
        if e.layer != "PLANNED":
            continue
        starts = placed.get(e.event_id, set())
        if starts and starts != {e.time_s}:
            v.append(Violation("G2", "C2.2", "FAIL",
                               f"앵커 이동: {e.time_s}s → {sorted(starts)}",
                               e.event_id))

    # C2.3 동시성 — 다중 참여 이벤트는 모든 참여 객체 행에 같은 id로 나와야 한다
    for e in events:
        if e.layer != "PLANNED" or len(e.actors) < 2:
            continue
        got = {c.object_id for c in cells if c.event_id == e.event_id}
        missing = set(e.actors) - got
        if missing:
            v.append(Violation("G2", "C2.3", "FAIL",
                               f"동시 참여 객체 누락: {sorted(missing)}", e.event_id))

    # C2.4 초기 상태
    for o in objs:
        if not initial.get(o):
            v.append(Violation("G2", "C2.4", "FAIL", f"초기 상태 미정의: {o}"))

    # C2.5 상태 연속성 — 원문이 기술한 이전 상태가 실제 직전 상태와 맞는가
    by_obj: dict[str, list[Cell]] = {}
    for c in sorted(cells, key=lambda x: (x.object_id, x.start_s)):
        by_obj.setdefault(c.object_id, []).append(c)
    ev_by_id = {e.event_id: e for e in events}
    for obj, seq in by_obj.items():
        prev_state = initial.get(obj, "")
        for c in seq:
            if c.source == "EVENT" and c.event_id in ev_by_id:
                e = ev_by_id[c.event_id]
                if e.state_from and prev_state and e.state_from != prev_state:
                    v.append(Violation("G2", "C2.5", "WARN",
                                       f"{obj} 상태 불연속: 직전 {prev_state} ≠ "
                                       f"기술된 {e.state_from}", c.event_id))
            prev_state = c.state

    # C2.6 로스터 규칙 — PLANNED 행동이 없는 객체가 표에 있으면 안 된다
    stray = {c.object_id for c in cells} - set(objs)
    for s in sorted(stray):
        v.append(Violation("G2", "C2.6", "FAIL",
                           f"PLANNED 행동 없는 객체가 로스터에 있음: {s}"))
    return v
