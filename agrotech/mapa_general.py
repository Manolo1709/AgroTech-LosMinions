# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mapa general (/mapa): todas las parcelas con su estado, sus sensores colocados y la humedad del suelo."""

import reflex as rx

from agrotech.rutas import ruta
from agrotech.vistas import MARGEN, cabecera, etiqueta, titulo_pantalla
from marca.tokens import COLOR, RADIUS


def pagina() -> rx.Component:
    return rx.box(
        cabecera(),
        rx.vstack(
            rx.link(rx.text("← Volver a las parcelas", style=etiqueta), href="/", underline="always"),
            rx.heading("Mapa de las parcelas", style=titulo_pantalla),
            rx.text(
                "Cada parcela se colorea según su estado. Activa la humedad para ver dónde está más seco el suelo.",
                style={"color": COLOR["bruma_muted"], "max_width": "46rem"},
            ),
            rx.box(
                rx.el.iframe(
                    src=ruta("/mapa-general.html"),
                    title="Mapa con todas las parcelas",
                    style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                ),
                height="min(46rem, 80vh)",
                width="100%",
                border=f"1px solid {COLOR['linea']}",
                border_radius=RADIUS["base"],
            ),
            spacing="4",
            align="start",
            margin_top="2.5rem",
            padding_x=MARGEN,
            padding_bottom="4rem",
            max_width="96rem",
            margin_x="auto",
        ),
        min_height="100vh",
    )
