# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Estado de la app Reflex: lo que ve cada navegador y lo que puede hacer."""

from datetime import datetime

import reflex as rx
from sqlmodel import Session, select

from agrotech import datos
from agrotech.rutas import ir_a_entrar
from backend import config, db, limite, services
from backend.access import PERSONAL_ROLES, permissions, token_user, visible_parcels
from backend.organization import lock_permissions
from backend.ml_predictions import predictions_for_parcels
from backend.models import Alert, Sensor, User
from backend.security import create_token, decode_token, verify_password

MAX_AVISOS = 6


class Panel(rx.State):
    # Datos del tablero (se rellenan en cargar)
    parcelas: list[datos.TarjetaParcela] = []
    avisos: list[datos.Aviso] = []
    n_ok: int = 0
    n_vigilar: int = 0
    n_alerta: int = 0
    predicciones_ml: list[datos.TarjetaPrediccionML] = []
    ml_warning: str = (
        "Demo técnica: las etiquetas de entrenamiento y la humedad inicial son sintéticas. "
        "La predicción no es una medición ni una recomendación agronómica."
    )
    ml_error: str = ""
    actualizado: str = ""
    # Hasta que llegan los primeros datos se enseña un esqueleto, no una pantalla vacía
    cargando: bool = True
    # "todas" o el id de una parcela
    seleccion: str = "todas"
    # Buscador y filtro por zona ("todas" = sin filtrar)
    busqueda: str = ""
    zona: str = "todas"
    # Sesión: el token se guarda en el navegador
    token: str = rx.LocalStorage("", name="tilth_token")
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
            and all(w in p["busqueda"] for w in palabras)
        ]

    @rx.var
    def predicciones_ml_visibles(self) -> list[datos.TarjetaPrediccionML]:
        ids = {parcel["id"] for parcel in self.visibles}
        return [prediction for prediction in self.predicciones_ml if prediction["parcel_id"] in ids]

    @rx.var
    def zonas(self) -> list[str]:
        """Zonas distintas que hay, por orden alfabético (sin contar las parcelas sin zona)."""
        return sorted({p["zona"] for p in self.parcelas if p["zona"]})

    @rx.var
    def hay_zonas(self) -> bool:
        return len(self.zonas) > 0

    @rx.var
    def filtrando(self) -> bool:
        return self.busqueda.strip() != "" or self.zona != "todas" or self.seleccion != "todas"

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
            visible = visible_parcels(session, user, demo=config.PUBLIC_READ and not self.token)
            t = datos.tablero(session, visible=visible, user=user, con_riego=True)
            try:
                ml_result = predictions_for_parcels(session, visible)
                ml_cards = datos.tarjetas_prediccion_ml(ml_result)
                ml_warning = ml_result["warning"]
                ml_error = ""
            except FileNotFoundError:
                ml_cards = []
                ml_warning = self.ml_warning
                ml_error = "El modelo de demostración no está disponible en este servidor."
        self.parcelas = t["parcelas"]
        self.avisos = t["avisos"]
        self.n_ok = t["n_ok"]
        self.n_vigilar = t["n_vigilar"]
        self.n_alerta = t["n_alerta"]
        self.predicciones_ml = ml_cards
        self.ml_warning = ml_warning
        self.ml_error = ml_error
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
    def limpiar_filtros(self):
        self.busqueda = ""
        self.zona = "todas"
        self.seleccion = "todas"

    # --- Sesión y avisos ----------------------------------------------------

    @rx.event
    def entrar(self, formulario: dict):
        nombre = str(formulario.get("usuario", "")).strip()
        clave = str(formulario.get("clave", ""))
        # Mismo límite de intentos que /api/auth/login (comparten contador por IP)
        cabeceras = self.router.headers.raw_headers
        ip = limite.ip_real(cabeceras.get("asgi-scope-client", ""), cabeceras)
        if segundos := limite.espera(ip):
            self.error_entrada = limite.mensaje_espera(segundos)
            return
        with Session(db.engine) as session:
            user = session.exec(select(User).where(User.username == nombre)).first()
            ok = user is not None and verify_password(clave, user.password_hash)
            token = create_token(user.username, user.role) if ok else ""
        if not ok:
            limite.anotar_fallo(ip)
            self.error_entrada = "Usuario o contraseña incorrectos"
            return
        limite.anotar_acierto(ip)
        self.error_entrada = ""
        self.token = token
        return rx.redirect("/")

    @rx.event
    def salir(self):
        self.token = ""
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
