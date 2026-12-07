# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Envío de avisos nuevos a Telegram y por correo (los dos opcionales).

Telegram se activa con AGRO_TELEGRAM_TOKEN y AGRO_TELEGRAM_CHAT. El correo, con AGRO_SMTP_HOST: lo reciben
los usuarios que lo han pedido en la página de Avisos. El envío va en un hilo aparte y un fallo de red
nunca afecta a quien registra la lectura.
"""

import re
import smtplib
from email.message import EmailMessage

import threading
from typing import Callable, Iterable, Optional

import httpx
from sqlmodel import Session, select

from backend import config, texto
from backend.access import visible_parcels
from backend.models import Alert, Sensor, User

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


def correo_activo() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_FROM)


def email_valido(texto_: str) -> bool:
    return bool(EMAIL.fullmatch(texto_)) and len(texto_) <= 120


def enviar_correo(destinos: list[str], asunto: str, cuerpo: str, smtp_clase: Optional[Callable] = None) -> None:
    """Manda un correo con el servidor SMTP configurado. Lanza la excepción si falla (quien llama decide)."""
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = config.SMTP_FROM
    msg["To"] = ", ".join(destinos)
    msg.set_content(cuerpo)
    ssl = config.SMTP_SEGURIDAD == "ssl"
    clase = smtp_clase or (smtplib.SMTP_SSL if ssl else smtplib.SMTP)
    with clase(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as smtp:
        if config.SMTP_SEGURIDAD == "starttls":
            smtp.starttls()
        if config.SMTP_USER:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(msg)


def enviar_invitacion(email: str) -> None:
    if not correo_activo():
        return

    def enviar():
        try:
            enviar_correo(
                [email], "Invitación a Tilth",
                "Te han invitado a colaborar en Tilth. Entra o regístrate con esta dirección de Google.\n\n"
                + config.INVITE_LOGIN_URL,
            )
        except Exception:
            # El acceso y la invitación ya quedaron guardados.
            pass

    threading.Thread(target=enviar, daemon=True).start()


def _enviar_correos(destinos: list[str], textos: list[str], smtp_clase: Optional[Callable] = None) -> None:
    asunto = textos[0].splitlines()[0].lstrip("⚠️ ").strip() if len(textos) == 1 else f"{len(textos)} avisos nuevos"
    asunto = "Tilth: " + asunto
    cuerpo = "\n\n".join(textos) + "\n\nPuedes dejar de recibir estos correos en la página de Avisos de Tilth."
    try:
        enviar_correo(destinos, asunto, cuerpo, smtp_clase)
    except Exception:
        pass  # el aviso sigue estando en la app


def avisar(
    alertas: Iterable[Alert],
    sensores: dict[str, Sensor],
    post: Optional[Callable] = None,
    esperar: bool = False,
    session: Optional[Session] = None,
    smtp_clase: Optional[Callable] = None,
) -> None:
    """Manda los avisos nuevos a Telegram y por correo. `esperar` y las clases de envío solo los usan los tests."""
    alertas = list(alertas)
    if not alertas:
        return
    entradas = [(sensor.parcel_id, mensaje(a, sensor)) for a in alertas
                if (sensor := sensores.get(a.sensor_id)) is not None]
    hilos = []
    if session is not None and activo():
        compartidas = visible_parcels(session, None, demo=True)
        telegram = [texto for pid, texto in entradas if pid in compartidas]
        if telegram:
            hilos.append(threading.Thread(target=_enviar, args=(telegram, post), daemon=True))
    if session is not None and correo_activo():
        usuarios = session.exec(select(User).where(User.avisos_email == True, User.email != "")).all()  # noqa: E712
        por_correo: dict[str, set[int]] = {}
        for user in usuarios:
            visibles = visible_parcels(session, user)
            por_correo.setdefault(user.email, set()).update(visibles)
        for email, visibles in por_correo.items():
            propios = [texto for pid, texto in entradas if pid in visibles]
            if propios:
                hilos.append(threading.Thread(target=_enviar_correos, args=([email], propios, smtp_clase), daemon=True))
    for h in hilos:
        h.start()
    if esperar:
        for h in hilos:
            h.join()
