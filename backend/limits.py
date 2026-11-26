
"""Límites efectivos y migración de configuraciones anteriores."""

from math import isfinite

from fastapi import HTTPException
from sqlmodel import Session, select

from backend.models import ParcelLimit, Sensor

FIELDS = ("threshold_low", "threshold_high", "range_low", "range_high")


def values(item) -> dict:
    return {key: getattr(item, key) if item is not None else None for key in FIELDS}


def validate(settings: dict) -> None:
    for value in settings.values():
        if value is not None and not isfinite(value):
            raise HTTPException(422, "Introduce límites numéricos válidos")
    for low, high in (("threshold_low", "threshold_high"), ("range_low", "range_high")):
        if settings[low] is not None and settings[high] is not None and settings[low] >= settings[high]:
            raise HTTPException(422, "El mínimo debe ser menor que el máximo")


def apply(sensor: Sensor, settings: dict) -> None:
    for key, value in settings.items():
        setattr(sensor, key, value)


def migrate(session: Session) -> None:
    groups = {(item.parcel_id, item.sensor_type): item for item in session.exec(select(ParcelLimit))}
    for sensor in session.exec(select(Sensor).order_by(Sensor.id)):
        if sensor.limit_override is not None:
            continue
        key = (sensor.parcel_id, sensor.type)
        group = groups.get(key)
        if group is None:
            group = ParcelLimit(parcel_id=key[0], sensor_type=key[1], **values(sensor))
            session.add(group)
            groups[key] = group
        sensor.limit_override = values(sensor) != values(group)
    session.commit()
