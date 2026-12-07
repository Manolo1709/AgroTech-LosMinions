# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Envia avisos nuevos a Telegram si esta configurado."""

import re
import threading
from typing import Callable, Iterable, Optional

import httpx

from backend import config, texto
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


def avisar(alertas: Iterable[Alert], sensores: dict[str, Sensor]) -> None:
    if not activo():
        return
    textos = [mensaje(alerta, sensores.get(alerta.sensor_id)) for alerta in alertas]
    if textos:
        threading.Thread(target=_enviar, args=(textos,), daemon=True).start()
