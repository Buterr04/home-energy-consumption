from fastapi.testclient import TestClient

MINI_CSV = (
    "Home ID,Appliance Type,Energy Consumption (kWh),Time,Date,"
    "Outdoor Temperature (°C),Season,Household Size\n"
    "42,Fridge,1.4,09:00,2024-01-05,6.0,Winter,2\n"
    "42,Heater,2.1,18:00,2024-01-05,6.0,Winter,2\n"
    "43,Oven,0.9,12:00,2024-01-06,8.0,Winter,4\n"
)


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_source(
    client: TestClient, admin_token: str, name: str
) -> dict:
    response = client.post(
        "/api/v1/admin/imports",
        files={"file": ("source.csv", MINI_CSV, "text/csv")},
        data={"name": name},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 200, response.text
    return response.json()


def _login(
    client: TestClient, username: str, password: str, data_source: str
) -> dict:
    return client.post(
        "/api/v1/auth/login",
        json={
            "username": username,
            "password": password,
            "data_source": data_source,
        },
    ).json()


def test_public_data_source_list_requires_no_token(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/datasources")
    assert response.status_code == 200
    items = response.json()["items"]
    assert items, "the default data source must always be listed"
    default = next(item for item in items if item["is_default"])
    assert default["id"] == "default"
    assert default["available"] is True
    assert default["household_count"] >= 3
    # Reading counts stay on the admin-only endpoint.
    assert "reading_count" not in default


def test_login_requires_an_existing_data_source(
    client: TestClient,
) -> None:
    missing = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "admin123",
            "data_source": "does-not-exist",
        },
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "DATASOURCE_NOT_FOUND"


def test_login_defaults_to_default_source_and_reports_it(
    client: TestClient,
) -> None:
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["data_source"] == "default"
    assert body["data_source_name"]

    me = client.get(
        "/api/v1/auth/me", headers=auth_headers(body["access_token"])
    )
    assert me.status_code == 200
    assert me.json()["data_source"] == "default"
    assert me.json()["data_source_name"] == body["data_source_name"]


def test_new_source_contains_only_admin(
    client: TestClient, admin_token: str
) -> None:
    created = _create_source(client, admin_token, "Only Admin Source")
    source_id = created["data_source"]

    admin = _login(client, "admin", "admin123", source_id)
    assert admin.get("access_token"), admin
    assert admin["data_source"] == source_id

    users = client.get(
        "/api/v1/admin/users",
        headers=auth_headers(admin["access_token"]),
    )
    assert users.status_code == 200
    assert [item["username"] for item in users.json()["items"]] == ["admin"]

    for username, password in (("demo1", "demo123"), ("demo2", "demo123")):
        denied = _login(client, username, password, source_id)
        assert "access_token" not in denied


def test_data_sources_are_isolated(
    client: TestClient, admin_token: str, demo_token: str
) -> None:
    created = _create_source(client, admin_token, "Isolated Source")
    source_id = created["data_source"]
    assert created["inserted_rows"] == 3

    source_admin = _login(client, "admin", "admin123", source_id)
    source_homes = client.get(
        "/api/v1/households",
        headers=auth_headers(source_admin["access_token"]),
    )
    assert source_homes.status_code == 200
    assert [
        item["household_id"] for item in source_homes.json()["items"]
    ] == [42, 43]

    # The same account on the default source keeps seeing its own data only.
    default_token = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    ).json()["access_token"]
    default_homes = client.get(
        "/api/v1/households", headers=auth_headers(default_token)
    )
    assert default_homes.status_code == 200
    default_ids = {
        item["household_id"] for item in default_homes.json()["items"]
    }
    assert default_ids.isdisjoint({42, 43})

    # A token issued for one source cannot read another source's households:
    # household 42 only exists in the imported source.
    cross = client.get(
        "/api/v1/households/42", headers=auth_headers(demo_token)
    )
    assert cross.status_code == 404


def test_source_ids_stay_unique_for_repeated_names(
    client: TestClient, admin_token: str
) -> None:
    first = _create_source(client, admin_token, "Repeat Name")
    second = _create_source(client, admin_token, "Repeat Name")
    assert first["data_source"] != second["data_source"]
    assert second["data_source"].startswith(first["data_source"])


def test_source_ids_are_slugified_or_timestamped(
    client: TestClient, admin_token: str
) -> None:
    latin = _create_source(client, admin_token, "Campus Demo")
    assert latin["data_source"] == "campus-demo"

    # Names without ASCII letters fall back to a timestamp instead of an
    # unreadable empty slug.
    cjk = _create_source(client, admin_token, "验证数据源")
    assert cjk["data_source"].startswith("ds-")


def test_token_for_missing_source_is_rejected(
    client: TestClient, admin_token: str
) -> None:
    from app.security import create_access_token

    ghost_token, _ = create_access_token(1, "admin", "ghost-source")
    response = client.get(
        "/api/v1/households", headers=auth_headers(ghost_token)
    )
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "DATASOURCE_UNAVAILABLE"


def test_csv_without_valid_rows_creates_nothing(
    client: TestClient, admin_token: str
) -> None:
    empty_csv = (
        "Home ID,Appliance Type,Energy Consumption (kWh),Time,Date,"
        "Outdoor Temperature (°C),Season,Household Size\n"
        "1,Fridge,not-a-number,10:00,2023-12-01,4.0,Winter,3\n"
    )
    before = len(client.get("/api/v1/datasources").json()["items"])
    response = client.post(
        "/api/v1/admin/imports",
        files={"file": ("broken.csv", empty_csv, "text/csv")},
        data={"name": "Broken Source"},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "IMPORT_EMPTY"
    assert len(client.get("/api/v1/datasources").json()["items"]) == before
    assert client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "admin123",
            "data_source": "broken-source",
        },
    ).status_code == 404


def test_admin_data_source_listing_includes_counts(
    client: TestClient, admin_token: str, demo_token: str
) -> None:
    listing = client.get(
        "/api/v1/admin/datasources", headers=auth_headers(admin_token)
    )
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert items[0]["is_default"] is True
    assert "reading_count" in items[0]
    assert any(item["created_by"] for item in items if not item["is_default"])

    forbidden = client.get(
        "/api/v1/admin/datasources", headers=auth_headers(demo_token)
    )
    assert forbidden.status_code == 403


def test_delete_data_source_removes_file_and_registry(
    client: TestClient, admin_token: str
) -> None:
    from app.services import datasources

    created = _create_source(client, admin_token, "Disposable Source")
    source_id = created["data_source"]
    source = datasources.get_source(source_id)
    assert source is not None and source.path.exists()

    deleted = client.delete(
        f"/api/v1/admin/datasources/{source_id}",
        headers=auth_headers(admin_token),
    )
    assert deleted.status_code == 204
    assert not source.path.exists()
    assert datasources.get_source(source_id) is None
    listed = client.get("/api/v1/datasources").json()["items"]
    assert all(item["id"] != source_id for item in listed)
    assert (
        client.post(
            "/api/v1/auth/login",
            json={
                "username": "admin",
                "password": "admin123",
                "data_source": source_id,
            },
        ).status_code
        == 404
    )

    missing = client.delete(
        "/api/v1/admin/datasources/nope",
        headers=auth_headers(admin_token),
    )
    assert missing.status_code == 404

    non_admin = client.delete(
        "/api/v1/admin/datasources/nope",
        headers=auth_headers(
            client.post(
                "/api/v1/auth/login",
                json={"username": "demo1", "password": "demo123"},
            ).json()["access_token"]
        ),
    )
    assert non_admin.status_code == 403


def test_cannot_delete_current_or_default_source(
    client: TestClient, admin_token: str
) -> None:
    # The admin token is bound to "default", so that is the in-use rejection.
    in_use = client.delete(
        "/api/v1/admin/datasources/default",
        headers=auth_headers(admin_token),
    )
    assert in_use.status_code == 400
    assert in_use.json()["detail"]["code"] == "DATASOURCE_IN_USE"

    created = _create_source(client, admin_token, "Default Guard")
    other_token = _login(client, "admin", "admin123", created["data_source"])[
        "access_token"
    ]
    protected = client.delete(
        "/api/v1/admin/datasources/default",
        headers=auth_headers(other_token),
    )
    assert protected.status_code == 400
    assert protected.json()["detail"]["code"] == "DATASOURCE_DEFAULT_PROTECTED"
