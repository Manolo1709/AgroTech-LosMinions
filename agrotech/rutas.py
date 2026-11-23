# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rutas de la interfaz. Si la app cuelga de un prefijo (AGRO_FRONTEND_PATH=/app),
los enlaces y las imágenes escritas a mano necesitan ese prefijo."""
import os

PREFIJO = os.environ.get("AGRO_FRONTEND_PATH", "").rstrip("/")


def ruta(destino: str) -> str:
    return f"{PREFIJO}{destino}" if PREFIJO else destino
