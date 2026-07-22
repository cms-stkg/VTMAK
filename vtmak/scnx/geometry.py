"""map_pack 로더 + 좌표 해석.

좌표의 정본은 map_pack의 points다. map_pack에 없는 LOC_id는
location_registry.ref_value(공백제거 후 "lat lon alt")로 폴백한다.
어느 쪽으로도 유효 좌표를 못 얻으면 ZERO를 돌려주고, 판정은 G3에 맡긴다
(여기서 예외를 던지지 않는 이유: 커버리지 리포트가 한 곳에서 나와야
사용자가 어떤 지점이 비었는지 한 번에 보기 때문).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from ..config import Registry

ZERO = (0.0, 0.0, 0.0)

# WGS84 타원체 상수. golden ys2.scnx의 (location X Y Z)가 지구중심 좌표
# (ECEF, 미터)임을 확인했다 — 예: (3140936.9 5440262.2 1100248.7), 원점거리
# ≈ 6.37e6 m. map_pack은 사람이 읽기 쉬운 위경도로 두고, 여기서 변환한다.
_WGS84_A = 6378137.0
_WGS84_E2 = 6.69437999014e-3  # 이심률² = 2f - f²


@dataclass(frozen=True)
class Coord:
    lat: float
    lon: float
    alt: float

    def as_tuple(self) -> tuple[float, float, float]:
        return (self.lat, self.lon, self.alt)

    def is_zero(self) -> bool:
        return self.as_tuple() == ZERO

    def to_ecef(self) -> tuple[float, float, float]:
        """WGS84 geodetic(위도·경도 도, 고도 m) → ECEF geocentric 미터.

        .scnx의 좌표 인코딩. writer가 (location/aiming-point 등)에 쓴다.
        """
        lat, lon = math.radians(self.lat), math.radians(self.lon)
        sin_lat = math.sin(lat)
        n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin_lat * sin_lat)
        x = (n + self.alt) * math.cos(lat) * math.cos(lon)
        y = (n + self.alt) * math.cos(lat) * math.sin(lon)
        z = (n * (1.0 - _WGS84_E2) + self.alt) * sin_lat
        return (x, y, z)

    @classmethod
    def from_ecef(cls, x: float, y: float, z: float) -> "Coord":
        """ECEF geocentric 미터 → WGS84 geodetic(도, m). Bowring 근사.

        golden .scnx에서 점 좌표를 수확할 때 쓴다.
        """
        b = _WGS84_A * math.sqrt(1.0 - _WGS84_E2)
        ep2 = _WGS84_E2 / (1.0 - _WGS84_E2)
        p = math.hypot(x, y)
        if p == 0.0:  # 극점
            lat = math.copysign(math.pi / 2, z)
            return cls(math.degrees(lat), 0.0, abs(z) - b)
        th = math.atan2(z * _WGS84_A, p * b)
        lat = math.atan2(z + ep2 * b * math.sin(th) ** 3,
                         p - _WGS84_E2 * _WGS84_A * math.cos(th) ** 3)
        lon = math.atan2(y, x)
        n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * math.sin(lat) ** 2)
        alt = p / math.cos(lat) - n
        return cls(math.degrees(lat), math.degrees(lon), alt)


def _clean(s: str) -> str:
    out = re.sub(r"\s+", "", s or "")
    for ch in "/·.-,()":
        out = out.replace(ch, "")
    return out


def _lcs_len(a: str, b: str) -> int:
    """최장 공통 부분문자열 길이(이름 유사도)."""
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    best = 0
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


def _offset(c: Coord, key: str, meters: float) -> Coord:
    """키 해시로 ±meters 결정적 오프셋(앵커 지형 주변 분산)."""
    h = hashlib.sha256(("off:" + key).encode("utf-8")).digest()
    dlat = (int.from_bytes(h[:4], "big") / 2 ** 32 - 0.5) * 2 * meters / 111320.0
    dlon = (int.from_bytes(h[4:8], "big") / 2 ** 32 - 0.5) * 2 * meters / (
        111320.0 * max(0.1, math.cos(math.radians(c.lat))))
    return Coord(c.lat + dlat, c.lon + dlon, c.alt)


@dataclass(frozen=True)
class Route:
    route_id: str
    vertices: tuple[Coord, ...]


class AutoPlacer:
    """지명별 결정적 좌표 자동 배치.

    좌표는 임의여도 되지만 반드시 '지형 위'여야 한다(땅속·공중이면 실행 시
    문제). 그래서 두 방식을 지원한다:
      1) positions(golden에서 수확한 지형-클램프된 실제 위치 풀): 지명을 해시해
         이 풀에서 한 위치를 고른다. 고도까지 지형에 맞아 가장 안전(권장).
      2) bounds(위경도 박스): 풀이 없을 때 폴백. 고도는 근사값이라 지형과
         어긋날 수 있다.
    같은 지명은 항상 같은 위치가 나온다(재현성).
    """

    def __init__(self, bounds: dict | None = None, default_alt: float = 0.0,
                 positions: list | None = None,
                 clusters: dict | None = None) -> None:
        self.positions = [tuple(p) for p in (positions or [])]
        self.default_alt = default_alt
        # {side: {center:[lat,lon], radius_m}} — 피아별로 한 중심 주변에 흩어
        # 배치. 아군/적군을 백마고지 양쪽에 조밀하게 두면서 포병 사거리 확보.
        self.clusters = clusters or {}
        if bounds:
            self.lat0, self.lat1 = bounds["lat"]
            self.lon0, self.lon1 = bounds["lon"]
        else:
            self.lat0 = self.lat1 = self.lon0 = self.lon1 = 0.0

    def place(self, location_id: str, side: str | None = None) -> Coord:
        h = hashlib.sha256(location_id.encode("utf-8")).digest()
        cl = self.clusters.get(side) if side else None
        if cl:
            r = cl.get("radius_m", 400.0)
            fa = int.from_bytes(h[:4], "big") / 2 ** 32 - 0.5
            fo = int.from_bytes(h[4:8], "big") / 2 ** 32 - 0.5
            lat = cl["center"][0] + (fa * 2 * r) / 111320.0
            lon = cl["center"][1] + (fo * 2 * r) / (
                111320.0 * max(0.1, math.cos(math.radians(cl["center"][0]))))
            return Coord(lat, lon, self.default_alt)
        if self.positions:
            idx = int.from_bytes(h[:8], "big") % len(self.positions)
            lat, lon, alt = self.positions[idx]
            return Coord(lat, lon, alt)
        fa = int.from_bytes(h[:8], "big") / 2 ** 64
        fo = int.from_bytes(h[8:16], "big") / 2 ** 64
        return Coord(self.lat0 + fa * (self.lat1 - self.lat0),
                     self.lon0 + fo * (self.lon1 - self.lon0),
                     self.default_alt)


class MapPack:
    def __init__(self, data: dict, reg: Registry) -> None:
        self.terrain: str = data.get("terrain", "")
        self.coord_unit: str = data.get("coord_unit", "degree")
        self._points: dict[str, Coord] = {
            k: Coord(v["lat"], v["lon"], v.get("alt", 0.0))
            for k, v in (data.get("points") or {}).items()
        }
        self._routes_raw: dict[str, list[str]] = data.get("routes") or {}
        # location_id → LocationDef (registry는 nz(surface)로 키가 잡혀 있어
        # id 역인덱스를 여기서 만든다).
        self._loc_by_id = {l.location_id: l for l in reg.locations.values()}
        # 매핑된 실지형 point의 이름(정규화) — 미매핑 location을 이름으로 여기에
        # 앵커링해 "저 지형들 주변"에만 배치한다.
        self._anchor_names = {
            lid: _clean(self._loc_by_id[lid].surface)
            for lid in self._points if lid in self._loc_by_id}
        ap = data.get("auto_placement") or {}
        self._enemy_markers = ap.get("enemy_markers") or ["적"]
        clusters = ap.get("clusters")
        self._placer = (
            AutoPlacer(ap.get("bounds"), ap.get("default_alt", 0.0),
                       ap.get("terrain_positions"), clusters)
            if ap.get("enabled") and (ap.get("bounds") or ap.get("terrain_positions")
                                      or clusters)
            else None)

    def side_of(self, name: str) -> str:
        """이름에 적군 표식이 있으면 RED, 아니면 BLUE(아군/중립)."""
        return "RED" if any(m in name for m in self._enemy_markers) else "BLUE"

    @classmethod
    def load(cls, path, reg: Registry) -> "MapPack":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data, reg)

    def coord(self, location_id: str, side: str | None = None) -> Coord:
        """LOC_id → 좌표. 우선순위: 명시 점(실지형) > registry.ref_value >
        이름 앵커(가장 이름이 비슷한 실지형 주변) > bounds > ZERO."""
        pt = self._points.get(location_id)
        if pt is not None and not pt.is_zero():
            return pt
        loc = self._loc_by_id.get(location_id)
        if loc and loc.ref_value:
            parts = loc.ref_value.split()
            if len(parts) == 3:
                try:
                    c = Coord(float(parts[0]), float(parts[1]), float(parts[2]))
                    if not c.is_zero():
                        return c
                except ValueError:
                    pass
        if self._placer is not None:
            anc = self._anchor(location_id)
            if anc is not None:
                base = self._points[anc]
                # 앵커 지형 주변 ~250m로 흩어 배치(같은 지형계 객체 분산)
                return _offset(Coord(base.lat, base.lon, self._placer.default_alt),
                               location_id, 250.0)
            return self._placer.place(location_id, side)
        return Coord(*ZERO)

    def _anchor(self, location_id: str) -> str | None:
        """미매핑 location을 이름이 가장 비슷한(최장 공통부분열) 실지형에 앵커."""
        loc = self._loc_by_id.get(location_id)
        if not loc or not self._anchor_names:
            return None
        name = _clean(loc.surface)
        best, best_len = None, 0
        for lid, aname in self._anchor_names.items():
            n = _lcs_len(name, aname)
            if n > best_len:
                best, best_len = lid, n
        return best if best_len >= 3 else None

    def place_key(self, key: str, side: str | None = None) -> Coord:
        """위치가 없는 객체를 임의 키(object_id 등)로 자동 배치.

        auto_placement가 꺼져 있으면 ZERO(→ G3가 미할당으로 표시).
        """
        return self._placer.place(key, side) if self._placer else Coord(*ZERO)

    def route(self, route_id: str) -> Route | None:
        pts = self._routes_raw.get(route_id)
        if not pts:
            return None
        return Route(route_id, tuple(self.coord(p) for p in pts))
