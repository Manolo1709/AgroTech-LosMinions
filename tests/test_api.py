# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import datetime

from simulator.model import SENSOR_PROFILES, simulated_value


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_login_ok_y_mal(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert r.json()["role"] == "admin"
    r = client.post("/api/auth/login", json={"username": "admin", "password": "mal"})
    assert r.status_code == 401


def test_parcelas_y_sensores(client):
    parcels = client.get("/api/parcels").json()
    assert [p["id"] for p in parcels] == [1, 2]
    assert parcels[0]["sensor_count"] == 4
    sensors = client.get("/api/parcels/1/sensors").json()
    assert {s["id"] for s in sensors} == {"t001", "hs001", "l001", "ha001"}
    t = next(s for s in sensors if s["id"] == "t001")
    assert t["unit"] == "ºC" and t["threshold_low"] == 5.0 and t["threshold_high"] == 35.0
    assert client.get("/api/parcels/99/sensors").status_code == 404


def test_post_dato_exige_token(client):
    r = client.post("/api/sensors/t001/data", json={"value": 20})
    assert r.status_code == 401


def test_post_y_get_dato_formato_bases(client, auth):
    r = client.post(
        "/api/sensors/t001/data",
        json={"value": 23.7, "timestamp": "2025-10-10T12:34:56Z", "raw": {"bat": 90}},
        headers=auth,
    )
    assert r.status_code == 201
    assert r.json()["alert"] is None
    data = client.get("/api/sensors/t001/data").json()
    # Mismo formato que el ejemplo de las bases técnicas.
    assert data == [
        {"sensor_id": "t001", "timestamp": "2025-10-10T12:34:56Z", "type": "temperatura", "value": 23.7, "unit": "ºC"}
    ]
    assert client.post("/api/sensors/nope/data", json={"value": 1}, headers=auth).status_code == 404


def test_filtros_from_to_limit(client, auth):
    for i, h in enumerate(range(8, 14)):
        client.post(
            "/api/sensors/hs001/data",
            json={"value": 30 + i, "timestamp": f"2026-11-19T{h:02d}:00:00Z"},
            headers=auth,
        )
    all_rows = client.get("/api/sensors/hs001/data").json()
    assert len(all_rows) == 6
    assert all_rows[0]["timestamp"] == "2026-11-19T13:00:00Z"  # más reciente primero
    rows = client.get(
        "/api/sensors/hs001/data", params={"from": "2026-11-19T09:00:00Z", "to": "2026-11-19T11:00:00Z"}
    ).json()
    assert [r["value"] for r in rows] == [33, 32, 31]
    assert len(client.get("/api/sensors/hs001/data", params={"limit": 2}).json()) == 2


def test_alertas_low_high_y_reconocer(client, auth):
    r = client.post("/api/sensors/t001/data", json={"value": 40}, headers=auth).json()
    assert r["alert"]["type"] == "HIGH" and r["alert"]["parcel_id"] == 1
    # Una segunda lectura alta no duplica la alerta abierta.
    assert client.post("/api/sensors/t001/data", json={"value": 41}, headers=auth).json()["alert"] is None
    r = client.post("/api/sensors/hs001/data", json={"value": 10}, headers=auth).json()
    assert r["alert"]["type"] == "LOW"

    open_alerts = client.get("/api/alerts", params={"acknowledged": False}).json()
    assert len(open_alerts) == 2
    aid = open_alerts[0]["id"]
    assert client.post(f"/api/alerts/{aid}/ack").status_code == 401
    assert client.post(f"/api/alerts/{aid}/ack", headers=auth).json()["acknowledged"] is True
    assert len(client.get("/api/alerts", params={"acknowledged": False}).json()) == 1


def test_dashboard(client, auth):
    client.post("/api/sensors/t001/data", json={"value": 22}, headers=auth)
    client.post("/api/sensors/hs001/data", json={"value": 5}, headers=auth)
    d = client.get("/api/dashboard").json()
    p1 = d["parcels"][0]
    by_id = {s["id"]: s for s in p1["sensors"]}
    assert by_id["t001"]["status"] == "OK" and by_id["t001"]["last"]["value"] == 22
    assert by_id["hs001"]["status"] == "LOW"
    assert by_id["l001"]["status"] == "SIN_DATOS"
    assert len(d["open_alerts"]) == 1


def test_websocket_recibe_lecturas(client, auth):
    with client.websocket_connect("/ws/parcels/1") as ws:
        assert ws.receive_json() == {"event": "hello", "parcel_id": 1}
        client.post("/api/sensors/t001/data", json={"value": 50}, headers=auth)
        msg = ws.receive_json()
        assert msg["event"] == "data"
        assert msg["data"]["sensor_id"] == "t001"
        assert msg["alert"]["type"] == "HIGH"


def test_simulador_valores_en_rango():
    t = datetime(2026, 7, 1, 15, 0)
    for kind, p in SENSOR_PROFILES.items():
        v = simulated_value(kind, t)
        assert p["min"] <= v <= p["max"]
    assert simulated_value("luminosidad", datetime(2026, 7, 1, 2, 0)) == 0
