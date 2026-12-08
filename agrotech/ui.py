# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Estructura y piezas comunes de la interfaz "campo" (la de la app Android).

- `pagina(seccion, *contenido)`: lateral en escritorio, barra arriba y abajo en el móvil.
- `COLOR`, `boton_primario`, `tarjeta`…: los mismos nombres que marca/tokens.py, pero con
  variables CSS (assets/campo.css). Las pantallas que venían del tema oscuro los importan de aquí
  y cambian de aspecto sin reescribirlas.
"""

import reflex as rx

from agrotech.estado import Panel
from agrotech.rutas import enlace_entrar, ruta
from marca.tokens import COLOR as COLOR_MARCA
from marca.tokens import FONT, SPACE
from marca.tokens import RADIUS as RADIUS_MARCA

RADIUS = {**RADIUS_MARCA, "base": "12px"}

# Dónde está la API (para las fotos de las fincas): la misma dirección pública de la app
API = rx.config.get_config().api_url.rstrip("/")

# --- Colores y estilos con variables CSS ------------------------------------------------------

COLOR = {
    **COLOR_MARCA,
    "noche": "var(--c-noche)",
    "panel": "var(--c-panel)",
    "panel_2": "var(--c-panel-2)",
    "linea": "var(--c-linea)",
    "bruma": "var(--c-texto)",
    "bruma_muted": "var(--c-tenue)",
    "accion": "var(--c-accion)",
    "accion_hover": "var(--bosque-2)",
    "sobre_accion": "var(--c-sobre-accion)",
    "ok": "var(--c-ok)",
    "warn": "var(--c-warn)",
    "alert": "var(--c-alert)",
    "verde": "var(--c-verde)",
}

_boton_base = {
    "font_family": FONT["acento"],
    "font_weight": "500",
    "font_size": "1rem",
    "min_height": "48px",
    "padding": "0 1.1rem",
    "border_radius": "12px",
    "cursor": "pointer",
    "transition": "transform 160ms cubic-bezier(0.23, 1, 0.32, 1), background-color 160ms ease, border-color 160ms ease",
    "_active": {"transform": "scale(0.97)"},
}
boton_primario = {**_boton_base, "background": COLOR["accion"], "color": COLOR["sobre_accion"], "border": "1px solid transparent",
                  "_hover": {"background": COLOR["accion_hover"]}}
boton_secundario = {**_boton_base, "background": "transparent", "color": "var(--bosque)", "border": "1px solid #7b8475",
                    "_hover": {"background": "var(--indicador)", "border_color": "var(--indicador)"}}
tarjeta = {"background": COLOR["panel"], "border": f"1px solid {COLOR['linea']}", "border_radius": "18px", "padding": SPACE["6"]}

# --- Iconos (mismo trazo que los de Android, res/drawable) --------------------------------------

_T = 'fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.9" aria-hidden="true"'
ICONOS = {
    "inicio": f'<svg viewBox="0 0 24 24" {_T}><path d="M3 10L12 3L21 10"/><path d="M5 9V20H10V14H14V20H19V9"/></svg>',
    "avisos": f'<svg viewBox="0 0 24 24" {_T}><path d="M12 9v4"/><path d="M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636 -2.87l-8.106 -13.536a1.914 1.914 0 0 0 -3.274 0z"/><path d="M12 16h.01"/></svg>',
    "mapa": f'<svg viewBox="0 0 24 24" {_T}><path d="M3 6L9 3L15 6L21 3V18L15 21L9 18L3 21Z"/><path d="M9 3V18"/><path d="M15 6V21"/></svg>',
    "gestion": f'<svg viewBox="0 0 24 24" {_T}><path d="M4 6h8"/><path d="M16 6h4"/><path d="M4 12h2"/><path d="M10 12h10"/><path d="M4 18h11"/><path d="M19 18h1"/><circle cx="14" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="17" cy="18" r="2"/></svg>',
    "organizacion": f'<svg viewBox="0 0 24 24" {_T}><rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/></svg>',
    "carpeta": f'<svg viewBox="0 0 24 24" {_T}><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/></svg>',
    "personas": f'<svg viewBox="0 0 24 24" {_T}><circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6M18 14a5 5 0 0 1 3 4v2"/></svg>',
    "copia": f'<svg viewBox="0 0 24 24" {_T}><path d="M4 10V5h16v5M5 10h14l2 5v4H3v-4ZM3 15h18M8 7.5h8M16 17h2"/></svg>',
    "luna": f'<svg viewBox="0 0 24 24" {_T}><path d="M20.9 13.2A9 9 0 0 1 10.8 3.1a9 9 0 1 0 10.1 10.1Z"/></svg>',
    "mas": f'<svg viewBox="0 0 24 24" {_T}><path d="M12 5v14M5 12h14"/></svg>',
    "flecha": f'<svg viewBox="0 0 24 24" {_T}><path d="M5 12h14"/><path d="M13 6l6 6-6 6"/></svg>',
    "chevron": f'<svg viewBox="0 0 24 24" {_T}><path d="M9 6L15 12L9 18"/></svg>',
    "panel": f'<svg viewBox="0 0 24 24" {_T}><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4V20"/></svg>',
    "ok": f'<svg viewBox="0 0 24 24" {_T}><path d="M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0"/><path d="M9 12l2 2l4 -4"/></svg>',
    "vigilar": f'<svg viewBox="0 0 24 24" {_T}><path d="M10 12a2 2 0 1 0 4 0a2 2 0 0 0 -4 0"/><path d="M21 12c-2.4 4 -5.4 6 -9 6c-3.6 0 -6.6 -2 -9 -6c2.4 -4 5.4 -6 9 -6c3.6 0 6.6 2 9 6"/></svg>',
    "alerta": f'<svg viewBox="0 0 24 24" {_T}><path d="M12 9v4"/><path d="M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636 -2.87l-8.106 -13.536a1.914 1.914 0 0 0 -3.274 0z"/><path d="M12 16h.01"/></svg>',
    "sin_datos": f'<svg viewBox="0 0 24 24" {_T}><path d="M12 3A9 9 0 1 0 12 21A9 9 0 1 0 12 3"/><path d="M12 10V16"/><path d="M12 7H12.01"/></svg>',
    "gota": f'<svg viewBox="0 0 24 24" {_T}><path d="M12 3.5c3.6 4.3 6 7.6 6 10.5a6 6 0 0 1 -12 0c0 -2.9 2.4 -6.2 6 -10.5z"/><path d="M9.5 14.5a2.5 2.5 0 0 0 2.5 2.5"/></svg>',
    "buscar": f'<svg viewBox="0 0 24 24" {_T}><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>',
    "salir": f'<svg viewBox="0 0 24 24" {_T}><path d="M14 8V6a2 2 0 0 0 -2 -2H6a2 2 0 0 0 -2 2v12a2 2 0 0 0 2 2h6a2 2 0 0 0 2 -2v-2"/><path d="M9 12h12l-3 -3"/><path d="M18 15l3 -3"/></svg>',
    "entrar": f'<svg viewBox="0 0 24 24" {_T}><path d="M14 8V6a2 2 0 0 0 -2 -2H6a2 2 0 0 0 -2 2v12a2 2 0 0 0 2 2h6a2 2 0 0 0 2 -2v-2"/><path d="M21 12H9l3 -3"/><path d="M12 15l-3 -3"/></svg>',
    # Tiempo
    "sol": f'<svg viewBox="0 0 24 24" {_T}><circle cx="12" cy="12" r="4"/><path d="M12 3v1.5M12 19.5V21M3 12h1.5M19.5 12H21M5.6 5.6l1.1 1.1M17.3 17.3l1.1 1.1M5.6 18.4l1.1-1.1M17.3 6.7l1.1-1.1"/></svg>',
    "sol_nube": f'<svg viewBox="0 0 24 24" {_T}><path d="M8.5 3.5v1M3.5 8.5h1M5 5l.7.7M12 5l-.7.7"/><path d="M5.4 11.1a3.5 3.5 0 1 1 6.1-3.4"/><path d="M7 19h10a3.5 3.5 0 0 0 .4-7a5 5 0 0 0-9.6 1.5A2.8 2.8 0 0 0 7 19z"/></svg>',
    "nube": f'<svg viewBox="0 0 24 24" {_T}><path d="M6.5 18.5h11a4 4 0 0 0 .5-8a6 6 0 0 0-11.6 1.7a3.2 3.2 0 0 0 .1 6.3z"/></svg>',
    "niebla": f'<svg viewBox="0 0 24 24" {_T}><path d="M6.5 13.5h11a3.8 3.8 0 0 0 .4-7.5a5.6 5.6 0 0 0-10.8 1.6a3 3 0 0 0 -.6 5.9"/><path d="M4 17h16M6 20.5h12"/></svg>',
    "lluvia": f'<svg viewBox="0 0 24 24" {_T}><path d="M6.5 14.5h11a3.8 3.8 0 0 0 .4-7.5a5.6 5.6 0 0 0-10.8 1.6a3 3 0 0 0 -.6 5.9z"/><path d="M8 17.5l-1 2.5M12.5 17.5l-1 2.5M17 17.5l-1 2.5"/></svg>',
    "nieve": f'<svg viewBox="0 0 24 24" {_T}><path d="M6.5 14.5h11a3.8 3.8 0 0 0 .4-7.5a5.6 5.6 0 0 0-10.8 1.6a3 3 0 0 0 -.6 5.9z"/><path d="M8 18.5h.01M12 20h.01M16 18.5h.01M10 21.5h.01M14 21.5h.01"/></svg>',
    "tormenta": f'<svg viewBox="0 0 24 24" {_T}><path d="M6.5 14.5h11a3.8 3.8 0 0 0 .4-7.5a5.6 5.6 0 0 0-10.8 1.6a3 3 0 0 0 -.6 5.9z"/><path d="M12.5 14.5l-2 3.5h3l-2 3.5"/></svg>',
    "capas": f'<svg viewBox="0 0 24 24" {_T}><path d="M12 4l8 4l-8 4l-8 -4z"/><path d="M4 12l8 4l8 -4"/><path d="M4 16l8 4l8 -4"/></svg>',
}

SECCIONES = [
    ("inicio", "Inicio", "/"),
    ("avisos", "Avisos", "/avisos"),
    ("mapa", "Mapa", "/mapa"),
]


def icono(nombre: str, clase: str = "") -> rx.Component:
    return rx.el.span(rx.html(ICONOS[nombre], display="contents"), class_name=("ico " + clase).strip())


def icono_estado(estado) -> rx.Component:
    return rx.match(
        estado,
        ("alerta", icono("alerta")),
        ("vigilar", icono("vigilar")),
        ("ok", icono("ok")),
        icono("sin_datos"),
    )


def etiqueta_estado(estado, texto) -> rx.Component:
    """Estado con palabra + icono + color: el color nunca va solo."""
    return rx.el.span(icono_estado(estado), rx.el.span(texto), class_name="estado e-" + estado)


def enlace(texto, destino, ico: str | None = "flecha") -> rx.Component:
    return rx.link(texto, *([icono(ico)] if ico else []), href=destino, underline="none", class_name="enlace")


def cabecera_pagina(titulo, antetitulo=None, *extra) -> rx.Component:
    return rx.el.header(
        rx.el.div(
            rx.el.p(antetitulo, class_name="antetitulo") if antetitulo is not None else rx.fragment(),
            rx.el.h1(titulo, class_name="h1"),
            class_name="pagina-cab-txt",
        ),
        *extra,
        class_name="pagina-cab",
    )


def vivo() -> rx.Component:
    return rx.el.span(rx.el.span(class_name="vivo-punto"), "En vivo · ", Panel.actualizado, class_name="vivo",
                      title="Los datos se actualizan solos cada pocos segundos")


# --- Estructura común -------------------------------------------------------------------------


def _secciones() -> list[tuple[str, str, str]]:
    return SECCIONES


def _item(clave: str, nombre: str, destino: str, actual: str) -> rx.Component:
    insignia = (
        rx.cond(
            Panel.hay_avisos,
            rx.el.span(rx.cond(Panel.avisos.length() > 99, "99+", Panel.avisos.length().to_string()), class_name="insignia",
                       aria_label=Panel.avisos.length().to_string() + " avisos sin ver"),
            rx.fragment(),
        )
        if clave == "avisos" else rx.fragment()
    )
    return rx.link(
        icono(clave), rx.el.span(nombre), insignia,
        href=destino, underline="none", class_name="item-nav",
        aria_current="page" if clave == actual else None,
    )


def _items(actual: str) -> list[rx.Component]:
    items = [_item(c, n, d, actual) for c, n, d in _secciones()]
    items.append(rx.cond(Panel.cuenta_personal, _item("organizacion", "Organización", "/organizacion", actual), rx.fragment()))
    items.append(rx.cond(Panel.cuenta_personal, _item("gestion", "Gestión", "/gestion", actual), rx.fragment()))
    return items


def _usuario() -> rx.Component:
    return rx.cond(
        Panel.con_sesion,
        rx.el.div(
            rx.link(
                rx.el.span(Panel.usuario.to(str)[:1], class_name="avatar", aria_hidden="true"),
                rx.el.div(
                    rx.el.span(rx.cond(Panel.nombre_cuenta != "", Panel.nombre_cuenta, Panel.usuario), class_name="usuario-nombre"),
                    class_name="usuario-txt",
                ),
                href="/cuenta", underline="none", class_name="usuario", aria_label="Mi cuenta",
            ),
            rx.el.button(icono("salir"), rx.el.span("Cerrar sesión", class_name="txt-salir"), on_click=Panel.salir, type="button", class_name="btn btn-texto btn-peq"),
            style={"display": "flex", "flex_direction": "column", "gap": "6px", "align_items": "flex-start"},
        ),
        rx.el.div(
            rx.el.span("Vista pública", class_name="sesion-publica"),
            enlace_entrar(rx.el.span(icono("entrar"), "Entrar", class_name="btn btn-lleno btn-peq")),
            class_name="sesion-sin-cuenta",
        ),
    )


def _cuenta_movil() -> rx.Component:
    return rx.cond(
        Panel.con_sesion,
        rx.menu.root(
            rx.menu.trigger(rx.el.button(rx.el.span(Panel.usuario.to(str)[:1], class_name="avatar"), type="button",
                                         aria_label="Cuenta", style={"background": "none", "border": "0", "padding": "0", "cursor": "pointer"})),
            rx.menu.content(
                rx.menu.item(rx.cond(Panel.nombre_cuenta != "", Panel.nombre_cuenta, Panel.usuario), disabled=True),
                rx.menu.item("Mi cuenta", on_click=rx.redirect("/cuenta")),
                rx.menu.separator(),
                rx.menu.item("Cerrar sesión", on_click=Panel.salir),
                align="end",
                # El menú se abre en un portal, fuera de la página: "light" le da los colores claros de Radix
                class_name="light menu-campo",
            ),
        ),
        enlace_entrar(rx.el.span("Entrar", class_name="btn btn-lleno btn-peq")),
    )


def _tema() -> rx.Component:
    return rx.el.button(
        rx.el.img(src=ruta("/tema-luna.png"), alt="", class_name="tema-icono tema-luna"),
        rx.el.img(src=ruta("/tema-sol.png"), alt="", class_name="tema-icono tema-sol"),
        type="button", class_name="tema-boton", aria_label="Modo oscuro", aria_pressed="false",
        title="Activar modo oscuro",
        custom_attrs={"data-tema-toggle": ""},
    )


def _interruptor_tema() -> rx.Component:
    """Claro | Oscuro en el pie del menú: la pastilla se desliza al lado elegido (tema.js lo cambia)."""
    return rx.el.button(
        rx.el.span(class_name="tema-pastilla", aria_hidden="true"),
        rx.el.span(icono("sol"), rx.el.span("Claro", class_name="tema-txt"), class_name="tema-op tema-op-claro"),
        rx.el.span(icono("luna"), rx.el.span("Oscuro", class_name="tema-txt"), class_name="tema-op tema-op-oscuro"),
        type="button", class_name="tema-switch", aria_label="Modo oscuro", aria_pressed="false",
        title="Activar modo oscuro", custom_attrs={"data-tema-toggle": ""},
    )


def esq(alto: str, ancho: str = "100%", radio: str = "", margen: str = "") -> rx.Component:
    """Un bloque gris con un brillo que pasa: el hueco de algo que aún se está cargando."""
    estilo = {"height": alto, "width": ancho}
    if radio:
        estilo["border_radius"] = radio
    if margen:
        estilo["margin_top"] = margen
    return rx.el.div(class_name="esq", style=estilo, aria_hidden="true")


def pagina(actual: str, *contenido, refresco: bool = True, pantalla_completa: bool = False) -> rx.Component:
    """Página con la estructura de la app. `actual` marca la sección en la navegación.
    Con `pantalla_completa` el contenido ocupa todo el hueco, sin márgenes (el mapa)."""
    logo = rx.el.span(
        rx.image(src=ruta("/tilth-logo-fondo-claro.svg"), alt="Tilth, ir a inicio", class_name="marca marca-clara"),
        rx.image(src=ruta("/tilth-logo-fondo-oscuro.svg"), alt="Tilth, ir a inicio", class_name="marca marca-oscura"),
    )
    return rx.theme(
        rx.box(
            # Reloj: refresca los datos cada 5 s sin tocar nada
            rx.moment(interval=5000, on_change=Panel.refrescar, display="none") if refresco else rx.fragment(),
            rx.el.a("Saltar al contenido", href="#contenido", class_name="saltar"),
            rx.el.aside(
                rx.el.div(
                    rx.link(logo, href="/", underline="none", class_name="marca-enlace"),
                    # En Inicio el lateral va siempre abierto; en el resto se puede plegar (lo recuerda el navegador)
                    rx.el.button(icono("panel"), type="button", class_name="lateral-toggle",
                                 aria_label="Plegar o desplegar el menú", title="Plegar o desplegar el menú",
                                 custom_attrs={"data-lateral-toggle": ""}) if actual != "inicio" else rx.fragment(),
                    class_name="lateral-cab",
                ),
                rx.el.nav(
                    *_items(actual), aria_label="Secciones",
                    style={"display": "flex", "flex_direction": "column", "gap": "4px"},
                ),
                rx.el.div(_interruptor_tema(), vivo(), _usuario(), class_name="lateral-pie"),
                class_name="lateral",
            ),
            rx.el.header(
                rx.link(logo, href="/", underline="none"), vivo(), _cuenta_movil(),
                _tema() if not pantalla_completa else rx.fragment(), class_name="barra-movil",
            ),
            rx.el.main(
                rx.cond(
                    Panel.sesion_caducada & ~Panel.con_sesion,
                    rx.el.div(
                        rx.el.p("Tu sesión ya no está activa. Vuelve a entrar para recuperar tu cuenta y tus menús."),
                        enlace_entrar(rx.el.span("Volver a entrar", class_name="btn btn-borde btn-peq")),
                        class_name="sesion-caducada", role="status",
                    ),
                    rx.fragment(),
                ),
                *contenido, id="contenido", class_name="campo-main campo-completo" if pantalla_completa else "campo-main",
            ),
            rx.el.nav(*_items(actual), class_name="nav-inferior", aria_label="Secciones"),
            class_name="campo campo-con-lateral campo-inicio" if actual == "inicio" else "campo campo-con-lateral",
        ),
        appearance="light",
        has_background=False,
        accent_color="grass",
        radius="large",
    )


__all__ = ["COLOR", "FONT", "RADIUS", "boton_primario", "boton_secundario", "tarjeta", "pagina", "icono",
           "etiqueta_estado", "enlace", "cabecera_pagina", "vivo", "esq"]
