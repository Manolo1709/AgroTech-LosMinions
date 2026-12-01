# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Portal de notificaciones (/avisos): todos los avisos con filtros, y marcarlos como vistos."""

import reflex as rx

from agrotech.rutas import ruta
from agrotech import ui


def pagina() -> rx.Component:
    return ui.pagina(
        "avisos",
        ui.cabecera_pagina("Avisos", "Lo que han avisado los sensores"),
        rx.el.p("Valores fuera de rango y sensores sin señal. Filtra por parcela o estado y márcalos como vistos.",
                class_name="tenue", style={"max_width": "46rem", "margin_bottom": "20px"}),
        rx.el.div(rx.el.iframe(src=ruta("/lista-avisos.html"), title="Avisos de las parcelas"), class_name="marco",
                  style={"height": "min(46rem, calc(100vh - 260px))", "min_height": "28rem"}),
        rx.el.section(
            rx.el.h2("Avisos por correo", class_name="h2"),
            rx.el.div(rx.el.iframe(src=ruta("/correo-avisos.html"), title="Avisos por correo", loading="lazy"), class_name="marco",
                      style={"height": "min(15rem, 80vh)"}),
            class_name="seccion",
        ),
    )
