# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Datos para el mapa general: contornos, estado de cada parcela y posición de sus sensores."""

from sqlmodel import Session, select

from backend import services
from backend.agrupaciones import agrupaciones
from backend.mantenimiento import polygon_of
from backend.models import Parcel, Sensor
from backend.schemas import MapGroup, MapOut, MapParcel, MapSensor


def estado_parcela(sensores: list[MapSensor]) -> str:
    """Peor estado de la parcela: una alerta pesa más que un sensor caído, y este más que 'vigilar'."""
    if any(s.state == "alerta" for s in sensores):
        return "alerta"
    if any(s.stale for s in sensores):
        return "sin_senal"
    if any(s.state == "vigilar" for s in sensores):
        return "vigilar"
    if any(s.state == "ok" for s in sensores):
        return "ok"
    return "sin_datos"


def mapa(session: Session, visible: set[int], user=None, *, editable: set[int] | None = None) -> MapOut:
    resumen = services.dashboard(session, visible, user)
    posiciones = {s.id: (s.lat, s.lon) for s in session.exec(select(Sensor).where(Sensor.parcel_id.in_(visible))).all()}
    parcelas = {p.id: p for p in session.exec(select(Parcel).where(Parcel.id.in_(visible))).all()}
    agr = agrupaciones(session, user, visible)
    out = []
    for r in resumen.parcels:
        p = parcelas[r.id]
        sensores = []
        humedad = None
        for s in r.sensors:
            lat, lon = posiciones.get(s.id, (None, None))
            valor = s.last.value if s.last else None
            sensores.append(
                MapSensor(id=s.id, type=s.type, unit=s.unit, lat=lat, lon=lon, value=valor, state=s.state, stale=s.stale)
            )
            if s.type == "humedad_suelo" and valor is not None and not s.stale and humedad is None:
                humedad = valor
        out.append(
            MapParcel(
                id=p.id, name=p.name, zone=p.zone, crop=p.crop, area_ha=p.area_ha, lat=p.lat, lon=p.lon,
                polygon=polygon_of(p), state=estado_parcela(sensores), soil_moisture=humedad, sensors=sensores,
                can_edit_sensors=editable is not None and p.id in editable,
                groups=agr["en"].get(p.id, []),
            )
        )
    grupos = [MapGroup(key=n["clave"], name=n["nombre"], path=n["ruta"], kind=n["tipo"], count=n["n"])
              for n in agr["nodos"] if n["n"] > 0]
    return MapOut(generated_at=resumen.generated_at, parcels=out, groups=grupos)
