from fastapi.testclient import TestClient


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def predict(client: TestClient, token: str, household_id: int, **extra) -> dict:
    payload = {"household_id": household_id, **extra}
    response = client.post(
        "/api/v1/ai/predict", json=payload, headers=auth_headers(token)
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_forecast_three_months_after_last_reading(
    client: TestClient, admin_token: str
) -> None:
    body = predict(client, admin_token, 4)

    assert body["anchor_month"] == "2023-03"
    assert body["last_reading_date"] == "2023-03-28"
    assert body["household_size"] == 3
    assert [month["period"] for month in body["months"]] == [
        "2023-04",
        "2023-05",
        "2023-06",
    ]
    assert [month["gap_months"] for month in body["months"]] == [1, 2, 3]
    # gap-aware level weights: 0.5, 0.35, 0.20 for gaps 1..3.
    for month, weight in zip(body["months"], (0.500, 0.350, 0.200), strict=True):
        assert f"w={weight:.3f}" in month["level_model"]

    for month in body["months"]:
        assert month["shape_basis"] == "observed"
        curve = month["average_daily_power_curve_kw"]
        assert len(curve) == 24
        assert all(value >= 0 for value in curve)
        assert abs(sum(curve) - month["daily_average_energy_kwh"]) < 0.01
        assert month["daily_average_energy_kwh"] > 0
        assert month["temperature_source"] == "builtin"
        assert month["monthly_energy_estimate_kwh"] == round(
            month["daily_average_energy_kwh"] * month["days_assumed"], 1
        )

    # The hourly household has a real diurnal shape, not a flat climatology.
    curve = body["months"][0]["average_daily_power_curve_kw"]
    assert max(curve) > min(curve) * 1.5
    # Builtin Loughborough normals: April is cooler than June.
    assert body["months"][0]["temperature_c"] < body["months"][2]["temperature_c"]

    assert len(body["history"]) == 3
    assert body["history"][-1]["period"] == "2023-03"
    assert body["location"] == "Loughborough, UK"


def test_daily_only_household_gets_no_24h_curve(
    client: TestClient, admin_token: str
) -> None:
    body = predict(client, admin_token, 5)
    for month in body["months"]:
        assert month["shape_basis"] == "unavailable"
        assert month["average_daily_power_curve_kw"] == []
        assert month["daily_average_energy_kwh"] > 0
    assert any("hourly" in warning for warning in body["warnings"])
    assert any("hourly" in warning for warning in body["warnings"])


def test_household_size_override_and_short_history(
    client: TestClient, admin_token: str
) -> None:
    default = predict(client, admin_token, 1)
    grown = predict(client, admin_token, 1, household_size=6)

    assert grown["household_size"] == 6
    assert default["household_size"] == 3
    # A larger household cannot predict less energy with this model.
    assert (
        grown["months"][0]["daily_average_energy_kwh"]
        > default["months"][0]["daily_average_energy_kwh"]
    )
    # Household 1 only has one month of readings.
    assert len(default["history"]) == 1
    assert default["warnings"]


def test_monthly_temperature_is_cached_and_deterministic(
    client: TestClient, admin_token: str
) -> None:
    first = predict(client, admin_token, 4)
    second = predict(client, admin_token, 4)
    assert [month["temperature_c"] for month in first["months"]] == [
        month["temperature_c"] for month in second["months"]
    ]
    for month in first["months"]:
        assert month["temperature_source"] in {"builtin", "local-reference"}


def test_prediction_requires_known_household(
    client: TestClient, admin_token: str
) -> None:
    missing = client.post(
        "/api/v1/ai/predict",
        json={"household_id": 98765},
        headers=auth_headers(admin_token),
    )
    assert missing.status_code == 403
    assert missing.json()["detail"]["code"] == "FORBIDDEN_HOUSEHOLD"
