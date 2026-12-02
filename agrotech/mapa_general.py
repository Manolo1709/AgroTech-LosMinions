# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mapa general (/mapa): todas las parcelas con su estado, sus sensores colocados y la humedad del suelo."""

import reflex as rx

from agrotech.rutas import ruta
from agrotech import ui


def _cambio(actual: str) -> rx.Component:
    return rx.el.nav(
        rx.link("Mapa", href="/mapa", underline="none", class_name="segmento", aria_current="page" if actual == "2d" else None),
        rx.link(ui.icono("capas"), "\u00a03D", href="/mapa-3d", underline="none", class_name="segmento", aria_current="page" if actual == "3d" else None),
        class_name="segmentos",
        aria_label="Tipo de mapa",
    )


def _pagina(titulo: str, texto: str, iframe: str, actual: str) -> rx.Component:
    # El mapa ocupa toda la pantalla; los controles flotan encima (los del panel, dentro del iframe,
    # y el cambio Mapa / 3D, aquí).
    return ui.pagina(
        "mapa",
        rx.el.div(
            rx.el.iframe(src=ruta(iframe), title=titulo + ". " + texto),
            rx.el.div(rx.el.h1(titulo, class_name="sr-only"), _cambio(actual), class_name="mapa-flotante"),
            class_name="mapa-pantalla",
        ),
        pantalla_completa=True,
    )


def pagina() -> rx.Component:
    return _pagina(
        "Mapa",
        "Cada parcela se colorea según su estado. Activa la humedad para ver dónde está más seco el suelo.",
        "/mapa-general.html",
        "2d",
    )


def pagina_3d() -> rx.Component:
    return _pagina(
        "Mapa 3D",
        "Cada parcela es un volumen: cuanto más alta, más húmedo está el suelo. El color es su estado.",
        "/vista-3d.html",
        "3d",
    )
