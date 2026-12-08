# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Estado de la app Reflex: lo que ve cada navegador y lo que puede hacer."""

from datetime import datetime

import reflex as rx
from sqlmodel import Session

from agrotech import datos
from agrotech.rutas import ir_a_entrar
from backend import config, db, limite, services
from backend.access import PERSONAL_ROLES, permissions, revoke_session, token_user, visible_parcels
from backend.authentication import authenticate
from backend.models import Alert, Sensor
from backend.organization import lock_permissions
from backend.security import create_token, decode_token

MAX_AVISOS = 6


class Panel(rx.State):
    # Datos del tablero (se rellenan en cargar)
    parcelas: list[datos.TarjetaParcela] = []
    avisos: list[datos.Aviso] = []
    n_ok: int = 0
    n_vigilar: int = 0
    n_alerta: int = 0
    n_sin_datos: int = 0
    actualizado: str = ""
    # Hasta que llegan los primeros datos se enseña un esqueleto, no una pantalla vacía
    cargando: bool = True
    # "todas" o el id de una parcela
    seleccion: str = "todas"
    # Buscador y filtro por zona ("todas" = sin filtrar)
    busqueda: str = ""
    zona: str = "todas"
    # Carpetas personales y grupos: por dónde se puede filtrar y cuál está elegido ("" = ninguno)
    agrupaciones: list[datos.Nodo] = []
    carpeta: str = ""
    # Sesión: el token se guarda en el navegador
    token: str = rx.LocalStorage("", name="tilth_token")
    nombre_cuenta: str = ""
    sesion_caducada: bool = False
    error_entrada: str = ""

    # --- Variables calculadas ---------------------------------------------

    @rx.var
    def visibles(self) -> list[datos.TarjetaParcela]:
        palabras = datos.normalizar(self.busqueda).split()
        return [
            p
            for p in self.parcelas
            if (self.seleccion == "todas" or p["id"] == self.seleccion)
            and (self.zona == "todas" or p["zona"] == self.zona)
            and (self.carpeta == "" or self.carpeta in p["en"])
            and all(w in p["busqueda"] for w in palabras)
        ]

    @rx.var
    def chips_carpetas(self) -> list[datos.Nodo]:
        """Lo que se puede abrir desde donde estás: en la raíz, tus carpetas y los grupos; dentro de una
        carpeta, sus subcarpetas. Solo las que tienen alguna finca."""
        return [n for n in self.agrupaciones if n["padre"] == self.carpeta and n["n"] > 0]

    @rx.var
    def ruta_carpeta(self) -> list[datos.Nodo]:
        """De la raíz a la carpeta elegida, para la miga de pan ("Mis carpetas › Clientes › Juan")."""
        por_clave = {n["clave"]: n for n in self.agrupaciones}
        out, clave = [], self.carpeta
        while clave and clave in por_clave and len(out) < 20:
            out.append(por_clave[clave]); clave = por_clave[clave]["padre"]
        return out[::-1]

    @rx.var
    def en_carpeta(self) -> bool:
        return self.carpeta != ""

    @rx.var
    def hay_carpetas(self) -> bool:
        return any(n["n"] > 0 for n in self.agrupaciones)

    @rx.var
    def sugerencias_carpetas(self) -> list[datos.Nodo]:
        """Carpetas y grupos cuyo nombre encaja con lo que se escribe en el buscador."""
        palabras = datos.normalizar(self.busqueda).split()
        if not palabras:
            return []
        return [n for n in self.agrupaciones
                if n["n"] > 0 and n["clave"] != self.carpeta and all(w in datos.normalizar(n["ruta"]) for w in palabras)][:4]

    @rx.var
    def zonas(self) -> list[str]:
        """Zonas distintas que hay, por orden alfabético (sin contar las parcelas sin zona)."""
        return sorted({p["zona"] for p in self.parcelas if p["zona"]})

    @rx.var
    def hay_zonas(self) -> bool:
        return len(self.zonas) > 0

    @rx.var
    def filtrando(self) -> bool:
        return (self.busqueda.strip() != "" or self.zona != "todas" or self.seleccion != "todas"
                or self.carpeta != "")

    @rx.var
    def sin_resultados(self) -> bool:
        return len(self.parcelas) > 0 and len(self.visibles) == 0

    @rx.var
    def resumen_busqueda(self) -> str:
        n, total = len(self.visibles), len(self.parcelas)
        return f"{n} de {total} fincas" if self.filtrando else f"{total} fincas"

    @rx.var
    def hay_parcelas(self) -> bool:
        return len(self.parcelas) > 0

    # --- Estado de los sensores (el resumen del tablero) ------------------
    # Una frase con lo más importante, una barra con el reparto y, debajo, solo las cifras que no son cero.

    @rx.var
    def n_sensores(self) -> int:
        return self.n_ok + self.n_vigilar + self.n_alerta + self.n_sin_datos

    @rx.var
    def salud_tono(self) -> str:
        if self.n_alerta:
            return "alerta"
        if self.n_vigilar:
            return "vigilar"
        return "ok" if self.n_ok else "sin_datos"

    @rx.var
    def salud_titulo(self) -> str:
        def sensores(n: int) -> str:
            return f"{n} sensor" if n == 1 else f"{n} sensores"
        if not self.n_sensores:
            return "Todavía no hay sensores"
        if self.n_alerta:
            return f"{sensores(self.n_alerta)} en alerta"
        if self.n_vigilar:
            return f"{sensores(self.n_vigilar)} para vigilar"
        if not self.n_ok:
            return "Ningún sensor manda datos"
        return "Todo en su punto"

    @rx.var
    def salud_sub(self) -> str:
        n, f = self.n_sensores, len(self.parcelas)
        txt = f"{n} {'sensor' if n == 1 else 'sensores'} en {f} {'finca' if f == 1 else 'fincas'}"
        return txt + (" · Ningún aviso sin ver" if not self.avisos else "")

    @rx.var
    def salud_partes(self) -> list[dict[str, str]]:
        total = self.n_sensores or 1
        partes = [("alerta", self.n_alerta, "en alerta"), ("vigilar", self.n_vigilar, "para vigilar"),
                  ("ok", self.n_ok, "en su punto"), ("sin_datos", self.n_sin_datos, "sin datos")]
        return [{"estado": e, "n": str(n), "texto": t, "ancho": f"{n / total * 100:.2f}%"} for e, n, t in partes if n]

    @rx.var
    def destacada(self) -> datos.TarjetaParcela:
        """La parcela que más atención necesita: la tarjeta grande de la portada."""
        if not self.parcelas:
            return datos.PARCELA_VACIA
        return max(self.parcelas, key=lambda p: datos.GRAVEDAD.get(p["estado"], 0))

    @rx.var
    def hoy(self) -> str:
        """'martes, 1 de diciembre' (hora de la península)."""
        return datos.fecha_larga()

    @rx.var
    def usuario(self) -> str:
        payload = decode_token(self.token) if self.token else None
        return payload["sub"] if payload else ""

    @rx.var
    def con_sesion(self) -> bool:
        return self.usuario != ""

    @rx.var
    def es_admin(self) -> bool:
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            return bool(user and user.role == "admin")

    @rx.var
    def cuenta_personal(self) -> bool:
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            return bool(user and user.role in PERSONAL_ROLES)

    @rx.var
    def hay_avisos(self) -> bool:
        return len(self.avisos) > 0

    @rx.var
    def avisos_visibles(self) -> list[datos.Aviso]:
        """Los 6 más recientes; el resto se cuenta aparte para no alargar la página."""
        return self.avisos[:MAX_AVISOS]

    @rx.var
    def avisos_ocultos(self) -> int:
        return max(0, len(self.avisos) - MAX_AVISOS)

    # --- Datos --------------------------------------------------------------

    def _recargar(self):
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            if self.token and user is None:
                self.token = ""
                self.sesion_caducada = True
            elif user is not None:
                self.sesion_caducada = False
            self.nombre_cuenta = user.display_name if user is not None else ""
            visible = visible_parcels(session, user, demo=config.PUBLIC_READ and not self.token)
            t = datos.tablero(session, visible=visible, user=user, con_riego=True)
        self.parcelas = t["parcelas"]
        self.avisos = t["avisos"]
        self.n_ok = t["n_ok"]
        self.n_vigilar = t["n_vigilar"]
        self.n_alerta = t["n_alerta"]
        self.n_sin_datos = t["n_sin_datos"]
        self.agrupaciones = t["agrupaciones"]
        if self.carpeta and self.carpeta not in {n["clave"] for n in self.agrupaciones}:
            self.carpeta = ""
        self.actualizado = datetime.now().strftime("%H:%M:%S")
        self.cargando = False

    @rx.event
    def cargar(self):
        # Sin sesión y sin lectura pública no hay nada que enseñar: directo a la pantalla de entrar
        if not self.con_sesion and not config.PUBLIC_READ:
            return ir_a_entrar(self.router.page.path)
        self._recargar()

    @rx.event
    def refrescar(self, _fecha: str):
        """Lo llama el reloj de la página cada pocos segundos."""
        self._recargar()

    @rx.event
    def elegir_parcela(self, valor: str):
        self.seleccion = valor

    @rx.event
    def buscar(self, valor: str):
        self.busqueda = valor

    @rx.event
    def elegir_zona(self, valor: str):
        self.zona = valor

    @rx.event
    def elegir_carpeta(self, clave: str):
        self.carpeta = clave

    @rx.event
    def abrir_sugerencia(self, clave: str):
        """Desde el buscador: entra en la carpeta o grupo y deja el buscador limpio."""
        self.carpeta = clave
        self.busqueda = ""

    @rx.event
    def limpiar_filtros(self):
        self.busqueda = ""
        self.zona = "todas"
        self.seleccion = "todas"
        self.carpeta = ""

    # --- Sesión y avisos ----------------------------------------------------

    @rx.event
    def entrar(self, formulario: dict):
        nombre = str(formulario.get("usuario", "")).strip()
        clave = str(formulario.get("clave", ""))
        # Mismo límite de intentos que /api/auth/login (comparten contador por IP)
        cabeceras = self.router.headers.raw_headers
        ip = limite.ip_real(cabeceras.get("asgi-scope-client", ""), cabeceras)
        with Session(db.engine) as session:
            user, segundos = authenticate(session, nombre, clave, ip)
            token = create_token(user) if user is not None else ""
        if segundos:
            self.error_entrada = limite.mensaje_espera(segundos)
            return
        if not token:
            self.error_entrada = "Usuario o contraseña incorrectos"
            return
        self.error_entrada = ""
        self.token = token
        self.sesion_caducada = False
        return rx.redirect("/")

    @rx.event
    def salir(self):
        if self.token:
            with Session(db.engine) as session:
                revoke_session(session, self.token)
        self.token = ""
        self.sesion_caducada = False
        self.seleccion = "todas"
        self._recargar()
        return ir_a_entrar()  # al cerrar sesión se vuelve a la pantalla de entrar

    @rx.event
    def reconocer(self, aviso_id: int):
        if not self.con_sesion:
            return ir_a_entrar()
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            if user is None:
                return ir_a_entrar()
            lock_permissions(session, user)
            alerta = session.get(Alert, aviso_id)
            sensor = session.get(Sensor, alerta.sensor_id) if alerta else None
            if sensor and permissions(session, user, sensor.parcel_id).get("review"):
                services.mark_seen(session, user, alerta)
        self._recargar()
