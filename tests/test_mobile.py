
from datetime import timedelta

from sqlmodel import Session, select

from agrotech import datos
from backend import config
from backend.access import visible_parcels
from backend.models import Alert, SensorData, User, utcnow
from backend.notifications import detect_offline


def login(client, username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_private_parcels_permissions_sensor_and_incidents(client, engine, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_READ", False)
    assert client.get("/api/dashboard").status_code == 401
    admin = login(client, "admin", "admin123")
    for name in ("ana", "luis"):
        result = client.post("/api/users", headers=admin, json={"username": name, "password": "prueba-2026"})
        assert result.status_code == 201, result.text
    ana = login(client, "ana", "prueba-2026")
    luis = login(client, "luis", "prueba-2026")
    polygon = [[36.73, -3.68], [36.74, -3.68], [36.74, -3.67]]
    parcel = client.post("/api/parcels", headers=ana, json={
        "name": "Olivar Norte", "area_ha": 3.2, "polygon": polygon,
        "photo_url": "https://example.test/olivar.jpg",
    }).json()
    summary = client.get("/api/dashboard", headers=ana).json()["parcels"][0]
    assert summary["area_ha"] == 3.2 and summary["polygon"] == polygon
    assert summary["photo_url"] == "https://example.test/olivar.jpg"
    pid = parcel["id"]
    path = f"/api/parcels/{pid}"
    assert client.patch(path, headers=ana, json={"photo_url": "http://example.test/olivar.jpg"}).status_code == 422
    cleared = client.patch(path, headers=ana, json={"photo_url": None})
    assert cleared.status_code == 200 and cleared.json()["photo_url"] is None
    assert client.get("/api/dashboard", headers=luis).json()["parcels"] == []
    with Session(engine) as session:
        user = session.exec(select(User).where(User.username == "ana")).one()
        assert {p["id"] for p in datos.tablero(session, visible=visible_parcels(session, user), user=user)["parcelas"]} == {str(pid)}
    assert client.get(path + "/sensors", headers=luis).status_code == 403

    luis_id = next(u["id"] for u in client.get("/api/users", headers=admin).json() if u["username"] == "luis")
    access = path + f"/access/{luis_id}"
    assert client.put(access, headers=admin, json={"edit_parcel": True}).status_code == 200
    assert client.patch(path, headers=luis, json={"location": "Granada"}).status_code == 200
    assert client.put(path + "/limits/temperatura", headers=luis, json={"threshold_high": 30}).status_code == 403

    group = path + "/limits/temperatura"
    assert client.put(group, headers=ana, json={"threshold_high": 30}).status_code == 200
    device = client.post("/api/device-codes", headers=admin, json={
        "sensor_id": "sensor01", "sensor_type": "temperatura", "unit": "°C", "expected_seconds": 5,
    }).json()
    claim = {"code": device["code"]}
    assert client.post(path + "/sensors/claim", headers=luis, json=claim).status_code == 403
    response = client.post(path + "/sensors/claim", headers=ana, json=claim)
    assert response.status_code == 201, response.text
    assert client.post(path + "/sensors/claim", headers=ana, json=claim).status_code == 404
    device_auth = login(client, device["device_username"], device["device_password"])
    reading = "/api/sensors/sensor01/data"
    assert client.post("/api/sensors/t001/data", headers=device_auth, json={"value": 35}).status_code == 403
    assert client.post(reading, headers=ana, json={"value": 35}).status_code == 403

    override = "/api/sensors/sensor01/limit"
    assert client.put(override, headers=ana, json={"enabled": True, "threshold_high": 40}).status_code == 200
    assert client.post(reading, headers=device_auth, json={"value": 35}).json()["alert"] is None
    assert client.put(override, headers=ana, json={"enabled": False}).status_code == 200
    alert = client.post(reading, headers=device_auth, json={"value": 35}).json()["alert"]
    assert alert["type"] == "HIGH"
    assert client.post(f"/api/alerts/{alert['id']}/ack", headers=ana).status_code == 200
    assert client.get("/api/dashboard", headers=ana).json()["open_alerts"] == []
    assert client.get("/api/dashboard", headers=luis).json()["open_alerts"][0]["id"] == alert["id"]
    assert client.post(reading, headers=device_auth, json={"value": 36}).json()["alert"] is None

    assert client.delete(access, headers=admin).status_code == 204
    assert client.get(reading, headers=luis).status_code == 403
    assert client.get("/api/dashboard", headers=luis).json()["open_alerts"] == []

    with Session(engine) as session:
        for row in session.exec(select(SensorData).where(SensorData.sensor_id == "sensor01")):
            row.timestamp = utcnow() - timedelta(minutes=1)
        session.commit()
        detect_offline(session)
        detect_offline(session)
        offline = session.exec(select(Alert).where(Alert.type == "OFFLINE")).all()
        assert len(offline) == 1
    assert client.post(reading, headers=device_auth, json={"value": 25}).status_code == 201
    assert client.get("/api/dashboard", headers=ana).json()["open_alerts"] == []
    history = client.get("/api/alerts", headers=ana).json()
    assert all(item["resolved"] for item in history)
    assert {item["type"] for item in history} == {"HIGH", "OFFLINE"}


def test_migration_preserves_existing_sensor_limits(tmp_path):
    from sqlalchemy import text
    from backend import db
    from backend.models import Parcel, ParcelLimit, Sensor

    engine = db.make_engine("sqlite:///" + (tmp_path / "previous.db").as_posix())
    db.init_db(engine)
    with Session(engine) as session:
        parcel = Parcel(name="Existente")
        session.add(parcel)
        session.flush()
        session.add_all([
            Sensor(id="first", parcel_id=parcel.id, type="temperatura", unit="°C", threshold_high=35),
            Sensor(id="second", parcel_id=parcel.id, type="temperatura", unit="°C", threshold_high=42),
        ])
        session.commit()
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE sensors DROP COLUMN limit_override"))
    db.init_db(engine)
    db.init_db(engine)
    with Session(engine) as session:
        assert session.get(ParcelLimit, (1, "temperatura")).threshold_high == 35
        first, second = session.get(Sensor, "first"), session.get(Sensor, "second")
        assert first.threshold_high == 35 and first.limit_override is False
        assert second.threshold_high == 42 and second.limit_override is True
