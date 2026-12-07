# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import datetime, timezone

from sqlmodel import Session, select

from backend import datos_reales
from backend.models import Holding, Parcel, Sensor, SensorData

AHORA = datetime(2026, 11, 30, 12, 30, tzinfo=timezone.utc)


def falso(lat, lon):
    horas = ["2026-11-30T10:00", "2026-11-30T11:00", "2026-11-30T12:00", "2026-11-30T13:00"]  # la última es futura
    return {"hourly": {
        "time": horas,
        "temperature_2m": [10.0, 11.0, 12.0, 13.0],
        "relative_humidity_2m": [80, 78, None, 70],
        "soil_moisture_3_to_9cm": [0.25, 0.26, 0.27, 0.28],
    }}


def test_crea_parcelas_y_sensores_una_sola_vez(engine):
    with Session(engine) as s:
        datos_reales.crear(s)
        datos_reales.crear(s)
        assert len(s.exec(select(Parcel).where(Parcel.id >= 101)).all()) == len(datos_reales.PARCELAS)
        assert len(s.exec(select(Sensor).where(Sensor.id.like("r10%"))).all()) == 3 * len(datos_reales.PARCELAS)
        assert "datos reales" in s.get(Parcel, 101).name
        assert "estimados" in s.get(Sensor, "r101s").description
        assert s.get(Parcel, 104).indoor_cover is True


def test_datos_de_ejemplo_respetan_ids_de_fincas_existentes(engine):
    with Session(engine) as session:
        holding_id = session.get(Parcel, 1).holding_id
        session.add(Parcel(id=101, holding_id=holding_id, name="Finca de produccion"))
        session.add(Sensor(id="r102s", parcel_id=1, type="humedad_suelo", unit="%"))
        session.commit()
        datos_reales.crear(session)
        assert not datos_reales.estado(session)["parcelas"][0]["existe"]
        datos_reales.actualizar(session, falso, AHORA)
        assert not session.exec(select(SensorData).where(SensorData.sensor_id == "r102s")).all()
        assert datos_reales.borrar(session) == len(datos_reales.PARCELAS) - 1
        assert session.get(Parcel, 101).name == "Finca de produccion"
        assert session.get(Sensor, "r102s").parcel_id == 1


def test_datos_de_ejemplo_respetan_la_explotacion(engine):
    with Session(engine) as session:
        datos_reales.crear(session)
        parcela = session.get(Parcel, 101)
        parcela.name = "Ejemplo renombrado"
        otra_explotacion = Holding(name="Otra explotacion")
        session.add(otra_explotacion)
        session.commit()
        assert datos_reales.estado(session)["parcelas"][0]["existe"]

        parcela.holding_id = otra_explotacion.id
        session.add(parcela)
        session.commit()
        assert not datos_reales.estado(session)["parcelas"][0]["existe"]
        datos_reales.actualizar(session, falso, AHORA)
        assert not session.exec(select(SensorData).where(SensorData.sensor_id == "r101t")).all()
        assert datos_reales.borrar(session) == len(datos_reales.PARCELAS) - 1
        assert session.get(Parcel, 101) is not None


def test_actualizar_guarda_horas_pasadas_sin_repetir(engine):
    with Session(engine) as s:
        datos_reales.crear(s)
        n = datos_reales.actualizar(s, falso, AHORA)
        assert n == 4 * 8  # por parcela: 3 de temperatura, 2 de humedad (un hueco y una hora futura fuera) y 3 de suelo
        assert datos_reales.actualizar(s, falso, AHORA) == 0
        suelo = s.exec(select(SensorData).where(SensorData.sensor_id == "r101s").order_by(SensorData.timestamp)).all()
        assert [round(x.value, 2) for x in suelo] == [25.0, 26.0, 27.0]  # m³/m³ pasado a %


def test_si_open_meteo_falla_no_rompe(engine):
    def roto(lat, lon):
        raise RuntimeError("sin red")

    with Session(engine) as s:
        datos_reales.crear(s)
        assert datos_reales.actualizar(s, roto, AHORA) == 0


def test_borrar_las_quita_del_todo_y_no_toca_las_demas(engine):
    with Session(engine) as s:
        datos_reales.crear(s)
        datos_reales.actualizar(s, falso, AHORA)
        assert datos_reales.estado(s)["lecturas"] > 0
        assert datos_reales.borrar(s) == len(datos_reales.PARCELAS)
        assert datos_reales.estado(s) == {"creadas": False, "parcelas": [
            {"id": p[0], "nombre": p[1], "zona": p[5], "existe": False} for p in datos_reales.PARCELAS], "lecturas": 0, "ultima_lectura": None}
        assert s.get(Parcel, 1) is not None and s.get(Sensor, "t001") is not None
        assert datos_reales.borrar(s) == 0


def _admin(client):
    return {"Authorization": "Bearer " + client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]}


def test_api_solo_admin_y_ciclo_completo(client, monkeypatch):
    monkeypatch.setattr(datos_reales, "descargar", falso)
    assert client.get("/api/datos-reales").status_code == 401
    h = _admin(client)
    assert client.get("/api/datos-reales", headers=h).json()["creadas"] is False
    r = client.post("/api/datos-reales", headers=h)
    assert r.status_code == 201 and r.json()["creadas"] is True
    assert client.get("/api/parcels/101/sensors").status_code == 200
    assert client.delete("/api/datos-reales", headers=h).json()["borradas"] == len(datos_reales.PARCELAS)
    assert client.get("/api/parcels/101/sensors").status_code == 404
