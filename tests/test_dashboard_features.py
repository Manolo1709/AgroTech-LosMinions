
from datetime import timedelta

from sqlmodel import Session, select

from backend import config, notifications, riego, services
from backend.models import PushDevice, Sensor, User, utcnow


def test_irrigation_uses_fresh_reading_and_respects_access(client, engine, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_READ", False)

    def authenticate(name, password):
        result = client.post("/api/auth/login", json={"username": name, "password": password})
        return {"Authorization": "Bearer " + result.json()["access_token"]}

    admin = authenticate("admin", "admin123")
    user = client.post("/api/users", headers=admin, json={"username": "prueba", "password": "prueba-2026"})
    assert user.status_code == 201
    unassigned = authenticate("prueba", "prueba-2026")
    url = "/api/parcels/1/irrigation"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=unassigned).status_code == 403
    assert client.get(url, headers=admin).json()["decision"] == "sin_datos"

    monkeypatch.setattr(riego, "prevision", lambda *_: [
        riego.DiaPrevision(fecha="2026-11-30", et0_mm=3, lluvia_mm=9),
        riego.DiaPrevision(fecha="2026-12-01", et0_mm=3, lluvia_mm=2),
    ])
    with Session(engine) as session:
        sensor = session.get(Sensor, "hs001")
        services.add_reading(session, sensor, 26)
    response = client.get(url, headers=admin)
    assert response.status_code == 200
    assert response.json()["decision"] == "esperar_lluvia"
    assert response.json()["fuente"] == "open-meteo"


def test_push_routes_to_visible_parcel_and_does_not_repeat(engine, monkeypatch):
    import firebase_admin
    from firebase_admin import messaging

    deliveries = []
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", "fixture-no-credentials")
    monkeypatch.setattr(firebase_admin, "get_app", lambda: object())
    monkeypatch.setattr(messaging, "send", deliveries.append)
    with Session(engine) as session:
        admin = session.exec(select(User).where(User.username == "admin")).one()
        outsider = User(username="outsider", password_hash="fixture", role="agricultor")
        session.add(outsider)
        session.flush()
        session.add_all([PushDevice(token="admin-token", user_id=admin.id),
                         PushDevice(token="outside-token", user_id=outsider.id)])
        session.commit()
        sensor = session.get(Sensor, "t001")
        _, alert = services.add_reading(session, sensor, 50)
        assert alert is not None
        for _ in range(2):
            notifications.deliver(session, utcnow() - timedelta(minutes=10))
        assert len(deliveries) == 1
        assert deliveries[0].token == "admin-token"
        assert deliveries[0].data == {"tilth_parcel_id": "1", "tilth_alert_id": str(alert.id)}
