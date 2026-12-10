import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    google_maps_api_key: str = os.getenv("GOOGLE_MAPS_API_KEY", "")
    google_routes_timeout_s: float = float(os.getenv("GOOGLE_ROUTES_TIMEOUT_S", "6.0"))
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen3:4b")
    # auto: Gemini when a key is set, else Ollama when reachable, else rules only.
    llm_mode: str = os.getenv("LLM_MODE", "auto")
    sim_autostart: bool = _bool("SIM_AUTOSTART", True)
    sim_interval_s: float = float(os.getenv("SIM_INTERVAL_S", "25"))
    watchdog_interval_s: float = float(os.getenv("WATCHDOG_INTERVAL_S", "10"))
    seconds_per_sim_minute: float = float(os.getenv("SECONDS_PER_SIM_MINUTE", "2.0"))
    data_dir: Path = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
    static_dir: Path = Path(os.getenv("STATIC_DIR", BASE_DIR / "static"))
    allowed_origins: str = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")


settings = Settings()
