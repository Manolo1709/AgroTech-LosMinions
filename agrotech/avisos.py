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
        ui.cabecera_pagina("Avisos"),
        rx.el.iframe(src=ruta("/lista-avisos.html"), title="Avisos de las parcelas", class_name="panel-suelto",
                     style={"height": "24rem"}),
        rx.el.section(
            rx.el.h2("Avisos por correo", class_name="h2"),
            rx.el.div(
                rx.el.iframe(src=ruta("/correo-avisos.html"), title="Avisos por correo", loading="lazy",
                             style={"height": "15rem"}, custom_attrs={"data-panel-adaptable": ""}),
                class_name="marco",
            ),
            class_name="seccion",
        ),
    )
