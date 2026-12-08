# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mapa general (/mapa): todas las parcelas con su estado, sus sensores colocados y la humedad del suelo."""

import reflex as rx

from agrotech.rutas import ruta
from agrotech import ui


def _pagina(titulo: str, texto: str, iframe: str) -> rx.Component:
    # El mapa ocupa toda la pantalla; los controles (buscador y capas) flotan encima, dentro del iframe.
    return ui.pagina(
        "mapa",
        rx.el.div(
            rx.el.iframe(src=ruta(iframe), title=titulo + ". " + texto),
            rx.el.h1(titulo, class_name="sr-only"),
            class_name="mapa-pantalla",
        ),
        pantalla_completa=True,
    )


def pagina() -> rx.Component:
    return _pagina(
        "Mapa",
        "Cada parcela se colorea según su estado. Activa la humedad para ver dónde está más seco el suelo.",
        "/mapa-general.html",
    )

