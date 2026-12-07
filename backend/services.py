# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lógica de negocio que no depende de HTTP: lecturas, alertas, tendencia y resumen.

El frontend de Reflex puede importar estas funciones directamente
(sin pasar por la API) usando una sesión de la base de datos.
"""

import json
import math
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import Integer, cast, func, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from backend.access import permissions
from backend.mantenimiento import polygon_of

from backend import config, notificar, texto, tiempo
from backend.models import Alert, AlertSeen, Parcel, ParcelImage, Sensor, SensorData, User
from backend.schemas import (
    AlertOut,
    DashboardOut,
    DataOut,
    ParcelSummary,
    SeriesAlert,
    SeriesOut,
    SeriesPoint,
    SeriesSensor,
    SensorSummary,
    SeriesAlert,
    SeriesOut,
    SeriesPoint,
    SeriesSensor,
    StatsBucket,
    StatsOut,
    TrendOut,
    TrendPoint,
    iso,
)

TREND_HOURS = 6
STALE_TYPE = "CAIDO"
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
    dentro = (SensorData.sensor_id == sensor.id, SensorData.timestamp >= start, SensorData.timestamp <= end)

    # Se agrupa en la base de datos: con un sensor que manda cada pocos segundos, traer todas las filas
    # de 6 h (miles) para promediarlas en Python era lo que más tardaba.
    width = (end - start) / TREND_BUCKETS
    ancho = max(1, int(width.total_seconds()))
    desde = int(start.timestamp())
    rel = _epoch(session) - desde
    tramo = (rel - (rel % ancho)).label("tramo")
    buckets: dict[int, tuple[float, int]] = {}
    for t, media, n in session.exec(
        select(tramo, func.avg(SensorData.value), func.count(SensorData.id)).where(*dentro).group_by(tramo)
    ).all():
        i = min(max(int(t) // ancho, 0), TREND_BUCKETS - 1)
        previo = buckets.get(i)
        buckets[i] = (media, n) if previo is None else (
            (previo[0] * previo[1] + media * n) / (previo[1] + n), previo[1] + n)
    points = [
        TrendPoint(
            timestamp=iso(start + width * (i + 0.5)),
            value=round(media, 2),
        )
        for i, (media, _n) in sorted(buckets.items())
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

    ultima = session.exec(
        select(SensorData.value).where(*dentro).order_by(col(SensorData.timestamp).desc(), col(SensorData.id).desc()).limit(1)
    ).first()
    last_value = ultima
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


# Valores físicamente posibles por tipo de sensor. Fuera de aquí la lectura es un fallo del aparato
# (cable suelto, sensor mal calibrado) y se rechaza en vez de guardarla y lanzar una alerta falsa.
LIMITES_FISICOS = {
    "temperatura": (-40.0, 70.0),
    "humedad_suelo": (0.0, 100.0),
    "humedad_ambiente": (0.0, 100.0),
    "luminosidad": (0.0, 200000.0),
}
MAX_FUTURO = timedelta(hours=1)


def validar_lectura(sensor: Sensor, value: float, timestamp: Optional[datetime] = None) -> Optional[str]:
    """Devuelve el motivo si la lectura no es posible, o None si vale."""
    if not math.isfinite(value):
        return "El valor no es un número"
    limites = LIMITES_FISICOS.get(sensor.type)
    if limites and not limites[0] <= value <= limites[1]:
        return f"{value:g} {sensor.unit} no es posible para un sensor de {sensor.type.replace('_', ' ')} (entre {limites[0]:g} y {limites[1]:g})"
    if timestamp is not None and to_utc(timestamp) > datetime.now(timezone.utc) + MAX_FUTURO:
        return "La fecha de la lectura está en el futuro"
    return None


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

    latest = last_reading(session, sensor)
    if latest.id != row.id:
        session.commit()
        return row, None

    # Si el sensor estaba caído, vuelve a dar señal: se cierra su aviso.
    for caido in session.exec(
        select(Alert).where(
            Alert.sensor_id == sensor.id,
            Alert.type == STALE_TYPE,
            Alert.acknowledged == False,  # noqa: E712
        )
    ).all():
        caido.acknowledged = True
        caido.resolved = True

    alert = None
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
        notificar.avisar([alert], {sensor.id: sensor}, session)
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


SERIES_MAX_SPAN = timedelta(days=400)
SERIES_MIN_BUCKET = 10  # segundos: las lecturas llegan cada 5 s como mucho


def _epoch(session: Session):
    """Segundos desde 1970 de la marca de tiempo, en SQL (para agrupar sin traer todas las filas)."""
    ts = SensorData.timestamp
    dialecto = session.get_bind().dialect.name
    if dialecto == "sqlite":
        return cast(func.strftime("%s", ts), Integer)
    if dialecto == "postgresql":
        return cast(func.extract("epoch", ts), Integer)
    return func.unix_timestamp(ts)


def series(
    session: Session,
    parcel: Parcel,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    points: int = 300,
    sensor_ids: Optional[list[str]] = None,
    with_weather: bool = True,
    now: Optional[datetime] = None,
) -> SeriesOut:
    """Series de todos los sensores de la parcela, agrupadas en unos `points` tramos.

    El tramo se ajusta al rango: al acercar el zoom (rango más corto) los tramos
    son más finos. Por defecto, las últimas 24 h.
    """
    now = to_utc(now) if now else datetime.now(timezone.utc)
    end = to_utc(date_to) if date_to else now
    start = to_utc(date_from) if date_from else end - timedelta(hours=24)
    if start >= end:
        raise ValueError("'from' debe ser anterior a 'to'")
    if end - start > SERIES_MAX_SPAN:
        raise ValueError(f"El rango máximo es {SERIES_MAX_SPAN.days} días")
    points = max(20, min(points, 1000))
    span = int((end - start).total_seconds())
    bucket = max(SERIES_MIN_BUCKET, -(-span // points))  # redondeo hacia arriba

    sensores = session.exec(select(Sensor).where(Sensor.parcel_id == parcel.id).order_by(Sensor.id)).all()
    if sensor_ids:
        sensores = [s for s in sensores if s.id in sensor_ids]
    ids = [s.id for s in sensores]

    por_sensor: dict[str, list[SeriesPoint]] = {i: [] for i in ids}
    if ids:
        epoch = _epoch(session)
        tramo = (epoch - (epoch % bucket)).label("tramo")
        filas = session.exec(
            select(
                SensorData.sensor_id, tramo, func.avg(SensorData.value),
                func.min(SensorData.value), func.max(SensorData.value), func.count(SensorData.id),
            )
            .where(SensorData.sensor_id.in_(ids), SensorData.timestamp >= start, SensorData.timestamp <= end)
            .group_by(SensorData.sensor_id, tramo)
            .order_by(SensorData.sensor_id, tramo)
        ).all()
        for sid, t0, media, minimo, maximo, n in filas:
            centro = datetime.fromtimestamp(int(t0) + bucket / 2, tz=timezone.utc)
            por_sensor[sid].append(
                SeriesPoint(t=iso(centro), avg=round(media, 2), min=minimo, max=maximo, n=n)
            )

    avisos = session.exec(
        select(Alert, Sensor)
        .join(Sensor, Sensor.id == Alert.sensor_id)
        .where(Sensor.parcel_id == parcel.id, Alert.timestamp >= start, Alert.timestamp <= end)
        .order_by(col(Alert.timestamp).asc())
    ).all()

    clima = None
    if with_weather and parcel.lat is not None and parcel.lon is not None:
        clima = tiempo.horas(parcel.lat, parcel.lon, start, end, ahora=now)

    return SeriesOut(
        parcel_id=parcel.id,
        name=parcel.name,
        date_from=iso(start),
        date_to=iso(end),
        now=iso(now),
        bucket_seconds=bucket,
        series=[
            SeriesSensor(
                sensor_id=s.id, type=s.type, label=texto.label(s.type), unit=s.unit,
                threshold_low=s.threshold_low, threshold_high=s.threshold_high,
                range_low=s.range_low, range_high=s.range_high, points=por_sensor[s.id],
            )
            for s in sensores
        ],
        alerts=[
            SeriesAlert(
                t=iso(a.timestamp), sensor_id=a.sensor_id, type=a.type,
                title=texto.alert_title(a.type, s.type), message=a.message,
            )
            for a, s in avisos
        ],
        weather=clima,
    )


def last_reading(session: Session, sensor: Sensor) -> Optional[SensorData]:
    return session.exec(
        select(SensorData)
        .where(SensorData.sensor_id == sensor.id)
        .order_by(col(SensorData.timestamp).desc(), col(SensorData.id).desc())
        .limit(1)
    ).first()


def minutes_since(last: Optional[SensorData], now: Optional[datetime] = None) -> Optional[int]:
    """Minutos desde la última lectura (None si no hay ninguna)."""
    if last is None:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0, int((now - to_utc(last.timestamp)).total_seconds() // 60))


def is_stale(last: Optional[SensorData], now: Optional[datetime] = None) -> bool:
    minutes = minutes_since(last, now)
    return minutes is not None and minutes >= config.STALE_MINUTES


def check_stale(session: Session, now: Optional[datetime] = None) -> list[Alert]:
    """Crea un aviso CAIDO por cada sensor que lleva demasiado sin enviar datos.

    Solo hay un aviso por caída. Se cierra solo cuando llega una
    lectura nueva (ver add_reading). Los sensores que nunca han enviado nada
    no cuentan: aún no han empezado.
    """
    now = now or datetime.now(timezone.utc)
    nuevas: list[Alert] = []
    sensores = session.exec(select(Sensor).order_by(Sensor.id)).all()
    for sensor in sensores:
        if sensor.expected_seconds:
            continue
        last = last_reading(session, sensor)
        if not is_stale(last, now):
            continue
        # Un solo aviso por caída: si ya hay uno posterior a la última lectura
        # (aunque el técnico lo haya reconocido), no se repite.
        previa = session.exec(
            select(Alert)
            .where(Alert.sensor_id == sensor.id, Alert.type == STALE_TYPE)
            .order_by(col(Alert.timestamp).desc())
            .limit(1)
        ).first()
        if previa is not None and to_utc(previa.timestamp) >= to_utc(last.timestamp):
            continue
        parcel = session.get(Parcel, sensor.parcel_id)
        alert = Alert(
            sensor_id=sensor.id,
            timestamp=now,
            type=STALE_TYPE,
            message=texto.stale_message(
                parcel.name if parcel else f"Parcela {sensor.parcel_id}",
                sensor.type,
                minutes_since(last, now) or 0,
            ),
        )
        session.add(alert)
        nuevas.append(alert)
    if nuevas:
        session.commit()
        for a in nuevas:
            session.refresh(a)
        notificar.avisar(nuevas, {s.id: s for s in sensores}, session)
    return nuevas


def sensor_is_stale(sensor: Sensor, last: SensorData | None, now: datetime | None = None) -> bool:
    since = last.timestamp if last else sensor.linked_at
    if not sensor.expected_seconds:
        return is_stale(last, now)
    if since is None:
        return False
    return (to_utc(now or datetime.now(timezone.utc)) - to_utc(since)).total_seconds() > 3 * sensor.expected_seconds


def sensor_telemetry(row):
    if row is None or not row.raw:
        return {}
    try:
        raw = json.loads(row.raw)
    except ValueError:
        return {}
    if not isinstance(raw, dict):
        return {}
    result = {}
    for key, aliases, low, high in (
        ("battery_pct", ("battery_pct", "battery", "bateria", "estado_bateria"), 0, 100),
        ("signal_dbm", ("signal_dbm", "rssi"), -200, 0),
    ):
        for alias in aliases:
            value = raw.get(alias)
            if type(value) in (int, float) and low <= value <= high:
                result[key] = value
                break
    return result


def dashboard(session: Session, visible: set[int] | None = None, user: User | None = None) -> DashboardOut:
    parcel_query = select(Parcel).order_by(Parcel.id)
    sensor_query = select(Sensor).order_by(Sensor.id)
    if visible is not None:
        parcel_query = parcel_query.where(Parcel.id.in_(visible))
        sensor_query = sensor_query.where(Sensor.parcel_id.in_(visible))
    parcels = session.exec(parcel_query).all()
    sensors = session.exec(sensor_query).all()
    sensor_by_id = {s.id: s for s in sensors}

    photo_revisions = dict(session.exec(select(ParcelImage.parcel_id, ParcelImage.revision)
        .where(ParcelImage.parcel_id.in_([p.id for p in parcels]))).all())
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
                    source=("arduino" if s.id.startswith(f"arduino-{s.parcel_id}-")
                            else "open_meteo" if "Open-Meteo, estimados" in s.description
                            else "device" if s.device_user_id is not None else None),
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
                    minutes_since=minutes_since(last),
                    **sensor_telemetry(last),
                )
            )
        summaries.append(
            ParcelSummary(id=p.id, permissions=permissions(session, user, p.id), name=p.name, location=p.location, zone=p.zone, area_ha=p.area_ha, lat=p.lat, lon=p.lon, polygon=polygon_of(p), photo_revision=photo_revisions.get(p.id), photo_url=p.photo_url, crop=p.crop, soil_type=p.soil_type, kc=p.kc, indoor_cover=p.indoor_cover, sensors=items)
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
