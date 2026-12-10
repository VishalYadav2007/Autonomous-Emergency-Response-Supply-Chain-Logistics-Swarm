"""Static supply-chain reference data for Karnataka regional hubs and fleet."""

ITEM_TYPES = {
    "water_kits": "Water & Purification Kits",
    "food_mres": "Food / MRE Rations",
    "medical_supplies": "Emergency Medical Kits",
}

PRIORITIES = ("critical", "high", "normal")

# Regional Karnataka warehouses / suppliers: (id, name, district, lat, lon, initial_stock)
WAREHOUSES = [
    (
        "WH-BLR-01",
        "Bengaluru Central Relief Depot",
        "BLR",
        12.9716,
        77.5946,
        {"water_kits": 800, "food_mres": 1000, "medical_supplies": 500},
    ),
    (
        "WH-MYS-01",
        "Mysuru Southern Supply Hub",
        "MYS",
        12.3091,
        76.6557,
        {"water_kits": 450, "food_mres": 600, "medical_supplies": 250},
    ),
    (
        "WH-MGL-01",
        "Mangaluru Coastal Logistics Hub",
        "MGL",
        12.9141,
        74.8560,
        {"water_kits": 500, "food_mres": 550, "medical_supplies": 300},
    ),
    (
        "WH-HBL-01",
        "Hubballi-Dharwad North-Central Hub",
        "HBL",
        15.3647,
        75.1240,
        {"water_kits": 550, "food_mres": 650, "medical_supplies": 320},
    ),
    (
        "WH-BLG-01",
        "Belagavi Border Relief Warehouse",
        "BLG",
        15.8497,
        74.4976,
        {"water_kits": 500, "food_mres": 700, "medical_supplies": 280},
    ),
    (
        "WH-KLB-01",
        "Kalaburagi Kalyana-Karnataka Depot",
        "KLB",
        17.3297,
        76.8343,
        {"water_kits": 450, "food_mres": 600, "medical_supplies": 240},
    ),
]

# Supply fleet vehicles: (id, district, kind, capacity_units)
SUPPLY_FLEET = [
    ("TRK-BLR-01", "BLR", "supply_truck", 500),
    ("TRK-BLR-02", "BLR", "med_van", 250),
    ("TRK-MYS-01", "MYS", "supply_truck", 400),
    ("TRK-MGL-01", "MGL", "4x4_convoy", 350),
    ("TRK-HBL-01", "HBL", "supply_truck", 450),
    ("TRK-BLG-01", "BLG", "supply_truck", 400),
    ("TRK-KLB-01", "KLB", "supply_truck", 400),
    ("TRK-SHM-01", "SHM", "4x4_convoy", 300),
]
