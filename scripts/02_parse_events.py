"""scenario_src/*.v2.txt → build/events/{seg}.jsonl (+ G1 검증)"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vtmak.config import Registry  # noqa: E402
from vtmak.events import parse_segment  # noqa: E402
from vtmak.gates import check_g1  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--src", default="scenario_src")
    p.add_argument("--config", default="config")
    p.add_argument("--out", default="build/events")
    p.add_argument("--suggest-registry", action="store_true",
                   help="미등록 surface 후보만 집계해 출력하고 종료")
    a = p.parse_args()

    reg = Registry.load(a.config)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    all_unknown: Counter[str] = Counter()
    fails = 0
    for f in sorted(Path(a.src).glob("*.v2.txt")):
        seg_id = f.name.split(".")[0]
        events, unknown = parse_segment(f.read_text(encoding="utf-8"), seg_id, "v2", reg)
        all_unknown.update(unknown)
        if a.suggest_registry:
            continue
        # 원문 나열 순서가 시각과 어긋나는 곳이 있어(C1.4 WARN) 시각순으로
        # 재정렬해 저장한다. 인과 연결은 이미 문서 순서로 끝난 상태다.
        with open(out / f"{seg_id}.jsonl", "w", encoding="utf-8") as fh:
            for e in sorted(events, key=lambda x: x.time_s):
                fh.write(json.dumps(e.to_json(), ensure_ascii=False) + "\n")
        for x in check_g1(events, reg, unknown):
            print(f"[{x.severity}] {x.cond} {x.event_id or ''} {x.message}")
            fails += x.severity == "FAIL"
        print(f"{seg_id}: 이벤트 {len(events)}개")

    if a.suggest_registry:
        for surf, n in all_unknown.most_common():
            print(f"{n}\t{surf}")
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
