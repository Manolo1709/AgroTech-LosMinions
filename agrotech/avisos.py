# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Portal de notificaciones (/avisos): todos los avisos con filtros, y marcarlos como vistos."""

import reflex as rx

from agrotech.rutas import ruta
from agrotech.vistas import MARGEN, cabecera, etiqueta, titulo_pantalla
from marca.tokens import COLOR, RADIUS


def pagina() -> rx.Component:
    return rx.box(
        cabecera(),
        rx.vstack(
            rx.link(rx.text("← Volver a las parcelas", style=etiqueta), href="/", underline="always"),
            rx.heading("Avisos", style=titulo_pantalla),
            rx.text(
                "Todo lo que han avisado los sensores: valores fuera de rango y sensores sin señal. Filtra por parcela o estado.",
                style={"color": COLOR["bruma_muted"], "max_width": "46rem"},
            ),
            rx.box(
                rx.el.iframe(
                    src=ruta("/lista-avisos.html"),
                    title="Avisos de las parcelas",
                    style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                ),
                height="min(42rem, 80vh)",
                width="100%",
                max_width="64rem",
                border=f"1px solid {COLOR['linea']}",
                border_radius=RADIUS["base"],
            ),
            rx.heading("Avisos por correo", size="5", margin_top="1.5rem"),
            rx.box(
                rx.el.iframe(
                    src=ruta("/correo-avisos.html"),
                    title="Avisos por correo",
                    loading="lazy",
                    style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                ),
                height="min(15rem, 80vh)",
                width="100%",
                max_width="64rem",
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
