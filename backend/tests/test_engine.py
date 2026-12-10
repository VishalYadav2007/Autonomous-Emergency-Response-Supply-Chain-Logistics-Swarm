from app.engine import risk
from app.engine.routing import RoadNetwork
from app.engine.world import World


def test_shortest_path_prefers_travel_time():
    net = RoadNetwork()
    route = net.shortest_path("MYS", "MGL")
    assert route.path == ["MYS", "MGK", "MGL"]
    assert route.km == 255


def test_closed_road_forces_detour():
    net = RoadNetwork()
    net.set_blocked("BLR-SHM", True, "flood")
    route = net.shortest_path("SHM", "BLR")
    assert "BLR-SHM" not in route.roads
    assert route.path[0] == "SHM" and route.path[-1] == "BLR"


def test_unreachable_returns_none():
    net = RoadNetwork()
    net.set_blocked("KRW-UDP", True)
    assert net.shortest_path("KRW", "BLR") is None


def test_rainfall_uses_imd_bands():
    assert risk.assess_rainfall(60, "coastal").level == "Green"
    assert risk.assess_rainfall(64.5, "coastal").level == "Yellow"
    assert risk.assess_rainfall(150, "coastal").level == "Orange"
    assert risk.assess_rainfall(210, "coastal").level == "Red"


def test_heavy_rain_on_highland_is_landslide():
    assert risk.assess_rainfall(150, "highland").hazard == "landslide"
    assert risk.assess_rainfall(80, "highland").hazard == "heavy_rain"


def test_river_levels_against_marks():
    assert risk.assess_river(2.0, 2.5, 3.5).level == "Green"
    assert risk.assess_river(3.0, 2.5, 3.5).level == "Yellow"
    assert risk.assess_river(3.9, 2.5, 3.5).level == "Orange"
    assert risk.assess_river(4.8, 2.5, 3.5).level == "Red"


def test_dispatched_unit_is_not_offered_again():
    w = World()
    first = w.unit_candidates("ambulance", "BLR")[0]
    assert w.dispatch(first.id, "INC-1", "BLR", first.route.minutes)
    assert first.id not in [c.id for c in w.unit_candidates("ambulance", "BLR")]
    assert not w.dispatch(first.id, "INC-2", "BLR", 10)


def test_shelter_admission_respects_capacity():
    w = World()
    s = w.shelters["SH-BLR-02"]
    taken = w.admit("SH-BLR-02", 10_000)
    assert taken == s.capacity - (s.occupied - taken)
    assert s.free == 0
