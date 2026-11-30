from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_DATA_SOURCE_ID = "default"


class Settings(BaseSettings):
    app_name: str = "Home Energy Consumption API"
    api_prefix: str = "/api/v1"
    database_url: str = f"sqlite:///{BASE_DIR / 'app.db'}"
    jwt_secret: str = "dev-only-change-this-secret-32-bytes-min"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    model_version: str = "linear-v1"
    # Two-stage REFIT artifacts: history Ridge (level) + shared-weight LR (shape).
    prediction_model_dir: str = str(BASE_DIR / "models" / "refit-v1")

    # Monthly temperature for the forecast: "auto" queries Open-Meteo,
    # "offline" uses the bundled Loughborough reference only.
    weather_mode: str = "auto"
    weather_cache_path: str = str(BASE_DIR / "cache" / "weather_loughborough.json")
    weather_reference_path: str = str(
        BASE_DIR.parent
        / "model_training"
        / "data"
        / "weather"
        / "weather_loughborough_2013_2015.json"
    )

    # Directory that holds imported SQLite data sources and their manifest.
    data_sources_dir: str = str(BASE_DIR / "data_sources")

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
