from fastapi.testclient import TestClient


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_authentication_and_ownership(
    client: TestClient, demo_token: str
) -> None:
    me = client.get("/api/v1/auth/me", headers=auth_headers(demo_token))
    assert me.status_code == 200
    assert me.json()["username"] == "demo1"

    invalid = client.post(
        "/api/v1/auth/login",
        json={"username": "demo1", "password": "wrong"},
    )
    assert invalid.status_code == 401
    assert invalid.json()["detail"]["code"] == "AUTH_INVALID_CREDENTIALS"

    households = client.get(
        "/api/v1/households", headers=auth_headers(demo_token)
    )
    assert households.status_code == 200
    assert [item["household_id"] for item in households.json()["items"]] == [1, 2]
    assert "owner_user_id" not in households.json()["items"][0]

    forbidden = client.get(
        "/api/v1/households/3", headers=auth_headers(demo_token)
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "FORBIDDEN_HOUSEHOLD"


def test_consumption_series_and_validation(
    client: TestClient, demo_token: str
) -> None:
    response = client.get(
        "/api/v1/consumption/series",
        params=[("household_ids", 1), ("household_ids", 2)],
        headers=auth_headers(demo_token),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["granularity"] == "day"
    assert len(body["items"]) >= 2
    assert set(body["meta"]) == {
        "unit",
        "max_households",
        "excluded_appliance_ids",
    }

    too_many = client.get(
        "/api/v1/consumption/series",
        params=[("household_ids", value) for value in range(1, 7)],
        headers=auth_headers(demo_token),
    )
    assert too_many.status_code == 400
    assert too_many.json()["detail"]["code"] == "TOO_MANY_HOUSEHOLDS"

    filters = client.get(
        "/api/v1/consumption/series",
        params=[
            ("household_ids", 1),
            ("include_appliance_ids", 1),
            ("exclude_appliance_ids", 2),
        ],
        headers=auth_headers(demo_token),
    )
    assert filters.status_code == 400
    assert filters.json()["detail"]["code"] == "INVALID_APPLIANCE_FILTER"

    invalid_dates = client.get(
        "/api/v1/consumption/series",
        params={
            "household_ids": 1,
            "start_date": "2023-12-10",
            "end_date": "2023-12-01",
        },
        headers=auth_headers(demo_token),
    )
    assert invalid_dates.status_code == 400
    assert invalid_dates.json()["detail"]["code"] == "INVALID_DATE_RANGE"


def test_aggregate_is_not_double_counted(
    client: TestClient, admin_token: str
) -> None:
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import Appliance, EnergyReading, Household

    db = SessionLocal()
    try:
        identifiers = {
            name: int(appliance_id)
            for appliance_id, name in db.execute(
                select(Appliance.id, Appliance.name)
            ).all()
        }
        aggregate_id = identifiers["Aggregate"]
        fridge_id = identifiers["Fridge"]
        heater_id = identifiers["Heater"]

        db.add(Household(id=98, display_name="Aggregate Regression"))
        db.flush()
        db.add_all(
            [
                EnergyReading(
                    household_id=98,
                    appliance_id=aggregate_id,
                    reading_date="2024-01-01",
                    reading_time="00:00",
                    energy_kwh=10.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=98,
                    appliance_id=fridge_id,
                    reading_date="2024-01-01",
                    reading_time="00:00",
                    energy_kwh=4.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=98,
                    appliance_id=heater_id,
                    reading_date="2024-01-01",
                    reading_time="00:00",
                    energy_kwh=2.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=98,
                    appliance_id=aggregate_id,
                    reading_date="2024-01-02",
                    reading_time="00:00",
                    energy_kwh=12.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=98,
                    appliance_id=fridge_id,
                    reading_date="2024-01-02",
                    reading_time="00:00",
                    energy_kwh=5.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=98,
                    appliance_id=heater_id,
                    reading_date="2024-01-02",
                    reading_time="00:00",
                    energy_kwh=3.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
            ]
        )
        db.commit()

        common = {
            "household_ids": 98,
            "granularity": "year",
            "start_date": "2024-01-01",
            "end_date": "2024-12-31",
        }
        headers = auth_headers(admin_token)
        plain = client.get(
            "/api/v1/consumption/series", params=common, headers=headers
        )
        assert plain.status_code == 200
        assert plain.json()["items"][0]["kwh"] == 22.0

        excluded = client.get(
            "/api/v1/consumption/series",
            params={**common, "exclude_appliance_ids": fridge_id},
            headers=headers,
        )
        assert excluded.status_code == 200
        assert excluded.json()["items"][0]["kwh"] == 13.0

        included = client.get(
            "/api/v1/consumption/series",
            params={**common, "include_appliance_ids": fridge_id},
            headers=headers,
        )
        assert included.status_code == 200
        assert included.json()["items"][0]["kwh"] == 9.0

        breakdown = client.get(
            "/api/v1/consumption/breakdown",
            params={
                "household_id": 98,
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
            },
            headers=headers,
        )
        assert breakdown.status_code == 200
        assert breakdown.json()["total_kwh"] == 14.0
    finally:
        household = db.get(Household, 98)
        if household is not None:
            db.delete(household)
            db.commit()
        db.close()


def test_average_breakdown_and_report(
    client: TestClient, demo_token: str, admin_token: str
) -> None:
    average = client.get(
        "/api/v1/consumption/average",
        headers=auth_headers(demo_token),
    )
    assert average.status_code == 200
    assert average.json()["items"]
    # The average curve covers every household of the data source (5 in fixtures).
    assert average.json()["scope"] == "all"
    assert average.json()["items"][0]["expected_households"] == 5

    accessible_scope = client.get(
        "/api/v1/consumption/average",
        params={"scope": "accessible"},
        headers=auth_headers(demo_token),
    )
    assert accessible_scope.status_code == 200
    assert accessible_scope.json()["scope"] == "accessible"
    assert accessible_scope.json()["items"][0]["expected_households"] == 2

    admin_average = client.get(
        "/api/v1/consumption/average",
        params={"scope": "all"},
        headers=auth_headers(admin_token),
    )
    assert admin_average.status_code == 200
    assert admin_average.json()["items"][0]["expected_households"] == 5
    assert set(average.json()["meta"]) == {
        "unit",
        "excluded_appliance_ids",
    }

    breakdown = client.get(
        "/api/v1/consumption/breakdown",
        params={"household_id": 1},
        headers=auth_headers(demo_token),
    )
    assert breakdown.status_code == 200
    assert breakdown.json()["total_kwh"] > 0
    assert len(breakdown.json()["items"]) == 2
    assert breakdown.json()["household_id"] == 1
    assert breakdown.json()["household_ids"] == [1]

    breakdown_two = client.get(
        "/api/v1/consumption/breakdown",
        params={"household_id": 2},
        headers=auth_headers(demo_token),
    )
    assert breakdown_two.status_code == 200

    breakdown_multi = client.get(
        "/api/v1/consumption/breakdown",
        params=[("household_ids", 1), ("household_ids", 2)],
        headers=auth_headers(demo_token),
    )
    assert breakdown_multi.status_code == 200
    multi_body = breakdown_multi.json()
    assert multi_body["household_id"] is None
    assert multi_body["household_ids"] == [1, 2]
    assert multi_body["total_kwh"] == round(
        breakdown.json()["total_kwh"] + breakdown_two.json()["total_kwh"], 3
    )

    appliances = client.get(
        "/api/v1/appliances", headers=auth_headers(demo_token)
    )
    assert appliances.status_code == 200
    assert len(appliances.json()["items"]) == 2

    report = client.get(
        "/api/v1/reports/summary",
        params=[
            ("household_ids", 1),
            ("household_ids", 2),
            ("granularity", "month"),
            ("format", "csv"),
        ],
        headers=auth_headers(demo_token),
    )
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/csv")
    assert report.text.splitlines()[0].startswith("household_id,period")
    assert ",3.0," not in report.text


def test_model_info_and_prediction(
    client: TestClient, demo_token: str
) -> None:
    info = client.get(
        "/api/v1/ai/model", headers=auth_headers(demo_token)
    )
    assert info.status_code == 200
    model = info.json()
    assert model["version"] == "test-refit"
    assert "lag1" in model["features"]
    assert model["metrics"]["mae"] == 1.508
    assert abs(model["weights"]["prev"] - 0.4346) < 1e-9
    assert model["gap_start"] == 2

    prediction = client.post(
        "/api/v1/ai/predict",
        json={"household_id": 1},
        headers=auth_headers(demo_token),
    )
    assert prediction.status_code == 200
    body = prediction.json()
    assert body["household_id"] == 1
    assert body["anchor_month"] == "2023-12"
    assert body["last_reading_date"] == "2023-12-02"
    assert body["household_size"] == 3
    assert [month["period"] for month in body["months"]] == [
        "2024-01",
        "2024-02",
        "2024-03",
    ]
    assert len(body["months"]) == 3

    first = body["months"][0]
    assert first["days_assumed"] == 31
    assert first["gap_months"] == 1
    assert first["monthly_energy_estimate_kwh"] == round(
        first["daily_average_energy_kwh"] * 31, 1
    )
    # The mini CSV only has two reading times, so no hourly profile exists and
    # no 24h curve is produced.
    assert first["average_daily_power_curve_kw"] == []
    assert first["shape_basis"] == "unavailable"
    assert any("hourly" in warning for warning in body["warnings"])
    assert first["temperature_source"] == "builtin"
    assert -10 < first["temperature_c"] < 30

    forbidden = client.post(
        "/api/v1/ai/predict",
        json={"household_id": 3},
        headers=auth_headers(demo_token),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "FORBIDDEN_HOUSEHOLD"

    missing = client.post(
        "/api/v1/ai/predict",
        json={"household_id": 0},
        headers=auth_headers(demo_token),
    )
    assert missing.status_code == 422

    # The old batch endpoint is gone: prediction is per household now.
    batch = client.post(
        "/api/v1/ai/predict/batch",
        json={"items": [{"household_id": 1}]},
        headers=auth_headers(demo_token),
    )
    assert batch.status_code == 404


def test_monthly_history_prefers_aggregate() -> None:
    from app.database import SessionLocal
    from app.models import Appliance, EnergyReading, Household
    from app.services.consumption import household_monthly_energy_profile

    db = SessionLocal()
    try:
        from sqlalchemy import select

        aggregate = db.scalar(
            select(Appliance).where(Appliance.name == "Aggregate")
        )
        if aggregate is None:
            aggregate = Appliance(name="Aggregate")
            db.add(aggregate)
            db.flush()
        db.add(Household(id=99, display_name="Aggregate Test"))
        db.flush()
        db.add_all(
            [
                EnergyReading(
                    household_id=99,
                    appliance_id=int(aggregate.id),
                    reading_date="2024-01-01",
                    reading_time="00:00",
                    energy_kwh=10.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=99,
                    appliance_id=1,
                    reading_date="2024-01-01",
                    reading_time="00:00",
                    energy_kwh=4.0,
                    outdoor_temp_c=8.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=99,
                    appliance_id=int(aggregate.id),
                    reading_date="2024-01-02",
                    reading_time="00:00",
                    energy_kwh=12.0,
                    outdoor_temp_c=9.0,
                    season="Winter",
                    household_size=3,
                ),
                EnergyReading(
                    household_id=99,
                    appliance_id=1,
                    reading_date="2024-01-02",
                    reading_time="00:00",
                    energy_kwh=5.0,
                    outdoor_temp_c=9.0,
                    season="Winter",
                    household_size=3,
                ),
            ]
        )
        db.flush()

        result = household_monthly_energy_profile(db, 99)

        assert len(result) == 1
        assert result[0]["period"] == "2024-01"
        # Aggregate wins over the 4 + 5 kWh appliance rows.
        assert result[0]["total_kwh"] == 22.0
        assert result[0]["reading_days"] == 2
        assert result[0]["daily_energy_kwh"] == 11.0
        # A single reading time is not an hourly profile.
        assert result[0]["hourly_curve_kw"] is None
    finally:
        db.rollback()
        db.close()


def test_admin_management(
    client: TestClient, admin_token: str
) -> None:
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "pytest_user",
            "password": "pytest123",
            "display_name": "Pytest User",
            "role": "user",
        },
        headers=auth_headers(admin_token),
    )
    assert created.status_code == 201
    user_id = created.json()["id"]

    assigned = client.post(
        f"/api/v1/admin/users/{user_id}/households",
        json={"household_ids": [1, 2]},
        headers=auth_headers(admin_token),
    )
    assert assigned.status_code == 200
    assert assigned.json()["owned"] == [1, 2]

    users = client.get(
        "/api/v1/admin/users", headers=auth_headers(admin_token)
    )
    assert users.status_code == 200
    assert any(item["username"] == "pytest_user" for item in users.json()["items"])

    all_households = client.get(
        "/api/v1/households", headers=auth_headers(admin_token)
    )
    assert all_households.status_code == 200
    assert "owner_user_id" not in all_households.json()["items"][0]

    admin_households = client.get(
        "/api/v1/admin/households", headers=auth_headers(admin_token)
    )
    assert admin_households.status_code == 200
    assert "owner_user_id" in admin_households.json()["items"][0]


def test_admin_csv_import_creates_new_data_source(
    client: TestClient, admin_token: str
) -> None:
    csv_content = (
        "Home ID,Appliance Type,Energy Consumption (kWh),Time,Date,"
        "Outdoor Temperature (°C),Season,Household Size\n"
        "7,Fridge,1.1,12:00,2023-12-03,4.0,Winter,3\n"
    )
    imported = client.post(
        "/api/v1/admin/imports",
        files={"file": ("api-import.csv", csv_content, "text/csv")},
        data={"name": "API 导入源"},
        headers=auth_headers(admin_token),
    )
    assert imported.status_code == 200
    body = imported.json()
    assert body["import_id"] > 0
    assert body["status"] == "completed"
    assert body["inserted_rows"] == 1
    assert body["data_source"].startswith("api")
    assert body["data_source_name"] == "API 导入源"

    # The import must not leak into the data source it was uploaded from.
    # Batch ids are per database, so compare filenames instead of ids.
    history = client.get(
        "/api/v1/admin/imports",
        headers=auth_headers(admin_token),
    )
    assert history.status_code == 200
    assert all(
        item["filename"] != "api-import.csv"
        for item in history.json()["items"]
    )

    # The new database only knows the admin account.
    admin_login = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "admin123",
            "data_source": body["data_source"],
        },
    )
    assert admin_login.status_code == 200
    assert admin_login.json()["data_source"] == body["data_source"]

    new_token = admin_login.json()["access_token"]
    demo_login = client.post(
        "/api/v1/auth/login",
        json={
            "username": "demo1",
            "password": "demo123",
            "data_source": body["data_source"],
        },
    )
    assert demo_login.status_code == 401
    assert (
        demo_login.json()["detail"]["code"] == "AUTH_INVALID_CREDENTIALS"
    )

    # Data is isolated per source: only household 7 was imported here.
    new_households = client.get(
        "/api/v1/households", headers=auth_headers(new_token)
    )
    assert new_households.status_code == 200
    assert [item["household_id"] for item in new_households.json()["items"]] == [7]

    new_history = client.get(
        "/api/v1/admin/imports", headers=auth_headers(new_token)
    )
    assert new_history.status_code == 200
    assert [item["filename"] for item in new_history.json()["items"]] == [
        "api-import.csv"
    ]

    # Dry runs validate only and never create a source.
    dry = client.post(
        "/api/v1/admin/imports",
        files={"file": ("dry.csv", csv_content, "text/csv")},
        data={"dry_run": "true"},
        headers=auth_headers(admin_token),
    )
    assert dry.status_code == 200
    assert dry.json()["status"] == "dry_run"
    assert dry.json()["data_source"] is None


def test_dry_run_is_recorded_in_import_history(
    client: TestClient, admin_token: str
) -> None:
    csv_content = (
        "Home ID,Appliance Type,Energy Consumption (kWh),Time,Date,"
        "Outdoor Temperature (°C),Season,Household Size\n"
        "79,Fridge,1.5,00:00,2024-03-01,6.0,Winter,3\n"
    )
    dry = client.post(
        "/api/v1/admin/imports",
        files={"file": ("history-dry.csv", csv_content, "text/csv")},
        data={"dry_run": "true"},
        headers=auth_headers(admin_token),
    )
    assert dry.status_code == 200
    import_id = dry.json()["import_id"]
    assert dry.json()["status"] == "dry_run"

    history = client.get(
        "/api/v1/admin/imports", headers=auth_headers(admin_token)
    )
    assert history.status_code == 200
    entries = {item["import_id"]: item for item in history.json()["items"]}
    assert entries[import_id]["status"] == "dry_run"

    households = client.get(
        "/api/v1/households", headers=auth_headers(admin_token)
    )
    assert households.status_code == 200
    assert 79 not in [
        item["household_id"] for item in households.json()["items"]
    ]


def test_last_active_admin_is_protected(
    client: TestClient, admin_token: str
) -> None:
    response = client.patch(
        "/api/v1/admin/users/1",
        json={"is_active": False},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "LAST_ADMIN_PROTECTED"

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert login.status_code == 200

