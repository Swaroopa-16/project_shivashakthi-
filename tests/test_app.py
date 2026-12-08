from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import email_service, main
from backend.db import Base, get_db
from backend.models import Employee


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(main, "OWNER_USERNAME", "test-owner")
    monkeypatch.setattr(main, "OWNER_PASSWORD", "owner-password-for-tests")
    monkeypatch.setattr(main, "EMPLOYEE_USERNAME", "test-employee")
    monkeypatch.setattr(main, "EMPLOYEE_PASSWORD", "employee-password-for-tests")
    monkeypatch.setattr(main, "SESSION_SECRET", "test-session-secret-must-be-at-least-32-chars")
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_session = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(main, "engine", test_engine)
    monkeypatch.setattr(main, "SessionLocal", test_session)

    def override_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_db
    with TestClient(main.app) as test_client:
        login = test_client.post("/api/auth/login", json={
            "username": "test-owner",
            "password": "owner-password-for-tests",
        })
        assert login.status_code == 200
        yield test_client
    main.app.dependency_overrides.clear()
    test_engine.dispose()


def new_order_payload() -> dict:
    return {
        "client_name": "Test Client",
        "client_email": "swaroopa.aids24@cmrit.ac.in",
        "client_phone": "+91 98765 43210",
        "site_address": "12, Kaggadasapura Main Road, Bengaluru - 560093",
        "category": "Steel Windows",
        "material_specs": "MS box section, powder coated",
        "dimensions": "1200 mm W × 1500 mm H",
        "quoted_amount": 24500,
        "estimated_completion_date": "2027-01-15",
        "warranty_start_date": "2027-01-15",
        "warranty_duration_months": 12,
    }


def expected_email_status() -> str:
    return (
        "sent"
        if email_service.SMTP_EMAIL and "".join(email_service.SMTP_APP_PASSWORD.split())
        else "dry_run"
    )


def test_seeded_orders_and_public_tracking_privacy(client: TestClient) -> None:
    orders = client.get("/api/orders").json()
    assert len(orders) == 4
    assert any(order["stage"] == "Completed" for order in orders)
    assert all(order["warranty_start_date"] and order["warranty_duration_months"] for order in orders)
    assert {order["category"] for order in orders} >= {
        "Rolling Shutters", "S.S. Works", "Collapsible Gates", "Steel Windows",
    }

    order = orders[0]
    tracking = client.get(f"/api/track/{order['tracking_token']}")
    assert tracking.status_code == 200
    assert tracking.json()["progress"]
    assert "client_email" not in tracking.json()
    assert "quoted_amount" not in tracking.json()
    assert client.get("/api/track/unknown-token").status_code == 404


def test_create_order_and_log_confirmation(client: TestClient) -> None:
    response = client.post("/api/orders", json=new_order_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["order"]["stage"] == "Order Confirmed & Measurement Scheduled"
    assert body["order"]["warranty_expiry_date"] == "2028-01-15"
    assert len(body["order"]["progress"]) == 1
    assert body["email_status"] == expected_email_status()
    assert body["order"]["email_notifications"][0]["status"] == expected_email_status()


def test_progress_is_sequential_immutable_and_emails_are_logged(client: TestClient) -> None:
    created = client.post("/api/orders", json=new_order_payload()).json()["order"]
    order_id = created["id"]

    skipped = client.post(
        f"/api/orders/{order_id}/progress",
        data={"stage": "Welding & Fabrication", "note": "Attempting to skip design."},
    )
    assert skipped.status_code == 409

    update = client.post(
        f"/api/orders/{order_id}/progress",
        data={"stage": "Design & Cutting", "note": "Measurements checked; cutting list approved."},
    )
    assert update.status_code == 200
    order = update.json()["order"]
    assert order["stage"] == "Design & Cutting"
    assert [item["stage"] for item in order["progress"]] == [
        "Order Confirmed & Measurement Scheduled", "Design & Cutting",
    ]
    assert order["progress"][-1]["note"] == "Measurements checked; cutting list approved."
    note_update = client.post(
        f"/api/orders/{order_id}/progress",
        data={"stage": "Design & Cutting", "note": "The cut pieces are labeled for assembly."},
    )
    assert note_update.status_code == 200
    order = note_update.json()["order"]
    assert order["progress"][-1]["note"] == "The cut pieces are labeled for assembly."
    assert len(order["email_notifications"]) == 3
    assert all(
        notification["status"] == expected_email_status()
        for notification in order["email_notifications"]
    )


def test_owner_can_edit_order_and_warranty_details(client: TestClient) -> None:
    created = client.post("/api/orders", json=new_order_payload()).json()["order"]
    payload = new_order_payload()
    payload.update({
        "client_name": "Updated Client",
        "category": "Doors",
        "quoted_amount": 31000,
        "warranty_start_date": "2027-02-28",
        "warranty_duration_months": 1,
    })

    updated = client.put(f"/api/orders/{created['id']}", json=payload)

    assert updated.status_code == 200
    assert updated.json()["client_name"] == "Updated Client"
    assert updated.json()["category"] == "Doors"
    assert updated.json()["quoted_amount"] == "31000"
    assert updated.json()["warranty_expiry_date"] == "2027-03-28"
    assert client.put("/api/orders/missing", json=payload).status_code == 404


def test_legacy_orders_receive_default_warranty_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    legacy_engine = create_engine("sqlite://")
    legacy_session = sessionmaker(bind=legacy_engine, autoflush=False, expire_on_commit=False)
    with legacy_engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TABLE orders (
                id VARCHAR(32) PRIMARY KEY,
                client_name VARCHAR(120) NOT NULL,
                client_email VARCHAR(254) NOT NULL,
                client_phone VARCHAR(32) NOT NULL,
                site_address VARCHAR(500) NOT NULL,
                category VARCHAR(60) NOT NULL,
                material_specs VARCHAR(500) NOT NULL,
                dimensions VARCHAR(300) NOT NULL,
                quoted_amount NUMERIC(12, 2) NOT NULL,
                estimated_completion_date DATE NOT NULL,
                stage VARCHAR(80) NOT NULL,
                tracking_token VARCHAR(64) NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO orders VALUES (
                'SSW-2025-0001', 'Legacy Client', 'legacy@example.com', '+91 98765 43210',
                '12, Bengaluru Main Road', 'Doors', 'Mild steel', '1000 x 2000 mm',
                10000, '2025-02-01', 'Completed', 'legacy-token',
                '2025-01-02 00:00:00', '2025-02-01 00:00:00'
            )
        """)
    monkeypatch.setattr(main, "engine", legacy_engine)
    monkeypatch.setattr(main, "SessionLocal", legacy_session)

    main._ensure_warranty_columns()

    with legacy_session() as db:
        order = db.get(main.Order, "SSW-2025-0001")
        assert order is not None
        assert order.warranty_start_date.isoformat() == "2025-01-02"
        assert order.warranty_duration_months == 12
    legacy_engine.dispose()


def test_authentication_and_role_permissions(client: TestClient) -> None:
    orders = client.get("/api/orders").json()
    completed = next(order for order in orders if order["stage"] == "Completed")
    active = next(order for order in orders if order["stage"] != "Completed")

    client.post("/api/auth/logout")
    invalid_login = client.post("/api/auth/login", json={
        "username": "test-employee",
        "password": "incorrect-password",
    })
    assert invalid_login.status_code == 401
    assert client.get("/api/orders").status_code == 401

    login = client.post("/api/auth/login", json={
        "username": "test-employee",
        "password": "employee-password-for-tests",
    })
    assert login.status_code == 200
    assert login.json()["role"] == "employee"
    assert "httponly" in login.headers["set-cookie"].lower()

    employee_orders = client.get("/api/orders").json()
    assert employee_orders
    assert all(order["stage"] != "Completed" for order in employee_orders)
    owner_only_fields = {
        "quoted_amount", "email_notifications", "client_email",
        "warranty_start_date", "warranty_duration_months", "warranty_expiry_date",
    }
    assert all(owner_only_fields.isdisjoint(order) for order in employee_orders)
    assert client.get(f"/api/orders/{completed['id']}").status_code == 404
    active_detail = client.get(f"/api/orders/{active['id']}").json()
    assert owner_only_fields.isdisjoint(active_detail)
    assert client.post("/api/orders", json=new_order_payload()).status_code == 403
    assert client.put(f"/api/orders/{active['id']}", json=new_order_payload()).status_code == 403
    next_stage = main.STAGES[main.STAGES.index(active["stage"]) + 1]
    progress = client.post(
        f"/api/orders/{active['id']}/progress",
        data={"stage": next_stage, "note": "Employee workshop update."},
    )
    assert progress.status_code == 200
    assert progress.json()["email_status"] == expected_email_status()
    assert owner_only_fields.isdisjoint(progress.json()["order"])
    assert client.post("/api/assistant", json={
        "mode": "ask",
        "message": "List active orders",
    }).status_code == 403
    assert client.post("/api/assistant", json={
        "mode": "measurements",
        "message": "2 windows, 1200 x 1500 mm, SS 304",
    }).status_code == 200
    assert client.get(f"/api/track/{completed['tracking_token']}").status_code == 200

    client.post("/api/auth/logout")
    assert client.get("/api/orders").status_code == 401


def test_management_routes_require_configured_session_secret(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "SESSION_SECRET", "")
    assert client.get("/api/orders").status_code == 503


def test_owner_can_create_employees_and_revoke_their_sessions(client: TestClient) -> None:
    payload = {
        "employee_name": "Workshop Employee",
        "username": "Shop.Worker",
        "password": "temporary-password-123",
    }
    created = client.post("/api/employees", json=payload)

    assert created.status_code == 201
    employee = created.json()
    assert employee["username"] == "shop.worker"
    assert employee["role"] == "employee"
    assert employee["is_active"] is True
    assert "password_hash" not in employee
    assert "temporary-password-123" not in created.text

    assert client.post("/api/employees", json=payload).status_code == 409
    assert client.post("/api/employees", json={**payload, "password": "short"}).status_code == 422
    listed = client.get("/api/employees")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert all("password_hash" not in item for item in listed.json())
    with main.SessionLocal() as db:
        stored = db.scalar(select(Employee).where(Employee.username == "shop.worker"))
        assert stored is not None
        assert stored.password_hash.startswith("$2")
        assert stored.password_hash != payload["password"]

    client.post("/api/auth/logout")
    employee_login = client.post("/api/auth/login", json={
        "username": "SHOP.WORKER",
        "password": payload["password"],
    })
    assert employee_login.status_code == 200
    assert employee_login.json()["role"] == "employee"
    employee_cookie = client.cookies.get("shiva_session")
    client.post("/api/auth/logout")

    owner_login = client.post("/api/auth/login", json={
        "username": "test-owner",
        "password": "owner-password-for-tests",
    })
    assert owner_login.status_code == 200
    owner_cookie = client.cookies.get("shiva_session")
    disabled = client.patch(f"/api/employees/{employee['id']}/toggle")
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False

    client.cookies.set("shiva_session", employee_cookie)
    assert client.get("/api/orders").status_code == 401
    client.cookies.set("shiva_session", owner_cookie)
    assert client.patch(f"/api/employees/{employee['id']}/toggle").json()["is_active"] is True
    client.cookies.set("shiva_session", employee_cookie)
    assert client.get("/api/orders").status_code == 401

    client.cookies.clear()
    login_again = client.post("/api/auth/login", json={
        "username": "shop.worker",
        "password": payload["password"],
    })
    assert login_again.status_code == 200
    assert client.get("/api/employees").status_code == 403


def test_assistant_mock_supports_measurements_and_order_queries(client: TestClient) -> None:
    measurements = client.post("/api/assistant", json={
        "mode": "measurements",
        "message": "3 steel windows, 1200 x 1500 mm, SS 304, 2 mm thick",
    }).json()
    assert measurements["provider"] == "mock"
    assert "1200 x 1500 mm" in measurements["answer"]

    query = client.post("/api/assistant", json={
        "mode": "ask",
        "message": "Which active orders are due in the next 14 days?",
    }).json()
    assert query["provider"] == "mock"
    assert "SSW-2026-" in query["answer"] or "no active orders" in query["answer"].lower()
