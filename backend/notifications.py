
"""Detección de sensores sin lecturas y entrega a dispositivos registrados."""

import asyncio
import logging
import os
from datetime import timedelta

from sqlalchemy import update
from sqlmodel import Session, col, select

from backend import alert_email, db, services
from backend.access import visible_parcels
from backend.models import Alert, Parcel, PushDelivery, PushDevice, Sensor, User, utcnow

logger = logging.getLogger(__name__)


def detect_offline(session: Session) -> None:
    now = utcnow()
    ids = session.exec(select(Sensor.id).where(col(Sensor.expected_seconds).is_not(None))).all()
    for sensor_id in ids:
        sensor = session.get(Sensor, sensor_id)
        if sensor is None or not services.sensor_is_stale(sensor, services.last_reading(session, sensor), now):
            continue
        # Serializar con la entrada de lecturas antes de verificar de nuevo.
        session.exec(update(Sensor).where(Sensor.id == sensor_id).values(expected_seconds=Sensor.expected_seconds))
        session.refresh(sensor)
        if not services.sensor_is_stale(sensor, services.last_reading(session, sensor), now):
            session.rollback()
            continue
        active = session.exec(select(Alert.id).where(
            Alert.sensor_id == sensor_id, Alert.type == "OFFLINE", col(Alert.resolved).is_(False)
        )).first()
        if active is None:
            parcel = session.get(Parcel, sensor.parcel_id)
            session.add(Alert(sensor_id=sensor_id, timestamp=now, type="OFFLINE",
                              message=f"{parcel.name} · El sensor {sensor_id} ha dejado de enviar lecturas."))
        session.commit()


def deliver(session: Session, started_at) -> None:
    if not os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
        return
    import firebase_admin
    from firebase_admin import messaging

    try:
        firebase_admin.get_app()
    except ValueError:
        firebase_admin.initialize_app()

    incidents = session.exec(select(Alert).where(
        col(Alert.resolved).is_(False), col(Alert.acknowledged).is_(False), Alert.timestamp >= started_at,
    )).all()
    targets = session.exec(select(PushDevice, User).join(User, User.id == PushDevice.user_id)).all()
    access = {user.id: visible_parcels(session, user) for _, user in targets}
    for alert in incidents:
        sensor = session.get(Sensor, alert.sensor_id)
        if sensor is None:
            continue
        for device, user in targets:
            if sensor.parcel_id not in access[user.id] or services.has_seen(session, user, alert):
                continue
            delivery = session.get(PushDelivery, (alert.id, device.token))
            if delivery and delivery.sent:
                continue
            try:
                messaging.send(messaging.Message(
                    token=device.token,
                    data={"tilth_parcel_id": str(sensor.parcel_id), "tilth_alert_id": str(alert.id)},
                    notification=messaging.Notification(title="Tilth · Nueva incidencia", body="Abre Tilth para ver el aviso."),
                    android=messaging.AndroidConfig(notification=messaging.AndroidNotification(
                        channel_id="tilth_alerts", tag=f"tilth-{alert.id}"
                    )),
                ))
            except messaging.UnregisteredError:
                session.delete(device)
                session.commit()
                continue
            except Exception:
                logger.warning("No se pudo entregar el aviso %s; se volverá a intentar", alert.id)
                continue
            session.add(delivery or PushDelivery(alert_id=alert.id, token=device.token, user_id=user.id, sent=True))
            if delivery:
                delivery.sent = True
            session.commit()


def poll():
    with Session(db.engine) as session:
        services.check_stale(session)
        detect_offline(session)
        deliver(session, utcnow() - timedelta(days=1))
        alert_email.deliver(session)


async def worker() -> None:
    while True:
        await asyncio.sleep(15)
        try:
            await asyncio.to_thread(poll)
        except Exception:
            logger.exception("No se pudo comprobar los avisos de Tilth")
