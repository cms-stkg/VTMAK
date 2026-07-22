"""golden .scnx에서 좌표와 DIS를 한 번에 수확한다.

- 좌표: 점/지역 객체(한글 지명 marking) → ECEF를 geodetic으로 변환 →
  location_registry surface와 매칭 → config/map_pack.json 채움.
- DIS: 엔티티 객체(marking-text에 모델명을 적어 배치) → object-type 7튜플 →
  dis_catalog.csv의 entity_class와 매칭 → dis 컬럼 채움.

전제: 엔티티를 배치할 때 marking-text(이름)를 모델명 그대로 적어 둘 것
(예: "T-72 MBT", "M109 Howitzer"). 지점은 지명 그대로(예: "백마고지 정상").
좌표는 임의 위치여도 되며(자동배치 대신 실제값 우선), 각 모델은 시나리오와
무관하게 한 번만 배치하면 된다.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vtmak.config import Registry, nz  # noqa: E402
from vtmak.scnx.geometry import Coord  # noqa: E402
from vtmak.scnx.golden import ENTITY_KINDS, Golden  # noqa: E402


def _norm(s: str) -> str:
    out = nz(s)
    for ch in "/·.-,()":
        out = out.replace(ch, "")
    return out


# golden 표기 → registry 표기 차이 보정(정규화 후 키)
_ALIAS = {"포병박격포사격진지": "아군포병박격포사격진지"}


def harvest_coords(g: Golden, reg: Registry, mp_path: Path,
                   overwrite: bool) -> None:
    """ys2 Tactical Graphics(점/지역) 실좌표 → map_pack.points, 그리고 그
    지형들의 bounding box → auto_placement.bounds(미매핑 location은 이 범위
    안에서만 배치 = '저 지형들 주변에서만 전개'). 시나리오 범위가 ys2에서
    지형을 벌린 만큼 자동으로 넓어진다."""
    surf_to_id = {_norm(l.surface): l.location_id
                  for l in reg.locations.values()}
    data = json.loads(mp_path.read_text(encoding="utf-8"))
    points = {}
    coords = []
    matched = unmatched = 0
    for o in g.points_and_areas():
        if not o.marking or o.position is None:
            continue
        key = _norm(o.marking)
        loc_id = surf_to_id.get(_ALIAS.get(key, key))
        if not loc_id:
            unmatched += 1
            print(f"  [미매칭] '{o.marking}' (registry에 없음)")
            continue
        c = Coord.from_ecef(*o.position)
        points[loc_id] = {"lat": round(c.lat, 7), "lon": round(c.lon, 7),
                          "alt": round(c.alt, 3)}
        coords.append((c.lat, c.lon))
        matched += 1
        print(f"  [지형] {loc_id} ← '{o.marking}' "
              f"({c.lat:.5f}, {c.lon:.5f})")
    data["points"] = points
    ap = data.setdefault("auto_placement", {})
    ap["enabled"] = True
    ap.pop("terrain_positions", None)
    ap.pop("clusters", None)
    ap.setdefault("default_alt", 0.0)
    if coords:
        lats = [c[0] for c in coords]
        lons = [c[1] for c in coords]
        mlat = (max(lats) - min(lats)) * 0.1 + 0.001
        mlon = (max(lons) - min(lons)) * 0.1 + 0.001
        ap["bounds"] = {"lat": [round(min(lats) - mlat, 5),
                                round(max(lats) + mlat, 5)],
                        "lon": [round(min(lons) - mlon, 5),
                                round(max(lons) + mlon, 5)]}
    mp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    print(f"지형 수확: 매핑 {matched} · 미매칭 {unmatched} → "
          f"bounds {ap.get('bounds')}\n")


def harvest_dis(g: Golden, dis_path: Path, overwrite: bool) -> None:
    rows = list(csv.DictReader(open(dis_path, encoding="utf-8-sig")))
    fields = list(rows[0].keys())
    by_norm = {_norm(r["entity_class"]): r for r in rows}
    # golden 엔티티 marking(모델명) → DIS 7튜플
    seen: dict[str, tuple[int, ...]] = {}
    for o in g.objects:
        if o.kind in ENTITY_KINDS and o.marking:
            seen[_norm(o.marking)] = o.dis
    matched = unmatched = 0
    for key, dis in seen.items():
        r = by_norm.get(key)
        if r is None:
            unmatched += 1
            print(f"  [DIS 미매칭] golden 엔티티 '{key}' → dis_catalog에 없음")
            continue
        if r["dis"].strip() and not overwrite:
            continue
        r["dis"] = " ".join(str(x) for x in dis)
        matched += 1
        print(f"  [DIS] {r['entity_class']} ← ({r['dis']})")
    with open(dis_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"DIS 수확: 채움 {matched} · 미매칭 {unmatched}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--golden", default="ys2.scnx")
    p.add_argument("--config", default="config")
    p.add_argument("--map-pack", default="config/map_pack.json")
    p.add_argument("--dis-catalog", default="config/dis_catalog.csv")
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--only", choices=["coords", "dis"],
                   help="한 종류만 수확")
    a = p.parse_args()

    reg = Registry.load(a.config)
    g = Golden.load(a.golden)
    if a.only != "dis":
        harvest_coords(g, reg, Path(a.map_pack), a.overwrite)
    if a.only != "coords":
        harvest_dis(g, Path(a.dis_catalog), a.overwrite)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
