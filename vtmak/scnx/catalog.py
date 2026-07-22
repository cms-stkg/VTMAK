"""scnx 단계 전용 사전 로더 — task_catalog / dis_catalog / action_task_map.

기존 vtmak.config.Registry(엔티티·장소·행동·상태)는 그대로 두고, .scnx 저작에만
필요한 세 사전을 여기서 읽는다. 코드에 어휘·문법을 하드코딩하지 않는다는
config.py의 원칙을 이 단계에도 그대로 적용한다.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from ..config import nz


def _rows(path: Path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


@dataclass(frozen=True)
class TaskTemplate:
    type_group: str
    action_label: str  # task_catalog '행동' 컬럼
    plan_element: str  # Task | Set | If / Condition
    task_or_request_type: str
    pln: str  # 실제 S-expression 템플릿(placeholder 포함)
    params: str  # 교체할 파라미터 설명


class TaskCatalog:
    """(type_group, 행동) → TaskTemplate."""

    def __init__(self) -> None:
        self._by_key: dict[tuple[str, str], TaskTemplate] = {}

    @classmethod
    def load(cls, path) -> "TaskCatalog":
        c = cls()
        for r in _rows(Path(path)):
            t = TaskTemplate(
                r["객체_타입_그룹"].strip(), r["행동"].strip(),
                r.get("Plan_요소", "").strip(),
                r.get("task_type_or_request_type", "").strip(),
                r.get("PLN_문법", ""), r.get("교체할_파라미터", ""),
            )
            c._by_key[(t.type_group, t.action_label)] = t
        return c

    def get(self, type_group: str, action_label: str) -> TaskTemplate | None:
        return self._by_key.get((type_group, action_label))

    def labels_for(self, type_group: str) -> list[str]:
        return [a for (g, a) in self._by_key if g == type_group]


class DisCatalog:
    """entity_class → DIS 7튜플(tuple[int,...]) 또는 None(미확정)."""

    def __init__(self) -> None:
        self._dis: dict[str, tuple[int, ...] | None] = {}
        self.domain: dict[str, str] = {}

    @classmethod
    def load(cls, path) -> "DisCatalog":
        c = cls()
        for r in _rows(Path(path)):
            cls_name = r["entity_class"].strip()
            raw = (r.get("dis") or "").strip()
            dis: tuple[int, ...] | None = None
            if raw:
                parts = [p for p in raw.replace(",", " ").split() if p]
                try:
                    dis = tuple(int(p) for p in parts)
                except ValueError:
                    dis = None
            c._dis[cls_name] = dis
            c.domain[cls_name] = (r.get("domain") or "").strip()
        return c

    def dis(self, entity_class: str) -> tuple[int, ...] | None:
        return self._dis.get(entity_class)

    def known(self, entity_class: str) -> bool:
        return entity_class in self._dis


class ActionTaskMap:
    """action_id → task_kind(move/fire_direct/fire_indirect/aim/embark/
    disembark/follow/noop/unmapped)."""

    def __init__(self) -> None:
        self._kind: dict[str, str] = {}

    @classmethod
    def load(cls, path) -> "ActionTaskMap":
        c = cls()
        for r in _rows(Path(path)):
            c._kind[r["action_id"].strip()] = (r.get("task_kind") or "").strip()
        return c

    def kind(self, action_id: str) -> str:
        """미등록 action_id는 'unmapped'로 본다."""
        return self._kind.get(action_id, "unmapped")
