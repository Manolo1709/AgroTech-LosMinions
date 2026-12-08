# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Envia avisos nuevos a Telegram si esta configurado."""

import re
import smtplib
import threading
from typing import Callable, Iterable, Optional

import httpx
from sqlmodel import Session

from backend import config, limite, texto
from backend.access import visible_parcels
from backend.models import Alert, Sensor

TELEGRAM_URL = "https://api.telegram.org/bot{token}/sendMessage"


def activo() -> bool:
    return bool(config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT)


def mensaje(alert: Alert, sensor: Optional[Sensor]) -> str:
    titulo = texto.alert_title(alert.type, sensor.type if sensor else "")
    return f"⚠️ {titulo}\n{alert.message}"


def _enviar(textos: list[str], post: Optional[Callable] = None) -> None:
    post = post or httpx.post
    for t in textos:
        try:
            post(TELEGRAM_URL.format(token=config.TELEGRAM_TOKEN), json={"chat_id": config.TELEGRAM_CHAT, "text": t}, timeout=8.0)
        except Exception:
            pass  # sin red o Telegram caído: el aviso sigue estando en la app


EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def email_valido(texto_: str) -> bool:
    return bool(EMAIL.fullmatch(texto_)) and len(texto_) <= 120


def enviar_invitacion(email: str, user_id: int) -> None:
    from backend import alert_email

    if not alert_email.configured() or limite.reservar_envio_correo("invitacion", user_id, email):
        return

    def enviar():
        try:
            alert_email.send(
                email, "Invitación a Tilth",
                "Te han invitado a colaborar en Tilth. Entra o regístrate con esta dirección de Google.\n\n"
                + config.INVITE_LOGIN_URL,
            )
        except (OSError, ValueError, smtplib.SMTPException):
            # El acceso y la invitación ya quedaron guardados.
            pass

    threading.Thread(target=enviar, daemon=True).start()


def avisar(alertas: Iterable[Alert], sensores: dict[str, Sensor], session: Session) -> None:
    if not activo():
        return
    compartidas = visible_parcels(session, None, demo=True)
    textos = [mensaje(alerta, sensor) for alerta in alertas
              if (sensor := sensores.get(alerta.sensor_id)) is not None and sensor.parcel_id in compartidas]
    if textos:
        threading.Thread(target=_enviar, args=(textos,), daemon=True).start()
