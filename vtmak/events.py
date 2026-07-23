"""시나리오 문장 → 이벤트 레코드.

문법 분석을 하지 않는다. 공백을 제거한 문자열에서 레지스트리 surface를
최장일치로 찾고, 뒤따르는 조사로 actor/location/target 역할을 판정한다.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .config import Registry, nz

EVENT_RE = re.compile(r"(\d{2}):(\d{2})\s*에\s*(.*?)(?=\d{2}:\d{2}\s*에|$)", re.S)
TRANSITION_RE = re.compile(r"(.{1,12}?)상태에서(.{1,12}?)상태로전환")

LOC_PARTICLES = ("에서", "에위치", "주변에", "주변의", "인근에", "인근의",
                 "일대", "에정차", "에")
# '두 객체는 …', '세 객체는 …'처럼 앞 문장의 주체를 가리키는 대용 표현
ANAPHORA_RE = re.compile(r"(?:두|세|네|다섯|여섯|모든|이들|양)\s*객체")
TARGET_PARTICLES = ("을향해", "를향해", "에게", "방향으로", "방향을", "으로", "로", "을", "를")
ACTOR_PARTICLES = ("은", "는", "이", "가", "과", "와", ",", ")")


@dataclass
class Event:
    event_id: str
    segment: str
    version: str
    time_s: int
    layer: str  # PLANNED | OBSERVED
    actors: list[str]
    affected: list[str]
    action: str
    targets: list[str]
    location: str
    state_from: str | None
    state_to: str | None
    cause: str | None
    source_line: str

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class _Match:
    start: int
    end: int
    kind: str  # entity | location
    ident: str


def parse_segment(body: str, seg_id: str, version: str,
                  reg: Registry) -> tuple[list[Event], list[str]]:
    events: list[Event] = []
    unknown: list[str] = []
    seq = 0
    for m in EVENT_RE.finditer(body):
        raw = m.group(0).strip()
        rest = m.group(3)
        if not rest.strip():
            continue
        seq += 1
        key = nz(rest)
        ev = _parse_one(key, raw, reg, seq, seg_id, version,
                        int(m.group(1)) * 60 + int(m.group(2)), unknown)
        events.append(ev)
    _resolve_anaphora(events)
    _link_causes(events)
    return events, unknown


def _resolve_anaphora(events: list[Event]) -> None:
    """'두 객체는 …'처럼 주체를 대용 표현으로 쓴 문장의 actor를 상속한다.

    원문이 앞 문장의 주체를 그대로 가리키는 서술이므로, 가장 가까운
    선행 이벤트의 actor 집합을 물려받는다.
    """
    for i, e in enumerate(events):
        if e.layer != "PLANNED" or e.actors:
            continue
        if not ANAPHORA_RE.search(e.source_line):
            continue
        for prev in reversed(events[:i]):
            if prev.actors:
                e.actors = list(prev.actors)
                break


def _parse_one(key: str, raw: str, reg: Registry, seq: int, seg_id: str,
               version: str, time_s: int, unknown: list[str]) -> Event:
    matches = _find_matches(key, reg)
    action_def = _find_action(_action_scope(raw), reg)

    actors: list[str] = []
    targets: list[str] = []
    location = ""
    for mt in matches:
        role = _role_of(key, mt)
        ident = mt.ident
        if role == "location" and mt.kind == "location" and not location:
            location = ident
        elif role == "target":
            if ident not in targets:
                targets.append(ident)
        elif role == "actor" and mt.kind == "entity":
            if ident not in actors:
                actors.append(ident)

    state_from = state_to = None
    tm = TRANSITION_RE.search(key)
    if tm:
        state_from = _state_id(tm.group(1), reg, unknown)
        state_to = _state_id(tm.group(2), reg, unknown)

    if action_def is None:
        unknown.append(f"[action] {raw[:60]}")
        action_id, layer = "UNKNOWN", "L4"
    else:
        action_id, layer = action_def.action_id, action_def.layer

    if not matches:
        unknown.append(f"[surface] {raw[:60]}")

    affected: list[str] = []
    if layer == "L4":
        # 결과 이벤트에서 지목된 지점은 조사에 따라 location으로도 target으로도
        # 잡힌다('목표 A 주변의 …'는 target 쪽으로 떨어진다). 둘 다 피영향
        # 대상이므로 순서대로 폴백한다.
        affected = actors or ([location] if location else list(targets))
        actors = []
        layer_out = "OBSERVED"
    else:
        layer_out = "PLANNED"

    return Event(
        event_id=f"{seg_id}-E{seq:04d}", segment=seg_id, version=version,
        time_s=time_s, layer=layer_out, actors=actors, affected=affected,
        action=action_id, targets=targets, location=location,
        state_from=state_from, state_to=state_to, cause=None, source_line=raw,
    )


def _find_matches(key: str, reg: Registry) -> list[_Match]:
    """최장일치·비중첩으로 엔티티/장소 surface를 찾는다."""
    table: list[tuple[str, str, str]] = []
    for k, e in reg.entities.items():
        table.append((k, "entity", e.object_id))
    for k, l in reg.locations.items():
        table.append((k, "location", l.location_id))
    table.sort(key=lambda t: -len(t[0]))

    taken = [False] * len(key)
    found: list[_Match] = []
    for surf, kind, ident in table:
        if not surf:
            continue
        start = 0
        while True:
            i = key.find(surf, start)
            if i < 0:
                break
            if not any(taken[i:i + len(surf)]):
                for j in range(i, i + len(surf)):
                    taken[j] = True
                found.append(_Match(i, i + len(surf), kind, ident))
            start = i + 1
    found.sort(key=lambda x: x.start)
    return found


def _action_scope(raw: str) -> str:
    """행동을 찾을 범위. 상태 서술 문장을 뺀 나머지다.

    '… 간접사격을 실시한다. 대기 상태에서 사격 상태로 전환한다.' 처럼
    상태 서술이 뒤에 붙는데, 거기 등장하는 상태어(사격·이동·피격…)가
    문장 끝에 있어서 진짜 서술어를 밀어낸다. 그러면 '간접사격'이 '사격'으로
    뭉개져 pln 임무를 특정할 수 없게 된다.
    """
    kept = [s for s in raw.split(".") if "상태" not in s]
    scope = nz(".".join(kept))
    # 문장이 전부 상태 서술이면 원문 전체로 되돌린다(행동 미해석보다 낫다)
    return scope if scope else nz(raw)


def _find_action(key: str, reg: Registry):
    """가장 뒤에서 끝나는 행동어. 끝 위치가 같으면 긴 쪽이 이긴다.

    서술어가 문장 끝에 오므로 끝 위치를 우선한다. 길이 비교가 없으면
    '간접사격'이 같은 자리에서 끝나는 '사격'에 밀린다.
    """
    best, best_rank = None, (-1, -1)
    for surf, a in reg.actions.items():
        i = key.rfind(surf)
        if i < 0:
            continue
        rank = (i + len(surf), len(surf))
        if rank > best_rank:
            best, best_rank = a, rank
    return best


def _role_of(key: str, mt: _Match) -> str:
    # 역할명 뒤에 닫는 괄호가 붙는다('… 적 자주포 1)을 향해'). 괄호를 먼저
    # 걷어내지 않으면 ')'가 행위자 조사로 잡혀 대상이 행위자로 둔갑한다.
    tail = key[mt.end:mt.end + 10].lstrip(")(]}")
    for p in LOC_PARTICLES:
        if tail.startswith(p):
            return "location"
    for p in TARGET_PARTICLES:
        if tail.startswith(p):
            return "target"
    for p in ACTOR_PARTICLES:
        if tail.startswith(p):
            return "actor"
    return "actor" if mt.kind == "entity" else "target"


def _state_id(fragment: str, reg: Registry, unknown: list[str]) -> str | None:
    best = None
    for surf, s in reg.states.items():
        if fragment.endswith(surf) and (best is None or len(surf) > len(best[0])):
            best = (surf, s.state_id)
    if best is None:
        unknown.append(f"[state] {fragment}")
        return None
    return best[1]


def _link_causes(events: list[Event]) -> None:
    """OBSERVED 이벤트를 선행 이벤트에 연결한다.

    세 단계로 시도한다:
      1) 대상 일치 — 선행 이벤트가 이 결과의 피영향 대상(객체 또는 지점)을
         겨냥했는가. targets뿐 아니라 location도 참조 집합에 넣는다.
         '적 포병진지에서 …를 향해 사격' 뒤의 '적 포병진지에 착탄'처럼
         피영향 지점이 target이 아니라 location으로 잡히는 문장이 많다.
      2) 착탄 연쇄 — 피격/제압/손상은 직전 착탄의 결과로 본다.
      3) 최근 선행 행동 — 위 둘이 실패하면 가장 가까운 선행 PLANNED
         이벤트에 건다. 원문이 서술 순서로 인과를 표현하기 때문이다.
    """
    for i, e in enumerate(events):
        if e.layer != "OBSERVED" or e.cause:
            continue
        affected = set(e.affected)
        prior = [p for p in events[:i] if p.time_s <= e.time_s]

        for prev in reversed(prior):
            if prev.layer == "PLANNED" and affected & _referents(prev):
                e.cause = prev.event_id
                break
        if e.cause:
            continue

        if e.action != "IMPACT":
            for prev in reversed(prior):
                if prev.action == "IMPACT":
                    e.cause = prev.event_id
                    break
        if e.cause:
            continue

        for prev in reversed(prior):
            if prev.layer == "PLANNED":
                e.cause = prev.event_id
                break


def _referents(e: Event) -> set[str]:
    refs = set(e.targets)
    if e.location:
        refs.add(e.location)
    return refs
