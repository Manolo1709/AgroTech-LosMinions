# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantallas y piezas de la interfaz, con los estilos de marca/DESIGN.md."""

import reflex as rx

from agrotech import datos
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
                    Panel.es_admin,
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
            Panel.puede_editar,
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


def tablero() -> rx.Component:
    return rx.box(
        # Reloj: refresca los datos cada 5 s sin tocar nada
        rx.moment(interval=5000, on_change=Panel.refrescar, display="none"),
        cabecera(),
        rx.box(
            rx.vstack(
                rx.text("01 · Tus parcelas", style=etiqueta),
                rx.heading("La tierra, en su punto.", style=titulo_pantalla),
                spacing="3",
                align="start",
                margin_top="3rem",
            ),
            rx.box(resumen(), margin_top="2.5rem"),
            rx.box(filtros(), margin_top="2.5rem", margin_bottom="2rem"),
            rx.box(panel_avisos(), margin_bottom="3.5rem"),
            rx.box(rx.foreach(Panel.visibles, seccion_parcela)),
            padding_x=MARGEN,
            padding_bottom="4rem",
            max_width="96rem",
            margin_x="auto",
        ),
        min_height="100vh",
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
