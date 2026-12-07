# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Página de una parcela (/parcela/<id>): su riego, el tiempo de la semana y una gráfica con todos sus datos."""

import reflex as rx
from fastapi import HTTPException
from pydantic import ValidationError
from sqlmodel import Session

from agrotech import datos, ui
from agrotech.estado import Panel
from agrotech.gestion import _campo_g
from backend import config, db
from backend.access import permissions, token_user, visible_parcels
from backend.api.routes import post_data
from backend.ml_predictions import predictions_for_parcels
from backend.models import Sensor
from backend.schemas import DataIn


class FichaParcela(Panel):
    f: datos.Ficha = datos.FICHA_VACIA
    cargando_ficha: bool = True
    puede_escribir: bool = False
    mensaje_lectura: str = ""
    prediccion_ml: datos.TarjetaPrediccionML = datos.PREDICCION_ML_VACIA
    ml_warning: str = "Predicción demostrativa con etiquetas y estado de humedad sintéticos; no es una medición ni recomendación agronómica."
    ml_error: str = ""

    def _cargar(self):
        try:
            parcela_id = int(self.router.page.params.get("parcela_id", "0"))
        except ValueError:
            parcela_id = 0
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            visible = visible_parcels(session, user, demo=config.PUBLIC_READ and not self.token)
            self.puede_escribir = permissions(session, user, parcela_id).get("write", False)
            if parcela_id in visible:
                self.f = datos.ficha(session, parcela_id)
                try:
                    result = predictions_for_parcels(session, {parcela_id})
                    cards = datos.tarjetas_prediccion_ml(result)
                    self.prediccion_ml = cards[0] if cards else datos.PREDICCION_ML_VACIA
                    self.ml_warning = result["warning"]
                    self.ml_error = ""
                except FileNotFoundError:
                    self.prediccion_ml = datos.PREDICCION_ML_VACIA
                    self.ml_error = "El modelo de demostración no está disponible en este servidor."
            else:
                self.f = datos.FICHA_VACIA
                self.prediccion_ml = datos.PREDICCION_ML_VACIA
                self.ml_error = ""

    @rx.event
    def cargar_ficha(self):
        # Al entrar en otra parcela se enseña el esqueleto en vez de los datos de la anterior
        if str(self.f["id"]) != str(self.router.page.params.get("parcela_id", "")):
            self.cargando_ficha = True
            self.f = datos.FICHA_VACIA
            self.mensaje_lectura = ""
            yield
        self._cargar()
        self.cargando_ficha = False

    @rx.event
    def refrescar_ficha(self, _fecha: str):
        self._cargar()

    @rx.event
    async def apuntar_lectura(self, form: dict):
        try:
            data = DataIn(value=form.get("valor"))
            with Session(db.engine) as session:
                user = token_user(session, self.token)
                if user is None:
                    raise HTTPException(401, "Entra para registrar lecturas")
                sensor = session.get(Sensor, form.get("sensor", ""))
                if sensor is None or str(sensor.parcel_id) != self.f["id"]:
                    raise HTTPException(404, "Sensor no encontrado en esta parcela")
                await post_data(sensor.id, data, session, user)
        except ValidationError:
            self.mensaje_lectura = "Introduce un valor numérico"
        except HTTPException as e:
            self.mensaje_lectura = str(e.detail)
        else:
            self.mensaje_lectura = "Lectura guardada"
        self._cargar()


def _lectura():
    return rx.cond(
        FichaParcela.puede_escribir & (FichaParcela.f["sensores"].length() > 0),
        rx.el.details(
            rx.el.summary("Registrar lectura", class_name="g-avanzado"),
            rx.form(
                rx.el.label(
                    rx.el.span("Sensor", class_name="g-rotulo"),
                    rx.el.select(
                        rx.foreach(FichaParcela.f["sensores"], lambda s: rx.el.option(
                            s["nombre"] + " · " + s["id"] + " (" + s["unidad"] + ")", value=s["id"],
                        )),
                        name="sensor", class_name="g-input", required=True,
                    ), class_name="g-campo",
                ),
                _campo_g("valor", "Valor", requerido=True, modo="decimal"),
                rx.el.button("Guardar lectura", type="submit", class_name="btn btn-borde"),
                rx.el.p(FichaParcela.mensaje_lectura, role="status"),
                on_submit=FichaParcela.apuntar_lectura, reset_on_submit=False, class_name="g-tarjeta",
            ),
        ), rx.fragment(),
    )


def _dia(d: datos.DiaFicha) -> rx.Component:
    return rx.el.li(
        rx.el.span(d["dia"], class_name="dia-nombre"),
        rx.el.span(
            rx.match(d["icono"], ("sol", ui.icono("sol")), ("sol_nube", ui.icono("sol_nube")), ("nube", ui.icono("nube")),
                     ("niebla", ui.icono("niebla")), ("nieve", ui.icono("nieve")), ("tormenta", ui.icono("tormenta")), ui.icono("lluvia")),
            class_name="dia-ico ti-" + d["icono"],
        ),
        rx.el.span(rx.el.b(d["maxima"]), " ", rx.el.span(d["minima"], class_name="dia-min"), class_name="dia-temp"),
        rx.cond(d["prob"] != "", rx.el.span(d["prob"], class_name="dia-lluvia"), rx.el.span("\u00a0", class_name="dia-lluvia")),
        class_name="dia",
        title=d["descripcion"] + " · " + d["lluvia"],
    )


def _sensor(t: datos.TarjetaSensor) -> rx.Component:
    return rx.el.article(
        rx.el.div(
            rx.el.div(rx.el.h3(t["nombre"], class_name="sensor-nombre"), rx.el.p("Sensor ", t["id"], class_name="sensor-id")),
            # Un sensor callado no está "en su punto": se pinta como sin datos aunque su última lectura fuera buena
            ui.etiqueta_estado(rx.cond(t["estado_texto"] == "Sin señal", "sin_datos", t["estado"]), t["estado_texto"]),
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


def _prediccion_ml() -> rx.Component:
    return rx.el.section(
        rx.el.p("Predicción del modelo · DEMO", class_name="riego-cab"),
        rx.cond(
            FichaParcela.ml_error != "",
            rx.el.p(FichaParcela.ml_error, class_name="riego-detalle"),
            rx.fragment(
                rx.el.p(FichaParcela.prediccion_ml["estimate_text"], class_name="riego-titulo"),
                rx.el.p(FichaParcela.prediccion_ml["target_text"], class_name="riego-detalle"),
                rx.el.p(FichaParcela.prediccion_ml["weather_text"], class_name="riego-detalle"),
                rx.el.p(FichaParcela.prediccion_ml["current_soil_text"], class_name="riego-detalle"),
            ),
        ),
        rx.el.p(FichaParcela.ml_warning, class_name="riego-detalle", style={"font_size": "13px"}),
        class_name="riego r-neutro",
        aria_label="Predicción demostrativa de humedad del suelo",
    )


def _marco(src, titulo: str, alto: str, perezoso: bool = True, clase: str = "") -> rx.Component:
    return rx.el.div(
        rx.el.iframe(src=src, title=titulo, loading="lazy" if perezoso else None),
        class_name=("marco " + clase).strip(),
        style={"height": alto},
    )


def _seccion(titulo: str, *hijos, extra=None) -> rx.Component:
    return rx.el.section(
        rx.el.div(rx.el.h2(titulo, class_name="h2"), extra if extra is not None else rx.fragment(), class_name="seccion-cab"),
        *hijos,
        class_name="seccion",
    )


def _esqueleto() -> rx.Component:
    """Lo que se ve mientras llegan los datos de la parcela: la misma forma que la ficha, sin contenido."""
    return rx.el.div(
        ui.esq("clamp(240px, 34vw, 400px)", radio="24px"),
        rx.el.div(ui.esq("34px", "8.5rem", "999px"), ui.esq("20px", "13rem", "999px"), class_name="ficha-datos"),
        ui.esq("min(46rem, 70vh)", radio="22px", margen="6px"),
        ui.esq("64px", radio="18px", margen="14px"),
        rx.el.div(ui.esq("7rem", radio="16px"), ui.esq("10rem", radio="16px"), class_name="ficha-rejilla"),
        rx.el.div(*[ui.esq("11rem", radio="16px") for _ in range(3)], class_name="sensores", style={"margin_top": "16px"}),
        class_name="cargando-pag",
        role="status",
        aria_busy="true",
        aria_label="Cargando la parcela",
    )


def pagina() -> rx.Component:
    from agrotech.vistas import texto_parcela

    f = FichaParcela.f
    return ui.pagina(
        "inicio",
        rx.moment(interval=30000, on_change=FichaParcela.refrescar_ficha, display="none"),
        rx.link(ui.icono("flecha"), "Todas las parcelas", href="/", underline="none", class_name="enlace atras"),
        rx.cond(
            FichaParcela.cargando_ficha,
            _esqueleto(),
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
                # El gemelo digital en primer plano: la maqueta 3D de la finca, con su relieve y sus árboles reales
                rx.cond(
                    f["tiene_posicion"],
                    _marco(f["gemelo"], "Gemelo digital en 3D de la parcela", "min(46rem, 86vh)", perezoso=False, clase="gemelo-marco"),
                    rx.fragment(),
                ),
                # El tiempo de la semana: una tira fina, día a día
                rx.cond(
                    f["hay_tiempo"],
                    rx.el.ol(rx.foreach(f["dias"], _dia), class_name="tiempo", aria_label="El tiempo esta semana"),
                    rx.el.p(
                        rx.cond(
                            f["tiene_posicion"],
                            "No se pudo consultar el tiempo ahora. Se volverá a intentar en unos minutos.",
                            "Marca la parcela en el mapa (Gestión) para ver el tiempo de su zona.",
                        ),
                        class_name="pequeno",
                        style={"margin_top": "10px"},
                    ),
                ),
                rx.el.div(
                    rx.el.div(
                        rx.cond(
                            (f["riego_titulo"] != "") & (f["riego_clase"] != "r-neutro"),
                            rx.el.section(
                                rx.el.p(ui.icono("gota"), "Riego", class_name="riego-cab"),
                                rx.el.p(f["riego_titulo"], class_name="riego-titulo"),
                                rx.el.p(f["riego_detalle"], class_name="riego-detalle"),
                                class_name="riego " + f["riego_clase"],
                                aria_label="Recomendación de riego",
                            ),
                            rx.fragment(),
                        ),
                        _prediccion_ml(),
                        _seccion(
                            rx.cond(f["nombre"] == "datos-reales", "Sensores reales", "Sensores"),
                            rx.cond(
                                f["tarjetas"].length() > 0,
                                rx.el.div(rx.foreach(f["tarjetas"], _sensor), class_name="sensores"),
                                rx.el.div("Esta parcela todavía no tiene sensores.", class_name="vacio"),
                            ),
                            _lectura(),
                        ),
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
        ),
    )
