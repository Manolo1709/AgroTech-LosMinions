# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Página de historial de un sensor (/sensor/<id>): media, mínimo y máximo por hora o por día."""

import reflex as rx
from sqlmodel import Session

from agrotech import datos, ui
from agrotech.estado import Panel
from backend import config, db
from backend.access import token_user, visible_parcels
from backend.models import Sensor

VACIO: datos.Historial = {
    "existe": False, "nombre": "", "etiqueta": "", "svg": "", "desde": "", "hasta": "",
    "minimo": "-", "media": "-", "maximo": "-", "lecturas": "0", "rango_texto": "", "hay_datos": False,
}


class Historia(Panel):
    h: datos.Historial = VACIO
    intervalo: str = "hour"

    def _cargar(self):
        sensor_id = self.router.page.params.get("sensor_id", "")
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            sensor = session.get(Sensor, sensor_id)
            visible = visible_parcels(session, user, demo=config.PUBLIC_READ and not self.token)
            self.h = datos.historial(session, sensor_id, self.intervalo) if sensor and sensor.parcel_id in visible else VACIO

    @rx.event
    def cargar_historial(self):
        self._cargar()

    @rx.event
    def cambiar_intervalo(self, valor: str):
        self.intervalo = valor
        self._cargar()

    @rx.event
    def refrescar_historial(self, _fecha: str):
        self._cargar()


def _selector(valor: str, rotulo: str) -> rx.Component:
    return rx.el.button(rotulo, on_click=Historia.cambiar_intervalo(valor), type="button", class_name="chip",
                        aria_pressed=Historia.intervalo == valor)


def _cifra(rotulo: str, valor) -> rx.Component:
    return rx.el.div(
        rx.el.span(rotulo, class_name="pequeno"),
        rx.el.span(valor, style={"font": "400 32px/1 Inter, sans-serif", "letter_spacing": "-0.03em", "font_variant_numeric": "tabular-nums"}),
        style={"display": "flex", "flex_direction": "column", "gap": "6px", "padding": "14px 16px", "border_radius": "14px", "background": "var(--fondo)"},
    )


def pagina() -> rx.Component:
    h = Historia.h
    return ui.pagina(
        "inicio",
        rx.moment(interval=30000, on_change=Historia.refrescar_historial, display="none"),
        rx.link(ui.icono("flecha"), "Volver", href="/", underline="none", class_name="enlace atras",
                on_click=rx.call_script("history.length > 1 && history.back()")),
        rx.cond(
            h["existe"],
            rx.fragment(
                ui.cabecera_pagina(h["nombre"], h["etiqueta"]),
                rx.el.div(_selector("hour", "Últimas 48 horas"), _selector("day", "Últimos 30 días"), class_name="chips",
                          role="group", aria_label="Periodo"),
                rx.el.section(
                    rx.cond(
                        h["hay_datos"],
                        rx.fragment(
                            rx.el.div(rx.el.div(rx.html(h["svg"]), style={"min_width": "620px"}), style={"overflow_x": "auto"}),
                            rx.el.div(rx.el.span(h["desde"]), rx.el.span(h["rango_texto"], style={"color": "var(--ok-tinta)"}), rx.el.span(h["hasta"]),
                                      class_name="pequeno", style={"display": "flex", "justify_content": "space-between", "gap": "8px"}),
                            rx.el.p("Línea: la media. Franja gris: de mínimo a máximo. Franja rayada: el rango ideal.", class_name="tenue",
                                    style={"font_size": "15px"}),
                            rx.el.div(
                                _cifra("Mínimo", h["minimo"]), _cifra("Media", h["media"]), _cifra("Máximo", h["maximo"]), _cifra("Lecturas", h["lecturas"]),
                                style={"display": "grid", "grid_template_columns": "repeat(auto-fill, minmax(140px, 1fr))", "gap": "10px", "margin_top": "8px"},
                            ),
                        ),
                        rx.el.p("Todavía no hay lecturas en este periodo.", class_name="tenue"),
                    ),
                    class_name="tarjeta",
                    style={"display": "flex", "flex_direction": "column", "gap": "12px", "padding": "20px", "margin_top": "20px"},
                ),
            ),
            rx.el.div(rx.el.h1("No encontramos ese sensor", class_name="h2"),
                      rx.link("Volver a las parcelas", href="/", class_name="btn btn-lleno"), class_name="vacio"),
        ),
    )
