"""Static reference data for the Karnataka operating area.

District HQ coordinates are approximate. Road distances are rounded highway
distances between district headquarters; travel times assume monsoon driving
conditions (slower on ghat roads). Gauge thresholds are illustrative values
chosen to resemble CWC warning / danger levels, not official figures.
"""
from typing import Any

DISTRICTS: dict[str, dict[str, Any]] = {
    "BLR": {"name": "Bengaluru", "lat": 12.9716, "lon": 77.5946, "population": 9621551, "terrain": "plains"},
    "MYS": {"name": "Mysuru", "lat": 12.3091, "lon": 76.6557, "population": 3001132, "terrain": "plains"},
    "MGL": {"name": "Mangaluru", "lat": 12.9141, "lon": 74.8560, "population": 2083628, "terrain": "coastal"},
    "UDP": {"name": "Udupi", "lat": 13.3409, "lon": 74.7421, "population": 1177361, "terrain": "coastal"},
    "MGK": {"name": "Madikeri (Kodagu)", "lat": 12.4233, "lon": 75.7374, "population": 554519, "terrain": "highland"},
    "SHM": {"name": "Shivamogga", "lat": 13.9299, "lon": 75.5681, "population": 1754875, "terrain": "highland"},
    "BLG": {"name": "Belagavi", "lat": 15.8497, "lon": 74.4976, "population": 4779661, "terrain": "plains"},
    "HBL": {"name": "Hubballi-Dharwad", "lat": 15.3647, "lon": 75.1240, "population": 1847023, "terrain": "plains"},
    "KLB": {"name": "Kalaburagi", "lat": 17.3297, "lon": 76.8343, "population": 2566436, "terrain": "plains"},
    "RCR": {"name": "Raichur", "lat": 16.2072, "lon": 77.3529, "population": 1924825, "terrain": "plains"},
    "CKM": {"name": "Chikkamagaluru", "lat": 13.3179, "lon": 75.7713, "population": 1137961, "terrain": "highland"},
    "KRW": {"name": "Karwar (Uttara Kannada)", "lat": 14.8215, "lon": 74.1244, "population": 1437169, "terrain": "coastal"},
}

# (a, b, km, ghat_road)
ROADS = [
    ("BLR", "MYS", 145, False),
    ("BLR", "CKM", 245, True),
    ("MYS", "MGK", 120, True),
    ("MGK", "MGL", 135, True),
    ("MGL", "UDP", 60, False),
    ("UDP", "KRW", 195, False),
    ("MGL", "CKM", 125, True),
    ("CKM", "SHM", 110, False),
    ("SHM", "BLR", 275, False),
    ("SHM", "HBL", 175, False),
    ("HBL", "BLG", 90, False),
    ("BLG", "KLB", 260, False),
    ("KLB", "RCR", 150, False),
]

# River gauges report water level in metres; rain gauges report 24h rainfall in mm.
SENSORS: list[dict[str, Any]] = [
    {"id": "RG-MYR", "type": "river_gauge", "district": "MYS", "station": "Mysuru (Kaveri)", "warning": 2.5, "danger": 3.5},
    {"id": "RG-NET", "type": "river_gauge", "district": "MGL", "station": "Mangaluru (Netravati)", "warning": 1.6, "danger": 2.4},
    {"id": "RG-KAL", "type": "river_gauge", "district": "KRW", "station": "Karwar (Kali)", "warning": 1.4, "danger": 2.0},
    {"id": "RG-TBG", "type": "river_gauge", "district": "RCR", "station": "Raichur (Tungabhadra)", "warning": 6.2, "danger": 7.1},
    {"id": "RG-MPR", "type": "river_gauge", "district": "BLG", "station": "Belagavi (Malaprabha)", "warning": 5.0, "danger": 6.0},
    {"id": "RG-GHP", "type": "river_gauge", "district": "HBL", "station": "Hubballi-Dharwad (Ghataprabha)", "warning": 5.0, "danger": 6.0},
    {"id": "RG-BHA", "type": "river_gauge", "district": "SHM", "station": "Shivamogga (Bhadra)", "warning": 7.0, "danger": 8.2},
    {"id": "RF-CKM", "type": "rain_gauge", "district": "CKM", "station": "Chikkamagaluru"},
    {"id": "RF-MGK", "type": "rain_gauge", "district": "MGK", "station": "Madikeri"},
    {"id": "RF-SHM", "type": "rain_gauge", "district": "SHM", "station": "Sagara"},
    {"id": "RF-UDP", "type": "rain_gauge", "district": "UDP", "station": "Karkala"},
    {"id": "RF-MYR", "type": "rain_gauge", "district": "MYS", "station": "Krishnarajasagara"},
    {"id": "RF-BLR", "type": "rain_gauge", "district": "BLR", "station": "Devanahalli"},
    {"id": "RF-BLG", "type": "rain_gauge", "district": "BLG", "station": "Athani"},
    {"id": "RF-KLB", "type": "rain_gauge", "district": "KLB", "station": "Kalaburagi"},
]

AMBULANCES = [
    ("AMB-BLR-01", "BLR", "ALS"), ("AMB-BLR-02", "BLR", "BLS"),
    ("AMB-MYS-01", "MYS", "ALS"),
    ("AMB-MGL-01", "MGL", "ALS"), ("AMB-MGL-02", "MGL", "BLS"),
    ("AMB-UDP-01", "UDP", "BLS"),
    ("AMB-SHM-01", "SHM", "ALS"), ("AMB-SHM-02", "SHM", "BLS"),
    ("AMB-BLG-01", "BLG", "ALS"),
    ("AMB-HBL-01", "HBL", "BLS"),
    ("AMB-KLB-01", "KLB", "BLS"),
    ("AMB-RCR-01", "RCR", "BLS"),
    ("AMB-MGK-01", "MGK", "BLS"),
    ("AMB-CKM-01", "CKM", "BLS"),
    ("AMB-KRW-01", "KRW", "BLS"),
]

# Boats are used for flood rescue, Fire & Rescue Services teams for landslides.
RESCUE_UNITS = [
    ("BOAT-MGL-01", "MGL", "boat"), ("BOAT-KRW-01", "KRW", "boat"), ("BOAT-UDP-01", "UDP", "boat"),
    ("BOAT-MYS-01", "MYS", "boat"), ("BOAT-SHM-01", "SHM", "boat"), ("BOAT-RCR-01", "RCR", "boat"),
    ("FRS-MGK-01", "MGK", "fire_rescue"), ("FRS-CKM-01", "CKM", "fire_rescue"),
    ("FRS-SHM-02", "SHM", "fire_rescue"), ("FRS-BLR-01", "BLR", "fire_rescue"),
]

# (id, name, district, capacity, occupied)
SHELTERS = [
    ("SH-BLR-01", "National College Grounds, Basavanagudi", "BLR", 400, 60),
    ("SH-BLR-02", "Christ University Campus, Hosur Road", "BLR", 300, 40),
    ("SH-MYS-01", "Maharaja's College Grounds", "MYS", 250, 120),
    ("SH-MGL-01", "St. Aloysius College Hall, Mangaluru", "MGL", 600, 410),
    ("SH-MGL-02", "Canara College Auditorium", "MGL", 350, 90),
    ("SH-UDP-01", "Govt. College Udupi", "UDP", 500, 150),
    ("SH-SHM-01", "Kuvempu University Grounds", "SHM", 200, 30),
    ("SH-BLG-01", "KLE College Grounds, Belagavi", "BLG", 700, 260),
    ("SH-HBL-01", "KIT Grounds, Hubballi", "HBL", 300, 220),
    ("SH-KLB-01", "Gulbarga University Grounds", "KLB", 450, 80),
    ("SH-RCR-01", "Raichur University Campus", "RCR", 350, 40),
    ("SH-MGK-01", "Madikeri Town Hall", "MGK", 400, 70),
    ("SH-CKM-01", "Chikkamagaluru Town Hall", "CKM", 500, 110),
    ("SH-KRW-01", "Karwar Town Hall", "KRW", 250, 60),
]
