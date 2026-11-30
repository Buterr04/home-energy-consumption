"""Loughborough monthly mean temperature for the prediction feature.

Primary source is the Open-Meteo archive API (free, no key):

* a month that is already complete in the past  -> its observed monthly mean;
* a month in the future / not yet archived      -> climatological mean of the
  same calendar month over the last few complete years.

Every lookup is cached on disk. When the network is unavailable (or
``WEATHER_MODE=offline``) the service falls back to the bundled REFIT-era
Loughborough file, then to embedded climate normals. The response always
reports which source was used.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from app.config import get_settings

LOUGHBOROUGH_NAME = "Loughborough, UK"
LOUGHBOROUGH_LATITUDE = 52.7667
LOUGHBOROUGH_LONGITUDE = -1.2
LOUGHBOROUGH_TIMEZONE = "Europe/London"

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
ARCHIVE_LAG_DAYS = 7
CLIMATOLOGY_YEARS = 5
CLIMATOLOGY_TTL_SECONDS = 180 * 24 * 3600
REQUEST_TIMEOUT_SECONDS = 10
TOTAL_DEADLINE_SECONDS = 20
CACHE_VERSION = 1

# Loughborough monthly mean temperature (°C) from the bundled 2013-2015
# hourly Open-Meteo/ERA5 file; used when every network path fails.
BUILTIN_MONTHLY_MEAN_C = {
    1: 4.68,
    2: 4.69,
    3: 6.46,
    4: 9.26,
    5: 11.35,
    6: 14.22,
    7: 17.53,
    8: 16.02,
    9: 13.65,
    10: 11.84,
    11: 7.84,
    12: 6.82,
}

SOURCE_ARCHIVE = "open-meteo-archive"
SOURCE_CLIMATOLOGY = "open-meteo-climatology"
SOURCE_LOCAL = "local-reference"
SOURCE_BUILTIN = "builtin"

_lock = threading.Lock()
_local_climatology: dict[int, float] | None = None


def _settings():
    return get_settings()


def _cache_path() -> Path:
    path = Path(_settings().weather_cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _read_cache() -> dict:
    path = _cache_path()
    if not path.is_file():
        return {"version": CACHE_VERSION, "months": {}, "climatology": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": CACHE_VERSION, "months": {}, "climatology": {}}
    if not isinstance(payload, dict):
        return {"version": CACHE_VERSION, "months": {}, "climatology": {}}
    payload.setdefault("version", CACHE_VERSION)
    payload.setdefault("months", {})
    payload.setdefault("climatology", {})
    return payload


def _write_cache(payload: dict) -> None:
    path = _cache_path()
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(path)
    except OSError:
        return


def _month_bounds(year: int, month: int) -> tuple[str, str]:
    last_day = (date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)).day
    return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"


def _fetch_json(url: str, params: dict, timeout: float) -> dict:
    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(
        f"{url}?{query}",
        headers={"User-Agent": "watt-home-energy/0.1 (prediction feature)"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _monthly_mean(series: dict) -> float | None:
    values = [
        float(value)
        for value in series.get("temperature_2m_mean", [])
        if value is not None
    ]
    if not values:
        return None
    return sum(values) / len(values)


def _fetch_archive_month(year: int, month: int) -> float:
    start, end = _month_bounds(year, month)
    payload = _fetch_json(
        ARCHIVE_URL,
        {
            "latitude": LOUGHBOROUGH_LATITUDE,
            "longitude": LOUGHBOROUGH_LONGITUDE,
            "start_date": start,
            "end_date": end,
            "daily": "temperature_2m_mean",
            "timezone": LOUGHBOROUGH_TIMEZONE,
        },
        REQUEST_TIMEOUT_SECONDS,
    )
    mean = _monthly_mean(payload.get("daily") or {})
    if mean is None:
        raise ValueError("Open-Meteo returned no temperature values.")
    return mean


def _fetch_climatology(years: list[int]) -> dict[int, float]:
    """Per-month climatology from whole-year fetches (one request per year)."""
    deadline = time.monotonic() + TOTAL_DEADLINE_SECONDS
    totals: dict[int, float] = {}
    counts: dict[int, int] = {}
    for year in years:
        if time.monotonic() > deadline and totals:
            break
        try:
            payload = _fetch_json(
                ARCHIVE_URL,
                {
                    "latitude": LOUGHBOROUGH_LATITUDE,
                    "longitude": LOUGHBOROUGH_LONGITUDE,
                    "start_date": f"{year:04d}-01-01",
                    "end_date": f"{year:04d}-12-31",
                    "daily": "temperature_2m_mean",
                    "timezone": LOUGHBOROUGH_TIMEZONE,
                },
                REQUEST_TIMEOUT_SECONDS,
            )
        except (urllib.error.URLError, OSError, ValueError, TimeoutError):
            continue
        daily = payload.get("daily") or {}
        sums: dict[int, float] = {}
        sizes: dict[int, int] = {}
        for day, value in zip(
            daily.get("time") or [],
            daily.get("temperature_2m_mean") or [],
            strict=False,
        ):
            if value is None:
                continue
            month = int(str(day)[5:7])
            sums[month] = sums.get(month, 0.0) + float(value)
            sizes[month] = sizes.get(month, 0) + 1
        for month, total in sums.items():
            if sizes[month]:
                totals[month] = totals.get(month, 0.0) + total / sizes[month]
                counts[month] = counts.get(month, 0) + 1
    return {
        month: totals[month] / counts[month]
        for month in totals
        if counts.get(month)
    }


def _climatology_years(today: date) -> list[int]:
    last_complete = today.year - 1
    return [last_complete - offset for offset in range(CLIMATOLOGY_YEARS)][::-1]


def _local_reference_climatology() -> dict[int, float]:
    """Monthly means from the bundled REFIT-era Loughborough file."""
    global _local_climatology
    if _local_climatology is not None:
        return _local_climatology
    path = Path(_settings().weather_reference_path)
    result: dict[int, float] = {}
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            hourly = payload.get("hourly") or {}
            times = hourly.get("time") or []
            values = hourly.get("temperature_2m") or []
            sums: dict[int, float] = {}
            counts: dict[int, int] = {}
            for timestamp, value in zip(times, values, strict=False):
                if value is None:
                    continue
                month = int(str(timestamp)[5:7])
                sums[month] = sums.get(month, 0.0) + float(value)
                counts[month] = counts.get(month, 0) + 1
            result = {
                month: sums[month] / counts[month]
                for month in sums
                if counts.get(month)
            }
        except (OSError, ValueError, TypeError):
            result = {}
    _local_climatology = result
    return result


def _fallback(month: int) -> tuple[float, str]:
    local = _local_reference_climatology()
    if month in local:
        return round(local[month], 2), SOURCE_LOCAL
    return round(BUILTIN_MONTHLY_MEAN_C[month], 2), SOURCE_BUILTIN


def _entry_is_fresh(entry: dict, now: float) -> bool:
    if not entry or entry.get("temperature_c") is None:
        return False
    return now - float(entry.get("fetched_at") or 0) < CLIMATOLOGY_TTL_SECONDS


def _ensure_climatology(cache: dict, online: bool) -> None:
    """Fill the 12 monthly climatologies once (5 year-wide requests)."""
    now = time.time()
    missing = [
        month
        for month in range(1, 13)
        if not _entry_is_fresh(cache["climatology"].get(str(month)) or {}, now)
    ]
    if not missing:
        return

    if online:
        years = _climatology_years(date.today())
        values = _fetch_climatology(years)
        if values:
            for month, value in values.items():
                cache["climatology"][str(month)] = {
                    "temperature_c": round(value, 2),
                    "source": SOURCE_CLIMATOLOGY,
                    "years": years,
                    "fetched_at": now,
                }
            _write_cache(cache)
            remaining = [
                month
                for month in missing
                if not _entry_is_fresh(
                    cache["climatology"].get(str(month)) or {}, now
                )
            ]
            if not remaining:
                return

    for month in range(1, 13):
        if _entry_is_fresh(cache["climatology"].get(str(month)) or {}, now):
            continue
        value, source = _fallback(month)
        cache["climatology"][str(month)] = {
            "temperature_c": value,
            "source": source,
            "fetched_at": now,
        }
    _write_cache(cache)


def _climatology_for(month: int, cache: dict, online: bool) -> tuple[float, str]:
    _ensure_climatology(cache, online)
    entry = cache["climatology"].get(str(month)) or {}
    if entry.get("temperature_c") is None:
        value, source = _fallback(month)
        return value, source
    return round(float(entry["temperature_c"]), 2), (
        entry.get("source") or SOURCE_CLIMATOLOGY
    )


def month_temperature(period: str) -> dict:
    """Resolve one ``YYYY-MM`` period to a monthly mean temperature."""
    try:
        year, month = int(period[:4]), int(period[5:7])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid period: {period!r}") from exc
    if not 1 <= month <= 12:
        raise ValueError(f"Invalid period: {period!r}")

    online = _settings().weather_mode != "offline"
    with _lock:
        cache = _read_cache()
        cached = cache["months"].get(period)
        if cached and cached.get("temperature_c") is not None:
            return {
                "period": period,
                "temperature_c": round(float(cached["temperature_c"]), 2),
                "source": cached.get("source") or SOURCE_ARCHIVE,
            }

        today = date.today()
        month_end = date.fromisoformat(_month_bounds(year, month)[1])
        complete = month_end <= today - timedelta(days=ARCHIVE_LAG_DAYS)

        temperature: float | None = None
        source = SOURCE_CLIMATOLOGY
        if online and complete:
            try:
                temperature = _fetch_archive_month(year, month)
                source = SOURCE_ARCHIVE
            except (urllib.error.URLError, OSError, ValueError, TimeoutError):
                temperature = None

        if temperature is None:
            temperature, source = _climatology_for(month, cache, online)

        cache["months"][period] = {
            "temperature_c": round(temperature, 2),
            "source": source,
            "fetched_at": time.time(),
        }
        _write_cache(cache)
        return {
            "period": period,
            "temperature_c": round(temperature, 2),
            "source": source,
        }


def month_temperatures(periods: list[str]) -> dict[str, dict]:
    return {period: month_temperature(period) for period in periods}


def location() -> dict:
    return {
        "name": LOUGHBOROUGH_NAME,
        "latitude": LOUGHBOROUGH_LATITUDE,
        "longitude": LOUGHBOROUGH_LONGITUDE,
    }
