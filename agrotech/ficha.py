# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Página de una parcela (/parcela/<id>): su riego, el tiempo de la semana y una gráfica con todos sus datos."""

import reflex as rx
from sqlmodel import Session

from agrotech import datos
from agrotech.estado import Panel
from backend import config, db
from backend.access import token_user, visible_parcels
from marca.tokens import COLOR, FONT, RADIUS, tarjeta_surco


class FichaParcela(Panel):
    f: datos.Ficha = datos.FICHA_VACIA

    def _cargar(self):
        try:
            parcela_id = int(self.router.page.params.get("parcela_id", "0"))
        except ValueError:
            parcela_id = 0
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            visible = visible_parcels(session, user, demo=config.PUBLIC_READ and not self.token)
            self.f = datos.ficha(session, parcela_id) if parcela_id in visible else datos.FICHA_VACIA

    @rx.event
    def cargar_ficha(self):
        self._cargar()

    @rx.event
    def refrescar_ficha(self, _fecha: str):
        self._cargar()


def _dia(d: datos.DiaFicha) -> rx.Component:
    from agrotech.vistas import etiqueta

    return rx.vstack(
        rx.text(d["dia"], style=etiqueta),
        rx.hstack(
            rx.text(d["maxima"], style={"font_family": FONT["display"], "font_size": "1.6rem", "letter_spacing": "-0.03em", "line_height": "1"}),
            rx.text(d["minima"], style={"color": COLOR["tinta_muted"], "font_size": "1rem"}),
            align="baseline",
            spacing="2",
        ),
        rx.text(d["descripcion"], style={"font_size": "0.875rem"}),
        rx.text(
            d["lluvia"],
            rx.cond(d["prob"] != "", " · " + d["prob"], ""),
            style={"font_size": "0.8125rem", "color": COLOR["tinta_muted"]},
        ),
        spacing="1",
        align="start",
        style={**tarjeta_surco, "max_width": "none", "padding": "1rem", "min_width": "9.5rem", "flex": "1 1 9.5rem"},
    )


def _sensor(s: datos.SensorFicha) -> rx.Component:
    from agrotech.vistas import etiqueta

    return rx.link(
        rx.vstack(
            rx.text(s["nombre"], style=etiqueta),
            rx.hstack(
                rx.text(s["valor"], style={"font_family": FONT["display"], "font_size": "1.6rem", "letter_spacing": "-0.03em", "line_height": "1"}),
                rx.text(s["unidad"], style={"color": COLOR["tinta_muted"]}),
                align="baseline",
                spacing="1",
            ),
            rx.text(s["estado_texto"], style={"font_size": "0.8125rem", "color": s["color"]}),
            spacing="1",
            align="start",
            style={**tarjeta_surco, "max_width": "none", "padding": "1rem", "min_width": "11rem"},
        ),
        href="/sensor/" + s["id"],
        underline="none",
    )


def pagina() -> rx.Component:
    from agrotech.vistas import MARGEN, cabecera, etiqueta, titulo_pantalla

    f = FichaParcela.f
    return rx.box(
        cabecera(),
        rx.moment(interval=30000, on_change=FichaParcela.refrescar_ficha, display="none"),
        rx.vstack(
            rx.link(rx.text("← Volver a las parcelas", style=etiqueta), href="/", underline="always"),
            rx.cond(
                f["existe"],
                rx.vstack(
                    rx.cond(f["zona"] != "", rx.text(f["zona"], style=etiqueta), rx.fragment()),
                    rx.heading(f["nombre"], style=titulo_pantalla),
                    rx.text(f["meta"], style=etiqueta),
                    rx.text(f["cultivo"], style={"color": COLOR["bruma_muted"], "font_size": "0.9375rem"}),
                    rx.box(
                        rx.el.iframe(
                            src=f["foto"],
                            title="Foto de la finca",
                            style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                        ),
                        height="clamp(14rem, 32vw, 22rem)",
                        width="100%",
                        max_width="52rem",
                        margin_top="1rem",
                        border=f"1px solid {COLOR['linea']}",
                        border_radius=RADIUS["base"],
                    ),
                    rx.cond(
                        f["riego_titulo"] != "",
                        rx.box(
                            rx.text("Riego", style=etiqueta),
                            rx.text(f["riego_titulo"], style={"color": f["riego_color"], "font_size": "1.25rem", "font_weight": "500", "margin_top": "0.25rem"}),
                            rx.text(f["riego_detalle"], style={"color": COLOR["bruma_muted"], "max_width": "46rem", "margin_top": "0.25rem"}),
                            style={"padding": "1rem 1.25rem", "border": f"1px solid {COLOR['linea']}", "border_radius": RADIUS["base"], "background": COLOR["panel_2"], "margin_top": "1.5rem", "width": "100%", "max_width": "52rem"},
                        ),
                        rx.fragment(),
                    ),
                    rx.text("El tiempo", style={**etiqueta, "margin_top": "2.5rem"}),
                    rx.cond(
                        f["hay_tiempo"],
                        rx.flex(rx.foreach(f["dias"], _dia), wrap="wrap", gap="12px", width="100%"),
                        rx.text(
                            rx.cond(
                                f["tiene_posicion"],
                                "No se pudo consultar el tiempo ahora. Se volverá a intentar en unos minutos.",
                                "Marca la parcela en el mapa (Gestión) para ver el tiempo de su zona.",
                            ),
                            style={"color": COLOR["bruma_muted"]},
                        ),
                    ),
                    rx.text("Riegos programados", style={**etiqueta, "margin_top": "2.5rem"}),
                    rx.box(
                        rx.el.iframe(
                            src=f["riegos"],
                            title="Riegos programados",
                            loading="lazy",
                            style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                        ),
                        height="min(20rem, 80vh)",
                        width="100%",
                        max_width="52rem",
                        border=f"1px solid {COLOR['linea']}",
                        border_radius=RADIUS["base"],
                    ),
                    rx.text("Sensores", style={**etiqueta, "margin_top": "2.5rem"}),
                    rx.flex(rx.foreach(f["sensores"], _sensor), wrap="wrap", gap="12px", width="100%"),
                    rx.text("Todos los datos en una gráfica", style={**etiqueta, "margin_top": "2.5rem"}),
                    rx.box(
                        rx.el.iframe(
                            src=f["grafica"],
                            title="Gráfica con los datos de la parcela",
                            loading="lazy",
                            style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                        ),
                        height="min(42rem, 85vh)",
                        width="100%",
                        border=f"1px solid {COLOR['linea']}",
                        border_radius=RADIUS["base"],
                    ),
                    rx.text("Diario de la parcela", style={**etiqueta, "margin_top": "2.5rem"}),
                    rx.box(
                        rx.el.iframe(
                            src=f["diario"],
                            title="Diario de la parcela",
                            loading="lazy",
                            style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                        ),
                        height="min(28rem, 80vh)",
                        width="100%",
                        max_width="52rem",
                        border=f"1px solid {COLOR['linea']}",
                        border_radius=RADIUS["base"],
                    ),
                    rx.text("Descargar datos e informe", style={**etiqueta, "margin_top": "2.5rem"}),
                    rx.box(
                        rx.el.iframe(
                            src=f["exportar"],
                            title="Descargar datos e informe de la parcela",
                            loading="lazy",
                            style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                        ),
                        height="min(13rem, 80vh)",
                        width="100%",
                        max_width="52rem",
                        border=f"1px solid {COLOR['linea']}",
                        border_radius=RADIUS["base"],
                    ),
                    spacing="2",
                    align="start",
                    width="100%",
                ),
                rx.heading("No encontramos esa parcela.", style=titulo_pantalla),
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
