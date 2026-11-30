from typing import Literal

from pydantic import BaseModel, Field


class ModelMetrics(BaseModel):
    mae: float | None = None
    rmse: float | None = None
    r2: float | None = None
    share_mae: float | None = None
    profile_rmse_kw: float | None = None


class ModelInfo(BaseModel):
    version: str
    trained_at: str | None = None
    target: str = "avg_daily_kwh"
    location: str = "Loughborough, UK"
    dataset: str | None = None
    input_fields: list[str] = Field(default_factory=list)
    features: list[str] = Field(default_factory=list)
    metrics: ModelMetrics
    training_rows: int = 0
    validation_rows: int = 0
    level_model: str = "Ridge(L2) + persistence blend"
    shape_model: str = "Shared-weight LinearRegression"
    gap_start: int = 2
    gap_decay: float = 3.0
    weights: dict[str, float] = Field(default_factory=dict)
    notes: str | None = None


class PredictRequest(BaseModel):
    """Forecast from the household's last reading; only the home is required."""

    household_id: int = Field(ge=1)
    household_size: int | None = Field(default=None, ge=1, le=20)


class PredictHistoryPoint(BaseModel):
    period: str
    daily_average_energy_kwh: float
    reading_days: int


class PredictMonth(BaseModel):
    period: str
    daily_average_energy_kwh: float
    monthly_energy_estimate_kwh: float
    days_assumed: int
    temperature_c: float
    temperature_source: Literal[
        "open-meteo-archive",
        "open-meteo-climatology",
        "local-reference",
        "builtin",
    ]
    gap_months: int | None = None
    average_daily_power_curve_kw: list[float] = Field(default_factory=list)
    level_model: str = ""
    shape_model: str = ""
    shape_basis: Literal["observed", "unavailable"] = "observed"


class PredictResponse(BaseModel):
    household_id: int
    display_name: str
    household_size: int
    anchor_month: str | None = None
    last_reading_date: str | None = None
    history: list[PredictHistoryPoint] = Field(default_factory=list)
    months: list[PredictMonth] = Field(default_factory=list)
    location: str = "Loughborough, UK"
    model_version: str
    warnings: list[str] = Field(default_factory=list)
