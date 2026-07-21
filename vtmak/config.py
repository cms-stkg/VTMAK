"""레지스트리 CSV 로더.

파이프라인의 모든 판단 값(엔티티·장소·행동·상태)은 이 모듈을 통해서만 들어온다.
코드에 어휘를 하드코딩하지 않는다.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path


def nz(s: str) -> str:
    """공백을 모두 제거한 정규화 키.

    PDF 추출본은 '제 340 연대', 'US ArmyXM107'처럼 단어 안팎의 공백이
    불규칙하다. 공백을 전부 지운 문자열을 사전 키로 쓰면 이 아티팩트에
    영향받지 않는다.
    """
    return re.sub(r"\s+", "", s or "")


@dataclass(frozen=True)
class EntityDef:
    surface: str
    object_id: str
    entity_class: str
    type_group: str
    faction: str
    uuid: str
    weapons: tuple[str, ...]


@dataclass(frozen=True)
class LocationDef:
    surface: str
    location_id: str
    ref_kind: str  # COORD | CONTROL_POINT | ROUTE
    ref_value: str


@dataclass(frozen=True)
class ActionDef:
    surface: str
    action_id: str
    layer: str  # L1 직접 | L2 분해 | L3 Set+Wait | L4 이벤트
    expansion: tuple[str, ...]  # task_catalog '행동' 컬럼 값의 시퀀스
    kg_relation: str


@dataclass(frozen=True)
class StateDef:
    surface: str
    state_id: str


@dataclass
class Registry:
    entities: dict[str, EntityDef] = field(default_factory=dict)
    locations: dict[str, LocationDef] = field(default_factory=dict)
    actions: dict[str, ActionDef] = field(default_factory=dict)
    states: dict[str, StateDef] = field(default_factory=dict)

    @classmethod
    def load(cls, config_dir) -> "Registry":
        d = Path(config_dir)
        reg = cls()
        for row in _rows(d / "entity_registry.csv"):
            e = EntityDef(
                row["surface"], row["object_id"], row["entity_class"],
                row["type_group"], row["faction"], row.get("uuid", ""),
                tuple(w for w in (row.get("weapons") or "").split("|") if w),
            )
            reg.entities[nz(e.surface)] = e
        for row in _rows(d / "location_registry.csv"):
            l = LocationDef(row["surface"], row["location_id"],
                            row["ref_kind"], row["ref_value"])
            reg.locations[nz(l.surface)] = l
        for row in _rows(d / "action_lexicon.csv"):
            a = ActionDef(
                row["surface"], row["action_id"], row["layer"],
                tuple(x for x in (row.get("expansion") or "").split("|") if x),
                row.get("kg_relation", ""),
            )
            reg.actions[nz(a.surface)] = a
        for row in _rows(d / "state_lexicon.csv"):
            s = StateDef(row["surface"], row["state_id"])
            reg.states[nz(s.surface)] = s
        return reg


def _rows(path: Path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)
