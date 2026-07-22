"""14일치 이벤트를 하나의 연속 캠페인 .scnx로 병합.

각 일차(5분)를 시간순으로 이어붙여 70분 타임라인을 만든다. 전 일차에 등장한
모든 객체를 한 번에 배치하고, 객체별 플랜은 여러 날에 걸친 태스크 시퀀스가
되며 태스크 사이에 wait-duration(대기)을 넣어 각 일차 시각에 맞춰 실행한다.
백마고지가 오가는 실제 전개는 원문 이벤트 순서로 자연히 표현된다.

용법: python scripts/05_build_campaign.py --golden "ys2 (1).scnx"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vtmak.config import Registry  # noqa: E402
from vtmak.events import Event  # noqa: E402
from vtmak.scnx.catalog import ActionTaskMap, DisCatalog, TaskCatalog  # noqa: E402
from vtmak.scnx.gates import check_g3  # noqa: E402
from vtmak.scnx.geometry import MapPack  # noqa: E402
from vtmak.scnx.plan import add_campaign_timing  # noqa: E402
from vtmak.scnx.spec import build_spec  # noqa: E402
from vtmak.scnx.writer import get_writer  # noqa: E402

# 일차 시간순. 각 일차는 [0,300)초 창 → i번째는 i*SEG_DUR만큼 뒤로 민다.
SEG_ORDER = ["1일차-1", "1일차-2", "2일차-1", "2일차-2", "3일차", "4일차",
             "5일차-1", "5일차-2", "6일차-1", "6일차-2", "7일차", "8일차",
             "9일차", "10일차"]
SEG_DUR = 300  # 일차당 5분


def _load(events_dir: Path, seg: str) -> list[Event]:
    p = events_dir / f"{seg}.jsonl"
    return [Event(**json.loads(l))
            for l in p.read_text(encoding="utf-8").splitlines() if l]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", default="build/events")
    ap.add_argument("--config", default="config")
    ap.add_argument("--task-catalog", default="task_catalog.csv")
    ap.add_argument("--map-pack", default="config/map_pack.json")
    ap.add_argument("--golden", default="ys2 (1).scnx")
    ap.add_argument("--out", default="build/campaign")
    ap.add_argument("--seed", default="camp")
    a = ap.parse_args()

    ev_dir = Path(a.events)
    merged: list[Event] = []
    for i, seg in enumerate(SEG_ORDER):
        off = i * SEG_DUR
        for e in _load(ev_dir, seg):
            merged.append(Event(
                f"{seg}-{e.event_id}", seg, e.version, e.time_s + off,
                e.layer, e.actors, e.affected, e.action, e.targets,
                e.location, e.state_from, e.state_to, e.cause, e.source_line))

    reg = Registry.load(a.config)
    mp = MapPack.load(a.map_pack, reg)
    catalog = TaskCatalog.load(a.task_catalog)
    amap = ActionTaskMap.load(Path(a.config) / "action_task_map.csv")
    dis = DisCatalog.load(Path(a.config) / "dis_catalog.csv")

    spec = build_spec(merged, reg, mp, catalog, amap, dis,
                      scenario_id="campaign", seed=a.seed, enrich=True)
    # 각 객체 플랜에 일차별 타이밍(대기) 삽입
    for oid in list(spec.entity_plans):
        spec.entity_plans[oid] = add_campaign_timing(spec.entity_plans[oid])

    fails = sum(x.severity == "FAIL" for x in check_g3(spec))
    scnx = get_writer("template", a.golden).write(spec, Path(a.out))

    n_task = sum(1 for steps in spec.entity_plans.values()
                 for s in steps if s.pln and s.task_kind != "wait")
    n_wait = sum(1 for steps in spec.entity_plans.values()
                 for s in steps if s.task_kind == "wait")
    dur_min = len(SEG_ORDER) * SEG_DUR / 60
    print(f"캠페인 생성: 객체 {len(spec.entities)} · 통제객체 "
          f"{len(spec.control_objects)} · 행동 {n_task} · 대기 {n_wait}")
    print(f"타임라인 {dur_min:.0f}분 ({len(SEG_ORDER)}일차 × {SEG_DUR//60}분) "
          f"· G3 FAIL(대부분 의도적 스킵) {fails} → {scnx}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
