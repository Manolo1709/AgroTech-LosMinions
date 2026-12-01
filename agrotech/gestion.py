# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantalla de gestión: crear, editar y borrar parcelas y sensores (solo admin).

Usa las mismas funciones que la API (`backend/mantenimiento.py`), así las
reglas y los errores son los mismos.
"""

import json

import reflex as rx
from pydantic import ValidationError
from sqlmodel import Session

from agrotech import datos
from agrotech.estado import Panel
from backend import db, mantenimiento as m
from backend.access import token_user
from backend.cultivos import CULTIVOS, SUELOS
from backend.models import Sensor
from backend.schemas import ParcelIn, ParcelUpdate, SensorIn, SensorUpdate
from agrotech.rutas import enlace_entrar, ir_a_entrar, ruta
from marca.tokens import COLOR, FONT, RADIUS, boton_primario, boton_secundario, tarjeta


def _numero(texto: str, nombre: str):
    """'' -> None; '12,5' o '12.5' -> 12.5; si no es un número, error con el nombre del campo."""
    texto = (texto or "").strip().replace(",", ".")
    if texto == "":
        return None
    try:
        return float(texto)
    except ValueError:
        raise ValueError(f"{nombre}: «{texto}» no es un número")


def _marcado(valor) -> bool:
    """Una casilla de un formulario: True, "on", "true"... o ausente."""
    return valor is True or str(valor).lower() in ("on", "true", "1")


def _contorno(texto: str):
    """Texto JSON del mapa -> lista de [lat, lon], o None si no hay contorno."""
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        return json.loads(texto)
    except ValueError:
        raise ValueError("Contorno: el mapa envió un dato no válido")


def _mensaje(e: ValidationError) -> str:
    err = e.errors()[0]
    campo = ".".join(str(x) for x in err["loc"])
    if err["type"] == "string_pattern_mismatch":
        return "Id: minúsculas, números, guion o guion bajo, de 2 a 20 caracteres (por ejemplo t007)"
    texto = err["msg"].removeprefix("Value error, ")
    return f"{campo}: {texto}" if campo else texto


class Gestion(Panel):
    filas: list[datos.FilaParcela] = []
    mensaje: str = ""
    es_error: bool = False

    def _avisar(self, texto: str, error: bool = False):
        self.mensaje = texto
        self.es_error = error

    def _recargar_filas(self):
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            self.filas = datos.gestion(session) if user and user.role == "admin" else []

    def _ejecutar(self, hacer, ok: str):
        """Lanza una operación de mantenimiento y deja el aviso con el resultado."""
        if not self.es_admin:
            return ir_a_entrar("/gestion")
        try:
            with Session(db.engine) as session:
                hacer(session)
        except m.ErrorGestion as e:
            self._avisar(e.mensaje, True)
        except ValidationError as e:
            self._avisar(_mensaje(e), True)
        except ValueError as e:
            self._avisar(str(e), True)
        else:
            self._avisar(ok)
        self._recargar_filas()

    @rx.event
    def cargar_gestion(self):
        self._avisar("")
        self._recargar_filas()

    @rx.event
    def crear_parcela(self, f: dict):
        def hacer(s):
            m.create_parcel(
                s,
                ParcelIn(
                    name=f.get("nombre", ""),
                    location=f.get("ubicacion", ""),
                    zone=str(f.get("zona") or ""),
                    area_ha=_numero(f.get("area", ""), "Hectáreas"),
                    lat=_numero(f.get("lat", ""), "Latitud"),
                    lon=_numero(f.get("lon", ""), "Longitud"),
                    polygon=_contorno(f.get("polygon", "")),
                    crop=str(f.get("cultivo") or "aguacate"),
                    soil_type=str(f.get("suelo") or "franco_arenoso"),
                    kc=_numero(f.get("kc", ""), "kc"),
                    indoor_cover=_marcado(f.get("invernadero")),
                ),
            )

        return self._ejecutar(hacer, "Parcela creada")

    @rx.event
    def guardar_cultivo(self, f: dict):
        parcela_id = int(f.get("id"))

        def hacer(s):
            m.update_parcel(
                s,
                parcela_id,
                ParcelUpdate(
                    zone=str(f.get("zona") or ""),
                    crop=str(f.get("cultivo") or "") or None,
                    soil_type=str(f.get("suelo") or "") or None,
                    kc=_numero(f.get("kc", ""), "kc"),
                    indoor_cover=_marcado(f.get("invernadero")),
                ),
            )

        return self._ejecutar(hacer, "Cultivo y suelo guardados")

    @rx.event
    def guardar_ubicacion(self, f: dict):
        parcela_id = int(f.get("id"))

        def hacer(s):
            m.update_parcel(
                s,
                parcela_id,
                ParcelUpdate(
                    area_ha=_numero(f.get("area", ""), "Hectáreas"),
                    lat=_numero(f.get("lat", ""), "Latitud"),
                    lon=_numero(f.get("lon", ""), "Longitud"),
                    polygon=_contorno(f.get("polygon", "")),
                ),
            )

        return self._ejecutar(hacer, "Ubicación guardada")

    @rx.event
    def borrar_parcela(self, parcela_id: int):
        return self._ejecutar(lambda s: m.delete_parcel(s, parcela_id), "Parcela borrada")

    @rx.event
    def crear_sensor(self, f: dict):
        def hacer(s):
            m.create_sensor(
                s,
                SensorIn(
                    id=str(f.get("id", "")).strip().lower(),
                    parcel_id=int(f.get("parcela")),
                    type=str(f.get("tipo", "")).strip(),
                    unit=str(f.get("unidad", "")).strip(),
                    threshold_low=_numero(f.get("umbral_bajo", ""), "Umbral bajo"),
                    threshold_high=_numero(f.get("umbral_alto", ""), "Umbral alto"),
                    range_low=_numero(f.get("rango_bajo", ""), "Rango bajo"),
                    range_high=_numero(f.get("rango_alto", ""), "Rango alto"),
                ),
            )

        return self._ejecutar(hacer, "Sensor creado")

    @rx.event
    def guardar_sensor(self, f: dict):
        sensor_id = str(f.get("id", ""))

        def hacer(s):
            m.update_sensor(
                s,
                sensor_id,
                SensorUpdate(
                    threshold_low=_numero(f.get("umbral_bajo", ""), "Umbral bajo"),
                    threshold_high=_numero(f.get("umbral_alto", ""), "Umbral alto"),
                    range_low=_numero(f.get("rango_bajo", ""), "Rango bajo"),
                    range_high=_numero(f.get("rango_alto", ""), "Rango alto"),
                ),
            )

        return self._ejecutar(hacer, f"Sensor {sensor_id} guardado")

    @rx.event
    def borrar_sensor(self, sensor_id: str):
        return self._ejecutar(lambda s: m.delete_sensor(s, sensor_id), f"Sensor {sensor_id} borrado")


# --- Piezas -----------------------------------------------------------------

_etiqueta = {
    "font_family": FONT["mono"],
    "font_weight": "500",
    "font_size": "0.75rem",
    "letter_spacing": "0.08em",
    "text_transform": "uppercase",
    "color": COLOR["bruma_muted"],
}
_input = {
    "box_sizing": "border-box",
    "min_height": "44px",
    "padding": "0 0.75rem",
    "background": COLOR["noche"],
    "color": COLOR["bruma"],
    "border": f"1px solid {COLOR['linea']}",
    "border_radius": RADIUS["base"],
    "font_size": "1rem",
    "width": "100%",
    "_focus": {"border_color": COLOR["bruma"]},
}
_boton_peligro = {**boton_secundario, "min_height": "36px", "padding": "0.6rem 0.9rem", "color": COLOR["alert"], "border": f"1px solid {COLOR['alert']}"}
_boton_pequeno = {**boton_secundario, "min_height": "36px", "padding": "0.6rem 0.9rem", "font_size": "0.75rem"}


def _campo(nombre: str, rotulo: str, valor="", ancho: str = "100%", requerido: bool = False) -> rx.Component:
    return rx.vstack(
        rx.text(rotulo, style=_etiqueta),
        rx.el.input(name=nombre, default_value=valor, required=requerido, style=_input, input_mode="decimal" if nombre.startswith(("umbral", "rango", "area")) else "text"),
        spacing="1",
        align="stretch",
        width=ancho,
        min_width="7rem",
    )


def _confirmar(boton_texto: str, titulo: str, detalle: str, al_confirmar) -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.trigger(rx.button(boton_texto, type="button", style=_boton_peligro)),
        rx.alert_dialog.content(
            rx.alert_dialog.title(titulo),
            rx.alert_dialog.description(detalle),
            rx.hstack(
                rx.alert_dialog.cancel(rx.button("Cancelar", style=_boton_pequeno)),
                rx.alert_dialog.action(rx.button("Borrar", on_click=al_confirmar, style=_boton_peligro)),
                spacing="3",
                justify="end",
                margin_top="1.5rem",
            ),
        ),
    )


def _fila_sensor(s: datos.FilaSensor) -> rx.Component:
    return rx.form(
        rx.el.input(name="id", type="hidden", value=s["id"]),
        rx.flex(
            rx.vstack(
                rx.text(s["id"], style={"font_family": FONT["mono"], "font_size": "1rem"}),
                rx.text(s["tipo"], " · ", s["unidad"], style=_etiqueta),
                spacing="1",
                min_width="9rem",
            ),
            _campo("umbral_bajo", "Alerta bajo", s["umbral_bajo"], "8rem"),
            _campo("umbral_alto", "Alerta alto", s["umbral_alto"], "8rem"),
            _campo("rango_bajo", "Tempero bajo", s["rango_bajo"], "8rem"),
            _campo("rango_alto", "Tempero alto", s["rango_alto"], "8rem"),
            rx.hstack(
                rx.button("Guardar", type="submit", style=_boton_pequeno),
                _confirmar(
                    "Borrar",
                    "¿Borrar el sensor?",
                    "Se borran también todas sus lecturas y avisos. No se puede deshacer.",
                    Gestion.borrar_sensor(s["id"]),
                ),
                spacing="2",
            ),
            gap="1rem",
            wrap="wrap",
            align="end",
        ),
        on_submit=Gestion.guardar_sensor,
        reset_on_submit=False,
        padding_y="1rem",
        border_top=f"1px solid {COLOR['linea']}",
    )


def _nuevo_sensor(p: datos.FilaParcela) -> rx.Component:
    return rx.form(
        rx.el.input(name="parcela", type="hidden", value=p["id"].to_string()),
        rx.text("Añadir sensor", style=_etiqueta),
        rx.flex(
            _campo("id", "Id (t007)", requerido=True, ancho="7rem"),
            _campo("tipo", "Tipo (temperatura)", requerido=True, ancho="11rem"),
            _campo("unidad", "Unidad (ºC)", requerido=True, ancho="7rem"),
            _campo("umbral_bajo", "Alerta bajo", ancho="7rem"),
            _campo("umbral_alto", "Alerta alto", ancho="7rem"),
            _campo("rango_bajo", "Tempero bajo", ancho="7rem"),
            _campo("rango_alto", "Tempero alto", ancho="7rem"),
            rx.button("Añadir", type="submit", style=_boton_pequeno),
            gap="1rem",
            wrap="wrap",
            align="end",
            margin_top="0.75rem",
        ),
        on_submit=Gestion.crear_sensor,
        reset_on_submit=True,
        padding_y="1rem",
        border_top=f"1px solid {COLOR['linea']}",
    )


def _bloque_parcela(p: datos.FilaParcela) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(
                rx.heading(p["nombre"], style={"font_family": FONT["display"], "font_weight": "400", "font_size": "1.5rem", "margin": "0"}),
                rx.text(p["ubicacion"], rx.cond(p["area"] != "", " · " + p["area"] + " ha", ""), style=_etiqueta),
                rx.text(p["resumen_cultivo"], style=_etiqueta),
                spacing="1",
                align="start",
            ),
            rx.spacer(),
            rx.cond(
                p["n_sensores"] == 0,
                _confirmar("Borrar parcela", "¿Borrar la parcela?", "No tiene sensores. No se puede deshacer.", Gestion.borrar_parcela(p["id"])),
                rx.text("Borra antes sus sensores", style=_etiqueta),
            ),
            align="center",
            margin_bottom="1rem",
        ),
        _ubicacion_parcela(p),
        _cultivo_parcela(p),
        rx.foreach(p["sensores"], _fila_sensor),
        _nuevo_sensor(p),
        style={**tarjeta, "margin_bottom": "1.5rem"},
    )


def _mapa(consulta="") -> rx.Component:
    """Mapa para marcar la parcela. Escribe lat, lon, polygon y area en los campos de su formulario."""
    return rx.box(
        rx.el.iframe(
            src=ruta("/editor-contorno.html?") + consulta,
            title="Mapa para marcar la parcela",
            loading="lazy",
            style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
        ),
        height="26rem",
        width="100%",
        border=f"1px solid {COLOR['linea']}",
        border_radius=RADIUS["base"],
        margin_top="1rem",
    )


def _selector(nombre: str, rotulo: str, opciones: dict, valor="", ancho: str = "12rem") -> rx.Component:
    return rx.vstack(
        rx.text(rotulo, style=_etiqueta),
        rx.el.select(
            *[rx.el.option(texto, value=clave) for clave, texto in opciones.items()],
            name=nombre,
            default_value=valor,
            style={**_input, "padding": "0 0.5rem"},
        ),
        spacing="1",
        align="stretch",
        width=ancho,
        min_width="9rem",
    )


def _casilla_invernadero(marcada=False) -> rx.Component:
    return rx.hstack(
        rx.el.input(type="checkbox", name="invernadero", default_checked=marcada, style={"width": "20px", "height": "20px"}),
        rx.text("Invernadero", style=_etiqueta),
        spacing="2",
        align="center",
        min_height="44px",
    )


_OPCIONES_CULTIVO = {k: v[0] for k, v in CULTIVOS.items()}


def _cultivo_parcela(p: datos.FilaParcela) -> rx.Component:
    return rx.el.details(
        rx.el.summary("Zona, cultivo y suelo", style={**_etiqueta, "cursor": "pointer", "padding": "0.5rem 0"}),
        rx.form(
            rx.el.input(name="id", type="hidden", value=p["id"].to_string()),
            rx.flex(
                _campo("zona", "Zona (p. ej. Granada)", p["zona"], "12rem"),
                _selector("cultivo", "Cultivo", _OPCIONES_CULTIVO, p["cultivo"]),
                _selector("suelo", "Tipo de suelo", SUELOS, p["suelo"]),
                _campo("kc", "kc (coef. de cultivo)", p["kc"], "9rem"),
                _casilla_invernadero(p["invernadero"]),
                rx.button("Guardar", type="submit", style=_boton_pequeno),
                gap="1rem",
                wrap="wrap",
                align="end",
                margin_top="0.5rem",
            ),
            on_submit=Gestion.guardar_cultivo,
            reset_on_submit=False,
        ),
        padding_y="0.5rem",
        border_top=f"1px solid {COLOR['linea']}",
    )


def _campos_mapa(lat="", lon="", polygon="") -> rx.Component:
    return rx.fragment(
        rx.el.input(name="lat", type="hidden", default_value=lat),
        rx.el.input(name="lon", type="hidden", default_value=lon),
        rx.el.input(name="polygon", type="hidden", default_value=polygon),
    )


def _ubicacion_parcela(p: datos.FilaParcela) -> rx.Component:
    return rx.el.details(
        rx.el.summary(
            rx.cond(p["tiene_posicion"], "Ubicación en el mapa", "Marcar en el mapa"),
            style={**_etiqueta, "cursor": "pointer", "padding": "0.5rem 0"},
        ),
        rx.form(
            rx.el.input(name="id", type="hidden", value=p["id"].to_string()),
            _campos_mapa(p["lat"], p["lon"], p["polygon"]),
            rx.hstack(
                _campo("area", "Hectáreas", p["area"], "8rem"),
                rx.button("Guardar ubicación", type="submit", style=_boton_pequeno),
                align="end",
                spacing="3",
                margin_top="0.5rem",
            ),
            _mapa(p["mapa_query"]),
            on_submit=Gestion.guardar_ubicacion,
            reset_on_submit=False,
        ),
        padding_y="0.5rem",
        border_top=f"1px solid {COLOR['linea']}",
    )


def _nueva_parcela() -> rx.Component:
    return rx.form(
        rx.text("Nueva parcela", style=_etiqueta),
        _campos_mapa(),
        rx.flex(
            _campo("nombre", "Nombre", requerido=True, ancho="14rem"),
            _campo("ubicacion", "Ubicación (texto)", ancho="16rem"),
            _campo("zona", "Zona (p. ej. Granada)", ancho="12rem"),
            _campo("area", "Hectáreas", ancho="8rem"),
            _selector("cultivo", "Cultivo", _OPCIONES_CULTIVO, "aguacate"),
            _selector("suelo", "Tipo de suelo", SUELOS, "franco_arenoso"),
            _campo("kc", "kc (vacío = típico)", ancho="9rem"),
            _casilla_invernadero(),
            rx.button("Crear parcela", type="submit", style={**boton_primario, "min_height": "44px", "padding": "0.7rem 1.1rem"}),
            gap="1rem",
            wrap="wrap",
            align="end",
            margin_top="0.75rem",
        ),
        rx.text("Marca la parcela en el mapa (opcional): rellena las hectáreas y la posición.", style={**_etiqueta, "margin_top": "1rem"}),
        _mapa(),
        on_submit=Gestion.crear_parcela,
        reset_on_submit=True,
        style={**tarjeta, "margin_bottom": "2rem"},
    )


def pagina() -> rx.Component:
    from agrotech.vistas import MARGEN, cabecera, titulo_pantalla

    return rx.box(
        cabecera(),
        rx.cond(
            Gestion.es_admin,
            rx.vstack(
                rx.text("02 · Gestión", style=_etiqueta),
                rx.heading("Parcelas y sensores.", style=titulo_pantalla),
                rx.text(
                    "«Alerta» es donde salta un aviso. «Tempero» es el rango bueno: fuera de él, pero sin pasar la alerta, la tarjeta pide vigilar. Deja un campo vacío para quitar ese límite.",
                    style={"color": COLOR["bruma_muted"], "max_width": "44rem"},
                ),
                rx.cond(
                    Gestion.mensaje != "",
                    rx.text(
                        Gestion.mensaje,
                        role="status",
                        style={"padding": "0.75rem 1rem", "border": f"1px solid {COLOR['linea']}", "border_radius": RADIUS["base"], "background": COLOR["panel_2"]},
                        color=rx.cond(Gestion.es_error, COLOR["alert"], COLOR["ok"]),
                    ),
                    rx.fragment(),
                ),
                _nueva_parcela(),
                rx.box(rx.foreach(Gestion.filas, _bloque_parcela), width="100%"),
                rx.text("03 · Usuarios", style={**_etiqueta, "margin_top": "2rem"}),
                rx.heading("Quién entra y qué puede hacer.", style=titulo_pantalla),
                rx.box(
                    rx.el.iframe(
                        src=ruta("/usuarios.html"),
                        title="Gestión de usuarios",
                        loading="lazy",
                        style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                    ),
                    height="min(30rem, 80vh)",
                    width="100%",
                    max_width="56rem",
                    border=f"1px solid {COLOR['linea']}",
                    border_radius=RADIUS["base"],
                ),
                rx.text("04 · Copias de seguridad", style={**_etiqueta, "margin_top": "2rem"}),
                rx.heading("Por si algo sale mal.", style=titulo_pantalla),
                rx.box(
                    rx.el.iframe(
                        src=ruta("/copias.html"),
                        title="Copias de seguridad",
                        loading="lazy",
                        style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                    ),
                    height="min(22rem, 80vh)",
                    width="100%",
                    max_width="56rem",
                    border=f"1px solid {COLOR['linea']}",
                    border_radius=RADIUS["base"],
                ),
                rx.text("05 · Datos reales de ejemplo", style={**_etiqueta, "margin_top": "2rem"}),
                rx.heading("Parcelas de prueba, fáciles de borrar.", style=titulo_pantalla),
                rx.box(
                    rx.el.iframe(
                        src=ruta("/datos-reales.html"),
                        title="Datos reales de ejemplo",
                        loading="lazy",
                        style={"width": "100%", "height": "100%", "border": "0", "border_radius": RADIUS["base"]},
                    ),
                    height="min(24rem, 80vh)",
                    width="100%",
                    max_width="56rem",
                    border=f"1px solid {COLOR['linea']}",
                    border_radius=RADIUS["base"],
                ),
                spacing="4",
                align="start",
                margin_top="3rem",
                padding_x=MARGEN,
                padding_bottom="4rem",
                max_width="96rem",
                margin_x="auto",
            ),
            rx.vstack(
                rx.heading("Solo para el administrador.", style=titulo_pantalla),
                enlace_entrar(rx.button("Entrar", style=boton_primario), siguiente="/gestion"),
                spacing="5",
                align="start",
                margin_top="3rem",
                padding_x=MARGEN,
            ),
        ),
        min_height="100vh",
    )
