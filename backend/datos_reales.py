# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Parcelas e invernadero de ejemplo con datos reales de Open-Meteo.

Open-Meteo da por hora, para cualquier punto, la temperatura y la humedad del aire
y la humedad del suelo. Son valores de modelo (estimados), no de un sensor puesto
en la finca; por eso la ficha lo dice en el nombre de la parcela y en la descripción
de cada sensor. Los ids empiezan en 101 para no mezclarse con las parcelas de la maqueta.
No se crean solas: el administrador las crea y las borra desde Gestión (o la API). Si no existen,
la tarea de fondo no hace nada.
"""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

import httpx
from sqlalchemy import func
from sqlmodel import Session, select

from backend import db, mantenimiento, organization as org
from backend.cultivos import kc_de
from backend.models import Parcel, Sensor, SensorData
from backend.seed import posicion_sensor, rectangulo
from backend.services import add_reading
from simulator.model import SENSOR_PROFILES

URL = "https://api.open-meteo.com/v1/forecast"
ETIQUETA = "datos reales (Open-Meteo, estimados)"

# id, nombre, superficie (ha), latitud, longitud, zona, cultivo, suelo, invernadero
PARCELAS = [
    (101, "Olivar de Jaén (datos reales)", 4.0, 37.7796, -3.7849, "Jaén", "olivo", "franco_arcilloso", False),
    (102, "Regadío de la Vega (datos reales)", 2.5, 37.1500, -3.6500, "Granada", "maiz", "franco", False),
    (103, "Subtropicales de Motril (datos reales)", 1.8, 36.7500, -3.5200, "Costa Tropical", "aguacate", "franco_arenoso", False),
    (104, "Invernadero de El Ejido (datos reales)", 1.2, 36.7750, -2.8140, "Almería", "tomate", "arenoso", True),
]

# tipo de sensor -> (prefijo del id, variable de Open-Meteo, factor para pasar a la unidad del sensor)
SENSORES = {
    "temperatura": ("t", "temperature_2m", 1.0),
    "humedad_ambiente": ("h", "relative_humidity_2m", 1.0),
    "humedad_suelo": ("s", "soil_moisture_3_to_9cm", 100.0),  # m³/m³ -> %
}

Descarga = Callable[[float, float], dict]


def id_sensor(pid: int, tipo: str) -> str:
    return f"r{pid}{SENSORES[tipo][0]}"


def _parcelas_demo(session: Session) -> dict[int, Parcel]:
    holding = org.find_default_holding(session)
    if holding is None:
        return {}
    parcelas = {}
    for pid, nombre, _ha, _lat, _lon, zona, *_ in PARCELAS:
        parcela = session.get(Parcel, pid)
        if parcela is None or parcela.holding_id != holding.id:
            continue
        # Identifica tambien las parcelas de ejemplo creadas antes de tener el marcador.
        if parcela.open_meteo_example or (parcela.name == nombre and parcela.location == _ubicacion(zona)):
            parcelas[pid] = parcela
    return parcelas


def _ubicacion(zona: str) -> str:
    return f"Datos reales de ejemplo · {zona}"


def _sensor_ejemplo(session: Session, pid: int, tipo: str) -> Optional[Sensor]:
    sensor = session.get(Sensor, id_sensor(pid, tipo))
    if sensor is not None and sensor.parcel_id == pid and sensor.type == tipo and ETIQUETA in sensor.description:
        return sensor
    return None


def crear(session: Session) -> None:
    """Crea lo que falte de las parcelas y sensores de ejemplo (no toca lo que ya existe)."""
    org.lock_permissions(session)
    holding = org.default_holding(session)
    if holding is None:
        raise mantenimiento.ErrorGestion(409, "Primero crea la cuenta administradora de la plataforma")
    for pid, nombre, ha, lat, lon, zona, cultivo, suelo, invernadero in PARCELAS:
        if session.get(Parcel, pid) is None:
            session.add(
                Parcel(
                    id=pid, holding_id=holding.id, name=nombre, location=_ubicacion(zona), zone=zona, area_ha=ha, open_meteo_example=True,
                    lat=lat, lon=lon, polygon=json.dumps(rectangulo(lat, lon, ha)),
                    crop=cultivo, soil_type=suelo, kc=kc_de(cultivo), indoor_cover=invernadero,
                )
            )
    session.flush()
    demo = _parcelas_demo(session)
    for pid, _nombre, ha, lat, lon, *_ in PARCELAS:
        parcela = demo.get(pid)
        if parcela is None:
            continue
        if not parcela.open_meteo_example:
            parcela.open_meteo_example = True
            session.add(parcela)
        poligono = json.loads(parcela.polygon) if parcela.polygon else rectangulo(lat, lon, ha)
        for tipo in SENSORES:
            sid = id_sensor(pid, tipo)
            if session.get(Sensor, sid) is not None:
                continue
            perfil = SENSOR_PROFILES[tipo]
            lat_s, lon_s = posicion_sensor(poligono, tipo)
            session.add(
                Sensor(
                    id=sid, parcel_id=pid, type=tipo, unit=perfil["unit"], lat=lat_s, lon=lon_s,
                    description=f"{perfil['description']} — {ETIQUETA}",
                    threshold_low=perfil["low"], threshold_high=perfil["high"],
                    range_low=perfil["range_low"], range_high=perfil["range_high"],
                )
            )
    session.commit()


def descargar(lat: float, lon: float) -> dict:
    """Pide a Open-Meteo las últimas 48 h por hora, en UTC."""
    r = httpx.get(
        URL,
        params={
            "latitude": lat, "longitude": lon, "timezone": "UTC", "past_days": 2, "forecast_days": 1,
            "hourly": ",".join(v for _, v, _ in SENSORES.values()),
        },
        timeout=15,
    )
    r.raise_for_status()
    return r.json()


def _ultima(session: Session, sid: str) -> Optional[datetime]:
    t = session.exec(select(SensorData.timestamp).where(SensorData.sensor_id == sid).order_by(SensorData.timestamp.desc()).limit(1)).first()
    if t is not None and t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t


def actualizar(session: Session, bajar: Optional[Descarga] = None, ahora: Optional[datetime] = None) -> int:
    """Guarda las horas nuevas de cada parcela. Devuelve cuántas lecturas se añadieron.

    Si Open-Meteo falla para una parcela, se salta y se reintenta en la siguiente vuelta.
    """
    bajar = bajar or descargar
    ahora = ahora or datetime.now(timezone.utc)
    n = 0
    demo = _parcelas_demo(session)
    for pid, _n, _ha, lat, lon, *_ in PARCELAS:
        if pid not in demo:
            continue
        try:
            horas = bajar(lat, lon)["hourly"]
            tiempos = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in horas["time"]]
        except Exception:
            continue
        for tipo, (_p, variable, factor) in SENSORES.items():
            sensor = _sensor_ejemplo(session, pid, tipo)
            if sensor is None:
                continue
            ultima = _ultima(session, sensor.id)
            for t, v in zip(tiempos, horas.get(variable, [])):
                if v is None or t > ahora or (ultima is not None and t <= ultima):
                    continue
                add_reading(session, sensor, round(v * factor, 2), timestamp=t)
                n += 1
    session.commit()
    return n


def estado(session: Session) -> dict:
    existentes = _parcelas_demo(session)
    sids = [sensor.id for pid in existentes for tipo in SENSORES
            if (sensor := _sensor_ejemplo(session, pid, tipo)) is not None]
    lecturas = session.exec(select(func.count(SensorData.id)).where(SensorData.sensor_id.in_(sids))).one() if sids else 0
    ultima = session.exec(select(func.max(SensorData.timestamp)).where(SensorData.sensor_id.in_(sids))).one() if sids else None
    return {
        "creadas": bool(existentes),
        "parcelas": [{"id": p[0], "nombre": p[1], "zona": p[5], "existe": p[0] in existentes} for p in PARCELAS],
        "lecturas": lecturas,
        "ultima_lectura": ultima.replace(tzinfo=timezone.utc).isoformat() if ultima else None,
    }


def borrar(session: Session) -> int:
    """Quita del todo las parcelas de ejemplo: lecturas, avisos, sensores, diario, riegos y fotos."""
    n = 0
    for pid in _parcelas_demo(session):
        sensors = session.exec(select(Sensor.id).where(Sensor.parcel_id == pid)).all()
        for sensor_id in sensors:
            mantenimiento.delete_sensor(session, sensor_id)
        mantenimiento.delete_parcel(session, pid)
        n += 1
    return n


def _vuelta() -> int:
    with Session(db.engine) as session:
        return actualizar(session)


async def vigilar(cada_segundos: int = 3600) -> None:
    """Tarea de fondo: cada hora trae las lecturas nuevas."""
    while True:
        try:
            await asyncio.to_thread(_vuelta)
        except Exception:
            pass  # sin red o base ocupada: se reintenta en una hora
        await asyncio.sleep(cada_segundos)
