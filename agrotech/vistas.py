# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantallas y piezas de la interfaz, con los estilos de marca/DESIGN.md."""

import reflex as rx

from agrotech import datos, ui
from agrotech.estado import Panel
from agrotech.rutas import enlace_entrar, ruta
from marca.tokens import (
    COLOR,
    EASE_OUT,
    FONT,
    RADIUS,
    boton_primario,
    boton_secundario,
    surco_estado,
    surco_eje,
    surco_nombre,
    surco_sensor,
    surco_tendencia,
    surco_unidad,
    surco_valor,
    tarjeta,
    tarjeta_surco,
)

MARGEN = "clamp(1rem, 5vw, 5rem)"

# Etiqueta (eyebrow): mono, mayúsculas, gris cálido
etiqueta = {
    "font_family": FONT["mono"],
    "font_weight": "500",
    "font_size": "0.75rem",
    "letter_spacing": "0.08em",
    "text_transform": "uppercase",
    "color": COLOR["bruma_muted"],
}

titulo_pantalla = {
    "font_family": FONT["display"],
    "font_weight": "400",
    "font_size": "clamp(2rem, 6vw, 3.5rem)",
    "letter_spacing": "-0.03em",
    "line_height": "0.95",
    "margin": "0",
}

titulo_seccion = {
    "font_family": FONT["display"],
    "font_weight": "400",
    "font_size": "2rem",
    "letter_spacing": "-0.03em",
    "line_height": "1",
    "margin": "0",
}

boton_pequeno = {**boton_secundario, "min_height": "36px", "padding": "0.6rem 0.9rem", "font_size": "0.75rem"}
boton_primario_pequeno = {**boton_primario, "min_height": "44px", "padding": "0.7rem 1.1rem"}


# --- Cabecera ---------------------------------------------------------------


def cabecera() -> rx.Component:
    return rx.hstack(
        rx.link(
            rx.image(src=ruta("/tilth-logo-fondo-oscuro.svg"), alt="Tilth", height="28px", width="auto"),
            href="/",
            underline="none",
        ),
        rx.spacer(),
        rx.hstack(
            rx.box(width="8px", height="8px", border_radius="50%", background=COLOR["verde"]),
            rx.text("En vivo · ", Panel.actualizado, style=etiqueta),
            align="center",
            spacing="2",
            display=["none", "none", "flex"],
        ),
        rx.cond(
            Panel.con_sesion,
            rx.hstack(
                rx.link(
                    rx.text(
                        "Avisos",
                        rx.cond(Panel.hay_avisos, " (" + Panel.avisos.length().to_string() + ")", ""),
                        style=etiqueta,
                    ),
                    href="/avisos",
                    underline="always",
                ),
                rx.link(rx.text("Mapa", style=etiqueta), href="/mapa", underline="always"),
                rx.cond(
                    Panel.cuenta_personal,
                    rx.link(rx.text("Gestión", style=etiqueta), href="/gestion", underline="always"),
                    rx.fragment(),
                ),
                rx.text(Panel.usuario, style=etiqueta, display=["none", "block"]),
                rx.button("Salir", on_click=Panel.salir, style=boton_pequeno),
                align="center",
                spacing="3",
            ),
            enlace_entrar(rx.button("Entrar", style=boton_pequeno)),
        ),
        align="center",
        spacing="5",
        padding_x=MARGEN,
        padding_y="1rem",
        border_bottom=f"1px solid {COLOR['linea']}",
        width="100%",
    )


# --- Tarjeta de sensor "Surco" ---------------------------------------------


def tarjeta_sensor(t: datos.TarjetaSensor) -> rx.Component:
    return rx.link(_tarjeta_sensor(t), href="/sensor/" + t["id"], underline="none", color="inherit", display="block", width="100%", class_name="tarjeta-enlace")


def _tarjeta_sensor(t: datos.TarjetaSensor) -> rx.Component:
    return rx.box(
        rx.text(t["nombre"], style=surco_nombre),
        rx.text(t["etiqueta"], style={**surco_sensor, "margin_top": "4px"}),
        rx.flex(
            rx.text(
                t["valor"],
                rx.text.span(t["unidad"], style=surco_unidad),
                style={**surco_valor, "color": t["color_valor"]},
            ),
            rx.hstack(
                rx.html(t["icono"]),
                rx.text(t["estado_texto"]),
                style={**surco_estado, "color": t["color"]},
            ),
            justify="between",
            align="baseline",
            wrap="wrap",
            gap="8px",
            margin_top="1.25rem",
        ),
        rx.text(t["tendencia"], style={**surco_tendencia, "margin_top": "0.5rem", "margin_bottom": "0.75rem"}),
        rx.html(t["svg"]),
        rx.cond(
            t["svg"] != "",
            rx.flex(
                rx.text("Hace 6 h"),
                rx.text(t["eje_rango"], style={"color": COLOR["ok_cal"]}),
                rx.text("Ahora"),
                style={**surco_eje, "margin_top": "4px", "gap": "8px"},
            ),
            rx.fragment(),
        ),
        rx.text("Ver historial →", style={**surco_eje, "margin_top": "10px", "justify_content": "flex-end"}),
        style={**tarjeta_surco, "max_width": "none", "width": "100%"},
    )


def seccion_parcela(p: datos.TarjetaParcela) -> rx.Component:
    return rx.box(
        rx.flex(
            rx.vstack(
                rx.cond(p["zona"] != "", rx.text(p["zona"], style=etiqueta), rx.fragment()),
                rx.link(
                    rx.heading(p["nombre"], style=titulo_seccion),
                    href="/parcela/" + p["id"],
                    underline="none",
                    title="Ver la parcela: tiempo y gráfica con todos sus datos",
                ),
                rx.text(p["meta"], style=etiqueta),
                rx.cond(
                    p["riego_titulo"] != "",
                    rx.hstack(
                        rx.box(width="6px", height="6px", border_radius="50%", background=p["riego_color"]),
                        rx.text(
                            "Riego: ",
                            rx.text.strong(p["riego_titulo"], style={"color": p["riego_color"]}),
                            " " + p["riego_detalle"],
                            style={"color": COLOR["bruma_muted"], "font_size": "0.875rem", "max_width": "46rem"},
                        ),
                        align="start",
                        spacing="2",
                    ),
                    rx.fragment(),
                ),
                spacing="2",
                align="start",
            ),
            rx.hstack(
                rx.box(width="8px", height="8px", border_radius="50%", background=p["color"]),
                rx.text(p["estado_texto"], style={**etiqueta, "color": p["color"]}),
                align="center",
                spacing="2",
            ),
            justify="between",
            align="end",
            wrap="wrap",
            gap="12px",
            margin_bottom="1.25rem",
        ),
        rx.grid(
            rx.foreach(p["sensores"], tarjeta_sensor),
            columns={"initial": "1", "sm": "2", "lg": "3"},
            spacing="4",
            width="100%",
        ),
        margin_bottom="3.5rem",
    )


# --- Resumen y filtros -------------------------------------------------------


def cifra(numero, texto: str, color: str) -> rx.Component:
    return rx.vstack(
        rx.text(
            numero,
            style={
                "font_family": FONT["display"],
                "font_weight": "400",
                "font_size": "3rem",
                "letter_spacing": "-0.04em",
                "line_height": "0.9",
                "font_variant_numeric": "tabular-nums",
            },
        ),
        rx.hstack(
            rx.box(width="8px", height="8px", border_radius="50%", background=color),
            rx.text(texto, style=etiqueta),
            align="center",
            spacing="2",
        ),
        spacing="2",
        align="start",
    )


def resumen() -> rx.Component:
    return rx.hstack(
        cifra(Panel.n_ok, "En su punto", COLOR["ok"]),
        cifra(Panel.n_vigilar, "Vigilar", COLOR["warn"]),
        cifra(Panel.n_alerta, "En alerta", COLOR["alert"]),
        spacing="8",
        wrap="wrap",
    )


def chip(texto, valor, activo, al_pulsar=None) -> rx.Component:
    return rx.button(
        texto,
        on_click=al_pulsar if al_pulsar is not None else Panel.elegir_parcela(valor),
        style={
            **boton_secundario,
            "min_height": "36px",
            "padding": "0.6rem 0.9rem",
            "font_size": "0.75rem",
            "background": rx.cond(activo, COLOR["accion"], "transparent"),
            "color": rx.cond(activo, COLOR["sobre_accion"], COLOR["bruma"]),
        },
    )


def buscador() -> rx.Component:
    return rx.el.input(
        value=Panel.busqueda,
        on_change=Panel.buscar,
        placeholder="Buscar finca, cultivo o zona…",
        aria_label="Buscar finca",
        type="search",
        style={
            "width": "100%",
            "max_width": "28rem",
            "box_sizing": "border-box",
            "min_height": "44px",
            "padding": "0 1rem",
            "background": COLOR["panel"],
            "color": COLOR["bruma"],
            "border": f"1px solid {COLOR['linea']}",
            "border_radius": RADIUS["base"],
            "font_size": "1rem",
            "_focus": {"border_color": COLOR["bruma"]},
        },
    )


def filtros() -> rx.Component:
    return rx.vstack(
        rx.flex(
            buscador(),
            rx.text(Panel.resumen_busqueda, style=etiqueta),
            rx.cond(
                Panel.filtrando,
                rx.button("Quitar filtros", on_click=Panel.limpiar_filtros, style=boton_pequeno),
                rx.fragment(),
            ),
            align="center",
            wrap="wrap",
            gap="16px",
        ),
        rx.cond(
            Panel.hay_zonas,
            rx.flex(
                chip("Todas las zonas", "todas", Panel.zona == "todas", Panel.elegir_zona("todas")),
                rx.foreach(Panel.zonas, lambda z: chip(z, z, Panel.zona == z, Panel.elegir_zona(z))),
                wrap="wrap",
                gap="8px",
            ),
            rx.fragment(),
        ),
        rx.cond(
            Panel.sin_resultados,
            rx.text("Ninguna finca coincide con la búsqueda.", style={"color": COLOR["bruma_muted"]}),
            rx.fragment(),
        ),
        spacing="4",
        align="start",
        width="100%",
    )


# --- Avisos -----------------------------------------------------------------


def aviso(a: datos.Aviso) -> rx.Component:
    return rx.box(
        rx.flex(
            rx.hstack(
                rx.box(
                    rx.html(
                        '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
                        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                        '<path d="M12 9v4"/><path d="M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214'
                        'a1.914 1.914 0 0 0 1.636 -2.87l-8.106 -13.536a1.914 1.914 0 0 0 -3.274 0z"/>'
                        '<path d="M12 16h.01"/></svg>'
                    ),
                    color=COLOR["alert"],
                    display="flex",
                ),
                rx.text(a["titulo"], style={"font_weight": "500", "font_size": "1rem", "letter_spacing": "-0.01em"}),
                align="center",
                spacing="2",
            ),
            rx.text(a["hace"], style=etiqueta),
            justify="between",
            align="center",
            gap="8px",
        ),
        rx.text(a["mensaje"], style={"color": COLOR["bruma_muted"], "font_size": "0.9375rem", "margin_top": "0.5rem"}),
        rx.cond(
            a["puede_revisar"],
            rx.button(
                "Marcar como vista",
                on_click=Panel.reconocer(a["id"]),
                style={**boton_pequeno, "margin_top": "0.75rem"},
            ),
            rx.fragment(),
        ),
        style={
            "padding": "1rem",
            "border_radius": RADIUS["base"],
            "background": COLOR["panel_2"],
            "border": f"1px solid {COLOR['linea']}",
        },
    )


def panel_avisos() -> rx.Component:
    return rx.box(
        rx.flex(
            rx.heading("Avisos", style=titulo_seccion),
            rx.text(Panel.avisos.length(), style={**etiqueta, "color": COLOR["alert"]}),
            justify="between",
            align="baseline",
            margin_bottom="1.25rem",
        ),
        rx.cond(
            Panel.con_sesion,
            rx.fragment(),
            enlace_entrar(
                rx.text("Entra para marcar los avisos como vistos", style={**etiqueta, "text_decoration": "underline"}),
                style={"display": "inline-block", "margin_bottom": "1rem"},
            ),
        ),
        rx.cond(
            Panel.hay_avisos,
            rx.vstack(
                rx.grid(
                    rx.foreach(Panel.avisos_visibles, aviso),
                    columns={"initial": "1", "md": "2", "lg": "3"},
                    spacing="3",
                    width="100%",
                ),
                rx.cond(
                    Panel.avisos_ocultos > 0,
                    rx.text(Panel.avisos_ocultos, " avisos más, más antiguos", style=etiqueta),
                    rx.fragment(),
                ),
                spacing="4",
                align="start",
                width="100%",
            ),
            rx.text("Todo en su punto. No hay avisos abiertos.", style={"color": COLOR["bruma_muted"]}),
        ),
        style={**tarjeta, "padding": "1.5rem"},
    )


# --- Pantallas -----------------------------------------------------------------


def texto_parcela(estado) -> rx.Var:
    """El estado de una parcela en palabras, como en la app Android."""
    return rx.match(estado, ("alerta", "Necesita atención"), ("vigilar", "Conviene vigilar"), ("ok", "En su punto"), "Sin datos")


def foto_parcela(p, respaldo=None) -> rx.Var:
    """Fondo de una parcela: su foto (o la ilustración del cultivo que da la API) y, debajo, por si la
    foto no se puede cargar (sin sesión cuando la lectura no es pública), `respaldo` o el dibujo del cultivo."""
    abajo = f"url('{respaldo}')" if respaldo else rx.Var.create("url('") + p["ilustracion"] + "')"
    return rx.Var.create(f"url('{ui.API}/api/parcels/") + p["id"] + "/photo?format=image'), " + abajo


def _destacada() -> rx.Component:
    p = Panel.destacada
    return rx.link(
        rx.el.div(class_name="destacada-foto", style={"background_image": foto_parcela(p, ruta("/campo.jpg"))}),
        rx.el.div(
            rx.el.p(
                rx.match(p["estado"], ("alerta", "La que más atención necesita"), ("vigilar", "Para vigilar hoy"), "Todo en su punto"),
                class_name="destacada-sobre",
            ),
            ui.etiqueta_estado(p["estado"], texto_parcela(p["estado"])),
            rx.el.h2(p["nombre"], class_name="destacada-nombre"),
            rx.el.p(p["meta"], class_name="destacada-meta"),
            rx.cond(
                p["riego_titulo"] != "",
                rx.el.div(
                    ui.icono("gota"),
                    rx.el.div(rx.el.strong(p["riego_titulo"]), rx.el.br(), rx.el.span(p["riego_detalle"], style={"opacity": ".9"})),
                    class_name="destacada-riego",
                ),
                rx.fragment(),
            ),
            rx.el.span("Ver la parcela", ui.icono("flecha"), class_name="destacada-ir"),
            class_name="destacada-txt",
        ),
        href="/parcela/" + p["id"],
        underline="none",
        class_name="destacada",
    )


def _cifra(numero, texto: str, estado: str) -> rx.Component:
    return rx.el.div(
        rx.el.span(numero, class_name="cifra-num"),
        rx.el.span(ui.icono_estado(estado), texto, class_name="cifra-txt"),
        class_name="cifra-caja e-" + estado,
    )


def _resumen() -> rx.Component:
    return rx.el.section(
        _cifra(Panel.n_ok, "sensores en su punto", "ok"),
        _cifra(Panel.n_vigilar, "para vigilar", "vigilar"),
        _cifra(Panel.n_alerta, "en alerta", "alerta"),
        class_name="resumen",
        aria_label="Resumen de los sensores",
    )


def _tono_aviso(tipo) -> rx.Var:
    # Como en Android: sensor caído en azul, valor alto en ámbar, el resto en rojo
    return rx.match(tipo, ("CAIDO", "aviso e-sin_datos"), ("OFFLINE", "aviso e-sin_datos"), ("HIGH", "aviso e-vigilar"), "aviso e-alerta")


def _aviso(a: datos.Aviso) -> rx.Component:
    return rx.el.article(
        rx.el.div(
            rx.el.h3(ui.icono("alerta"), a["titulo"], class_name="aviso-titulo"),
            rx.el.span(a["hace"], class_name="aviso-cuando"),
            class_name="aviso-cab",
        ),
        rx.el.p(a["parcela"], class_name="aviso-parcela"),
        rx.el.p(a["mensaje"], class_name="aviso-msg"),
        rx.cond(
            a["puede_revisar"],
            rx.el.button("Marcar como visto", on_click=Panel.reconocer(a["id"]), type="button", class_name="btn btn-peq"),
            rx.fragment(),
        ),
        class_name=_tono_aviso(a["tipo"]),
    )


def _avisos() -> rx.Component:
    return rx.el.section(
        rx.el.div(
            rx.el.h2("Avisos sin ver", class_name="h2"),
            rx.cond(Panel.hay_avisos, ui.enlace(rx.cond(Panel.avisos_ocultos > 0, "Ver los " + Panel.avisos.length().to_string(), "Ver todos"), "/avisos"), rx.fragment()),
            class_name="seccion-cab",
        ),
        rx.cond(
            Panel.con_sesion,
            rx.fragment(),
            enlace_entrar(rx.el.span("Entra para marcar los avisos como vistos", ui.icono("flecha"), class_name="enlace")),
        ),
        rx.cond(
            Panel.hay_avisos,
            rx.el.div(rx.foreach(Panel.avisos_visibles, _aviso), class_name="avisos-fila"),
            rx.el.div(ui.icono("ok"), "Todo en su punto: no hay avisos sin ver.", class_name="todo-ok"),
        ),
        class_name="seccion",
    )


def _chip(texto, activo, al_pulsar) -> rx.Component:
    return rx.el.button(texto, on_click=al_pulsar, type="button", class_name="chip", aria_pressed=activo)


def _filtros() -> rx.Component:
    return rx.el.div(
        rx.el.div(
            ui.icono("buscar"),
            rx.el.input(value=Panel.busqueda, on_change=Panel.buscar, placeholder="Buscar finca, cultivo o zona",
                        aria_label="Buscar finca", type="search"),
            class_name="buscar",
        ),
        rx.cond(
            Panel.hay_zonas,
            rx.el.div(
                _chip("Todas las zonas", Panel.zona == "todas", Panel.elegir_zona("todas")),
                rx.foreach(Panel.zonas, lambda z: _chip(z, Panel.zona == z, Panel.elegir_zona(z))),
                class_name="chips",
                role="group",
                aria_label="Zonas",
            ),
            rx.fragment(),
        ),
        class_name="filtros",
    )


def _lectura(t: datos.TarjetaSensor) -> rx.Component:
    return rx.el.div(
        rx.el.span(t["corto"], class_name="lectura-nombre"),
        rx.el.span(t["valor"], rx.el.small(t["unidad"]), rx.el.span(class_name="lectura-punto", title=t["estado_texto"]), class_name="lectura-valor"),
        class_name="lectura e-" + rx.cond(t["estado_texto"] == "Sin señal", "sin_datos", t["estado"]),
        title=t["nombre"] + ": " + t["estado_texto"],
    )


def _tarjeta_parcela(p: datos.TarjetaParcela) -> rx.Component:
    return rx.link(
        rx.el.div(ui.etiqueta_estado(p["estado"], texto_parcela(p["estado"])), class_name="parcela-foto",
                  style={"background_image": foto_parcela(p)}),
        rx.el.div(
            rx.el.div(
                rx.el.h3(p["nombre"], class_name="parcela-nombre"),
                rx.el.p(p["meta"], class_name="pequeno"),
            ),
            rx.cond(p["sensores"].length() > 0, rx.el.div(rx.foreach(p["sensores"], _lectura), class_name="lecturas"), rx.fragment()),
            rx.cond(
                p["riego_titulo"] != "",
                rx.el.p(ui.icono("gota"), rx.el.span(rx.el.strong(p["riego_titulo"])), class_name="parcela-riego"),
                rx.fragment(),
            ),
            rx.el.span("Ver parcela", ui.icono("flecha"), class_name="parcela-pie"),
            class_name="parcela-cuerpo",
        ),
        href="/parcela/" + p["id"],
        underline="none",
        class_name="parcela",
    )


def _esqueleto_tablero() -> rx.Component:
    """El tablero mientras llegan las parcelas: la tarjeta grande, el resumen y tres fincas."""
    return rx.el.div(
        ui.esq("clamp(300px, 36vw, 380px)", radio="24px"),
        rx.el.div(*[ui.esq("84px", radio="16px") for _ in range(3)], class_name="ficha-rejilla", style={"margin_top": "16px"}),
        rx.el.div(*[ui.esq("17rem", radio="20px") for _ in range(3)], class_name="parcelas", style={"margin_top": "24px"}),
        class_name="cargando-pag",
        role="status",
        aria_busy="true",
        aria_label="Cargando tus parcelas",
    )


def tablero() -> rx.Component:
    return ui.pagina(
        "inicio",
        ui.cabecera_pagina("Tus parcelas", Panel.hoy),
        rx.cond(
            Panel.cargando,
            _esqueleto_tablero(),
            rx.cond(
            Panel.hay_parcelas,
            rx.fragment(
                _destacada(),
                rx.el.div(_resumen(), style={"margin_top": "16px"}),
                _seccion_predicciones_ml(),
                _avisos(),
                rx.el.section(
                    rx.el.div(rx.el.h2("Todas las parcelas", class_name="h2"), rx.el.span(Panel.resumen_busqueda, class_name="pequeno"),
                              class_name="seccion-cab"),
                    _filtros(),
                    rx.cond(
                        Panel.sin_resultados,
                        rx.el.div(
                            "Ninguna finca coincide con la búsqueda.",
                            rx.el.button("Quitar filtros", on_click=Panel.limpiar_filtros, type="button", class_name="btn btn-borde btn-peq"),
                            class_name="vacio",
                        ),
                        rx.el.div(rx.foreach(Panel.visibles, _tarjeta_parcela), class_name="parcelas"),
                    ),
                    class_name="seccion",
                ),
            ),
            rx.cond(
                Panel.con_sesion,
                rx.el.div(
                    "Todavía no hay parcelas para mostrar.",
                    rx.cond(Panel.cuenta_personal, rx.link("Organizar parcelas", href="/organizacion", class_name="btn btn-lleno"), rx.fragment()),
                    class_name="vacio",
                ),
                rx.el.div(
                    rx.el.p("Entra con tu cuenta para ver tus parcelas.", class_name="h3", style={"color": "var(--texto)"}),
                    enlace_entrar(rx.el.span(ui.icono("entrar"), "Entrar", class_name="btn btn-lleno"), siguiente="/"),
                    class_name="vacio",
                ),
            ),
            ),
        ),
    )


def _tarjeta_prediccion_ml(prediction: datos.TarjetaPrediccionML) -> rx.Component:
    return rx.el.article(
        rx.el.div(
            rx.el.h3(prediction["parcel_name"], class_name="h3"),
            rx.el.span("MODELO DEMO", class_name="pequeno"),
            class_name="seccion-cab",
        ),
        rx.el.p(prediction["parcel_profile_text"], class_name="pequeno"),
        rx.el.p(prediction["estimate_text"], class_name="h2", style={"margin": "1rem 0 0.4rem"}),
        rx.el.p(prediction["target_text"], class_name="pequeno"),
        rx.el.p(prediction["weather_text"], class_name="pequeno"),
        rx.el.p(prediction["current_soil_text"], class_name="pequeno"),
        style={
            "background": COLOR["panel"],
            "border": f"1px solid {COLOR['linea']}",
            "border_radius": "16px",
            "padding": "1.1rem",
        },
    )


def _seccion_predicciones_ml() -> rx.Component:
    return rx.el.section(
        rx.el.div(
            rx.el.h2("Predicción de humedad del suelo", class_name="h2"),
            rx.el.span("DEMO · SINTÉTICO", class_name="pequeno"),
            class_name="seccion-cab",
        ),
        rx.el.p(
            Panel.ml_warning,
            class_name="pequeno",
            style={"color": COLOR["warn"], "margin_bottom": "1rem"},
        ),
        rx.cond(
            Panel.ml_error != "",
            rx.el.p(Panel.ml_error, class_name="pequeno"),
            rx.cond(
                Panel.predicciones_ml_visibles.length() > 0,
                rx.el.div(
                    rx.foreach(Panel.predicciones_ml_visibles, _tarjeta_prediccion_ml),
                    class_name="parcelas",
                ),
                rx.el.p("No hay predicciones para los filtros seleccionados.", class_name="pequeno"),
            ),
        ),
        class_name="seccion",
    )


def campo(nombre: str, rotulo: str, tipo: str = "text") -> rx.Component:
    return rx.vstack(
        rx.text(rotulo, style=etiqueta),
        rx.el.input(
            name=nombre,
            type=tipo,
            required=True,
            auto_complete="username" if nombre == "usuario" else "current-password",
            style={
                "width": "100%",
                "box_sizing": "border-box",
                "min_height": "48px",
                "padding": "0 1rem",
                "background": COLOR["panel"],
                "color": COLOR["bruma"],
                "border": f"1px solid {COLOR['linea']}",
                "border_radius": RADIUS["base"],
                "font_size": "1rem",
                "transition": f"border-color 150ms {EASE_OUT}",
                "_focus": {"border_color": COLOR["bruma"]},
            },
        ),
        spacing="2",
        align="stretch",
        width="100%",
    )


def entrar() -> rx.Component:
    return rx.center(
        rx.box(
            rx.link(
                rx.image(src=ruta("/tilth-logo-fondo-oscuro.svg"), alt="Tilth", height="32px", width="auto"),
                href="/",
                underline="none",
            ),
            rx.heading("Entrar", style={**titulo_seccion, "margin_top": "2.5rem"}),
            rx.text(
                "Para marcar los avisos como vistos. Ver las parcelas no necesita cuenta.",
                style={"color": COLOR["bruma_muted"], "margin_top": "0.75rem"},
            ),
            rx.form(
                rx.vstack(
                    campo("usuario", "Usuario"),
                    campo("clave", "Contraseña", "password"),
                    rx.cond(
                        Panel.error_entrada != "",
                        rx.text(Panel.error_entrada, style={"color": COLOR["alert"], "font_size": "0.9375rem"}),
                        rx.fragment(),
                    ),
                    rx.button("Entrar", type="submit", style={**boton_primario, "width": "100%"}),
                    rx.el.iframe(
                        src=ruta("/google-entrar.html"),
                        title="Continuar con Google",
                        style={"width": "100%", "height": "4.5rem", "border": "0", "color_scheme": "dark"},
                    ),
                    rx.link(rx.text("Volver a las parcelas", style=etiqueta), href="/", underline="always"),
                    spacing="4",
                    align="stretch",
                    margin_top="2rem",
                ),
                on_submit=Panel.entrar,
                reset_on_submit=False,
            ),
            width="100%",
            max_width="24rem",
            padding="1.5rem",
        ),
        min_height="100vh",
        padding_x="1rem",
    )
