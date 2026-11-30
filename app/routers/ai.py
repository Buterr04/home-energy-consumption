from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import ensure_household_access, get_current_user
from app.errors import APIError
from app.models import EnergyReading, User
from app.schemas.ai import (
    ModelInfo,
    ModelMetrics,
    PredictHistoryPoint,
    PredictMonth,
    PredictRequest,
    PredictResponse,
)
from app.services import weather
from app.services.consumption import (
    household_monthly_energy_profile,
    household_summaries,
)
from app.services.prediction import prediction_registry

router = APIRouter(prefix="/ai", tags=["AI"])

FORECAST_MONTHS = 3
HISTORY_MONTHS = 36
RECENT_HISTORY_POINTS = 6


def _shift_period(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + month - 1 + delta
    return index // 12, index % 12 + 1


def _period(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def _default_household_size(
    db: Session, household_id: int, summary: dict
) -> int:
    median = summary.get("size_median")
    if median:
        return max(1, min(20, round(float(median))))
    latest = db.scalar(
        select(EnergyReading.household_size)
        .where(EnergyReading.household_id == household_id)
        .order_by(
            EnergyReading.reading_date.desc(), EnergyReading.reading_time.desc()
        )
        .limit(1)
    )
    if latest:
        return max(1, min(20, int(latest)))
    return 1


@router.get("/model", response_model=ModelInfo)
def model_info(
    _user: Annotated[User, Depends(get_current_user)],
) -> ModelInfo:
    info = prediction_registry.info()
    return ModelInfo(
        version=info["version"],
        trained_at=info.get("trained_at"),
        target=info.get("target", "avg_daily_kwh"),
        location=info.get("location", "Loughborough, UK"),
        dataset=info.get("dataset"),
        input_fields=info["input_fields"],
        features=info["features"],
        metrics=ModelMetrics(**info["metrics"]),
        training_rows=info.get("training_rows", 0),
        validation_rows=info.get("validation_rows", 0),
        level_model=info.get("level_model", ""),
        shape_model=info.get("shape_model", ""),
        gap_start=info.get("gap_start", 2),
        gap_decay=info.get("gap_decay", 3.0),
        weights=info.get("weights", {}),
        notes=info.get("notes"),
    )


@router.post("/predict", response_model=PredictResponse)
def predict(
    payload: PredictRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> PredictResponse:
    """Forecast the three months after a household's last reading.

    Temperatures come from the Loughborough monthly means resolved by the
    weather service; the model mirrors ``model_training/scripts/
    08_predict_final.py``.
    """
    ensure_household_access(db, user, [payload.household_id])
    summary = household_summaries(db, [payload.household_id]).get(
        payload.household_id
    )
    if summary is None:
        raise APIError(
            404, "HOUSEHOLD_NOT_FOUND", "The household does not exist."
        )

    last_date = summary.get("last_date")
    if not last_date:
        raise APIError(
            400,
            "NO_READINGS",
            "The household has no energy readings to forecast from.",
        )

    anchor_year = int(last_date[:4])
    anchor_month = int(last_date[5:7])
    anchor_period = _period(anchor_year, anchor_month)

    history = household_monthly_energy_profile(
        db,
        payload.household_id,
        end_period=anchor_period,
        months=HISTORY_MONTHS,
    )
    if not history:
        raise APIError(
            400,
            "NO_READINGS",
            "The household has no monthly energy history to forecast from.",
        )

    household_size = payload.household_size or _default_household_size(
        db, payload.household_id, summary
    )

    targets = [
        _period(*_shift_period(anchor_year, anchor_month, offset))
        for offset in range(1, FORECAST_MONTHS + 1)
    ]
    temperatures = weather.month_temperatures(targets)
    info = prediction_registry.info()

    months: list[PredictMonth] = []
    warnings: list[str] = []
    for period in targets:
        resolved = temperatures[period]
        result = prediction_registry.predict(
            target_period=period,
            temperature_c=resolved["temperature_c"],
            household_size=household_size,
            history=history,
        )
        warnings.extend(result.get("warnings") or [])
        months.append(
            PredictMonth(
                period=period,
                daily_average_energy_kwh=result["daily_average_energy_kwh"],
                monthly_energy_estimate_kwh=result[
                    "monthly_energy_estimate_kwh"
                ],
                days_assumed=result["days_assumed"],
                temperature_c=resolved["temperature_c"],
                temperature_source=resolved["source"],
                gap_months=result["gap_months"],
                average_daily_power_curve_kw=result[
                    "average_daily_power_curve_kw"
                ],
                level_model=result["level_model"],
                shape_model=result["shape_model"],
                shape_basis=result["shape_basis"],
            )
        )

    offline_sources = {
        month.temperature_source
        for month in months
        if month.temperature_source in {"local-reference", "builtin"}
    }
    if offline_sources:
        warnings.append(
            "Open-Meteo was unreachable; monthly temperatures came from the "
            "bundled Loughborough reference instead."
        )
    if summary.get("reading_count", 0) < 24:
        warnings.append(
            "The household has very few readings; the forecast is unreliable."
        )

    return PredictResponse(
        household_id=payload.household_id,
        display_name=summary["display_name"],
        household_size=household_size,
        anchor_month=anchor_period,
        last_reading_date=last_date,
        history=[
            PredictHistoryPoint(
                period=point["period"],
                daily_average_energy_kwh=point["daily_energy_kwh"],
                reading_days=point["reading_days"],
            )
            for point in history[-RECENT_HISTORY_POINTS:]
        ],
        months=months,
        location=info.get("location", "Loughborough, UK"),
        model_version=info["version"],
        warnings=list(dict.fromkeys(warnings)),
    )
