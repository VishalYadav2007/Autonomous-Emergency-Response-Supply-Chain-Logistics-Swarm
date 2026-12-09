"""Static reference data for the Kerala operating area.

District HQ coordinates are approximate. Road distances are rounded highway
distances between district headquarters; travel times assume monsoon driving
conditions (slower on ghat roads). Gauge thresholds are illustrative values
chosen to resemble CWC warning / danger levels, not official figures.
"""

DISTRICTS = {
    "TVM": {"name": "Thiruvananthapuram", "lat": 8.5241, "lon": 76.9366, "population": 3301427, "terrain": "coastal"},
    "KLM": {"name": "Kollam", "lat": 8.8932, "lon": 76.6141, "population": 2635375, "terrain": "coastal"},
    "PTA": {"name": "Pathanamthitta", "lat": 9.2648, "lon": 76.7870, "population": 1197412, "terrain": "highland"},
    "ALP": {"name": "Alappuzha", "lat": 9.4981, "lon": 76.3388, "population": 2127789, "terrain": "lowland"},
    "KTM": {"name": "Kottayam", "lat": 9.5916, "lon": 76.5222, "population": 1974551, "terrain": "midland"},
    "IDK": {"name": "Idukki", "lat": 9.8494, "lon": 76.9710, "population": 1108974, "terrain": "highland"},
    "EKM": {"name": "Ernakulam", "lat": 9.9816, "lon": 76.2999, "population": 3282388, "terrain": "lowland"},
    "TSR": {"name": "Thrissur", "lat": 10.5276, "lon": 76.2144, "population": 3121200, "terrain": "midland"},
    "PKD": {"name": "Palakkad", "lat": 10.7867, "lon": 76.6548, "population": 2809934, "terrain": "midland"},
    "MLP": {"name": "Malappuram", "lat": 11.0510, "lon": 76.0711, "population": 4112920, "terrain": "midland"},
    "KKD": {"name": "Kozhikode", "lat": 11.2588, "lon": 75.7804, "population": 3086293, "terrain": "coastal"},
    "WYD": {"name": "Wayanad", "lat": 11.6854, "lon": 76.1320, "population": 817420, "terrain": "highland"},
    "KNR": {"name": "Kannur", "lat": 11.8745, "lon": 75.3704, "population": 2523003, "terrain": "coastal"},
    "KSD": {"name": "Kasaragod", "lat": 12.4996, "lon": 74.9869, "population": 1307375, "terrain": "coastal"},
}

# (a, b, km, ghat_road)
ROADS = [
    ("TVM", "KLM", 70, False),
    ("KLM", "PTA", 62, False),
    ("KLM", "ALP", 85, False),
    ("PTA", "KTM", 50, False),
    ("PTA", "ALP", 58, False),
    ("ALP", "KTM", 46, False),
    ("ALP", "EKM", 55, False),
    ("KTM", "EKM", 65, False),
    ("KTM", "IDK", 98, True),
    ("IDK", "EKM", 108, True),
    ("EKM", "TSR", 75, False),
    ("IDK", "TSR", 138, True),
    ("TSR", "PKD", 66, False),
    ("TSR", "MLP", 92, False),
    ("PKD", "MLP", 85, False),
    ("MLP", "KKD", 50, False),
    ("KKD", "WYD", 72, True),
    ("KKD", "KNR", 92, False),
    ("WYD", "KNR", 95, True),
    ("KNR", "KSD", 90, False),
]

# River gauges report water level in metres; rain gauges report 24h rainfall in mm.
SENSORS = [
    {"id": "RG-ALV", "type": "river_gauge", "district": "EKM", "station": "Aluva (Periyar)", "warning": 2.5, "danger": 3.5},
    {"id": "RG-KMK", "type": "river_gauge", "district": "KTM", "station": "Kumarakom (Meenachil)", "warning": 1.6, "danger": 2.4},
    {"id": "RG-ARN", "type": "river_gauge", "district": "PTA", "station": "Aranmula (Pampa)", "warning": 4.5, "danger": 5.6},
    {"id": "RG-NDM", "type": "river_gauge", "district": "ALP", "station": "Nedumudi (Pampa)", "warning": 1.4, "danger": 2.0},
    {"id": "RG-CKD", "type": "river_gauge", "district": "TSR", "station": "Chalakudy (Chalakudy)", "warning": 6.2, "danger": 7.1},
    {"id": "RG-PTB", "type": "river_gauge", "district": "PKD", "station": "Pattambi (Bharathapuzha)", "warning": 5.0, "danger": 6.0},
    {"id": "RG-NLB", "type": "river_gauge", "district": "MLP", "station": "Nilambur (Chaliyar)", "warning": 7.0, "danger": 8.2},
    {"id": "RF-PMD", "type": "rain_gauge", "district": "IDK", "station": "Peermade"},
    {"id": "RF-VTR", "type": "rain_gauge", "district": "WYD", "station": "Vythiri"},
    {"id": "RF-KKY", "type": "rain_gauge", "district": "KKD", "station": "Kakkayam"},
    {"id": "RF-KNI", "type": "rain_gauge", "district": "PTA", "station": "Konni"},
    {"id": "RF-IRT", "type": "rain_gauge", "district": "KNR", "station": "Iritty"},
    {"id": "RF-PNL", "type": "rain_gauge", "district": "KLM", "station": "Punalur"},
    {"id": "RF-NYT", "type": "rain_gauge", "district": "TVM", "station": "Neyyattinkara"},
    {"id": "RF-VLR", "type": "rain_gauge", "district": "KSD", "station": "Vellarikundu"},
]

AMBULANCES = [
    ("AMB-TVM-01", "TVM", "ALS"), ("AMB-KLM-01", "KLM", "BLS"), ("AMB-PTA-01", "PTA", "BLS"),
    ("AMB-ALP-01", "ALP", "ALS"), ("AMB-ALP-02", "ALP", "BLS"), ("AMB-KTM-01", "KTM", "ALS"),
    ("AMB-IDK-01", "IDK", "BLS"), ("AMB-EKM-01", "EKM", "ALS"), ("AMB-EKM-02", "EKM", "BLS"),
    ("AMB-TSR-01", "TSR", "ALS"), ("AMB-PKD-01", "PKD", "BLS"), ("AMB-MLP-01", "MLP", "BLS"),
    ("AMB-KKD-01", "KKD", "ALS"), ("AMB-WYD-01", "WYD", "BLS"), ("AMB-KNR-01", "KNR", "BLS"),
]

# Boats are used for flood rescue, Fire & Rescue Services teams for landslides.
RESCUE_UNITS = [
    ("BOAT-ALP-01", "ALP", "boat"), ("BOAT-ALP-02", "ALP", "boat"), ("BOAT-EKM-01", "EKM", "boat"),
    ("BOAT-KTM-01", "KTM", "boat"), ("BOAT-TSR-01", "TSR", "boat"), ("BOAT-KLM-01", "KLM", "boat"),
    ("FRS-IDK-01", "IDK", "fire_rescue"), ("FRS-WYD-01", "WYD", "fire_rescue"),
    ("FRS-KKD-01", "KKD", "fire_rescue"), ("FRS-PTA-01", "PTA", "fire_rescue"),
    ("FRS-PKD-01", "PKD", "fire_rescue"),
]

# (id, name, district, capacity, occupied)
SHELTERS = [
    ("SH-TVM-01", "Govt. Model HSS, Pattom", "TVM", 400, 60),
    ("SH-KLM-01", "St. Aloysius HSS, Kollam", "KLM", 300, 40),
    ("SH-PTA-01", "Catholicate College Hall", "PTA", 250, 120),
    ("SH-ALP-01", "SD College Auditorium", "ALP", 600, 410),
    ("SH-ALP-02", "Govt. HSS Mavelikkara", "ALP", 350, 90),
    ("SH-KTM-01", "CMS College Campus", "KTM", 500, 150),
    ("SH-IDK-01", "Govt. HSS Painavu", "IDK", 200, 30),
    ("SH-EKM-01", "Kalamassery Town Hall", "EKM", 700, 260),
    ("SH-EKM-02", "Govt. Boys HSS, Aluva", "EKM", 300, 220),
    ("SH-TSR-01", "Thrissur Town Hall", "TSR", 450, 80),
    ("SH-PKD-01", "Victoria College Hall", "PKD", 350, 40),
    ("SH-MLP-01", "Govt. College Malappuram", "MLP", 400, 70),
    ("SH-KKD-01", "Malabar Christian College", "KKD", 500, 110),
    ("SH-WYD-01", "SKMJ HSS Kalpetta", "WYD", 250, 60),
    ("SH-KNR-01", "Kannur Municipal Hall", "KNR", 300, 30),
    ("SH-KSD-01", "Govt. College Kasaragod", "KSD", 250, 20),
]
