"""Simulated telemetry from the gauge network.

Readings are drawn so that most observations are routine and a minority cross
warning or danger marks, roughly like a heavy monsoon week.
"""
import random

from app.data.karnataka import DISTRICTS, SENSORS
from app.engine import risk

BAND_WEIGHTS = [0.30, 0.30, 0.25, 0.15]  # Green, Yellow, Orange, Red


def _pick_band(rng: random.Random) -> int:
    return rng.choices(range(4), weights=BAND_WEIGHTS)[0]


def river_reading(sensor: dict, band: int, rng: random.Random) -> float:
    w, d = sensor["warning"], sensor["danger"]
    lo, hi = [(w * 0.6, w), (w, d), (d, d + 1.0), (d + 1.0, d + 2.2)][band]
    return round(rng.uniform(lo, hi), 2)


def rain_reading(band: int, rng: random.Random) -> float:
    lo, hi = [(10, 64.4), (64.5, 115.5), (115.6, 204.4), (204.5, 330)][band]
    return round(rng.uniform(lo, hi), 1)


def assess_sensor(sensor: dict, value: float) -> risk.Assessment:
    if sensor["type"] == "river_gauge":
        return risk.assess_river(value, sensor["warning"], sensor["danger"])
    return risk.assess_rainfall(value, DISTRICTS[sensor["district"]]["terrain"])


def next_observation(rng: random.Random | None = None) -> tuple[dict, float, risk.Assessment]:
    rng = rng or random.Random()
    sensor = rng.choice(SENSORS)
    band = _pick_band(rng)
    value = river_reading(sensor, band, rng) if sensor["type"] == "river_gauge" else rain_reading(band, rng)
    return sensor, value, assess_sensor(sensor, value)
