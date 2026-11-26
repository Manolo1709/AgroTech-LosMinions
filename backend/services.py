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

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from backend.access import permissions
from backend.mantenimiento import polygon_of

from backend import texto
from backend.models import Alert, AlertSeen, Parcel, Sensor, SensorData, User
from backend.schemas import (
    AlertOut,
    DashboardOut,
    DataOut,
    ParcelSummary,
    SensorSummary,
    StatsBucket,
    StatsOut,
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


def seen_condition(user: User | None):
    if user is None:
        return col(Alert.acknowledged)
    return or_(Alert.acknowledged, select(AlertSeen.alert_id).where(
        AlertSeen.alert_id == Alert.id, AlertSeen.user_id == user.id
    ).exists())


def has_seen(session: Session, user: User | None, alert: Alert) -> bool:
    return alert.acknowledged or (user is not None and session.get(AlertSeen, (alert.id, user.id)) is not None)


def mark_seen(session: Session, user: User, alert: Alert) -> None:
    if not has_seen(session, user, alert):
        session.add(AlertSeen(alert_id=alert.id, user_id=user.id))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            if not has_seen(session, user, alert):
                raise


def alert_out(a: Alert, sensor: Optional[Sensor], seen: bool | None = None) -> AlertOut:
    kind = sensor.type if sensor else ""
    return AlertOut(
        id=a.id,
        sensor_id=a.sensor_id,
        parcel_id=sensor.parcel_id if sensor else None,
        timestamp=iso(a.timestamp),
        type=a.type,
        title="Sensor sin lecturas" if a.type == "OFFLINE" else texto.alert_title(a.type, kind),
        message=a.message,
        value=a.value,
        acknowledged=a.acknowledged if seen is None else seen,
        resolved=a.resolved,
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

    Una incidencia queda abierta hasta que cambia la condición del sensor.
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
    latest = last_reading(session, sensor)
    if latest.id != row.id:
        session.commit()
        return row, None
    kind = check_thresholds(sensor, value)
    active = session.exec(select(Alert).where(
        Alert.sensor_id == sensor.id, col(Alert.resolved).is_(False), col(Alert.acknowledged).is_(False)
    )).all()
    for incident in active:
        if incident.type != kind:
            incident.resolved = True
    if kind:
        open_same = next((incident for incident in active if incident.type == kind), None)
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


STATS_DEFAULT_SPAN = {"hour": timedelta(hours=48), "day": timedelta(days=30)}
STATS_MAX_SPAN = {"hour": timedelta(days=31), "day": timedelta(days=366)}


def stats(
    session: Session,
    sensor: Sensor,
    interval: str = "hour",
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
) -> StatsOut:
    """Media, mínimo y máximo por hora (`hour`) o por día UTC (`day`).

    Sin fechas: últimas 48 h por horas, o últimos 30 días por días. Las horas o
    días sin lecturas no aparecen. Se agrupa en Python para no depender del motor
    de base de datos.
    """
    if interval not in STATS_DEFAULT_SPAN:
        raise ValueError("interval debe ser 'hour' o 'day'")
    end = to_utc(date_to) if date_to else datetime.now(timezone.utc)
    start = to_utc(date_from) if date_from else end - STATS_DEFAULT_SPAN[interval]
    if start > end:
        raise ValueError("'from' no puede ser posterior a 'to'")
    if end - start > STATS_MAX_SPAN[interval]:
        raise ValueError(f"El rango máximo por {interval} es {STATS_MAX_SPAN[interval].days} días")

    rows = session.exec(
        select(SensorData.timestamp, SensorData.value)
        .where(
            SensorData.sensor_id == sensor.id,
            SensorData.timestamp >= start,
            SensorData.timestamp <= end,
        )
        .order_by(col(SensorData.timestamp).asc())
    ).all()

    groups: dict[datetime, list[float]] = {}
    for ts, value in rows:
        ts = to_utc(ts)
        key = ts.replace(minute=0, second=0, microsecond=0)
        if interval == "day":
            key = key.replace(hour=0)
        groups.setdefault(key, []).append(value)

    buckets = [
        StatsBucket(
            start=iso(key),
            count=len(v),
            avg=round(sum(v) / len(v), 2),
            min=min(v),
            max=max(v),
        )
        for key, v in sorted(groups.items())
    ]
    values = [value for _, value in rows]
    return StatsOut(
        sensor_id=sensor.id,
        type=sensor.type,
        unit=sensor.unit,
        interval=interval,
        date_from=iso(start),
        date_to=iso(end),
        count=len(values),
        avg=round(sum(values) / len(values), 2) if values else None,
        min=min(values) if values else None,
        max=max(values) if values else None,
        buckets=buckets,
    )


def last_reading(session: Session, sensor: Sensor) -> Optional[SensorData]:
    return session.exec(
        select(SensorData)
        .where(SensorData.sensor_id == sensor.id)
        .order_by(col(SensorData.timestamp).desc(), col(SensorData.id).desc())
        .limit(1)
    ).first()


def sensor_is_stale(sensor: Sensor, last: SensorData | None, now: datetime | None = None) -> bool:
    since = last.timestamp if last else sensor.linked_at
    if not sensor.expected_seconds or since is None:
        return False
    return (to_utc(now or datetime.now(timezone.utc)) - to_utc(since)).total_seconds() > 3 * sensor.expected_seconds


def dashboard(session: Session, visible: set[int] | None = None, user: User | None = None) -> DashboardOut:
    parcel_query = select(Parcel).order_by(Parcel.id)
    sensor_query = select(Sensor).order_by(Sensor.id)
    if visible is not None:
        parcel_query = parcel_query.where(Parcel.id.in_(visible))
        sensor_query = sensor_query.where(Sensor.parcel_id.in_(visible))
    parcels = session.exec(parcel_query).all()
    sensors = session.exec(sensor_query).all()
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
                    threshold_low=s.threshold_low,
                    threshold_high=s.threshold_high,
                    limit_override=bool(s.limit_override),
                    stale=sensor_is_stale(s, last),
                )
            )
        summaries.append(
            ParcelSummary(id=p.id, permissions=permissions(session, user, p.id), name=p.name, location=p.location, area_ha=p.area_ha, lat=p.lat, lon=p.lon, polygon=polygon_of(p), photo_url=p.photo_url, crop=p.crop, soil_type=p.soil_type, kc=p.kc, indoor_cover=p.indoor_cover, sensors=items)
        )

    open_alerts = session.exec(
        select(Alert).where(Alert.sensor_id.in_(sensor_by_id), ~seen_condition(user),
                            col(Alert.resolved).is_(False)).order_by(col(Alert.timestamp).desc())
    ).all()
    return DashboardOut(
        generated_at=iso(datetime.now(timezone.utc)),
        parcels=summaries,
        open_alerts=[alert_out(a, sensor_by_id.get(a.sensor_id)) for a in open_alerts],
    )
