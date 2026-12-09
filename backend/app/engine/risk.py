"""Rule-based hazard classification.

Rainfall bands follow the IMD 24-hour categories (heavy 64.5 mm, very heavy
115.6 mm, extremely heavy 204.5 mm). River levels are compared with the gauge's
warning and danger marks. Alert levels use the IMD colour scheme.
"""
from dataclasses import dataclass

LEVELS = ["Green", "Yellow", "Orange", "Red"]
LEVEL_RANK = {lvl: i for i, lvl in enumerate(LEVELS)}

HAZARDS = ("flood", "landslide", "heavy_rain")


@dataclass
class Assessment:
    hazard: str
    level: str
    score: float  # 0..1, how far into the band the reading sits
    basis: str

    def to_dict(self) -> dict:
        return {"hazard": self.hazard, "level": self.level, "score": self.score, "basis": self.basis}


def _band(value: float, edges: list[float]) -> tuple[int, float]:
    """Return (band index, normalised position) for value against ascending edges."""
    idx = sum(1 for e in edges if value >= e)
    lo = edges[idx - 1] if idx > 0 else 0.0
    hi = edges[idx] if idx < len(edges) else edges[-1] * 1.5
    pos = 0.0 if hi == lo else min(max((value - lo) / (hi - lo), 0.0), 1.0)
    return idx, round(pos, 2)


def assess_rainfall(mm_24h: float, terrain: str) -> Assessment:
    idx, pos = _band(mm_24h, [64.5, 115.6, 204.5])
    level = LEVELS[idx]
    hilly = terrain == "highland"
    if hilly and idx >= 2:
        hazard = "landslide"
        basis = f"{mm_24h:.0f} mm in 24h on highland terrain; slope failure likely above 115.6 mm"
    else:
        hazard = "heavy_rain"
        names = ["below heavy", "heavy", "very heavy", "extremely heavy"]
        basis = f"{mm_24h:.0f} mm in 24h ({names[idx]} rainfall, IMD scale)"
    return Assessment(hazard, level, pos, basis)


def assess_river(level_m: float, warning: float, danger: float) -> Assessment:
    idx, pos = _band(level_m, [warning, danger, danger + 1.0])
    rel = level_m - danger
    if rel >= 0:
        basis = f"{level_m:.2f} m, {rel:.2f} m above danger mark ({danger} m)"
    elif level_m >= warning:
        basis = f"{level_m:.2f} m, between warning ({warning} m) and danger ({danger} m)"
    else:
        basis = f"{level_m:.2f} m, below warning mark ({warning} m)"
    return Assessment("flood", LEVELS[idx], pos, basis)


def assess_report(hazard: str, level: str, note: str) -> Assessment:
    """Field reports arrive with an operator-chosen level."""
    return Assessment(hazard, level, 0.5, f"Field report: {note}" if note else "Field report")


def evacuees_estimate(level: str, population: int, score: float) -> int:
    """People expected to need shelter, scaled by alert level and district size."""
    base = {"Green": 0, "Yellow": 0, "Orange": 120, "Red": 320}[level]
    if base == 0:
        return 0
    scale = min(max(population / 2_500_000, 0.6), 1.6)
    return int(round(base * scale * (1 + score)))


def ambulances_needed(level: str, hazard: str) -> int:
    if level == "Red":
        return 3 if hazard == "landslide" else 2
    if level == "Orange":
        return 1
    return 0


def rescue_unit_type(hazard: str) -> str:
    return "fire_rescue" if hazard == "landslide" else "boat"
