from vtmak.config import Registry
from vtmak.scnx.geometry import AutoPlacer, MapPack

BOUNDS = {"lat": [21.37, 21.40], "lon": [-157.75, -157.73]}


def test_auto_placement_is_deterministic():
    p = AutoPlacer(BOUNDS, 40.0)
    assert p.place("LOC_X").as_tuple() == p.place("LOC_X").as_tuple()


def test_distinct_names_get_distinct_coords():
    p = AutoPlacer(BOUNDS, 40.0)
    assert p.place("LOC_A").as_tuple() != p.place("LOC_B").as_tuple()


def test_placed_coord_is_within_bounds():
    p = AutoPlacer(BOUNDS, 40.0)
    for name in ("LOC_목표A", "LOC_적포병진지", "OBJ_전차1", "zzz"):
        c = p.place(name)
        assert 21.37 <= c.lat <= 21.40
        assert -157.75 <= c.lon <= -157.73
        assert c.alt == 40.0 and not c.is_zero()


def test_explicit_point_wins_over_auto():
    reg = Registry()
    mp = MapPack({"points": {"LOC_P": {"lat": 21.5, "lon": -157.5, "alt": 9}},
                  "auto_placement": {"enabled": True, "bounds": BOUNDS}}, reg)
    assert mp.coord("LOC_P").lat == 21.5           # 명시 점 우선
    auto = mp.coord("LOC_UNSET")                    # 자동 배치
    assert not auto.is_zero() and 21.37 <= auto.lat <= 21.40


def test_auto_disabled_returns_zero():
    reg = Registry()
    mp = MapPack({"points": {}}, reg)
    assert mp.coord("LOC_UNSET").is_zero()
    assert mp.place_key("OBJ_X").is_zero()
