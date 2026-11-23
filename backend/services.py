# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lógica de negocio que no depende de HTTP: lecturas, alertas, tendencia y resumen.

El frontend de Reflex puede importar estas funciones directamente
(sin pasar por la API) usando una sesión de la base de datos.
"""

import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session, col, select

from backend import texto
from backend.models import Alert, Parcel, Sensor, SensorData
from backend.schemas import (
    AlertOut,
    DashboardOut,
    DataOut,
    ParcelSummary,
    SensorSummary,
    TrendOut,
    TrendPoint,
    iso,
)

TREND_HOURS = 6
TREND_BUCKETS = 12  # puntos de la gráfica: uno cada 30 min en 6 h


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


def alert_out(a: Alert, sensor: Optional[Sensor]) -> AlertOut:
    kind = sensor.type if sensor else ""
    return AlertOut(
        id=a.id,
        sensor_id=a.sensor_id,
        parcel_id=sensor.parcel_id if sensor else None,
        timestamp=iso(a.timestamp),
        type=a.type,
        title=texto.alert_title(a.type, kind),
        message=a.message,
        value=a.value,
        acknowledged=a.acknowledged,
    )


# --- Estados ---------------------------------------------------------------


def check_thresholds(sensor: Sensor, value: float) -> Optional[str]:
    """Devuelve "LOW", "HIGH" o None según los umbrales de alerta del sensor."""
    if sensor.threshold_low is not None and value < sensor.threshold_low:
        return "LOW"
    if sensor.threshold_high is not None and value > sensor.threshold_high:
        return "HIGH"
    return None


def state_of(sensor: Sensor, value: float) -> str:
    """Estado de la tarjeta de sensor: "ok", "vigilar" o "alerta".

    - alerta: fuera de los umbrales (se crea una alerta).
    - vigilar: fuera del rango "tempero" pero sin llegar a los umbrales.
    - ok: dentro del rango bueno.
    """
    if check_thresholds(sensor, value):
        return "alerta"
    if sensor.range_low is not None and value < sensor.range_low:
        return "vigilar"
    if sensor.range_high is not None and value > sensor.range_high:
        return "vigilar"
    return "ok"


# --- Tendencia -------------------------------------------------------------


def _span(sensor: Sensor) -> float:
    """Anchura del rango bueno (o de los umbrales), para decidir qué es 'estable'."""
    lo = sensor.range_low if sensor.range_low is not None else sensor.threshold_low
    hi = sensor.range_high if sensor.range_high is not None else sensor.threshold_high
    if lo is not None and hi is not None and hi > lo:
        return hi - lo
    return 10.0


def trend(
    session: Session,
    sensor: Sensor,
    hours: int = TREND_HOURS,
    until: Optional[datetime] = None,
) -> TrendOut:
    """Últimas `hours` horas del sensor, agrupadas en 12 puntos, y cuánto ha cambiado."""
    end = to_utc(until) if until else datetime.now(timezone.utc)
    start = end - timedelta(hours=hours)
    rows = session.exec(
        select(SensorData)
        .where(
            SensorData.sensor_id == sensor.id,
            SensorData.timestamp >= start,
            SensorData.timestamp <= end,
        )
        .order_by(col(SensorData.timestamp).asc(), col(SensorData.id).asc())
    ).all()

    width = (end - start) / TREND_BUCKETS
    buckets: dict[int, list[float]] = {}
    for r in rows:
        i = min(int((to_utc(r.timestamp) - start) / width), TREND_BUCKETS - 1)
        buckets.setdefault(i, []).append(r.value)
    points = [
        TrendPoint(
            timestamp=iso(start + width * (i + 0.5)),
            value=round(sum(v) / len(v), 2),
        )
        for i, v in sorted(buckets.items())
    ]

    delta: Optional[float] = None
    direction = "sin_datos"
    if len(points) >= 2:
        raw = points[-1].value - points[0].value
        delta = round(raw) if sensor.unit == "%" else round(raw, 1)
        # Cambios pequeños frente al rango bueno cuentan como "estable".
        limit = max(0.5, 0.05 * _span(sensor))
        if abs(raw) < limit:
            direction = "estable"
        else:
            direction = "sube" if raw > 0 else "baja"

    last_value = rows[-1].value if rows else None
    return TrendOut(
        sensor_id=sensor.id,
        type=sensor.type,
        unit=sensor.unit,
        hours=hours,
        points=points,
        delta=delta,
        direction=direction,
        text=texto.trend_sentence(direction, delta, sensor.unit, hours),
        range_low=sensor.range_low,
        range_high=sensor.range_high,
        state=state_of(sensor, last_value) if last_value is not None else "sin_datos",
    )


# --- Lecturas y alertas ----------------------------------------------------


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
    session.flush()  # para que la tendencia ya cuente esta lectura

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
            parcel = session.get(Parcel, sensor.parcel_id)
            tr = trend(session, sensor, until=row.timestamp)
            alert = Alert(
                sensor_id=sensor.id,
                timestamp=row.timestamp,
                type=kind,
                value=value,
                message=texto.alert_message(
                    parcel.name if parcel else f"Parcela {sensor.parcel_id}",
                    sensor.type, value, sensor.unit, tr.direction, tr.delta, tr.hours,
                ),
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
    sensor_by_id = {s.id: s for s in sensors}

    summaries = []
    for p in parcels:
        items = []
        for s in (s for s in sensors if s.parcel_id == p.id):
            last = last_reading(session, s)
            if last is None:
                status, state, tr = "SIN_DATOS", "sin_datos", None
            else:
                status = check_thresholds(s, last.value) or "OK"
                state = state_of(s, last.value)
                tr = trend(session, s)
            items.append(
                SensorSummary(
                    id=s.id,
                    type=s.type,
                    unit=s.unit,
                    last=data_out(last, s) if last else None,
                    state=state,
                    status=status,
                    range_low=s.range_low,
                    range_high=s.range_high,
                    delta=tr.delta if tr else None,
                    trend_text=tr.text if tr else "",
                )
            )
        summaries.append(
            ParcelSummary(id=p.id, name=p.name, location=p.location, area_ha=p.area_ha, sensors=items)
        )

    open_alerts = session.exec(
        select(Alert).where(Alert.acknowledged == False).order_by(col(Alert.timestamp).desc())  # noqa: E712
    ).all()
    return DashboardOut(
        generated_at=iso(datetime.now(timezone.utc)),
        parcels=summaries,
        open_alerts=[alert_out(a, sensor_by_id.get(a.sensor_id)) for a in open_alerts],
    )
