"""Two-stage REFIT inference: monthly daily-average energy + 24h power curve.

This is a direct port of ``model_training/scripts/08_predict_final.py`` so the
API produces the same numbers as the reference script:

    stage-1  level = w*last_obs + (1-w)*History Ridge(L2)
             w = max(0, 0.5 - 0.15*(gap-1))
    stage-2  S_LR = normalize(w_prev*P + w_hist*H + w_clim*C)
             gap<=2 -> S_LR; gap>2 -> (1-lam)*S_LR + lam*(0.7H+0.3C)
             no history -> climatology C

The script builds a pandas DataFrame for stage-1; here the same values are
passed as a numpy row in the model's stored feature order, which yields
identical predictions.
"""

from __future__ import annotations

import calendar
import json
import threading
import warnings
from pathlib import Path

import numpy as np

from app.config import get_settings
from app.errors import APIError

HOURS = range(24)
MONTHS = range(1, 13)
STAGE1_FILENAME = "stage1_history_ridge.joblib"
STAGE2_FILENAME = "stage2_shared_lr_gapaware.joblib"
METADATA_FILENAME = "metadata.json"

# Fallback used only when metadata.json is missing the precomputed value.
DEFAULT_FALLBACK_DAILY_MEAN = 12.149365


def _normalize(values) -> np.ndarray:
    array = np.clip(np.asarray(values, dtype=float), 0.0, None)
    total = float(array.sum())
    if total > 0:
        return array / total
    return np.full(24, 1.0 / 24.0)


def _climatology(stage2: dict, month: int) -> np.ndarray:
    climatology = stage2["climatology"]
    entry = climatology.get(month)
    if entry is None:
        entry = climatology.get(str(month))
    if entry is None:
        raise APIError(
            503,
            "MODEL_NOT_READY",
            f"The shape model has no climatology for month {month}.",
        )
    return _normalize(entry)


class PredictionRegistry:
    def __init__(self) -> None:
        self._stage1: dict | None = None
        self._stage2: dict | None = None
        self._metadata: dict = {}
        self._load_error: str | None = None
        self._lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return self._stage1 is not None and self._stage2 is not None

    def load(self, model_dir: str | Path | None = None) -> bool:
        base = Path(model_dir or get_settings().prediction_model_dir)
        with self._lock:
            self._stage1 = None
            self._stage2 = None
            self._metadata = {}
            if not base.is_dir():
                self._load_error = f"Model directory was not found: {base}"
                return False
            try:
                import joblib

                stage1 = joblib.load(base / STAGE1_FILENAME)
                stage2 = joblib.load(base / STAGE2_FILENAME)
                self._validate_stage1(stage1)
                self._validate_stage2(stage2)
                metadata_path = base / METADATA_FILENAME
                metadata: dict = {}
                if metadata_path.exists():
                    metadata = json.loads(
                        metadata_path.read_text(encoding="utf-8")
                    )
                self._stage1 = stage1
                self._stage2 = stage2
                self._metadata = metadata
                self._load_error = None
                return True
            except Exception as exc:  # pragma: no cover - local artifact
                self._load_error = str(exc)
                return False

    @staticmethod
    def _validate_stage1(stage1: dict) -> None:
        if not isinstance(stage1, dict) or "model" not in stage1:
            raise ValueError(f"{STAGE1_FILENAME} has an invalid format.")
        features = stage1.get("features")
        if not isinstance(features, list) or len(features) < 3:
            raise ValueError(f"{STAGE1_FILENAME} has no feature list.")
        expected = {
            "Outdoor Temperature (°C)",
            "Household Size",
            "Month",
            "lag1",
            "lag12",
            "hist_mean",
            "has_lag1",
        }
        missing = expected.difference(features)
        if missing:
            raise ValueError(
                f"{STAGE1_FILENAME} is missing stage-1 features: "
                + ", ".join(sorted(missing))
            )

    @staticmethod
    def _validate_stage2(stage2: dict) -> None:
        if not isinstance(stage2, dict):
            raise ValueError(f"{STAGE2_FILENAME} has an invalid format.")
        for key in ("climatology", "weights", "fallback_weights"):
            if key not in stage2:
                raise ValueError(
                    f"{STAGE2_FILENAME} is missing '{key}'."
                )
        weights = stage2["weights"]
        for key in ("intercept", "prev", "hist_mean", "clim"):
            if key not in weights:
                raise ValueError(
                    f"{STAGE2_FILENAME} weights are missing '{key}'."
                )
        climatology = stage2["climatology"]
        if len(climatology) != 12:
            raise ValueError(
                f"{STAGE2_FILENAME} must hold 12 monthly climatologies."
            )
        for month in MONTHS:
            entry = climatology.get(month) or climatology.get(str(month))
            if entry is None or len(entry) != 24:
                raise ValueError(
                    f"{STAGE2_FILENAME} climatology for month {month} "
                    "must hold 24 hourly shares."
                )

    def _require_models(self) -> tuple[dict, dict]:
        if not self.ready:
            self.load()
        if not self.ready:
            message = self._load_error or "The prediction model is not ready."
            raise APIError(503, "MODEL_NOT_READY", message)
        return self._stage1, self._stage2  # type: ignore[return-value]

    @property
    def fallback_daily_mean(self) -> float:
        if not self.ready:
            self.load()
        value = self._metadata.get("fallback_daily_mean_kwh")
        try:
            return float(value)
        except (TypeError, ValueError):
            return DEFAULT_FALLBACK_DAILY_MEAN

    def info(self) -> dict:
        stage1, stage2 = self._require_models()
        metadata = self._metadata
        metrics = metadata.get("metrics") or {}
        settings = get_settings()
        return {
            "version": str(metadata.get("version") or settings.model_version),
            "trained_at": metadata.get("trained_at"),
            "target": metadata.get("target", "avg_daily_kwh"),
            "location": metadata.get("location", "Loughborough, UK"),
            "dataset": metadata.get("dataset"),
            "input_fields": metadata.get(
                "input_fields",
                [
                    "last_reading_date",
                    "household_size",
                    "monthly_temperature_c",
                ],
            ),
            "features": metadata.get("features", list(stage1.get("features", []))),
            "metrics": {
                "mae": metrics.get("mae"),
                "rmse": metrics.get("rmse"),
                "r2": metrics.get("r2"),
                "share_mae": metrics.get("share_mae"),
                "profile_rmse_kw": metrics.get("profile_rmse_kw"),
            },
            "training_rows": int(metadata.get("training_rows") or 0),
            "validation_rows": int(metadata.get("validation_rows") or 0),
            "level_model": str(
                metadata.get("level_model")
                or "Ridge(L2) + persistence blend"
            ),
            "shape_model": str(
                metadata.get("shape_model") or "Shared-weight LinearRegression"
            ),
            "gap_start": int(stage2.get("gap_start", 2)),
            "gap_decay": float(stage2.get("gap_decay", 3.0)),
            "weights": dict(stage2["weights"]),
            "notes": metadata.get("notes"),
        }

    def predict(
        self,
        *,
        target_period: str,
        temperature_c: float,
        household_size: int,
        history: list[dict],
    ) -> dict:
        """Mirror of ``predict()`` in 08_predict_final.py.

        ``history`` items are ``{"period": "YYYY-MM", "daily_energy_kwh": float,
        "hourly_curve_kw": list[float] | None}``. Months without an hourly
        curve still feed stage-1 but cannot feed the stage-2 blend.
        """
        stage1, stage2 = self._require_models()
        target_year, target_month = int(target_period[:4]), int(target_period[5:7])
        target_index = target_year * 12 + target_month - 1
        temp = float(temperature_c)
        size = int(household_size)

        rows: list[dict] = []
        for item in sorted(history, key=lambda entry: str(entry["period"])):
            period = str(item["period"])[:7]
            index = int(period[:4]) * 12 + int(period[5:7]) - 1
            if index >= target_index:
                continue
            rows.append(
                {
                    "index": index,
                    "daily": float(item["daily_energy_kwh"]),
                    "shape": (
                        _normalize(item["hourly_curve_kw"])
                        if item.get("hourly_curve_kw")
                        else None
                    ),
                }
            )

        climatology = _climatology(stage2, target_month)
        weights = stage2["weights"]
        fallback_weights = stage2["fallback_weights"]
        gap_start = int(stage2.get("gap_start", 2))
        gap_decay = float(stage2.get("gap_decay", 3.0))
        warnings_list: list[str] = []

        shape_rows = [row for row in rows if row["shape"] is not None]
        shape: np.ndarray | None = None

        if not rows:
            daily = self.fallback_daily_mean
            gap: int | None = None
            level_note = "global mean (no history)"
            shape_note = "not available (no history)"
            shape_basis = "unavailable"
            warnings_list.append(
                "The data source has no history before this month; only the "
                "monthly daily average can be predicted."
            )
        else:
            values = np.asarray([row["daily"] for row in rows], dtype=float)
            last_index = rows[-1]["index"]
            last_obs = float(values[-1])
            gap = target_index - last_index
            hist_mean = float(values.mean())

            previous = rows[-1]["daily"] if last_index == target_index - 1 else None
            lag1 = float(previous) if previous is not None else hist_mean
            has_lag1 = int(previous is not None)
            lag12_row = next(
                (row for row in rows if row["index"] == target_index - 12), None
            )
            lag12 = float(lag12_row["daily"]) if lag12_row else hist_mean

            feature_values = {
                "Outdoor Temperature (°C)": temp,
                "Household Size": float(size),
                "Month": float(target_month),
                "lag1": lag1,
                "lag12": lag12,
                "hist_mean": hist_mean,
                "has_lag1": float(has_lag1),
            }
            columns = list(stage1["features"])
            missing = [
                column for column in columns if column not in feature_values
            ]
            if missing:
                raise APIError(
                    503,
                    "MODEL_NOT_READY",
                    "The level model expects unknown features: "
                    + ", ".join(missing),
                )
            matrix = np.asarray(
                [[feature_values[column] for column in columns]], dtype=float
            )
            with warnings.catch_warnings():
                # The artifact was fitted on a named DataFrame; a bare array is
                # numerically identical but triggers a feature-name warning.
                warnings.simplefilter("ignore")
                model_level = float(stage1["model"].predict(matrix)[0])

            weight = max(0.0, 0.5 - 0.15 * (gap - 1))
            daily = weight * last_obs + (1.0 - weight) * model_level
            level_note = (
                f"w={weight:.3f}*last_obs + {1.0 - weight:.3f}*History Ridge"
            )

            if not shape_rows:
                # Without hour-resolved history there is no 24h shape to learn;
                # return no curve rather than a generic one.
                shape = None
                shape_note = "not available (no hourly history)"
                shape_basis = "unavailable"
                warnings_list.append(
                    "The data source has no hourly readings before this month; "
                    "no 24h power curve is produced."
                )
            else:
                prev_shape = shape_rows[-1]["shape"]
                hist_shape = _normalize(
                    np.vstack([row["shape"] for row in shape_rows]).mean(axis=0)
                )
                raw = (
                    float(weights["intercept"])
                    + float(weights["prev"]) * prev_shape
                    + float(weights["hist_mean"]) * hist_shape
                    + float(weights["clim"]) * climatology
                )
                shared = _normalize(raw)
                if gap <= gap_start:
                    shape = shared
                    shape_note = "Shared-weight LR"
                else:
                    lam = min(
                        1.0, (gap - gap_start) / gap_decay
                    )
                    fallback = _normalize(
                        float(fallback_weights["hist_mean"]) * hist_shape
                        + float(fallback_weights["clim"]) * climatology
                    )
                    shape = _normalize((1.0 - lam) * shared + lam * fallback)
                    shape_note = (
                        "Shared-weight LR + gap fallback "
                        f"(lambda={lam:.2f})"
                    )
                shape_basis = "observed"

        curve = shape * daily if shape is not None else None
        days = calendar.monthrange(target_year, target_month)[1]
        return {
            "target_year_month": target_period,
            "gap_months": gap,
            "daily_average_energy_kwh": round(float(daily), 3),
            "average_daily_power_curve_kw": (
                [round(float(value), 4) for value in curve]
                if curve is not None
                else []
            ),
            "monthly_energy_estimate_kwh": round(float(daily) * days, 1),
            "days_assumed": days,
            "level_model": level_note,
            "shape_model": shape_note,
            "shape_basis": shape_basis,
            "warnings": warnings_list,
        }


prediction_registry = PredictionRegistry()
