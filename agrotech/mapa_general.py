# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mapa general (/mapa): todas las parcelas con su estado, sus sensores colocados y la humedad del suelo."""

import reflex as rx

from agrotech.rutas import ruta
from agrotech.vistas import MARGEN, cabecera, etiqueta, titulo_pantalla
from marca.tokens import COLOR, RADIUS


def _pagina(titulo: str, texto: str, iframe: str, enlace_texto: str, enlace: str) -> rx.Component:
    return rx.box(
        cabecera(),
        rx.vstack(
            rx.link(rx.text("← Volver a las parcelas", style=etiqueta), href="/", underline="always"),
            rx.heading(titulo, style=titulo_pantalla),
            rx.text(texto, style={"color": COLOR["bruma_muted"], "max_width": "46rem"}),
            rx.link(rx.text(enlace_texto, style=etiqueta), href=enlace, underline="always"),
            rx.box(
                rx.el.iframe(
                    src=ruta(iframe),
                    title=titulo,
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


def pagina() -> rx.Component:
    return _pagina(
        "Mapa de las parcelas",
        "Cada parcela se colorea según su estado. Activa la humedad para ver dónde está más seco el suelo.",
        "/mapa-general.html",
        "Ver en 3D →",
        "/mapa-3d",
    )


def pagina_3d() -> rx.Component:
    return _pagina(
        "Mapa 3D",
        "Cada parcela es un volumen: cuanto más alta, más húmedo está el suelo. El color es su estado.",
        "/vista-3d.html",
        "← Mapa normal",
        "/mapa",
    )
