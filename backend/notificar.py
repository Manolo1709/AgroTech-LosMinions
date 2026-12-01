# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Envío de avisos nuevos a Telegram (opcional).

Sin AGRO_TELEGRAM_TOKEN y AGRO_TELEGRAM_CHAT no hace nada. El envío va en un hilo aparte y un fallo
de red nunca afecta a quien registra la lectura.
"""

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


def avisar(alertas: Iterable[Alert], sensores: dict[str, Sensor], post: Optional[Callable] = None, esperar: bool = False) -> None:
    """Manda a Telegram los avisos nuevos. `esperar` solo lo usan los tests."""
    if not activo():
        return
    textos = [mensaje(a, sensores.get(a.sensor_id)) for a in alertas]
    if not textos:
        return
    hilo = threading.Thread(target=_enviar, args=(textos, post), daemon=True)
    hilo.start()
    if esperar:
        hilo.join()
