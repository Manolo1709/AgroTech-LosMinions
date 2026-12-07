
from datetime import datetime, timedelta
import hashlib

from sqlmodel import Session, select

from agrotech import datos
from backend import config
from backend.access import visible_parcels
from backend.models import Alert, SensorData, User, utcnow
from backend.notifications import detect_offline


def test_dashboard_accepts_machine_api_key(client, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_READ", False)
    key = "agro-m2m-test-key"
    monkeypatch.setattr(config, "M2M_API_KEY_SHA256", hashlib.sha256(key.encode()).hexdigest())
    response = client.get("/api/dashboard", headers={"X-API-Key": key})
    assert response.status_code == 200, response.text
    assert response.json()["parcels"]


def test_dashboard_rejects_invalid_machine_api_key(client, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_READ", False)
    monkeypatch.setattr(config, "M2M_API_KEY_SHA256", hashlib.sha256(b"correct-key").hexdigest())
    response = client.get("/api/dashboard", headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 401


def test_dashboard_rejects_missing_machine_key_without_user_jwt(client, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_READ", False)
    monkeypatch.setattr(config, "M2M_API_KEY_SHA256", hashlib.sha256(b"configured-key").hexdigest())
    assert client.get("/api/dashboard").status_code == 401


def login(client, username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_private_parcels_permissions_sensor_and_incidents(client, engine, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_READ", False)
    assert client.get("/api/dashboard").status_code == 401
    admin = login(client, "admin", "admin123")
    for name in ("ana", "luis"):
        result = client.post("/api/users", headers=admin, json={"username": name, "password": "prueba-2026", "role": "tecnico" if name == "ana" else "agricultor"})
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

    photo = path + "/photo"
    image = {"jpeg": "/9j/4P/Z"}
    assert client.put(photo, headers=ana, json={"jpeg": "invalid!"}).status_code == 422
    upload = client.put(photo, headers=ana, json=image)
    assert upload.status_code == 200, upload.text
    assert client.get(photo, headers=ana).json() == image
    assert client.get(photo + "?format=image", headers=ana).headers["content-type"] == "image/jpeg"
    assert client.get(photo + "?format=image", headers=luis).status_code == 403
    assert client.get(photo, headers=luis).status_code == 403
    assert client.put(photo, headers=luis, json=image).status_code == 403
    summary = client.get("/api/dashboard", headers=ana).json()["parcels"][0]
    assert summary["photo_revision"] == upload.json()["revision"]

    luis_id = next(u["id"] for u in client.get("/api/users", headers=admin).json() if u["username"] == "luis")
    access = path + f"/access/{luis_id}"
    assert client.put(access, headers=admin, json={"edit_parcel": True}).status_code == 200
    assert client.patch(path, headers=luis, json={"location": "Granada"}).status_code == 200
    assert client.put(path + "/limits/temperatura", headers=luis, json={"threshold_high": 30}).status_code == 200

    group = path + "/limits/temperatura"
    assert client.put(group, headers=ana, json={"threshold_high": 30}).status_code == 200
    device = client.post("/api/device-codes", headers=admin, json={
        "sensor_id": "sensor01", "sensor_type": "temperatura", "unit": "°C", "expected_seconds": 5,
    }).json()
    claim = {"code": device["code"]}
    assert client.put(access, headers=admin, json={}).status_code == 200
    assert client.post(path + "/sensors/claim", headers=luis, json=claim).status_code == 403
    response = client.post(path + "/sensors/claim", headers=ana, json=claim)
    assert response.status_code == 201, response.text
    assert client.post(path + "/sensors/claim", headers=ana, json=claim).status_code == 404
    device_auth = login(client, device["device_username"], device["device_password"])
    reading = "/api/sensors/sensor01/data"
    assert client.post("/api/sensors/t001/data", headers=device_auth, json={"value": 35}).status_code == 403
    assert client.post(reading, headers=luis, json={"value": 35}).status_code == 403
    assert client.post(reading, headers=ana, json={"value": 25}).status_code == 201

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
    assert client.post(reading, headers=device_auth, json={
        "value": 25, "raw": {"battery_pct": 76, "rssi": -61},
    }).status_code == 201
    sensor = client.get("/api/dashboard", headers=ana).json()["parcels"][0]["sensors"][0]
    assert sensor["battery_pct"] == 76 and sensor["signal_dbm"] == -61
    assert client.get("/api/dashboard", headers=ana).json()["open_alerts"] == []
    history = client.get("/api/alerts", headers=ana).json()
    assert all(item["resolved"] for item in history)
    assert {item["type"] for item in history} == {"HIGH", "OFFLINE"}

    at = datetime.fromisoformat(alert["timestamp"].replace("Z", "+00:00"))
    after = at + timedelta(seconds=1)
    filters = {"parcel_id": pid, "kind": "HIGH", "from": at.isoformat(), "to": after.isoformat()}
    filtered = client.get("/api/alerts", headers=ana, params=filters)
    assert filtered.status_code == 200, filtered.text
    assert [item["id"] for item in filtered.json()] == [alert["id"]]
    assert client.get("/api/alerts", headers=luis, params=filters).json() == []
    assert client.get("/api/alerts", headers=ana, params={**filters, "parcel_id": 1}).json() == []
    assert client.get("/api/alerts", headers=ana, params={**filters, "from": after.isoformat()}).json() == []


def test_migration_preserves_existing_sensor_limits(tmp_path):
    from sqlalchemy import text
    from backend import db, organization
    from backend.models import Parcel, ParcelLimit, Sensor

    engine = db.make_engine("sqlite:///" + (tmp_path / "previous.db").as_posix())
    db.init_db(engine)
    with Session(engine) as session:
        session.add(User(username="admin", password_hash="x", role="admin"))
        holding = organization.default_holding(session)
        parcel = Parcel(name="Existente", holding_id=holding.id)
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

def test_new_parcel_tools_keep_access_and_diary_consistent(client, engine, monkeypatch):
    from backend import tiempo
    from backend.models import ScheduledIrrigation

    monkeypatch.setattr(config, "PUBLIC_READ", False)
    admin = login(client, "admin", "admin123")
    password = "prueba-2026"
    users = {}
    for username, role in (("cuidador", "tecnico"), ("campo", "agricultor"), ("otro", "tecnico")):
        created = client.post("/api/users", headers=admin, json={
            "username": username, "password": password, "role": role,
        })
        assert created.status_code == 201, created.text
        users[username] = created.json()["id"], login(client, username, password)
    writer_id, writer = users["cuidador"]
    viewer_id, viewer = users["campo"]
    _, outsider = users["otro"]
    for user_id in (writer_id, viewer_id):
        assert client.put(f"/api/parcels/1/access/{user_id}", headers=admin, json={}).status_code == 200

    changed = client.patch("/api/parcels/1", headers=admin, json={
        "zone": "Granada", "lat": 36.74, "lon": -3.65,
    })
    assert changed.status_code == 200 and changed.json()["zone"] == "Granada"
    position = client.patch("/api/sensors/hs001", headers=admin, json={"lat": 36.74, "lon": -3.65})
    assert position.status_code == 200 and position.json()["lat"] == 36.74
    mapped = client.get("/api/map", headers=viewer).json()["parcels"]
    assert [parcel["id"] for parcel in mapped] == [1]
    assert mapped[0]["zone"] == "Granada"
    assert any(sensor["lat"] == 36.74 for sensor in mapped[0]["sensors"])

    monkeypatch.setattr(tiempo, "semana", lambda _lat, _lon, days: [
        tiempo.DiaTiempo(fecha="2026-12-01", temp_max=15)
    ] * days)
    assert len(client.get("/api/parcels/1/weather?days=7", headers=viewer).json()) == 7
    series = client.get("/api/parcels/1/series?weather=false", headers=viewer)
    assert series.status_code == 200 and len(series.json()["series"]) >= 2
    for segment in ("log", "irrigations", "series", "weather"):
        assert client.get(f"/api/parcels/1/{segment}", headers=outsider).status_code == 403

    journal = "/api/parcels/1/log"
    note = {"kind": "nota", "text": "Poda"}
    assert client.post(journal, json=note, headers=viewer).status_code == 403
    assert client.post(journal, json=note, headers=writer).status_code == 201
    assert client.post(journal, json={"kind": "riego", "mm": 10}, headers=writer).status_code == 201
    assert client.get(journal, headers=viewer).json()[0]["title"] == "Riego de 10 mm"

    plans = "/api/parcels/1/irrigations"
    request = {"start": (utcnow() + timedelta(hours=1)).isoformat(), "mm": 8}
    plan = client.post(plans, json=request, headers=writer)
    assert plan.status_code == 201 and not plan.json()["due"]
    plan_id = plan.json()["id"]
    path = f"/api/irrigations/{plan_id}"
    assert client.delete(path, headers=outsider).status_code == 403
    with Session(engine) as session:
        row = session.get(ScheduledIrrigation, plan_id)
        row.start = utcnow() - timedelta(minutes=1)
        session.add(row)
        session.commit()
    assert client.get(plans, headers=viewer).json()[0]["due"]
    assert client.post(path + "/done", headers=writer, json={}).json()["status"] == "hecho"
    assert client.post(path + "/done", headers=writer, json={}).status_code == 409
    assert client.get(journal, headers=viewer).json()[0]["text"] == "Riego programado"
    cancel = client.post(plans, json=request, headers=writer).json()["id"]
    assert client.delete(f"/api/irrigations/{cancel}", headers=writer).status_code == 204
    assert any(item["status"] == "cancelado" for item in client.get(plans, headers=viewer).json())

    assert client.post("/api/alerts/ack-all", headers=viewer).status_code == 403
    assert client.post("/api/alerts/ack-all?parcel_id=1", headers=outsider).status_code == 403
    assert client.post("/api/alerts/ack-all?parcel_id=1", headers=writer).status_code == 200

    updated = client.patch(f"/api/users/{viewer_id}", headers=admin, json={"role": "tecnico", "password": "renovada-2026"})
    assert updated.status_code == 200 and updated.json()["role"] == "tecnico"
    assert client.post("/api/auth/login", json={"username": "campo", "password": "renovada-2026"}).status_code == 200
    assert client.delete(f"/api/users/{viewer_id}", headers=admin).status_code == 204
    admin_id = next(item["id"] for item in client.get("/api/users", headers=admin).json() if item["role"] == "admin")
    assert client.delete(f"/api/users/{admin_id}", headers=admin).status_code == 409


def test_admin_backup_is_a_valid_sqlite_snapshot(client, tmp_path, monkeypatch):
    import gzip
    import sqlite3

    database = tmp_path / "source.db"
    with sqlite3.connect(database) as sample:
        sample.execute("CREATE TABLE sample (value TEXT)")
        sample.execute("INSERT INTO sample VALUES ('tilth')")
    monkeypatch.setattr(config, "DATABASE_URL", f"sqlite:///{database.as_posix()}")
    monkeypatch.setattr(config, "BACKUP_DIR", str(tmp_path / "backups"))
    admin = login(client, "admin", "admin123")
    assert client.get("/api/backups").status_code == 401
    created = client.post("/api/backups", headers=admin)
    assert created.status_code == 201, created.text
    name = created.json()["name"]
    assert name.endswith(".db.gz")
    download = client.get(f"/api/backups/{name}", headers=admin)
    assert download.status_code == 200
    restored = tmp_path / "restored.db"
    restored.write_bytes(gzip.decompress(download.content))
    with sqlite3.connect(restored) as sample:
        assert sample.execute("SELECT value FROM sample").fetchone() == ("tilth",)
