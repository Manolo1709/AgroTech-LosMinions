# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lógica de negocio que no depende de HTTP: lecturas, alertas y resumen.

El frontend de Reflex puede importar estas funciones directamente
(sin pasar por la API) usando una sesión de la base de datos.
"""

import json
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Session, col, select

from backend.models import Alert, Parcel, Sensor, SensorData
from backend.schemas import (
    AlertOut,
    DashboardOut,
    DataOut,
    ParcelSummary,
    SensorSummary,
    iso,
)


def to_utc(dt: datetime) -> datetime:
    """Pasa a UTC. Una fecha sin zona se interpreta como UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def data_out(row: SensorData, sensor: Sensor) -> DataOut:
    return DataOut(
        sensor_id=sensor.id,
        timestamp=iso(row.timestamp),
        type=sensor.type,
        value=row.value,
        unit=sensor.unit,
    )


def alert_out(a: Alert, parcel_id: Optional[int] = None) -> AlertOut:
    return AlertOut(
        id=a.id,
        sensor_id=a.sensor_id,
        parcel_id=parcel_id,
        timestamp=iso(a.timestamp),
        type=a.type,
        message=a.message,
        value=a.value,
        acknowledged=a.acknowledged,
    )


def check_thresholds(sensor: Sensor, value: float) -> Optional[str]:
    """Devuelve "LOW", "HIGH" o None según los umbrales del sensor."""
    if sensor.threshold_low is not None and value < sensor.threshold_low:
        return "LOW"
    if sensor.threshold_high is not None and value > sensor.threshold_high:
        return "HIGH"
    return None


def add_reading(
    session: Session,
    sensor: Sensor,
    value: float,
    timestamp: Optional[datetime] = None,
    raw: Optional[dict] = None,
) -> tuple[SensorData, Optional[Alert]]:
    """Guarda una lectura y, si sale de los umbrales, crea una alerta.

    Para no llenar la tabla de alertas, solo se crea una alerta nueva si no hay
    ya otra del mismo tipo sin reconocer para ese sensor.
    """
    row = SensorData(
        sensor_id=sensor.id,
        value=value,
        raw=json.dumps(raw, ensure_ascii=False) if raw is not None else None,
    )
    if timestamp is not None:
        row.timestamp = to_utc(timestamp)
    session.add(row)

    alert = None
    kind = check_thresholds(sensor, value)
    if kind:
        open_same = session.exec(
            select(Alert).where(
                Alert.sensor_id == sensor.id,
                Alert.type == kind,
                Alert.acknowledged == False,  # noqa: E712
            )
        ).first()
        if open_same is None:
            limit = sensor.threshold_low if kind == "LOW" else sensor.threshold_high
            word = "por debajo" if kind == "LOW" else "por encima"
            alert = Alert(
                sensor_id=sensor.id,
                timestamp=row.timestamp,
                type=kind,
                value=value,
                message=f"{sensor.type} {value} {sensor.unit} {word} del umbral {limit} {sensor.unit}",
            )
            session.add(alert)

    session.commit()
    session.refresh(row)
    if alert:
        session.refresh(alert)
    return row, alert


def history(
    session: Session,
    sensor: Sensor,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = 100,
) -> list[DataOut]:
    """Lecturas de un sensor, de más reciente a más antigua."""
    q = select(SensorData).where(SensorData.sensor_id == sensor.id)
    if date_from:
        q = q.where(SensorData.timestamp >= to_utc(date_from))
    if date_to:
        q = q.where(SensorData.timestamp <= to_utc(date_to))
    q = q.order_by(col(SensorData.timestamp).desc(), col(SensorData.id).desc()).limit(limit)
    return [data_out(r, sensor) for r in session.exec(q)]


def last_reading(session: Session, sensor: Sensor) -> Optional[SensorData]:
    return session.exec(
        select(SensorData)
        .where(SensorData.sensor_id == sensor.id)
        .order_by(col(SensorData.timestamp).desc(), col(SensorData.id).desc())
        .limit(1)
    ).first()


def dashboard(session: Session) -> DashboardOut:
    parcels = session.exec(select(Parcel).order_by(Parcel.id)).all()
    sensors = session.exec(select(Sensor).order_by(Sensor.id)).all()
    parcel_of = {s.id: s.parcel_id for s in sensors}

    summaries = []
    for p in parcels:
        items = []
        for s in (s for s in sensors if s.parcel_id == p.id):
            last = last_reading(session, s)
            if last is None:
                status = "SIN_DATOS"
            else:
                status = check_thresholds(s, last.value) or "OK"
            items.append(
                SensorSummary(
                    id=s.id,
                    type=s.type,
                    unit=s.unit,
                    last=data_out(last, s) if last else None,
                    status=status,
                )
            )
        summaries.append(ParcelSummary(id=p.id, name=p.name, location=p.location, sensors=items))

    open_alerts = session.exec(
        select(Alert).where(Alert.acknowledged == False).order_by(col(Alert.timestamp).desc())  # noqa: E712
    ).all()
    return DashboardOut(
        generated_at=iso(datetime.now(timezone.utc)),
        parcels=summaries,
        open_alerts=[alert_out(a, parcel_of.get(a.sensor_id)) for a in open_alerts],
    )
