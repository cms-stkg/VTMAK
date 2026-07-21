"""build/events/*.jsonl → build/timetable/{seg}.csv (+ G2 검증)"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vtmak.events import Event  # noqa: E402
from vtmak.gates import check_g2  # noqa: E402
from vtmak.timetable import build_timetable, initial_states, roster  # noqa: E402

FIELDS = ["segment", "object_id", "start_s", "end_s", "state", "action",
          "event_id", "source"]


def load_events(path: Path) -> list[Event]:
    return [Event(**json.loads(l))
            for l in path.read_text(encoding="utf-8").splitlines() if l]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--events", default="build/events")
    p.add_argument("--out", default="build/timetable")
    a = p.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fails = 0
    for f in sorted(Path(a.events).glob("*.jsonl")):
        events = load_events(f)
        init = initial_states(events)
        cells = build_timetable(events, init)
        with open(out / f"{f.stem}.csv", "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            for c in cells:
                w.writerow({k: getattr(c, k) for k in FIELDS})
        for x in check_g2(cells, events, init):
            print(f"[{x.severity}] {x.cond} {x.event_id or ''} {x.message}")
            fails += x.severity == "FAIL"
        objs = roster(events)
        spans = len(cells) // len(objs) if objs else 0
        print(f"{f.stem}: 객체 {len(objs)}개 × 구간 {spans}개 = 셀 {len(cells)}개")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
