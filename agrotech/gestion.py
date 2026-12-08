# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantalla de gestión de parcelas y sensores.

Usa las mismas funciones que la API (`backend/mantenimiento.py`), así las
reglas y los errores son los mismos.
"""

import json

import reflex as rx
from fastapi import HTTPException
from pydantic import ValidationError
from sqlmodel import Session

from agrotech import datos
from agrotech.estado import Panel
from backend import db, mantenimiento as m, organization as org
from backend.access import PERSONAL_ROLES, require_parcel, token_user, visible_parcels
from backend.cultivos import CULTIVOS, SUELOS
from backend.models import Sensor
from simulator.model import SENSOR_PROFILES
from sqlmodel import select
from backend.schemas import ParcelIn, ParcelUpdate, SensorIn, SensorUpdate
from agrotech.rutas import enlace_entrar, ir_a_entrar, ruta
from agrotech import ui
from agrotech.ui import COLOR, FONT, RADIUS, boton_primario, boton_secundario, tarjeta


PREFIJOS = {"temperatura": "t", "humedad_suelo": "hs", "luminosidad": "l", "humedad_ambiente": "ha"}
TIPOS = {"humedad_suelo": "Humedad del suelo", "temperatura": "Temperatura", "humedad_ambiente": "Humedad del aire", "luminosidad": "Luminosidad"}


def _texto_num(v) -> str:
    return "" if v is None else f"{v:g}"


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


FILA_VACIA: datos.FilaParcela = {
    "id": 0, "nombre": "", "ilustracion": "", "ubicacion": "", "zona": "", "area": "", "lat": "", "lon": "", "polygon": "",
    "mapa_query": "", "tiene_posicion": False, "cultivo": "", "suelo": "", "kc": "", "invernadero": False,
    "resumen_cultivo": "", "n_sensores": 0, "sensores": [],
}


class Gestion(Panel):
    filas: list[datos.FilaParcela] = []
    mensaje: str = ""
    es_error: bool = False
    # Qué se ve: la lista de parcelas, el asistente para añadir una o la edición de una
    vista: str = "lista"  # "lista" | "nueva" | "editar"
    pestana: str = "parcelas"
    paso: int = 1
    borrador: dict[str, str] = {}
    editando: int = 0
    explotaciones: dict[str, str] = {}
    parcelas_propias: list[int] = []

    @rx.var
    def puede_borrar_parcela(self) -> bool:
        return self.editando in self.parcelas_propias

    @rx.var
    def parcela_editada(self) -> datos.FilaParcela:
        return next((f for f in self.filas if f["id"] == self.editando), FILA_VACIA)

    @rx.event
    def ver_pestana(self, pestana: str):
        apartados_admin = ("usuarios", "copias", "prueba")
        self.pestana = pestana if pestana in apartados_admin and self.es_admin else "parcelas"
        self._avisar("")
        self.vista = "lista"

    @rx.event
    def ver_lista(self):
        self.vista = "lista"
        self._avisar("")

    @rx.event
    def nueva(self):
        self.vista, self.paso, self.borrador = "nueva", 1, {}
        self._avisar("")

    @rx.event
    def editar(self, parcela_id: int):
        self.vista, self.editando = "editar", parcela_id
        self._avisar("")

    @rx.event
    def paso_siguiente(self, f: dict):
        self.borrador = {**self.borrador, **{k: str(v) for k, v in f.items()}}
        if self.paso == 1 and not self.borrador.get("nombre", "").strip():
            return self._avisar("Ponle un nombre a la parcela", True)
        self._avisar("")
        self.paso = min(3, self.paso + 1)

    @rx.event
    def paso_anterior(self):
        self.paso = max(1, self.paso - 1)
        self._avisar("")

    @rx.event
    def terminar_asistente(self, f: dict):
        self.borrador = {**self.borrador, **{k: str(v) for k, v in f.items()}}
        antes = len(self.filas)
        resultado = self._crear_parcela(self.borrador)
        if not self.es_error:
            # Recién creada: se abre su edición, que es donde se le añaden los sensores
            self.vista = "lista"
            if len(self.filas) > antes:
                self.vista, self.editando = "editar", max(f["id"] for f in self.filas)
                self._avisar("Parcela creada. Ahora añádele sus sensores.")
        return resultado

    @rx.event
    def anadir_sensor(self, f: dict):
        """Añadir un sensor eligiendo solo el tipo: el id, la unidad y los límites salen solos."""
        tipo = str(f.get("tipo", ""))
        perfil = SENSOR_PROFILES.get(tipo)
        if perfil is None:
            return self._avisar("Elige qué mide el sensor", True)
        prefijo = PREFIJOS.get(tipo, tipo[:2])
        with Session(db.engine) as session:
            usados = {s.id for s in session.exec(select(Sensor)).all()}
        n = 1
        while f"{prefijo}{n:03d}" in usados:
            n += 1
        bajo, alto = f.get("rango_bajo", ""), f.get("rango_alto", "")
        return self._crear_sensor({
            "id": f"{prefijo}{n:03d}", "parcela": str(self.editando), "tipo": tipo, "unidad": perfil["unit"],
            "umbral_bajo": _texto_num(perfil["low"]), "umbral_alto": _texto_num(perfil["high"]),
            "rango_bajo": bajo if str(bajo).strip() else _texto_num(perfil["range_low"]),
            "rango_alto": alto if str(alto).strip() else _texto_num(perfil["range_high"]),
        })

    def _avisar(self, texto: str, error: bool = False):
        self.mensaje = texto
        self.es_error = error

    def _recargar_filas(self):
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            self.filas = []
            self.explotaciones = {}
            self.parcelas_propias = []
            if user is None or user.role not in PERSONAL_ROLES:
                return
            self.filas = datos.gestion(session, visible_parcels(session, user, minimum="admin"))
            organizacion = org.organization_view(session, user)
            holdings = {h["id"]: h["name"] for h in organizacion["holdings"] if h["role"] == "admin"}
            self.explotaciones = {str(uid): name for uid, name in holdings.items()}
            self.parcelas_propias = [p["id"] for p in organizacion["parcels"]
                                    if user.role == "admin" or p["holding_id"] in holdings]

    def _ejecutar(self, hacer, ok: str):
        """Lanza una operación de mantenimiento y deja el aviso con el resultado."""
        try:
            with Session(db.engine) as session:
                user = token_user(session, self.token)
                if user is None:
                    return ir_a_entrar("/gestion")
                org.lock_permissions(session, user)
                org.require_personal(user)
                hacer(session, user)
        except HTTPException as e:
            self._avisar(str(e.detail), True)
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
        self.vista, self.pestana = "lista", "parcelas"
        self._recargar_filas()

    @rx.event
    def crear_parcela(self, f: dict):
        return self._crear_parcela(f)

    def _crear_parcela(self, f: dict):
        def hacer(s, user):
            if not f.get("holding_id"):
                raise ValueError("Elige la explotación de la parcela")
            holding_id = org.parcel_holding(s, user, int(f["holding_id"]))
            m.create_parcel(
                s,
                ParcelIn(
                    holding_id=holding_id,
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

        def hacer(s, user):
            require_parcel(s, user, parcela_id, "edit_parcel")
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

        def hacer(s, user):
            require_parcel(s, user, parcela_id, "edit_parcel")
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
        self.vista = "lista"
        def hacer(s, user):
            org.require_parcel_owner(s, user, parcela_id)
            m.delete_parcel(s, parcela_id)

        return self._ejecutar(hacer, "Parcela borrada")

    @rx.event
    def crear_sensor(self, f: dict):
        return self._crear_sensor(f)

    def _crear_sensor(self, f: dict):
        def hacer(s, user):
            parcel_id = int(f.get("parcela"))
            require_parcel(s, user, parcel_id, "link_sensors")
            m.create_sensor(
                s,
                SensorIn(
                    id=str(f.get("id", "")).strip().lower(),
                    parcel_id=parcel_id,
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

        def hacer(s, user):
            require_parcel(s, user, m.sensor_or_404(s, sensor_id).parcel_id, "link_sensors")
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
        def hacer(s, user):
            require_parcel(s, user, m.sensor_or_404(s, sensor_id).parcel_id, "link_sensors")
            m.delete_sensor(s, sensor_id)

        return self._ejecutar(hacer, f"Sensor {sensor_id} borrado")


# --- Piezas -----------------------------------------------------------------

_etiqueta = {
    "font_family": FONT["acento"],
    "font_weight": "500",
    "font_size": "0.875rem",
    "color": COLOR["bruma_muted"],
}
_input = {
    "box_sizing": "border-box",
    "min_height": "44px",
    "padding": "0 0.75rem",
    "background": COLOR["noche"],
    "color": COLOR["bruma"],
    "border": "1px solid var(--linea-fuerte)",
    "border_radius": RADIUS["base"],
    "font_size": "1rem",
    "width": "100%",
    "_focus": {"border_color": "var(--bosque)", "outline": "none", "box_shadow": "0 0 0 3px #263b2c22"},
}
_boton_peligro = {**boton_secundario, "min_height": "40px", "padding": "0 0.9rem", "color": COLOR["alert"], "border": f"1px solid {COLOR['alert']}"}
_boton_pequeno = {**boton_secundario, "min_height": "40px", "padding": "0 0.9rem", "font_size": "0.9375rem"}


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
        height="clamp(24rem, 70vh, 46rem)",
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


# --- Pantalla nueva: lista, asistente y edición -----------------------------------------------


def _aviso() -> rx.Component:
    return rx.cond(
        Gestion.mensaje != "",
        rx.el.p(rx.cond(Gestion.es_error, ui.icono("alerta"), ui.icono("ok")), Gestion.mensaje, role="status",
                class_name=rx.cond(Gestion.es_error, "aviso-gestion e-alerta", "aviso-gestion e-ok")),
        rx.fragment(),
    )


def _pestanas() -> rx.Component:
    def apartado(clave: str, titulo: str, detalle: str, icono: str) -> rx.Component:
        return rx.el.button(
            ui.icono(icono, "admin-icono"),
            rx.el.span(rx.el.strong(titulo), rx.el.small(detalle), class_name="admin-opcion-texto"),
            on_click=Gestion.ver_pestana(clave), type="button", class_name="admin-opcion",
            aria_current=rx.cond(Gestion.pestana == clave, "page", None),
        )

    return rx.el.nav(
        apartado("parcelas", "Parcelas y sensores", "Crear, ubicar y configurar", "mapa"),
        rx.cond(Gestion.es_admin, rx.fragment(
            apartado("usuarios", "Usuarios", "Cuentas, roles y contraseñas", "personas"),
            apartado("copias", "Copias de seguridad", "Crear y descargar copias", "copia"),
            apartado("prueba", "Datos de prueba", "Explorar parcelas de ejemplo", "capas"),
        ), rx.fragment()),
        class_name="admin-opciones", aria_label="Apartados de gestión",
    )


def _fila_gestion(p: datos.FilaParcela) -> rx.Component:
    return rx.el.li(
        rx.el.button(
            rx.el.span(class_name="g-foto", style={"background_image": "url('" + p["ilustracion"] + "')"}),
            rx.el.span(
                rx.el.span(p["nombre"], class_name="g-nombre"),
                rx.el.span(rx.cond(p["zona"] != "", p["zona"] + " · ", ""), p["resumen_cultivo"], class_name="pequeno"),
                class_name="g-txt",
            ),
            rx.el.span(p["n_sensores"].to_string(), rx.cond(p["n_sensores"] == 1, " sensor", " sensores"), class_name="g-chip"),
            rx.cond(p["tiene_posicion"], rx.fragment(), rx.el.span("Sin ubicar", class_name="g-chip g-chip-aviso")),
            ui.icono("chevron"),
            on_click=Gestion.editar(p["id"]),
            type="button",
            class_name="g-fila",
        )
    )


def _lista() -> rx.Component:
    return rx.fragment(
        rx.el.div(
            rx.el.div(rx.el.h2("Tus parcelas", class_name="h2"),
                      rx.el.p("Abre una parcela para editar su cultivo, su ubicación o sus sensores.", class_name="tenue")),

            rx.cond(
                Gestion.explotaciones.items().length() > 0,
                rx.el.button(ui.icono("mas"), "Añadir parcela", on_click=Gestion.nueva, type="button", class_name="btn btn-lleno"),
                rx.link("Organizar parcelas", href="/organizacion", class_name="btn btn-borde"),
            ),
            class_name="admin-encabezado",
        ),
        rx.cond(
            Gestion.filas.length() > 0,
            rx.el.ul(rx.foreach(Gestion.filas, _fila_gestion), class_name="g-lista admin-lista"),
            rx.el.div("Aquí aparecen las parcelas que administras.", class_name="vacio"),
        ),
    )


def _campo_g(nombre: str, rotulo: str, valor="", ayuda: str = "", requerido: bool = False, tipo: str = "text", modo: str = "text") -> rx.Component:
    return rx.el.label(
        rx.el.span(rotulo, class_name="g-rotulo"),
        rx.el.input(name=nombre, default_value=valor, required=requerido, type=tipo, input_mode=modo, class_name="g-input"),
        rx.el.span(ayuda, class_name="g-ayuda") if ayuda else rx.fragment(),
        class_name="g-campo",
    )


def _select_g(nombre: str, rotulo: str, opciones: dict, valor="") -> rx.Component:
    return rx.el.label(
        rx.el.span(rotulo, class_name="g-rotulo"),
        rx.el.select(*[rx.el.option(t, value=k) for k, t in opciones.items()], name=nombre, default_value=valor, class_name="g-input"),
        class_name="g-campo",
    )


def _casilla_g(nombre: str, rotulo: str, marcada=False) -> rx.Component:
    return rx.el.label(rx.el.input(type="checkbox", name=nombre, default_checked=marcada), rx.el.span(rotulo), class_name="g-casilla")


def _pasos() -> rx.Component:
    def punto(n: int, nombre: str):
        return rx.el.li(rx.el.span(str(n), class_name="g-paso-num"), rx.el.span(nombre),
                        class_name=rx.cond(Gestion.paso == n, "g-paso actual", rx.cond(Gestion.paso > n, "g-paso hecho", "g-paso")))
    return rx.el.ol(punto(1, "Nombre"), punto(2, "En el mapa"), punto(3, "Cultivo"), class_name="g-pasos", aria_label="Pasos")


def _asistente() -> rx.Component:
    volver = rx.el.button(ui.icono("flecha"), "Volver", on_click=Gestion.paso_anterior, type="button", class_name="btn btn-texto atras-btn")
    return rx.fragment(
        rx.el.button(ui.icono("flecha"), "Todas las parcelas", on_click=Gestion.ver_lista, type="button", class_name="enlace atras"),
        rx.el.h2("Añadir parcela", class_name="h1", style={"margin_bottom": "16px"}),
        _pasos(),
        _aviso(),
        rx.match(
            Gestion.paso,
            (1, rx.form(
                rx.el.label(
                    rx.el.span("Explotación", class_name="g-rotulo"),
                    rx.el.select(
                        rx.foreach(Gestion.explotaciones.items(), lambda h: rx.el.option(h[1], value=h[0])),
                        name="holding_id", default_value=Gestion.borrador.get("holding_id", ""),
                        class_name="g-input", required=True,
                    ),
                    class_name="g-campo",
                ),
                _campo_g("nombre", "¿Cómo se llama?", Gestion.borrador.get("nombre", ""), "Por ejemplo: Olivar de la cuesta", requerido=True),
                _campo_g("ubicacion", "¿Dónde está?", Gestion.borrador.get("ubicacion", ""), "El pueblo o el paraje"),
                _campo_g("zona", "Zona", Gestion.borrador.get("zona", ""), "Para agrupar parcelas (Costa Tropical, Granada…)"),
                rx.el.div(rx.el.button("Siguiente", ui.icono("flecha"), type="submit", class_name="btn btn-lleno"), class_name="g-acciones"),
                on_submit=Gestion.paso_siguiente, reset_on_submit=False, class_name="g-tarjeta",
            )),
            (2, rx.form(
                rx.el.p("Pincha en el mapa para marcar las esquinas de la parcela: con tres o más se dibuja el contorno y se calculan las hectáreas. Puedes saltarte este paso.", class_name="tenue"),
                _campos_mapa(),
                rx.el.div(rx.el.iframe(src=ruta("/editor-contorno.html"), title="Mapa para marcar la parcela"), class_name="marco", style={"height": "clamp(24rem, 70vh, 46rem)"}),
                _campo_g("area", "Hectáreas", Gestion.borrador.get("area", ""), "Se rellena solo al dibujar el contorno", modo="decimal"),
                rx.el.div(volver, rx.el.button("Siguiente", ui.icono("flecha"), type="submit", class_name="btn btn-lleno"), class_name="g-acciones"),
                on_submit=Gestion.paso_siguiente, reset_on_submit=False, class_name="g-tarjeta",
            )),
            rx.form(
                _select_g("cultivo", "¿Qué hay plantado?", _OPCIONES_CULTIVO, Gestion.borrador.get("cultivo", "aguacate")),
                _select_g("suelo", "Tipo de suelo", SUELOS, Gestion.borrador.get("suelo", "franco_arenoso")),
                _casilla_g("invernadero", "Está en invernadero"),
                rx.el.details(rx.el.summary("Opciones avanzadas", class_name="g-avanzado"),
                              _campo_g("kc", "Coeficiente de cultivo (kc)", "", "Déjalo vacío para usar el típico del cultivo", modo="decimal")),
                rx.el.div(volver, rx.el.button(ui.icono("ok"), "Crear parcela", type="submit", class_name="btn btn-lleno"), class_name="g-acciones"),
                on_submit=Gestion.terminar_asistente, reset_on_submit=False, class_name="g-tarjeta",
            ),
        ),
    )


def _sensor_g(s: datos.FilaSensor) -> rx.Component:
    return rx.form(
        rx.el.input(name="id", type="hidden", value=s["id"]),
        rx.el.div(
            rx.el.div(rx.el.h3(s["nombre"], class_name="h3"), rx.el.p("Sensor ", s["id"], class_name="pequeno")),
            _confirmar("Quitar", "¿Quitar el sensor " + s["id"] + "?", "Se borran también todas sus lecturas y avisos. No se puede deshacer.",
                       Gestion.borrar_sensor(s["id"])),
            class_name="g-sensor-cab",
        ),
        rx.el.div(
            rx.el.span("Rango ideal", class_name="g-rotulo"),
            rx.el.div(
                rx.el.span("de", class_name="tenue"),
                rx.el.input(name="rango_bajo", default_value=s["rango_bajo"], input_mode="decimal", class_name="g-input g-num", aria_label="Rango ideal, desde"),
                rx.el.span("a", class_name="tenue"),
                rx.el.input(name="rango_alto", default_value=s["rango_alto"], input_mode="decimal", class_name="g-input g-num", aria_label="Rango ideal, hasta"),
                rx.el.span(s["unidad"], class_name="tenue"),
                class_name="g-rango",
            ),
            rx.el.span("Fuera de este rango, la tarjeta pide vigilar.", class_name="g-ayuda"),
            class_name="g-campo",
        ),
        rx.el.details(
            rx.el.summary("Opciones avanzadas", class_name="g-avanzado"),
            rx.el.div(
                rx.el.span("Avisar si baja de", class_name="tenue"),
                rx.el.input(name="umbral_bajo", default_value=s["umbral_bajo"], input_mode="decimal", class_name="g-input g-num", aria_label="Avisar si baja de"),
                rx.el.span("o sube de", class_name="tenue"),
                rx.el.input(name="umbral_alto", default_value=s["umbral_alto"], input_mode="decimal", class_name="g-input g-num", aria_label="Avisar si sube de"),
                rx.el.span(s["unidad"], class_name="tenue"),
                class_name="g-rango",
            ),
            rx.el.span("Deja un campo vacío para no avisar por ese lado.", class_name="g-ayuda"),
        ),
        rx.el.div(rx.el.button("Guardar", type="submit", class_name="btn btn-borde btn-peq"), class_name="g-acciones"),
        on_submit=Gestion.guardar_sensor,
        reset_on_submit=False,
        class_name="g-tarjeta g-sensor",
    )


def _editar() -> rx.Component:
    p = Gestion.parcela_editada
    return rx.fragment(
        rx.el.button(ui.icono("flecha"), "Todas las parcelas", on_click=Gestion.ver_lista, type="button", class_name="enlace atras"),
        rx.el.h2(p["nombre"], class_name="h1"),
        rx.el.p(rx.cond(p["zona"] != "", p["zona"] + " · ", ""), p["resumen_cultivo"], class_name="tenue", style={"margin": "6px 0 16px"}),
        _aviso(),
        rx.el.section(
            rx.el.h3("Sensores", class_name="h2"),
            rx.cond(p["sensores"].length() > 0, rx.el.div(rx.foreach(p["sensores"], _sensor_g), class_name="g-sensores"), rx.fragment()),
            rx.form(
                rx.el.span("Añadir un sensor", class_name="g-rotulo"),
                rx.el.div(
                    rx.el.select(*[rx.el.option(t, value=k) for k, t in TIPOS.items()], name="tipo", class_name="g-input", aria_label="Qué mide"),
                    rx.el.button("Añadir", type="submit", class_name="btn btn-lleno btn-peq"),
                    class_name="g-rango",
                ),
                rx.el.span("El código, la unidad y los límites se ponen solos; luego puedes ajustar el rango.", class_name="g-ayuda"),
                on_submit=Gestion.anadir_sensor, reset_on_submit=False, class_name="g-tarjeta g-campo",
            ),
            class_name="seccion", style={"margin_top": "8px"},
        ),
        rx.el.section(
            rx.el.h3("Cultivo", class_name="h2"),
            rx.form(
                rx.el.input(name="id", type="hidden", value=p["id"].to_string()),
                rx.el.div(
                    _select_g("cultivo", "Qué hay plantado", _OPCIONES_CULTIVO, p["cultivo"]),
                    _select_g("suelo", "Tipo de suelo", SUELOS, p["suelo"]),
                    _campo_g("zona", "Zona", p["zona"]),
                    class_name="g-columnas",
                ),
                _casilla_g("invernadero", "Está en invernadero", p["invernadero"]),
                rx.el.details(rx.el.summary("Opciones avanzadas", class_name="g-avanzado"),
                              _campo_g("kc", "Coeficiente de cultivo (kc)", p["kc"], "Vacío = el típico del cultivo", modo="decimal")),
                rx.el.div(rx.el.button("Guardar", type="submit", class_name="btn btn-borde btn-peq"), class_name="g-acciones"),
                on_submit=Gestion.guardar_cultivo, reset_on_submit=False, class_name="g-tarjeta",
            ),
            class_name="seccion",
        ),
        rx.el.section(
            rx.el.h3("En el mapa", class_name="h2"),
            rx.form(
                rx.el.input(name="id", type="hidden", value=p["id"].to_string()),
                _campos_mapa(p["lat"], p["lon"], p["polygon"]),
                rx.el.div(rx.el.iframe(src=ruta("/editor-contorno.html?") + p["mapa_query"], title="Mapa para marcar la parcela", loading="lazy"),
                          class_name="marco", style={"height": "clamp(24rem, 70vh, 46rem)"}),
                rx.el.div(_campo_g("area", "Hectáreas", p["area"], modo="decimal"),
                          rx.el.button("Guardar ubicación", type="submit", class_name="btn btn-borde btn-peq"),
                          class_name="g-rango", style={"align_items": "flex-end"}),
                on_submit=Gestion.guardar_ubicacion, reset_on_submit=False, class_name="g-tarjeta",
            ),
            class_name="seccion",
        ),
        rx.cond(Gestion.puede_borrar_parcela, rx.el.section(
            rx.el.h3("Borrar la parcela", class_name="h2"),
            rx.cond(
                p["n_sensores"] == 0,
                rx.el.div(rx.el.p("Se borra con su diario y sus riegos. No se puede deshacer.", class_name="tenue"),
                          _confirmar("Borrar parcela", "¿Borrar " + p["nombre"] + "?", "No se puede deshacer.", Gestion.borrar_parcela(p["id"])),
                          class_name="g-tarjeta g-peligro"),
                rx.el.p("Para borrarla, quita antes sus sensores.", class_name="tenue"),
            ),
            class_name="seccion",
        ), rx.fragment()),
    )


def _panel_sistema(titulo: str, texto: str, src: str) -> rx.Component:
    return rx.el.section(
        rx.el.div(rx.el.h2(titulo, class_name="h2"), rx.el.p(texto, class_name="tenue"), class_name="admin-encabezado"),
        rx.el.iframe(src=ruta(src), title=titulo, class_name="admin-iframe",
                     custom_attrs={"data-panel-adaptable": ""}),
        class_name="admin-panel",
    )


def pagina() -> rx.Component:
    parcelas = rx.match(
        Gestion.vista, ("nueva", _asistente()), ("editar", _editar()),
        rx.el.section(_aviso(), _lista(), class_name="admin-panel"),
    )
    return ui.pagina(
        "gestion",
        rx.cond(
            Gestion.cuenta_personal,
            rx.el.div(
                ui.cabecera_pagina("Gestión"),
                rx.el.p("Configura tus parcelas y sensores. Si administras Tilth, aquí también están los usuarios y las herramientas del sistema.", class_name="admin-intro"),
                _pestanas(),
                rx.cond(Gestion.es_admin, rx.match(
                    Gestion.pestana,
                    ("usuarios", _panel_sistema("Usuarios", "Crea cuentas y actualiza sus datos de acceso.", "/usuarios.html")),
                    ("copias", _panel_sistema("Copias de seguridad", "Haz una copia de la base de datos o descarga una existente.", "/copias.html")),
                    ("prueba", _panel_sistema("Datos de prueba", "Carga o retira las parcelas de ejemplo de Tilth.", "/datos-reales.html")),
                    parcelas,
                ), parcelas),
                class_name="admin-pagina",
            ),
            rx.el.div(
                rx.el.p("Entra para gestionar tus parcelas.", class_name="h3"),
                enlace_entrar(rx.el.span(ui.icono("entrar"), "Entrar", class_name="btn btn-lleno"), siguiente="/gestion"),
                class_name="vacio",
            ),
        ),
    )
