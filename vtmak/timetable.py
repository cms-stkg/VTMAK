"""이벤트 → 객체별 타임테이블 투영.

구간 경계는 세그먼트 내 모든 이벤트 시각의 합집합이다. 고정 그리드를
쓰지 않으므로 원문 시각이 반올림으로 훼손되지 않는다. 이벤트가 없는
구간은 직전 상태를 그대로 이어받아(CARRY) 커버리지를 채운다.
"""
from __future__ import annotations

from dataclasses import dataclass

from .events import Event

SEGMENT_END_S = 300


@dataclass(frozen=True)
class Cell:
    segment: str
    object_id: str
    start_s: int
    end_s: int
    state: str
    action: str | None
    event_id: str | None
    source: str  # EVENT | CARRY


def boundaries(events: list[Event]) -> list[int]:
    ts = {0, SEGMENT_END_S} | {e.time_s for e in events}
    return sorted(t for t in ts if 0 <= t <= SEGMENT_END_S)


def intervals(events: list[Event]) -> list[tuple[int, int]]:
    """셀이 덮을 [시작, 끝) 구간 목록.

    마지막 경계(05:00)는 끝으로만 쓰이므로 정각 05:00에 일어나는 행동은
    셀을 받지 못한다. 실제로 여러 세그먼트가 05:00 행동으로 끝나므로,
    그 경우에만 길이 0인 종단 구간을 하나 더 둔다.
    """
    b = boundaries(events)
    out = [(b[i], b[i + 1]) for i in range(len(b) - 1)]
    if any(e.layer == "PLANNED" and e.time_s == SEGMENT_END_S for e in events):
        out.append((SEGMENT_END_S, SEGMENT_END_S))
    return out


def roster(events: list[Event]) -> list[str]:
    """PLANNED 행동을 1회 이상 수행하는 객체만 로스터에 넣는다.

    시나리오 문서의 '단순 배치만 되고 행동하지 않는 객체는 생성하지
    않는다' 규칙과 같다. 결과(OBSERVED)만 당한 객체는 제외된다.
    """
    seen: list[str] = []
    for e in events:
        if e.layer != "PLANNED":
            continue
        for a in e.actors:
            if a not in seen:
                seen.append(a)
    return seen


def initial_states(events: list[Event]) -> dict[str, str]:
    """각 객체의 첫 PLANNED 이벤트의 state_from을 초기 상태로 삼는다."""
    out: dict[str, str] = {}
    for e in sorted(events, key=lambda x: x.time_s):
        if e.layer != "PLANNED" or not e.state_from:
            continue
        for a in e.actors:
            out.setdefault(a, e.state_from)
    for o in roster(events):
        out.setdefault(o, "Unknown")
    return out


def build_timetable(events: list[Event], initial: dict[str, str]) -> list[Cell]:
    segment = events[0].segment if events else ""
    spans = intervals(events)
    objs = roster(events)

    # (객체, 시각) → 이벤트. 같은 시각에 한 객체가 여러 이벤트를 가지면
    # 나중 것이 이긴다(원문 서술 순서상 뒤가 최종 상태).
    at: dict[tuple[str, int], Event] = {}
    for e in sorted(events, key=lambda x: x.time_s):
        if e.layer != "PLANNED":
            continue
        for a in e.actors:
            at[(a, e.time_s)] = e

    cells: list[Cell] = []
    for obj in objs:
        state = initial.get(obj, "")
        for start, end in spans:
            e = at.get((obj, start))
            if e is not None:
                state = e.state_to or state
                cells.append(Cell(segment, obj, start, end, state, e.action,
                                  e.event_id, "EVENT"))
            else:
                cells.append(Cell(segment, obj, start, end, state, None, None,
                                  "CARRY"))
    return cells
