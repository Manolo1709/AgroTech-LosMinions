# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rutas de la interfaz. Si la app cuelga de un prefijo (AGRO_FRONTEND_PATH=/app),
los enlaces y las imágenes escritas a mano necesitan ese prefijo."""
import json
import os
from urllib.parse import quote

import reflex as rx

PREFIJO = os.environ.get("AGRO_FRONTEND_PATH", "").rstrip("/")


def ruta(destino: str) -> str:
    return f"{PREFIJO}{destino}" if PREFIJO else destino


# Login: siempre es la página de entrar de la landing (landing/entrar.html), que pide el token a
# /api/auth/login y lo guarda en localStorage ("tilth_token"), el mismo sitio de donde lo lee la app.
# En producción la sirve nginx en /entrar.html. En local (reflex run, sin la landing delante) la app
# sirve una copia en /entrar.html, preparada por preparar_login_local() en agrotech.py.
LOGIN_EN_LANDING = True


def url_entrar(siguiente: str = "") -> str:
    """Dirección del login. `siguiente` es la página de la app a la que volver (p. ej. "/gestion")."""
    if not LOGIN_EN_LANDING:
        return "/entrar"
    return "/entrar.html" + (f"?siguiente={quote(ruta(siguiente))}" if siguiente else "")


def ir_a_entrar(siguiente: str = ""):
    """Evento que lleva al login. La página de la landing está fuera de la app, así que se va con
    una navegación normal del navegador, no con el enrutador de Reflex (que le añadiría /app)."""
    if not LOGIN_EN_LANDING:
        return rx.redirect("/entrar")
    return rx.call_script(f"window.location.assign({json.dumps(url_entrar(siguiente))})")


def enlace_entrar(hijo: rx.Component, siguiente: str = "", style: dict | None = None) -> rx.Component:
    """Enlace al login. En producción es un <a> del HTML tal cual (rx.el.A): rx.link y rx.el.a pasan
    por el enrutador de Reflex, que le pondría /app delante, y la página de la landing está fuera de /app."""
    estilo = {"text_decoration": "none", **(style or {})}
    if not LOGIN_EN_LANDING:
        return rx.link(hijo, href="/entrar", underline="none", style=estilo)
    return rx.el.A.create(hijo, href=url_entrar(siguiente), style=estilo)
