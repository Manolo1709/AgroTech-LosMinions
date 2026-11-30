# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fotos de las fincas: se guardan como ficheros y, si no hay foto, se dibuja una ilustración del cultivo."""

import hashlib
from pathlib import Path
from typing import Optional

from backend import config

# Tipo de imagen por sus primeros bytes (no nos fiamos de lo que diga el cliente).
FIRMAS = [(b"\xff\xd8\xff", "jpg", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "png", "image/png")]
TIPOS = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


class ErrorFoto(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


def detectar(datos: bytes) -> str:
    """Extensión según el contenido; lanza ErrorFoto si no es JPEG, PNG o WebP."""
    for firma, ext, _ in FIRMAS:
        if datos.startswith(firma):
            return ext
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "webp"
    raise ErrorFoto(415, "La foto debe ser JPEG, PNG o WebP")


def _ruta(parcel_id: int, ext: str) -> Path:
    return Path(config.FOTOS_DIR) / f"parcela-{int(parcel_id)}.{ext}"


def guardar(parcel_id: int, datos: bytes) -> str:
    if not datos:
        raise ErrorFoto(422, "No se recibió ninguna foto")
    if len(datos) > config.FOTO_MAX_BYTES:
        raise ErrorFoto(413, f"La foto pesa demasiado (máximo {config.FOTO_MAX_BYTES // (1024 * 1024)} MB)")
    ext = detectar(datos)
    borrar(parcel_id)
    ruta = _ruta(parcel_id, ext)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos)
    return ext


def borrar(parcel_id: int) -> None:
    for ext in TIPOS:
        _ruta(parcel_id, ext).unlink(missing_ok=True)


def leer(parcel_id: int) -> Optional[tuple[bytes, str]]:
    """(bytes, tipo MIME) de la foto guardada, o None."""
    for ext, mime in TIPOS.items():
        ruta = _ruta(parcel_id, ext)
        if ruta.is_file():
            return ruta.read_bytes(), mime
    return None


def ilustracion(cultivo: str, nombre: str) -> str:
    """SVG de relleno cuando la finca no tiene foto: un campo con surcos, de un verde propio de cada cultivo."""
    matiz = int(hashlib.md5(cultivo.encode()).hexdigest()[:4], 16) % 70 + 70  # tonos verdes y amarillentos
    surcos = "".join(
        f'<path d="M-20 {170 + i * 22} Q200 {140 + i * 22} 420 {170 + i * 22}" stroke="hsl({matiz},35%,{26 + i * 3}%)" stroke-width="9" fill="none"/>'
        for i in range(6)
    )
    cultivo_txt = (cultivo or "").replace("&", "").replace("<", "").replace(">", "")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300" preserveAspectRatio="xMidYMid slice">'
        f'<defs><linearGradient id="c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f1e9c8"/><stop offset=".55" stop-color="#cfd9a8"/></linearGradient></defs>'
        '<rect width="400" height="300" fill="url(#c)"/>'
        f'<circle cx="320" cy="60" r="26" fill="#f4d56b"/>{surcos}'
        f'<text x="16" y="282" font-family="sans-serif" font-size="16" fill="#13140e" opacity=".7">{cultivo_txt}</text></svg>'
    )
