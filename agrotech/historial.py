# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Página de historial de un sensor (/sensor/<id>): media, mínimo y máximo por hora o por día."""

import reflex as rx
from sqlmodel import Session

from agrotech import datos
from agrotech.estado import Panel
from backend import config, db
from backend.access import token_user, visible_parcels
from backend.models import Sensor
from marca.tokens import COLOR, FONT, RADIUS, boton_secundario, tarjeta_surco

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
    activo = Historia.intervalo == valor
    return rx.button(
        rotulo,
        on_click=Historia.cambiar_intervalo(valor),
        aria_pressed=activo,
        style={
            **boton_secundario,
            "min_height": "40px",
            "padding": "0.6rem 1rem",
            "font_size": "0.75rem",
        },
        background=rx.cond(activo, COLOR["bruma"], "transparent"),
        color=rx.cond(activo, COLOR["tinta"], COLOR["bruma"]),
    )


def _cifra(rotulo: str, valor) -> rx.Component:
    return rx.vstack(
        rx.text(rotulo, style={"font_family": FONT["mono"], "font_size": "0.75rem", "letter_spacing": "0.08em", "text_transform": "uppercase", "color": COLOR["tinta_muted"]}),
        rx.text(valor, style={"font_family": FONT["display"], "font_size": "2rem", "letter_spacing": "-0.03em", "line_height": "1", "font_variant_numeric": "tabular-nums"}),
        spacing="1",
        align="start",
    )


def pagina() -> rx.Component:
    from agrotech.vistas import MARGEN, cabecera, etiqueta, titulo_pantalla

    h = Historia.h
    return rx.box(
        cabecera(),
        rx.moment(interval=30000, on_change=Historia.refrescar_historial, display="none"),
        rx.vstack(
            rx.link(rx.text("← Volver a las parcelas", style=etiqueta), href="/", underline="always"),
            rx.cond(
                h["existe"],
                rx.vstack(
                    rx.text(h["etiqueta"], style=etiqueta),
                    rx.heading(h["nombre"], style=titulo_pantalla),
                    rx.hstack(
                        _selector("hour", "48 horas"),
                        _selector("day", "30 días"),
                        spacing="3",
                        margin_top="1rem",
                    ),
                    rx.box(
                        rx.cond(
                            h["hay_datos"],
                            rx.vstack(
                                rx.box(rx.box(rx.html(h["svg"]), min_width="620px"), overflow_x="auto", width="100%"),
                                rx.flex(
                                    rx.text(h["desde"]),
                                    rx.text(h["rango_texto"], style={"color": COLOR["ok_cal"]}),
                                    rx.text(h["hasta"]),
                                    style={"font_family": FONT["mono"], "font_size": "0.75rem", "color": COLOR["tinta_muted"], "display": "flex", "justify_content": "space-between", "gap": "8px", "width": "100%"},
                                ),
                                rx.text(
                                    "Línea: media. Franja gris: de mínimo a máximo.",
                                    style={"font_size": "0.875rem", "color": COLOR["tinta_muted"]},
                                ),
                                rx.hstack(
                                    _cifra("Mínimo", h["minimo"]),
                                    _cifra("Media", h["media"]),
                                    _cifra("Máximo", h["maximo"]),
                                    _cifra("Lecturas", h["lecturas"]),
                                    spacing="8",
                                    wrap="wrap",
                                    margin_top="1.25rem",
                                ),
                                spacing="3",
                                align="stretch",
                                width="100%",
                            ),
                            rx.text("Todavía no hay lecturas en este periodo."),
                        ),
                        style={**tarjeta_surco, "max_width": "none", "width": "100%", "margin_top": "1.5rem"},
                    ),
                    spacing="2",
                    align="start",
                    width="100%",
                ),
                rx.heading("No encontramos ese sensor.", style=titulo_pantalla),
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
