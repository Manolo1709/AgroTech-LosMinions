# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copias de seguridad de la base de datos SQLite.

Se usa la copia en caliente de sqlite3 (coherente aunque entren lecturas mientras tanto), se comprime
con gzip y se guardan las últimas AGRO_BACKUP_KEEP. Con otro motor (PostgreSQL, MySQL) la copia es
cosa del servidor de base de datos y aquí se avisa de ello.
"""

import asyncio
import gzip
import re
import shutil
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.engine import make_url

from backend import config

NOMBRE = re.compile(r"^tilth-\d{8}-\d{6}\.db\.gz$")


class ErrorCopia(Exception):
    pass


def _origen() -> Path:
    url = make_url(config.DATABASE_URL)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise ErrorCopia("Las copias automáticas solo funcionan con SQLite; con otra base de datos se hacen en su servidor")
    return Path(url.database)


def carpeta() -> Path:
    return Path(config.BACKUP_DIR)


def crear(ahora: Optional[datetime] = None) -> Path:
    """Hace una copia nueva y borra las más antiguas que sobren."""
    origen = _origen()
    if not origen.is_file():
        raise ErrorCopia("No se encuentra el fichero de la base de datos")
    ahora = ahora or datetime.now(timezone.utc)
    destino = carpeta()
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / f"tilth-{ahora:%Y%m%d-%H%M%S}.db.gz"
    with tempfile.TemporaryDirectory(dir=destino) as tmp:
        plano = Path(tmp) / "copia.db"
        src, dst = sqlite3.connect(str(origen)), sqlite3.connect(str(plano))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        comprimida = Path(tmp) / final.name
        with open(plano, "rb") as a, gzip.open(comprimida, "wb") as b:
            shutil.copyfileobj(a, b)
        comprimida.replace(final)
    purgar()
    return final


def listar() -> list[dict]:
    """Copias guardadas, la más reciente primero."""
    d = carpeta()
    if not d.is_dir():
        return []
    out = []
    for p in sorted((p for p in d.iterdir() if NOMBRE.match(p.name)), reverse=True):
        st = p.stat()
        out.append({"name": p.name, "size": st.st_size, "created": datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return out


def purgar(guardar: Optional[int] = None) -> int:
    """Deja solo las `guardar` más recientes; devuelve cuántas borró."""
    guardar = max(1, config.BACKUP_KEEP if guardar is None else guardar)
    sobran = listar()[guardar:]
    for c in sobran:
        (carpeta() / c["name"]).unlink(missing_ok=True)
    return len(sobran)


def ruta_de(nombre: str) -> Optional[Path]:
    """Ruta de una copia por su nombre; solo nombres con el formato propio (nada de rutas)."""
    if not NOMBRE.match(nombre):
        return None
    p = carpeta() / nombre
    return p if p.is_file() else None


def toca_copia(ahora: Optional[float] = None) -> bool:
    """True si no hay copias o la última tiene más de AGRO_BACKUP_HOURS horas."""
    if config.BACKUP_HOURS <= 0:
        return False
    copias = listar()
    if not copias:
        return True
    ultima = (carpeta() / copias[0]["name"]).stat().st_mtime
    return (ahora or time.time()) - ultima >= config.BACKUP_HOURS * 3600


async def vigilar(cada_segundos: int = 3600) -> None:
    """Tarea de fondo: cada hora comprueba si toca una copia automática."""
    while True:
        try:
            if toca_copia():
                await asyncio.to_thread(crear)
        except ErrorCopia:
            return  # otra base de datos: no hay nada que vigilar
        except Exception:
            pass  # un fallo puntual (disco lleno...) no debe tumbar la API; se reintenta en una hora
        await asyncio.sleep(cada_segundos)
