import hashlib

from sqlmodel import Session, select

from backend import config
from backend.models import Holding, Parcel, SensorData
from simulator.sensores import parse_line


def test_parse_arduino_line():
    assert parse_line("23.5,61.0,720") == (23.5, 61.0, 720.0)
    assert parse_line("ready") is None
    assert parse_line("23.5,101,720") is None


def test_m2m_arduino_route_writes_only_to_real_data_parcel(client, engine, monkeypatch):
    key = "arduino-m2m-test"
    monkeypatch.setattr(config, "M2M_API_KEY_SHA256", hashlib.sha256(key.encode()).hexdigest())
    with Session(engine) as session:
        holding = session.exec(select(Holding)).one()
        session.add(Parcel(id=90, name=" Datos-Reales ", holding_id=holding.id))
        session.commit()

    response = client.post("/api/m2m/arduino/readings", headers={"X-API-Key": key}, json={
        "parcel_id": 90, "temperature_c": 23.5, "humidity_percent": 61, "light_raw": 720,
    })
    assert response.status_code == 201, response.text
    assert len(response.json()["readings"]) == 3
    with Session(engine) as session:
        rows = session.exec(select(SensorData)).all()
        assert len(rows) == 3


def test_m2m_arduino_route_requires_key(client):
    response = client.post("/api/m2m/arduino/readings", json={
        "parcel_id": 90, "temperature_c": 23.5, "humidity_percent": 61, "light_raw": 720,
    })
    assert response.status_code == 401
