"""Comprobaciones a partir de lecturas reales y previsiones de lluvia."""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from statistics import median

from sqlalchemy import delete
from sqlmodel import Session, col, select

from backend import db, services, tiempo
from backend.models import Parcel, ParcelEvent, RainForecast, ScheduledIrrigation, Sensor, SensorData, utcnow

logger = logging.getLogger(__name__)
HOUR = timedelta(hours=1)
RESPONSE_WAIT = timedelta(hours=3)


def watering_response(session: Session, event: ParcelEvent, now=None) -> dict:
    now = now or utcnow()
    start = services.to_utc(event.timestamp)
    end = start + RESPONSE_WAIT
    result = {"t": services.iso(start), "status": "waiting", "available_at": services.iso(end), "sensors": []}
    if now < end:
        return result
    overlap = session.exec(select(ParcelEvent.id).where(
        ParcelEvent.parcel_id == event.parcel_id, ParcelEvent.kind == "riego", ParcelEvent.id != event.id,
        ParcelEvent.timestamp >= start - RESPONSE_WAIT, ParcelEvent.timestamp <= end,
    )).first()
    if overlap is not None:
        return {**result, "status": "overlap"}
    sensors = session.exec(select(Sensor).where(Sensor.parcel_id == event.parcel_id,
                                               Sensor.type == "humedad_suelo").order_by(Sensor.id)).all()
    if not sensors:
        return {**result, "status": "no_sensors"}
    groups = {sensor.id: ([], []) for sensor in sensors}
    samples = session.exec(select(SensorData.sensor_id, SensorData.timestamp, SensorData.value).where(
        col(SensorData.sensor_id).in_(groups), SensorData.timestamp >= start - HOUR, SensorData.timestamp <= end,
    ))
    for sid, when, value in samples:
        stamp = services.to_utc(when)
        if stamp < start:
            groups[sid][0].append(value)
        elif stamp >= start + timedelta(minutes=30):
            groups[sid][1].append(value)
    for sensor in sensors:
        before, after = groups[sensor.id]
        a = round(median(before), 2) if len(before) >= 2 else None
        b = round(median(after), 2) if len(after) >= 2 else None
        delta = round(b - a, 2) if a is not None and b is not None else None
        result["sensors"].append(dict(id=sensor.id, label=sensor.description or sensor.id, unit=sensor.unit,
                                     before=a, after=b, delta=delta,
                                     status="insufficient" if delta is None else "measured" if sensor.unit != "%" else "up" if delta >= 2
                                     else "down" if delta <= -2 else "stable"))
    return {**result, "status": "ready"}


def _coordinates(parcel):
    return f"{parcel.lat:.4f},{parcel.lon:.4f}"


def capture_forecasts():
    now = utcnow()
    with Session(db.engine) as session:
        upcoming = select(ScheduledIrrigation.parcel_id).where(
            ScheduledIrrigation.status == "pendiente", ScheduledIrrigation.start > now,
            ScheduledIrrigation.start <= now + timedelta(hours=54),
        )
        parcels = session.exec(select(Parcel).where(col(Parcel.id).in_(upcoming), Parcel.indoor_cover.is_(False),
                                                    col(Parcel.lat).is_not(None), col(Parcel.lon).is_not(None))).all()
        targets = []
        for parcel in parcels:
            key = _coordinates(parcel)
            latest = session.exec(select(RainForecast.id).where(
                RainForecast.parcel_id == parcel.id, RainForecast.coordinates == key,
                RainForecast.captured_at >= now - timedelta(hours=6),
            ).limit(1)).first()
            if latest is None:
                targets.append((parcel.id, parcel.lat, parcel.lon, key))
        session.exec(delete(RainForecast).where(RainForecast.captured_at < now - timedelta(days=3)))
        session.commit()
    downloaded = {}
    for pid, lat, lon, key in targets:
        if key not in downloaded:
            try:
                downloaded[key] = tiempo.lluvia_horaria(lat, lon)
            except Exception:
                downloaded[key] = {}
                logger.warning("No pudo actualizarse una prevision de lluvia")
        if downloaded[key]:
            with Session(db.engine) as session:
                parcel = session.get(Parcel, pid)
                if parcel and parcel.lat == lat and parcel.lon == lon:
                    session.add(RainForecast(parcel_id=pid, captured_at=now, coordinates=key,
                                             hours_json=json.dumps(downloaded[key])))
                    session.commit()


async def forecast_worker():
    await asyncio.sleep(30)
    while True:
        try:
            await asyncio.to_thread(capture_forecasts)
        except Exception:
            logger.exception("No pudieron actualizarse las previsiones de riego")
        await asyncio.sleep(1800)


def review_forecasts(session, irrigations, now=None):
    now = now or utcnow()
    plans = [(plan, services.to_utc(datetime.fromisoformat(plan.start))) for plan in irrigations
             if plan.status == "pendiente"]
    upcoming = [(plan, start) for plan, start in plans if now < start <= now + timedelta(hours=48)]
    if not upcoming:
        return []
    ids = {plan.parcel_id for plan, _ in upcoming}
    parcels = {p.id: p for p in session.exec(select(Parcel).where(col(Parcel.id).in_(ids)))}
    snapshots = {}
    for snapshot in session.exec(select(RainForecast).where(
        col(RainForecast.parcel_id).in_(ids), RainForecast.captured_at >= now - timedelta(hours=36),
    ).order_by(col(RainForecast.captured_at).desc())):
        snapshots.setdefault(snapshot.parcel_id, []).append(snapshot)
    warnings = []
    for plan, start in upcoming:
        parcel = parcels.get(plan.parcel_id)
        if not parcel or parcel.indoor_cover or parcel.lat is None or parcel.lon is None:
            continue
        available = [item for item in snapshots.get(parcel.id, []) if item.coordinates == _coordinates(parcel)]
        if len(available) < 2:
            continue
        current = available[0]
        if services.to_utc(current.captured_at) < now - timedelta(hours=12):
            continue
        previous = next((item for item in available[1:] if
                         services.to_utc(current.captured_at) - services.to_utc(item.captured_at) >= timedelta(hours=5)), None)
        if previous is None:
            continue
        end = start.replace(minute=0, second=0, microsecond=0)
        begin = max(now, end - timedelta(hours=24)).replace(minute=0, second=0, microsecond=0)
        first = begin + HOUR
        buckets = [services.iso(first + i * HOUR) for i in range(max(0, int((end - begin) / HOUR)))]
        latest, earlier = json.loads(current.hours_json), json.loads(previous.hours_json)
        if len(buckets) < 3 or not all(hour in latest and hour in earlier for hour in buckets):
            continue
        new_mm, old_mm = round(sum(latest[hour] for hour in buckets), 1), round(sum(earlier[hour] for hour in buckets), 1)
        if new_mm >= 5 and new_mm - old_mm >= 4:
            warnings.append(dict(irrigation_id=plan.id, previous_mm=old_mm, current_mm=new_mm,
                                 previous_at=services.iso(previous.captured_at), current_at=services.iso(current.captured_at),
                                 from_time=services.iso(begin), to_time=services.iso(end)))
    return warnings
