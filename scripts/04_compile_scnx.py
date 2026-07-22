"""build/events/*.jsonl → build/scnx/{seg}/ (+ .scnx) + G3 검증.

파일 직접 생성 방식의 백엔드. events(②)를 확정 스펙으로 조립하고 PLN 블록을
생성해 writer로 내보낸다. golden .scnx 확보 전이므로 기본 writer는 dir
(중간 산출 + zip 스텁)이며, VR-Forces 없이 로컬에서 완전히 돈다.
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
from vtmak.scnx.spec import build_spec  # noqa: E402
from vtmak.scnx.writer import get_writer  # noqa: E402


def load_events(path: Path) -> list[Event]:
    return [Event(**json.loads(l))
            for l in path.read_text(encoding="utf-8").splitlines() if l]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--events", default="build/events")
    p.add_argument("--config", default="config")
    p.add_argument("--task-catalog", default="task_catalog.csv")
    p.add_argument("--map-pack", default="config/map_pack.json")
    p.add_argument("--out", default="build/scnx")
    p.add_argument("--writer", default="dir", choices=["dir", "template"])
    p.add_argument("--golden", default="ys2.scnx",
                   help="template writer가 참조할 golden .scnx")
    p.add_argument("--uuid-seed", default="")
    a = p.parse_args()

    reg = Registry.load(a.config)
    mp = MapPack.load(a.map_pack, reg)
    catalog = TaskCatalog.load(a.task_catalog)
    amap = ActionTaskMap.load(Path(a.config) / "action_task_map.csv")
    dis = DisCatalog.load(Path(a.config) / "dis_catalog.csv")
    writer = get_writer(a.writer, a.golden)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fails = 0
    for f in sorted(Path(a.events).glob("*.jsonl")):
        seg_id = f.stem
        events = load_events(f)
        spec = build_spec(events, reg, mp, catalog, amap, dis,
                          scenario_id=seg_id, seed=a.uuid_seed)
        for x in check_g3(spec):
            print(f"[{x.severity}] {x.cond} {x.event_id or ''} {x.message}")
            fails += x.severity == "FAIL"
        n_tasks = sum(1 for steps in spec.entity_plans.values()
                      for s in steps if s.pln)
        try:
            scnx = writer.write(spec, out)
            print(f"{seg_id}: 객체 {len(spec.entities)} · 통제객체 "
                  f"{len(spec.control_objects)} · task {n_tasks} → {scnx.name}")
        except ValueError as ex:
            # template writer는 DIS 미확정 등 확정값 부족 시 저작 불가.
            # G3가 이미 원인을 보고했으므로 여기선 한 줄로 요약하고 넘어간다.
            fails += 1
            print(f"{seg_id}: 저작 보류 — {ex}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
