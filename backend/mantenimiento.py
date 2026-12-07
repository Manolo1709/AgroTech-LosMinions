# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Alta, cambio y baja de parcelas y sensores.

Lo usan la API (`backend/api/gestion.py`) y la interfaz de Reflex, así las
reglas son las mismas en los dos sitios. Los errores son `ErrorGestion` con el
código HTTP que corresponde.
"""

import json

from sqlmodel import Session, delete, func, select

from backend import fotos, limits
from backend.cultivos import kc_de
from backend.models import AccessGrant, Alert, AlertSeen, FolderParcel, GroupParcel, Parcel, ParcelAccess, ParcelEvent, ParcelImage, ParcelLimit, ParcelRiaStation, ParcelTreatment, PushDelivery, ScheduledIrrigation, Sensor, SensorData
from backend.schemas import ParcelIn, ParcelOut, ParcelUpdate, SensorIn, SensorUpdate


class ErrorGestion(Exception):
    def __init__(self, status: int, mensaje: str):
        super().__init__(mensaje)
        self.status = status
        self.mensaje = mensaje


def polygon_of(p: Parcel):
    """Contorno guardado como texto JSON -> lista de [lat, lon] (o None)."""
    if not p.polygon:
        return None
    try:
        return json.loads(p.polygon)
    except ValueError:
        return None


def parcel_to_out(p: Parcel, sensor_count: int) -> ParcelOut:
    return ParcelOut(
        id=p.id, holding_id=p.holding_id, name=p.name, location=p.location, zone=p.zone, area_ha=p.area_ha, photo_url=p.photo_url,
        lat=p.lat, lon=p.lon, polygon=polygon_of(p), sensor_count=sensor_count,
        crop=p.crop, soil_type=p.soil_type, kc=p.kc, indoor_cover=p.indoor_cover,
    )


def parcel_out(session: Session, p: Parcel) -> ParcelOut:
    n = session.exec(select(func.count(Sensor.id)).where(Sensor.parcel_id == p.id)).one()
    return parcel_to_out(p, n)


def parcel_or_404(session: Session, parcel_id: int) -> Parcel:
    p = session.get(Parcel, parcel_id)
    if p is None:
        raise ErrorGestion(404, "Parcela no encontrada")
    return p


def sensor_or_404(session: Session, sensor_id: str) -> Sensor:
    s = session.get(Sensor, sensor_id)
    if s is None:
        raise ErrorGestion(404, "Sensor no encontrado")
    return s


def _nombre_libre(session: Session, name: str, holding_id: int | None, except_id: int | None = None) -> None:
    query = select(Parcel.id).where(Parcel.holding_id == holding_id, func.lower(Parcel.name) == name.strip().lower())
    if except_id is not None:
        query = query.where(Parcel.id != except_id)
    if session.exec(query).first() is not None:
        raise ErrorGestion(409, "Ya existe una parcela con ese nombre")


# --- Parcelas ---------------------------------------------------------------


def create_parcel(session: Session, body: ParcelIn) -> ParcelOut:
    if body.holding_id is None:
        raise ErrorGestion(422, "Elige la explotación de la parcela")
    _nombre_libre(session, body.name, body.holding_id)
    p = Parcel(
        holding_id=body.holding_id, name=body.name.strip(), location=body.location.strip(),
        zone=body.zone.strip(), area_ha=body.area_ha, photo_url=body.photo_url,
        lat=body.lat, lon=body.lon, polygon=json.dumps(body.polygon) if body.polygon else None,
        crop=body.crop, soil_type=body.soil_type, indoor_cover=body.indoor_cover,
        kc=body.kc if body.kc is not None else kc_de(body.crop),
    )
    session.add(p)
    session.commit()
    session.refresh(p)
    return parcel_out(session, p)


def update_parcel(session: Session, parcel_id: int, body: ParcelUpdate) -> ParcelOut:
    p = parcel_or_404(session, parcel_id)
    cambios = body.model_dump(exclude_unset=True)
    for campo in ("name", "location", "zone"):  # no admiten null
        if cambios.get(campo, "") is None:
            del cambios[campo]
    for campo in ("crop", "soil_type", "kc", "indoor_cover"):  # no admiten null
        if campo in cambios and cambios[campo] is None:
            del cambios[campo]
    if "crop" in cambios and "kc" not in cambios and cambios["crop"] != p.crop:
        cambios["kc"] = kc_de(cambios["crop"])  # al cambiar de cultivo, su kc típico
    if "polygon" in cambios:  # se guarda como texto JSON
        cambios["polygon"] = json.dumps(cambios["polygon"]) if cambios["polygon"] else None
    if "zone" in cambios:
        cambios["zone"] = cambios["zone"].strip()
    if "name" in cambios:
        _nombre_libre(session, cambios["name"], p.holding_id, except_id=p.id)
        cambios["name"] = cambios["name"].strip()
    for k, v in cambios.items():
        setattr(p, k, v)
    session.add(p)
    session.commit()
    session.refresh(p)
    return parcel_out(session, p)


def delete_parcel(session: Session, parcel_id: int) -> None:
    """Solo se puede borrar una parcela sin sensores."""
    p = parcel_or_404(session, parcel_id)
    if session.exec(select(func.count(Sensor.id)).where(Sensor.parcel_id == p.id)).one():
        raise ErrorGestion(409, "La parcela tiene sensores: bórralos antes")
    session.exec(delete(ParcelEvent).where(ParcelEvent.parcel_id == p.id))
    session.exec(delete(ParcelTreatment).where(ParcelTreatment.parcel_id == p.id))
    session.exec(delete(ScheduledIrrigation).where(ScheduledIrrigation.parcel_id == p.id))
    session.exec(delete(ParcelImage).where(ParcelImage.parcel_id == p.id))
    session.exec(delete(ParcelAccess).where(ParcelAccess.parcel_id == p.id))
    for model in (AccessGrant, GroupParcel, FolderParcel):
        session.exec(delete(model).where(model.parcel_id == p.id))
    session.exec(delete(ParcelLimit).where(ParcelLimit.parcel_id == p.id))
    session.exec(delete(ParcelRiaStation).where(ParcelRiaStation.parcel_id == p.id))
    session.delete(p)
    session.commit()
    fotos.borrar(parcel_id)


# --- Sensores y umbrales -----------------------------------------------------


def create_sensor(session: Session, body: SensorIn) -> Sensor:
    parcel_or_404(session, body.parcel_id)
    if session.get(Sensor, body.id) is not None:
        raise ErrorGestion(409, "Ya existe un sensor con ese id")
    s = Sensor(**body.model_dump())
    group = session.get(ParcelLimit, (s.parcel_id, s.type))
    explicit = any(key in body.model_fields_set for key in limits.FIELDS)
    if group is None:
        group = ParcelLimit(parcel_id=s.parcel_id, sensor_type=s.type, **limits.values(s))
        session.add(group)
    elif not explicit:
        limits.apply(s, limits.values(group))
    s.limit_override = explicit and limits.values(s) != limits.values(group)
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def update_sensor(session: Session, sensor_id: str, body: SensorUpdate) -> Sensor:
    """Cambia datos o umbrales; el orden mínimo < máximo se valida con los valores finales."""
    s = sensor_or_404(session, sensor_id)
    cambios = body.model_dump(exclude_unset=True)
    # Texto y parcela no admiten null; los umbrales sí (quitarlos).
    for campo in ("parcel_id", "type", "unit", "description"):
        if campo in cambios and cambios[campo] is None:
            del cambios[campo]
    if "parcel_id" in cambios:
        parcel_or_404(session, cambios["parcel_id"])
    final = {k: cambios.get(k, getattr(s, k)) for k in ("threshold_low", "threshold_high", "range_low", "range_high")}
    for lo, hi, nombre in (("threshold_low", "threshold_high", "umbrales"), ("range_low", "range_high", "rango bueno")):
        if final[lo] is not None and final[hi] is not None and final[lo] >= final[hi]:
            raise ErrorGestion(422, f"{nombre}: el mínimo debe ser menor que el máximo")
    if ("lat" in cambios) != ("lon" in cambios):
        raise ErrorGestion(422, "posición: envía latitud y longitud a la vez")
    for k, v in cambios.items():
        setattr(s, k, v)
    if any(key in cambios for key in final) or "parcel_id" in cambios or "type" in cambios:
        s.limit_override = True
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def delete_sensor(session: Session, sensor_id: str) -> None:
    """Borra el sensor con todas sus lecturas y avisos."""
    s = sensor_or_404(session, sensor_id)
    session.exec(delete(SensorData).where(SensorData.sensor_id == s.id))
    alert_ids = select(Alert.id).where(Alert.sensor_id == s.id)
    session.exec(delete(AlertSeen).where(AlertSeen.alert_id.in_(alert_ids)))
    session.exec(delete(PushDelivery).where(PushDelivery.alert_id.in_(alert_ids)))
    session.exec(delete(Alert).where(Alert.sensor_id == s.id))
    session.delete(s)
    session.commit()
