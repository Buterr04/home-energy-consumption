import json
import math
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

TEST_ROOT = Path(tempfile.mkdtemp(prefix="home-energy-tests-"))
TEST_DB = TEST_ROOT / "test.db"
TEST_MODEL_DIR = TEST_ROOT / "refit-v1"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["DATA_SOURCES_DIR"] = str(TEST_ROOT / "data_sources")
os.environ["PREDICTION_MODEL_DIR"] = str(TEST_MODEL_DIR)
os.environ["MODEL_VERSION"] = "test-refit"
os.environ["WEATHER_MODE"] = "offline"
os.environ["WEATHER_CACHE_PATH"] = str(TEST_ROOT / "weather-cache.json")
os.environ["WEATHER_REFERENCE_PATH"] = str(TEST_ROOT / "missing-weather.json")
os.environ["JWT_SECRET"] = "test-only-secret-that-is-at-least-32-bytes"

from fastapi.testclient import TestClient  # noqa: E402

from app.config import BASE_DIR  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Appliance, EnergyReading, Household, User  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services.imports import import_csv  # noqa: E402

STAGE1_FEATURES = [
    "Outdoor Temperature (°C)",
    "Household Size",
    "Month",
    "lag1",
    "lag12",
    "hist_mean",
    "has_lag1",
]

MINI_CSV = (
    "Home ID,Appliance Type,Energy Consumption (kWh),Time,Date,"
    "Outdoor Temperature (°C),Season,Household Size\n"
    "1,Fridge,1.0,10:00,2023-12-01,4.0,Winter,3\n"
    "1,Heater,2.0,11:00,2023-12-01,4.0,Winter,3\n"
    "1,Fridge,0.8,10:00,2023-12-02,4.0,Winter,3\n"
    "1,Heater,1.8,11:00,2023-12-02,4.0,Winter,3\n"
    "2,Fridge,0.5,10:00,2023-12-01,12.0,Spring,2\n"
    "2,Fridge,0.4,10:00,2023-12-02,12.0,Spring,2\n"
    "2,Fridge,0.6,10:00,2023-12-03,12.0,Spring,2\n"
    "3,Fridge,0.7,10:00,2023-12-02,20.0,Summer,4\n"
)


def _diurnal_load(hour: int, month: int) -> float:
    base = 0.28 + 0.42 * math.sin((hour - 6) / 24 * 2 * math.pi) ** 2
    return round(max(0.04, base + 0.03 * month + 0.01 * (hour % 5)), 4)


@pytest.fixture(scope="session", autouse=True)
def model_artifact() -> Path:
    """Build the two-stage artifact pair the app expects at runtime."""
    import joblib
    import numpy as np
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    TEST_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    rows, targets = [], []
    for _ in range(80):
        temperature = float(rng.uniform(2, 24))
        size = float(rng.integers(1, 6))
        month = float(rng.integers(1, 13))
        lag1 = float(rng.uniform(4, 16))
        lag12 = lag1 + float(rng.normal(0, 0.4))
        history_mean = (lag1 + lag12) / 2
        rows.append([temperature, size, month, lag1, lag12, history_mean, 1.0])
        targets.append(
            0.35 * lag1 + 0.25 * lag12 + 0.1 * temperature + 0.4 * size + 2.0
        )
    pipeline = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
    pipeline.fit(np.asarray(rows), np.asarray(targets))
    joblib.dump(
        {
            "model": pipeline,
            "features": STAGE1_FEATURES,
            "target": "Daily Average Energy (kWh/day)",
            "min_history": 3,
            "alpha": 10.0,
        },
        TEST_MODEL_DIR / "stage1_history_ridge.joblib",
    )

    climatology = {
        month: [
            round(1 / 24 + 0.004 * math.sin((hour - 6) / 24 * 2 * math.pi), 6)
            for hour in range(24)
        ]
        for month in range(1, 13)
    }
    joblib.dump(
        {
            "method": "stage2_shared_lr_gapaware",
            "model": "LinearRegression()",
            "weights": {
                "intercept": -0.0007,
                "prev": 0.4346,
                "hist_mean": 0.3907,
                "clim": 0.1914,
            },
            "climatology": climatology,
            "features": [
                "prev_shape",
                "household_mean_shape",
                "monthly_climatology",
            ],
            "gap_start": 2,
            "gap_decay": 3.0,
            "fallback_weights": {"hist_mean": 0.7, "clim": 0.3},
            "note": "pytest fixture",
        },
        TEST_MODEL_DIR / "stage2_shared_lr_gapaware.joblib",
    )
    (TEST_MODEL_DIR / "metadata.json").write_text(
        json.dumps(
            {
                "version": "test-refit",
                "trained_at": None,
                "target": "avg_daily_kwh",
                "location": "Loughborough, UK",
                "dataset": "pytest fixture",
                "fallback_daily_mean_kwh": 12.149365,
                "features": STAGE1_FEATURES,
                "level_model": "Ridge(L2) + persistence blend (gap-aware)",
                "shape_model": "Shared-weight LinearRegression + gap-aware",
                "metrics": {
                    "mae": 1.508,
                    "rmse": 2.132,
                    "r2": 0.719,
                    "share_mae": 0.00675,
                    "profile_rmse_kw": 0.1346,
                },
                "training_rows": 346,
                "validation_rows": 231,
                "notes": "pytest fixture",
            }
        ),
        encoding="utf-8",
    )
    return TEST_MODEL_DIR


def _seed_prediction_households(db) -> None:
    """Household 4 has hourly readings, household 5 only daily granularity."""
    from sqlalchemy import select

    aggregate = db.scalar(
        select(Appliance).where(Appliance.name == "Aggregate")
    )
    if aggregate is None:
        aggregate = Appliance(name="Aggregate")
        db.add(aggregate)
        db.flush()

    db.add(Household(id=4, display_name="Hourly Home"))
    db.add(Household(id=5, display_name="Daily Home"))
    db.flush()

    hourly: list[EnergyReading] = []
    for month in (1, 2, 3):
        for day in range(1, 29):
            for hour in range(24):
                hourly.append(
                    EnergyReading(
                        household_id=4,
                        appliance_id=int(aggregate.id),
                        reading_date=f"2023-{month:02d}-{day:02d}",
                        reading_time=f"{hour:02d}:00",
                        energy_kwh=_diurnal_load(hour, month),
                        outdoor_temp_c=8.0,
                        season="Winter",
                        household_size=3,
                    )
                )
    db.add_all(hourly)

    daily: list[EnergyReading] = []
    for month in (1, 2, 3):
        for day in range(1, 29):
            daily.append(
                EnergyReading(
                    household_id=5,
                    appliance_id=int(aggregate.id),
                    reading_date=f"2023-{month:02d}-{day:02d}",
                    reading_time="00:00",
                    energy_kwh=12.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=2,
                )
            )
    db.add_all(daily)
    db.flush()


@pytest.fixture(scope="session", autouse=True)
def seeded_database(model_artifact: Path):
    with sqlite3.connect(TEST_DB) as connection:
        for schema_file in (BASE_DIR / "db" / "01_business.sql",):
            connection.executescript(schema_file.read_text(encoding="utf-8"))
        connection.commit()

    db = SessionLocal()
    try:
        admin = User(
            username="admin",
            password_hash=hash_password("admin123"),
            display_name="Administrator",
            role="admin",
            is_active=True,
        )
        demo1 = User(
            username="demo1",
            password_hash=hash_password("demo123"),
            display_name="Demo 1",
            role="user",
            is_active=True,
        )
        demo2 = User(
            username="demo2",
            password_hash=hash_password("demo123"),
            display_name="Demo 2",
            role="user",
            is_active=True,
        )
        db.add_all([admin, demo1, demo2])
        db.flush()
        import_csv(db, filename="mini.csv", raw_content=MINI_CSV)
        db.flush()
        for household_id in (1, 2):
            household = db.get(Household, household_id)
            household.owner_user_id = demo1.id
        household = db.get(Household, 3)
        household.owner_user_id = demo2.id
        _seed_prediction_households(db)
        db.commit()
    finally:
        db.close()

    yield
    engine.dispose()


@pytest.fixture(scope="session")
def client(seeded_database, model_artifact) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def demo_token(client: TestClient) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "demo1", "password": "demo123"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture(scope="session")
def admin_token(client: TestClient) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]
