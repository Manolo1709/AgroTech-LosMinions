# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Límite de intentos de inicio de sesión fallidos, por IP.

Tras MAX_FALLOS contraseñas incorrectas desde la misma IP en VENTANA segundos, esa IP
no puede volver a intentarlo hasta que pase el tiempo. Un acierto borra sus fallos.
Se guarda en memoria: vale para un solo proceso (el despliegue actual) y se vacía al
reiniciar. Es la segunda capa; la primera es el límite de peticiones de nginx.
"""

import ipaddress
import threading
import time
from collections import deque

MAX_FALLOS = 5
MAX_FALLOS_CUENTA = 15
VENTANA = 15 * 60  # segundos

_fallos: dict[str, deque] = {}
_cerrojo = threading.Lock()


def ip_real(ip_conexion: str, cabeceras) -> str:
    """IP del usuario. Solo se cree a la cabecera X-Real-IP (la pone nginx a partir de la de
    Cloudflare) si la conexión llega de la propia máquina, es decir, del proxy. Si alguien
    llegara directo a la app, la cabecera la podría inventar él, así que se ignora."""
    try:
        local = ipaddress.ip_address(ip_conexion).is_loopback
    except ValueError:
        local = False
    if local:
        real = (cabeceras.get("x-real-ip") or "").strip()
        try:
            return str(ipaddress.ip_address(real))
        except ValueError:
            pass
    return ip_conexion or "desconocida"


def _limpiar(cola: deque, ahora: float) -> None:
    while cola and ahora - cola[0] > VENTANA:
        cola.popleft()


def espera(ip: str, max_fallos: int = MAX_FALLOS) -> int:
    """Segundos que le faltan a esa IP para poder volver a intentarlo (0 si puede ya)."""
    ahora = time.monotonic()
    with _cerrojo:
        cola = _fallos.get(ip)
        if not cola:
            return 0
        _limpiar(cola, ahora)
        if len(cola) < max_fallos:
            return 0
        return max(1, int(VENTANA - (ahora - cola[0])) + 1)


def anotar_fallo(ip: str) -> None:
    ahora = time.monotonic()
    with _cerrojo:
        cola = _fallos.setdefault(ip, deque())
        _limpiar(cola, ahora)
        cola.append(ahora)
        if len(_fallos) > 10_000:  # que no crezca sin fin si llegan muchas IPs distintas
            for clave in [k for k, c in _fallos.items() if not c or ahora - c[-1] > VENTANA]:
                _fallos.pop(clave, None)


def anotar_acierto(ip: str) -> None:
    with _cerrojo:
        _fallos.pop(ip, None)


def mensaje_espera(segundos: int) -> str:
    minutos = max(1, round(segundos / 60))
    return f"Demasiados intentos fallidos. Vuelve a probar dentro de {minutos} min."
