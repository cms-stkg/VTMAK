"""터레인 고도 프로브 시나리오 생성.

넓은 지역에 격자로 엔티티를 배치한 .scnx를 만든다. 사용자가 VR-Forces에서
이 파일을 열고 [전체 선택 → Clamp to Ground → 저장]하면, 각 엔티티가 지형
높이로 내려앉는다. 그 저장본을 harvest_golden.py로 수확하면 넓은 지역의
지형 고도맵(terrain_positions)이 생겨, 이후 모든 시나리오의 객체를 지형 위에
넓게(포병 사거리 2km+) 배치할 수 있다. 한 번만 하면 재사용된다.

용법:
  python scripts/make_terrain_probe.py --golden "ys2 (1).scnx"
  → build/probe/terrain_probe.scnx 생성
  (조직 PC) 열기 → Ctrl+A(전체선택) → 우클릭 Clamp to Ground → 저장
  → python scripts/harvest_golden.py --golden <저장본> --only coords
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vtmak.scnx.geometry import Coord  # noqa: E402
from vtmak.scnx.ids import IdAllocator  # noqa: E402
from vtmak.scnx.spec import EntitySpec, ScnxSpec  # noqa: E402
from vtmak.scnx.writer import TemplateScnxWriter  # noqa: E402

# US Army M4 보병 — 지상 클램프가 확실한 단일 모델로 격자를 채운다
PROBE_DIS = (3, 1, 225, 1, 41, 1, 0)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--golden", default="ys2 (1).scnx")
    p.add_argument("--out", default="build/probe")
    p.add_argument("--lat0", type=float, default=21.368)
    p.add_argument("--lat1", type=float, default=21.402)
    p.add_argument("--lon0", type=float, default=-157.760)
    p.add_argument("--lon1", type=float, default=-157.725)
    p.add_argument("--n", type=int, default=12, help="격자 한 변 점 개수(n×n)")
    a = p.parse_args()

    ids = IdAllocator("probe")
    spec = ScnxSpec(scenario_id="terrain_probe", terrain="")
    for i in range(a.n):
        for j in range(a.n):
            lat = a.lat0 + (a.lat1 - a.lat0) * i / (a.n - 1)
            lon = a.lon0 + (a.lon1 - a.lon0) * j / (a.n - 1)
            oid = f"PRB_{i:02d}_{j:02d}"
            spec.entities.append(EntitySpec(
                object_id=oid, name=oid, uuid=ids.alloc("entity", oid),
                entity_class="US Army M4", type_group="보병 - 소총(M4 계열)",
                faction="BLUE", dis=PROBE_DIS,
                coord=Coord(lat, lon, 0.0), heading=0.0,
                initial_state="Holding"))

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    scnx = TemplateScnxWriter(a.golden, emit_plans=False).write(spec, out)
    km_lat = (a.lat1 - a.lat0) * 111.32
    km_lon = (a.lon1 - a.lon0) * 111.32 * 0.93
    print(f"프로브 생성: {scnx}  ({a.n}×{a.n}={a.n*a.n}점, "
          f"약 {km_lat:.1f}km×{km_lon:.1f}km)")
    print("다음: 조직 PC에서 열기 → 전체 선택 → Clamp to Ground → 저장 → 회수")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
