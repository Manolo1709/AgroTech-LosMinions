"""Entrega de avisos por correo respetando el acceso de cada cuenta."""

import logging
import re
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import delete, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from backend import config, services
from backend.access import PERSONAL_ROLES
from backend.models import AccessGrant, Alert, EmailDelivery, GroupParcel, Parcel, ParcelGroup, Sensor, User, utcnow

logger = logging.getLogger(__name__)


def configured():
    return bool(config.SMTP_HOST and config.SMTP_FROM and config.SMTP_SEGURIDAD in {"ssl", "starttls"})


def valid_address(value):
    return bool(re.fullmatch(r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", value))


def send(address, subject, body):
    if not configured():
        raise ValueError("El envío requiere un servidor SMTP con TLS")
    if not valid_address(address):
        raise ValueError("El destinatario del correo no es válido")
    message = EmailMessage()
    message["From"] = config.SMTP_FROM
    message["To"] = address
    message["Subject"] = subject
    message.set_content(body)
    context = ssl.create_default_context()
    host, port = config.SMTP_HOST, config.SMTP_PORT
    connection = (smtplib.SMTP_SSL(host, port, timeout=10, context=context)
                  if config.SMTP_SEGURIDAD == "ssl" else smtplib.SMTP(host, port, timeout=10))
    with connection as smtp:
        if config.SMTP_SEGURIDAD == "starttls":
            smtp.starttls(context=context)
        if config.SMTP_USER:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(message)


def deliver(session):
    if not configured():
        return
    cutoff = utcnow() - timedelta(days=1)
    groups = (select(GroupParcel.group_id).join(ParcelGroup, ParcelGroup.id == GroupParcel.group_id)
              .where(GroupParcel.parcel_id == Parcel.id, ParcelGroup.holding_id == Parcel.holding_id)
              .correlate(Parcel))
    granted = (select(AccessGrant.id).where(
        AccessGrant.user_id == User.id,
        or_(AccessGrant.parcel_id == Parcel.id, AccessGrant.holding_id == Parcel.holding_id,
            col(AccessGrant.group_id).in_(groups)),
    ).correlate(User, Parcel).exists())
    delivered = select(EmailDelivery.alert_id).where(
        EmailDelivery.alert_id == Alert.id, EmailDelivery.user_id == User.id,
    ).exists()
    query = select(Alert, User).select_from(Alert).join(Sensor).join(Parcel).join(
        User, col(User.email_enabled_at) <= Alert.timestamp,
    ).where(Alert.timestamp >= cutoff, col(Alert.resolved).is_(False),
            col(User.avisos_email).is_(True), col(User.role).in_(PERSONAL_ROLES),
            or_(User.role == "admin", granted),
            ~delivered, ~services.seen_condition(User))
    rows = session.exec(query.order_by(Alert.timestamp).limit(30)).all()
    for alert, user in rows:
        if not valid_address(user.email):
            continue
        receipt = EmailDelivery(alert_id=alert.id, user_id=user.id)
        address = user.email
        session.add(receipt)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            continue
        try:
            send(address, "Tilth · Nuevo aviso", "Abre Tilth con tu cuenta para consultar el aviso.")
        except (OSError, smtplib.SMTPException):
            logger.warning("No pudo entregarse un aviso por correo")
    session.exec(delete(EmailDelivery).where(col(EmailDelivery.created_at) < cutoff))
    session.commit()
