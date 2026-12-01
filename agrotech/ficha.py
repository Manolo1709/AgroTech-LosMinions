# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Página de una parcela (/parcela/<id>): su riego, el tiempo de la semana y una gráfica con todos sus datos."""

import reflex as rx
from sqlmodel import Session

from agrotech import datos, ui
from agrotech.estado import Panel
from backend import config, db
from backend.access import token_user, visible_parcels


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
    return rx.el.li(
        rx.el.span(d["dia"], class_name="dia-nombre"),
        rx.el.span(rx.el.span(d["maxima"], class_name="dia-max"), " ", rx.el.span(d["minima"], class_name="dia-min")),
        rx.el.span(d["descripcion"], class_name="dia-desc"),
        rx.el.span(d["lluvia"], rx.cond(d["prob"] != "", " · " + d["prob"], ""), class_name="dia-lluvia"),
        class_name="dia",
    )


def _sensor(t: datos.TarjetaSensor) -> rx.Component:
    return rx.el.article(
        rx.el.div(
            rx.el.div(rx.el.h3(t["nombre"], class_name="sensor-nombre"), rx.el.p("Sensor ", t["id"], class_name="sensor-id")),
            ui.etiqueta_estado(t["estado"], t["estado_texto"]),
            class_name="sensor-cab",
        ),
        rx.el.p(t["valor"], rx.el.small(t["unidad"]), class_name="cifra"),
        rx.el.p(t["tendencia"], class_name="tenue", style={"font_size": "15px", "line_height": "21px"}),
        rx.cond(
            t["svg"] != "",
            rx.el.div(
                rx.html(t["svg"]),
                rx.el.div(rx.el.span("Hace 6 h"), rx.el.span(t["eje_rango"], style={"color": "var(--ok-tinta)"}), rx.el.span("Ahora"),
                          class_name="pequeno", style={"display": "flex", "justify_content": "space-between", "gap": "8px", "margin_top": "4px"}),
            ),
            rx.fragment(),
        ),
        ui.enlace("Ver historial", "/sensor/" + t["id"]),
        class_name="sensor",
    )


def _marco(src, titulo: str, alto: str, perezoso: bool = True) -> rx.Component:
    return rx.el.div(
        rx.el.iframe(src=src, title=titulo, loading="lazy" if perezoso else None),
        class_name="marco",
        style={"height": alto},
    )


def _seccion(titulo: str, *hijos, extra=None) -> rx.Component:
    return rx.el.section(
        rx.el.div(rx.el.h2(titulo, class_name="h2"), extra if extra is not None else rx.fragment(), class_name="seccion-cab"),
        *hijos,
        class_name="seccion",
    )


def pagina() -> rx.Component:
    from agrotech.vistas import texto_parcela

    f = FichaParcela.f
    return ui.pagina(
        "inicio",
        rx.moment(interval=30000, on_change=FichaParcela.refrescar_ficha, display="none"),
        rx.link(ui.icono("flecha"), "Todas las parcelas", href="/", underline="none", class_name="enlace atras"),
        rx.cond(
            f["existe"],
            rx.fragment(
                # Cabecera con la foto de la finca (el iframe deja al admin cambiarla o quitarla)
                rx.el.section(
                    rx.el.iframe(src=f["foto"], title="Foto de la finca"),
                    rx.el.div(
                        rx.cond(f["zona"] != "", rx.el.p(f["zona"], class_name="antetitulo"), rx.fragment()),
                        rx.el.h1(f["nombre"], class_name="h1"),
                        rx.el.p(f["meta"], class_name="tenue"),
                        class_name="ficha-hero-txt",
                    ),
                    class_name="ficha-hero",
                ),
                rx.el.div(
                    ui.etiqueta_estado(f["estado"], texto_parcela(f["estado"])),
                    rx.el.span(f["cultivo"], class_name="pequeno"),
                    class_name="ficha-datos",
                ),
                rx.el.div(
                    rx.el.div(
                        rx.cond(
                            f["riego_titulo"] != "",
                            rx.el.section(
                                rx.el.p(ui.icono("gota"), "Riego", class_name="riego-cab"),
                                rx.el.p(f["riego_titulo"], class_name="riego-titulo"),
                                rx.el.p(f["riego_detalle"], class_name="riego-detalle"),
                                class_name="riego " + f["riego_clase"],
                                aria_label="Recomendación de riego",
                            ),
                            rx.fragment(),
                        ),
                        _seccion(
                            "Sensores",
                            rx.cond(
                                f["tarjetas"].length() > 0,
                                rx.el.div(rx.foreach(f["tarjetas"], _sensor), class_name="sensores"),
                                rx.el.div("Esta parcela todavía no tiene sensores.", class_name="vacio"),
                            ),
                        ),
                    ),
                    rx.el.div(
                        rx.el.section(
                            rx.el.h2("El tiempo esta semana", class_name="h2"),
                            rx.cond(
                                f["hay_tiempo"],
                                rx.el.ol(rx.foreach(f["dias"], _dia), class_name="tiempo"),
                                rx.el.p(
                                    rx.cond(
                                        f["tiene_posicion"],
                                        "No se pudo consultar el tiempo ahora. Se volverá a intentar en unos minutos.",
                                        "Marca la parcela en el mapa (Gestión) para ver el tiempo de su zona.",
                                    ),
                                    class_name="vacio",
                                ),
                            ),
                            class_name="seccion",
                            style={"margin_top": "0"},
                        ),
                        _seccion("Riegos programados", _marco(f["riegos"], "Riegos programados", "min(22rem, 80vh)")),
                    ),
                    class_name="ficha-rejilla",
                ),
                _seccion("Todos los datos en una gráfica", _marco(f["grafica"], "Gráfica con los datos de la parcela", "min(42rem, 85vh)")),
                _seccion("Diario de la parcela", _marco(f["diario"], "Diario de la parcela", "min(30rem, 80vh)")),
                _seccion("Descargar datos e informe", _marco(f["exportar"], "Descargar datos e informe de la parcela", "min(14rem, 80vh)")),
            ),
            rx.el.div(
                rx.el.h1("No encontramos esa parcela", class_name="h2"),
                rx.el.p("Puede que se haya borrado o que no tengas acceso a ella."),
                rx.link("Volver a las parcelas", href="/", class_name="btn btn-lleno"),
                class_name="vacio",
            ),
        ),
    )
