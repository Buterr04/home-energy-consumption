from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median
from typing import Literal

from sqlalchemy import case, delete, func, insert, select
from sqlalchemy.orm import Session

from app.errors import APIError
from app.models import (
    Appliance,
    EnergyReading,
    Household,
    HouseholdProfile,
)

Granularity = Literal["day", "month", "year"]
VALID_GRANULARITIES = {"day", "month", "year"}


def _shift_month(value: date, delta: int) -> date:
    month_index = value.year * 12 + (value.month - 1) + delta
    return date(month_index // 12, month_index % 12 + 1, 1)


def resolve_date_range(
    db: Session,
    start_date: date | None,
    end_date: date | None,
    granularity: Granularity,
) -> tuple[date, date]:
    latest_text = db.scalar(select(func.max(EnergyReading.reading_date)))
    latest = date.fromisoformat(latest_text) if latest_text else date.today()

    if end_date is None:
        end_date = latest
    if start_date is None:
        if granularity == "day":
            start_date = end_date - timedelta(days=29)
        elif granularity == "month":
            start_date = _shift_month(date(end_date.year, end_date.month, 1), -11)
        else:
            start_date = date(end_date.year - 4, 1, 1)

    if start_date > end_date:
        raise APIError(
            400,
            "INVALID_DATE_RANGE",
            "start_date must be earlier than or equal to end_date.",
        )
    return start_date, end_date


def _period_expression_for(column, granularity: Granularity):
    if granularity == "day":
        return column
    if granularity == "month":
        return func.substr(column, 1, 7)
    return func.substr(column, 1, 4)


def _period_expression(granularity: Granularity):
    return _period_expression_for(EnergyReading.reading_date, granularity)


def _dedupe(values: list[int]) -> list[int]:
    return list(dict.fromkeys(values))


def _household_period_totals(
    db: Session,
    household_ids: list[int],
    start_date: date,
    end_date: date,
    granularity: Granularity,
    include_appliance_ids: list[int] | None = None,
    exclude_appliance_ids: list[int] | None = None,
) -> list[dict]:
    """Totals per household and period with one consistent rule.

    The whole-home ``Aggregate`` row is authoritative when it exists. An
    inclusion filter sums the selected components; an exclusion filter
    subtracts the excluded components from the whole-home total. Sources
    without an aggregate row fall back to the sum of their components.
    """
    ids = _dedupe(household_ids)
    if not ids:
        return []

    include_ids = _dedupe(include_appliance_ids or [])
    exclude_ids = _dedupe(exclude_appliance_ids or [])
    if include_ids and exclude_ids:
        raise APIError(
            400,
            "INVALID_APPLIANCE_FILTER",
            "include_appliance_ids and exclude_appliance_ids cannot be combined.",
        )

    aggregate_ids = list(aggregate_appliance_ids(db)) or [-1]
    is_aggregate = EnergyReading.appliance_id.in_(aggregate_ids)
    is_component = ~is_aggregate
    is_excluded = EnergyReading.appliance_id.in_(exclude_ids or [-1])
    is_included = EnergyReading.appliance_id.in_(include_ids or [-1])

    daily = (
        select(
            EnergyReading.household_id.label("household_id"),
            EnergyReading.reading_date.label("reading_date"),
            func.sum(
                case((is_aggregate, EnergyReading.energy_kwh), else_=0.0)
            ).label("aggregate_kwh"),
            func.sum(case((is_aggregate, 1), else_=0)).label(
                "aggregate_rows"
            ),
            func.sum(
                case((is_component, EnergyReading.energy_kwh), else_=0.0)
            ).label("component_kwh"),
            func.sum(case((is_component, 1), else_=0)).label(
                "component_rows"
            ),
            func.sum(
                case((is_excluded, EnergyReading.energy_kwh), else_=0.0)
            ).label("excluded_kwh"),
            func.sum(case((is_excluded, 1), else_=0)).label(
                "excluded_rows"
            ),
            func.sum(
                case((is_included, EnergyReading.energy_kwh), else_=0.0)
            ).label("included_kwh"),
            func.sum(case((is_included, 1), else_=0)).label(
                "included_rows"
            ),
        )
        .where(
            EnergyReading.household_id.in_(ids),
            EnergyReading.reading_date >= start_date.isoformat(),
            EnergyReading.reading_date <= end_date.isoformat(),
        )
        .group_by(EnergyReading.household_id, EnergyReading.reading_date)
        .subquery()
    )

    if include_ids:
        base_kwh = daily.c.included_kwh
        base_count = daily.c.included_rows
    elif exclude_ids:
        aggregate_filtered = (
            daily.c.aggregate_kwh - daily.c.excluded_kwh
        )
        component_filtered = (
            daily.c.component_kwh - daily.c.excluded_kwh
        )
        base_kwh = case(
            (daily.c.aggregate_rows > 0, aggregate_filtered),
            else_=component_filtered,
        )
        base_kwh = case((base_kwh < 0, 0.0), else_=base_kwh)
        aggregate_count = daily.c.aggregate_rows
        component_count = (
            daily.c.component_rows - daily.c.excluded_rows
        )
        base_count = case(
            (daily.c.aggregate_rows > 0, aggregate_count),
            else_=component_count,
        )
        base_count = case((base_count < 0, 0), else_=base_count)
    else:
        base_kwh = case(
            (daily.c.aggregate_rows > 0, daily.c.aggregate_kwh),
            else_=daily.c.component_kwh,
        )
        base_count = case(
            (daily.c.aggregate_rows > 0, daily.c.aggregate_rows),
            else_=daily.c.component_rows,
        )

    daily_totals = select(
        daily.c.household_id.label("household_id"),
        daily.c.reading_date.label("reading_date"),
        base_kwh.label("kwh"),
        base_count.label("reading_count"),
    ).subquery()
    period_expr = _period_expression_for(
        daily_totals.c.reading_date, granularity
    )
    rows = db.execute(
        select(
            daily_totals.c.household_id.label("household_id"),
            period_expr.label("period"),
            func.sum(daily_totals.c.kwh).label("kwh"),
            func.sum(daily_totals.c.reading_count).label("reading_count"),
        )
        .group_by(daily_totals.c.household_id, period_expr)
        .order_by(period_expr, daily_totals.c.household_id)
    ).all()
    return [
        {
            "household_id": int(row.household_id),
            "period": str(row.period),
            "kwh": float(row.kwh or 0),
            "reading_count": int(row.reading_count or 0),
        }
        for row in rows
    ]


def series_data(
    db: Session,
    household_ids: list[int],
    start_date: date,
    end_date: date,
    granularity: Granularity,
    include_appliance_ids: list[int] | None = None,
    exclude_appliance_ids: list[int] | None = None,
) -> list[dict]:
    ids = _dedupe(household_ids)
    if not ids:
        return []

    totals = _household_period_totals(
        db,
        ids,
        start_date,
        end_date,
        granularity,
        include_appliance_ids,
        exclude_appliance_ids,
    )

    names = dict(
        db.execute(
            select(Household.id, Household.display_name).where(
                Household.id.in_(ids)
            )
        ).all()
    )
    color_index = {household_id: index for index, household_id in enumerate(ids)}

    return [
        {
            "household_id": row["household_id"],
            "display_name": names.get(row["household_id"])
            or f"Home {row['household_id']}",
            "period": row["period"],
            "kwh": round(row["kwh"], 3),
            "reading_count": row["reading_count"],
            "color_index": color_index.get(row["household_id"], 0),
        }
        for row in totals
    ]


def average_data(
    db: Session,
    household_ids: list[int],
    start_date: date,
    end_date: date,
    granularity: Granularity,
    include_appliance_ids: list[int] | None = None,
    exclude_appliance_ids: list[int] | None = None,
) -> list[dict]:
    ids = _dedupe(household_ids)
    if not ids:
        return []

    totals = _household_period_totals(
        db,
        ids,
        start_date,
        end_date,
        granularity,
        include_appliance_ids,
        exclude_appliance_ids,
    )
    by_period: dict[str, list[float]] = {}
    for row in totals:
        by_period.setdefault(row["period"], []).append(row["kwh"])

    return [
        {
            "period": period,
            "avg_kwh": round(sum(values) / len(values), 3),
            "household_count": len(values),
            "expected_households": len(ids),
        }
        for period, values in by_period.items()
    ]


def breakdown_data(
    db: Session,
    household_ids: list[int],
    start_date: date,
    end_date: date,
) -> dict:
    rows = db.execute(
        select(
            Appliance.id.label("appliance_id"),
            Appliance.name.label("appliance_name"),
            func.sum(EnergyReading.energy_kwh).label("kwh"),
        )
        .join(Appliance, Appliance.id == EnergyReading.appliance_id)
        .where(
            EnergyReading.household_id.in_(household_ids),
            EnergyReading.reading_date >= start_date.isoformat(),
            EnergyReading.reading_date <= end_date.isoformat(),
        )
        .group_by(Appliance.id, Appliance.name)
        .order_by(func.sum(EnergyReading.energy_kwh).desc())
    ).all()

    # The Aggregate channel is the household total; counting it alongside the
    # individual loads would double count the donut.
    aggregate_ids = aggregate_appliance_ids(db)
    rows = [
        row for row in rows if int(row.appliance_id) not in aggregate_ids
    ]
    total = round(sum(float(row.kwh or 0) for row in rows), 3)
    items = [
        {
            "appliance_id": int(row.appliance_id),
            "appliance_name": row.appliance_name,
            "kwh": round(float(row.kwh or 0), 3),
            "share": round(float(row.kwh or 0) / total, 3) if total else 0.0,
        }
        for row in rows
    ]
    return {
        "household_id": household_ids[0] if len(household_ids) == 1 else None,
        "household_ids": household_ids,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total_kwh": total,
        "items": items,
    }


def aggregate_appliance_ids(db: Session) -> set[int]:
    """IDs of the ``Aggregate`` pseudo-appliance (a household total, not a load)."""
    return set(
        db.scalars(
            select(Appliance.id).where(
                func.lower(Appliance.name) == "aggregate"
            )
        )
    )


def household_monthly_energy_profile(
    db: Session,
    household_id: int,
    *,
    end_period: str | None = None,
    months: int = 36,
) -> list[dict]:
    """Monthly daily-average energy plus the 24h average power profile.

    Aggregate rows win over summed appliances per (month, hour), so a source
    that stores both ``Aggregate`` and per-appliance readings is not counted
    twice. ``hourly_curve_kw`` is ``None`` for months that only carry daily
    granularity (a single reading time per day).
    """
    aggregate_ids = aggregate_appliance_ids(db)
    hour_expression = func.substr(EnergyReading.reading_time, 1, 2)
    stmt = (
        select(
            EnergyReading.reading_date.label("reading_date"),
            hour_expression.label("hour"),
            EnergyReading.appliance_id.label("appliance_id"),
            func.sum(EnergyReading.energy_kwh).label("kwh"),
        )
        .where(EnergyReading.household_id == household_id)
        .group_by(
            EnergyReading.reading_date,
            hour_expression,
            EnergyReading.appliance_id,
        )
    )
    if end_period:
        stmt = stmt.where(EnergyReading.reading_date <= f"{end_period}-31")
    rows = db.execute(stmt).all()

    months_map: dict[str, dict] = {}
    for row in rows:
        period = str(row.reading_date)[:7]
        month = months_map.setdefault(
            period, {"days": set(), "hours": {}, "hours_seen": set()}
        )
        month["days"].add(str(row.reading_date))
        try:
            hour = int(row.hour)
        except (TypeError, ValueError):
            hour = 0
        hour = max(0, min(23, hour))
        bucket = month["hours"].setdefault(
            hour,
            {
                "aggregate": 0.0,
                "component": 0.0,
                "has_aggregate": False,
            },
        )
        if int(row.appliance_id) in aggregate_ids:
            bucket["aggregate"] += float(row.kwh or 0)
            bucket["has_aggregate"] = True
        else:
            bucket["component"] += float(row.kwh or 0)
        month["hours_seen"].add(hour)

    result: list[dict] = []
    for period in sorted(months_map)[-months:]:
        month = months_map[period]
        days = max(1, len(month["days"]))
        total_kwh = 0.0
        curve = [0.0] * 24
        for hour, bucket in month["hours"].items():
            value = (
                bucket["aggregate"]
                if bucket["has_aggregate"]
                else bucket["component"]
            )
            curve[hour] += value
            total_kwh += value
        hourly = len(month["hours_seen"]) >= 12
        result.append(
            {
                "period": period,
                "total_kwh": round(total_kwh, 4),
                "reading_days": days,
                "daily_energy_kwh": round(total_kwh / days, 4),
                "hourly_curve_kw": (
                    [round(value / days, 5) for value in curve]
                    if hourly
                    else None
                ),
            }
        )
    return result


def _household_stats(
    db: Session, household_ids: list[int] | None = None
) -> dict[int, dict]:
    ids_stmt = select(Household.id)
    if household_ids is not None:
        if not household_ids:
            return {}
        ids_stmt = ids_stmt.where(Household.id.in_(household_ids))
    ids = list(db.scalars(ids_stmt.order_by(Household.id)).all())
    if not ids:
        return {}

    reading_counts = dict(
        db.execute(
            select(
                EnergyReading.household_id,
                func.count(EnergyReading.id),
            )
            .where(EnergyReading.household_id.in_(ids))
            .group_by(EnergyReading.household_id)
        ).all()
    )
    bounds = {
        int(row.household_id): row
        for row in db.execute(
            select(
                EnergyReading.household_id.label("household_id"),
                func.min(EnergyReading.reading_date).label("first_date"),
                func.max(EnergyReading.reading_date).label("last_date"),
            )
            .where(EnergyReading.household_id.in_(ids))
            .group_by(EnergyReading.household_id)
        ).all()
    }
    dated = [
        row
        for row in bounds.values()
        if row.first_date is not None and row.last_date is not None
    ]
    daily_totals: list[dict] = []
    if dated:
        start_date = date.fromisoformat(
            min(str(row.first_date) for row in dated)
        )
        end_date = date.fromisoformat(
            max(str(row.last_date) for row in dated)
        )
        daily_totals = _household_period_totals(
            db, ids, start_date, end_date, "day"
        )

    total_kwh: dict[int, float] = defaultdict(float)
    day_counts: dict[int, int] = defaultdict(int)
    for row in daily_totals:
        household_id = int(row["household_id"])
        total_kwh[household_id] += float(row["kwh"])
        day_counts[household_id] += 1

    daily_environment = (
        select(
            EnergyReading.household_id.label("household_id"),
            EnergyReading.reading_date.label("reading_date"),
            func.max(EnergyReading.outdoor_temp_c).label("outdoor_temp_c"),
            func.max(EnergyReading.household_size).label("household_size"),
        )
        .where(EnergyReading.household_id.in_(ids))
        .group_by(EnergyReading.household_id, EnergyReading.reading_date)
        .subquery()
    )
    avg_temps = dict(
        db.execute(
            select(
                daily_environment.c.household_id,
                func.avg(daily_environment.c.outdoor_temp_c),
            ).group_by(daily_environment.c.household_id)
        ).all()
    )

    sizes: dict[int, list[int]] = defaultdict(list)
    for household_id, size in db.execute(
        select(
            daily_environment.c.household_id,
            daily_environment.c.household_size,
        ).order_by(
            daily_environment.c.household_id,
            daily_environment.c.household_size,
        )
    ):
        sizes[int(household_id)].append(int(size))

    result: dict[int, dict] = {}
    for household_id in ids:
        bound = bounds.get(household_id)
        size_values = sizes.get(household_id, [])
        size_median = float(median(size_values)) if size_values else None
        size_mode = Counter(size_values).most_common(1)[0][0] if size_values else None
        day_count = day_counts.get(household_id, 0)
        avg_daily = (
            total_kwh.get(household_id, 0.0) / day_count
            if day_count
            else None
        )
        avg_temp = avg_temps.get(household_id)
        result[household_id] = {
            "size_median": round(size_median, 2) if size_median is not None else None,
            "size_mode": size_mode,
            "avg_temp_c": round(float(avg_temp), 2)
            if avg_temp is not None
            else None,
            "avg_daily_kwh": round(avg_daily, 3) if avg_daily is not None else None,
            "reading_count": int(reading_counts.get(household_id, 0)),
            "first_date": (
                str(bound.first_date)
                if bound is not None and bound.first_date
                else None
            ),
            "last_date": (
                str(bound.last_date)
                if bound is not None and bound.last_date
                else None
            ),
        }
    return result


def household_summaries(
    db: Session, household_ids: list[int] | None = None
) -> dict[int, dict]:
    rows = db.execute(
        select(Household.id, Household.display_name, Household.owner_user_id)
        .order_by(Household.id)
    ).all()
    requested = set(household_ids) if household_ids is not None else None
    household_rows = [
        row for row in rows if requested is None or row.id in requested
    ]
    stats = _household_stats(db, [row.id for row in household_rows])

    return {
        int(row.id): {
            "household_id": int(row.id),
            "display_name": row.display_name or f"Home {row.id}",
            "size_median": stats.get(row.id, {}).get("size_median"),
            "avg_temp_c": stats.get(row.id, {}).get("avg_temp_c"),
            "avg_daily_kwh": stats.get(row.id, {}).get("avg_daily_kwh"),
            "reading_count": stats.get(row.id, {}).get("reading_count", 0),
            "first_date": stats.get(row.id, {}).get("first_date"),
            "last_date": stats.get(row.id, {}).get("last_date"),
            "owner_user_id": row.owner_user_id,
        }
        for row in household_rows
    }


def refresh_household_profiles(
    db: Session, household_ids: list[int] | None = None
) -> None:
    stats = _household_stats(db, household_ids)
    ids = list(stats)
    if not ids:
        return

    db.execute(
        delete(HouseholdProfile).where(HouseholdProfile.household_id.in_(ids))
    )
    db.execute(
        insert(HouseholdProfile),
        [
            {
                "household_id": household_id,
                "size_median": value["size_median"],
                "size_mode": value["size_mode"],
                "avg_temp_c": value["avg_temp_c"],
                "avg_daily_kwh": value["avg_daily_kwh"],
                "reading_count": value["reading_count"],
                "first_date": value["first_date"],
                "last_date": value["last_date"],
            }
            for household_id, value in stats.items()
        ],
    )


def report_rows(
    db: Session,
    household_ids: list[int],
    start_date: date,
    end_date: date,
    granularity: Literal["month", "year"],
    include_appliance_ids: list[int] | None = None,
    exclude_appliance_ids: list[int] | None = None,
) -> list[dict]:
    series = series_data(
        db,
        household_ids,
        start_date,
        end_date,
        granularity,
        include_appliance_ids,
        exclude_appliance_ids,
    )

    period_expr = _period_expression(granularity)
    size_stmt = (
        select(
            EnergyReading.household_id.label("household_id"),
            period_expr.label("period"),
            EnergyReading.household_size.label("household_size"),
        )
        .where(
            EnergyReading.household_id.in_(_dedupe(household_ids)),
            EnergyReading.reading_date >= start_date.isoformat(),
            EnergyReading.reading_date <= end_date.isoformat(),
        )
    )
    if include_appliance_ids:
        size_stmt = size_stmt.where(
            EnergyReading.appliance_id.in_(_dedupe(include_appliance_ids))
        )
    elif exclude_appliance_ids:
        size_stmt = size_stmt.where(
            EnergyReading.appliance_id.not_in(_dedupe(exclude_appliance_ids))
        )

    sizes: dict[tuple[int, str], list[int]] = defaultdict(list)
    for row in db.execute(size_stmt).all():
        sizes[(int(row.household_id), str(row.period))].append(
            int(row.household_size)
        )

    result = []
    for item in series:
        key = (item["household_id"], item["period"])
        size_values = sizes.get(key, [])
        size_median = float(median(size_values)) if size_values else None
        if size_median is not None and size_median.is_integer():
            size_median = int(size_median)
        per_resident = (
            round(item["kwh"] / size_median, 2)
            if size_median not in (None, 0)
            else None
        )
        result.append(
            {
                "household_id": item["household_id"],
                "period": item["period"],
                "total_kwh": item["kwh"],
                "household_size_median": size_median,
                "kwh_per_resident": per_resident,
            }
        )
    return result


def household_avg_daily_kwh(db: Session, household_id: int) -> float | None:
    profile = db.get(HouseholdProfile, household_id)
    if profile is not None and profile.avg_daily_kwh is not None:
        return float(profile.avg_daily_kwh)

    row = db.execute(
        select(
            func.sum(EnergyReading.energy_kwh).label("total"),
            func.count(func.distinct(EnergyReading.reading_date)).label("days"),
        ).where(EnergyReading.household_id == household_id)
    ).one()
    if not row.days:
        return None
    return float(row.total or 0) / int(row.days)
