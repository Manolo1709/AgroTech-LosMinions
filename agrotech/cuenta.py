"""Perfil y contraseña de la cuenta activa."""

import reflex as rx
from fastapi import HTTPException
from pydantic import ValidationError
from sqlmodel import Session

from agrotech import ui
from agrotech.estado import Panel
from agrotech.rutas import ir_a_entrar
from backend import account, db, limite


class Cuenta(Panel):
    preparada: bool = False
    mensaje_nombre: str = ""
    mensaje_clave: str = ""
    error_nombre: bool = False

    @rx.event
    def cargar_cuenta(self):
        self.preparada = False
        self.mensaje_nombre = self.mensaje_clave = ""
        self.error_nombre = False
        with Session(db.engine) as session:
            try:
                user = account.personal(session, self.token)
            except HTTPException as error:
                if error.status_code == 401:
                    self.token = ""
                    return ir_a_entrar("/cuenta")
                self.mensaje_nombre = str(error.detail)
                self.error_nombre = True
                return
            self.nombre_cuenta = user.display_name
            self.preparada = True

    @rx.event
    def guardar_nombre(self, formulario: dict):
        self.error_nombre = True
        try:
            perfil = account.ProfileIn(display_name=formulario.get("nombre", ""))
            with Session(db.engine) as session:
                self.nombre_cuenta = account.save_profile(session, self.token, perfil).display_name
        except ValidationError:
            self.mensaje_nombre = "Escribe un nombre de hasta 80 caracteres."
            return
        except HTTPException as error:
            self.mensaje_nombre = str(error.detail)
            return
        self.error_nombre = False
        self.mensaje_nombre = "Nombre guardado."

    @rx.event
    def guardar_clave(self, formulario: dict):
        nueva = formulario.get("nueva", "")
        if nueva != formulario.get("confirmar", ""):
            self.mensaje_clave = "Las dos contraseñas nuevas deben coincidir."
            return
        try:
            datos = account.PasswordIn(current_password=formulario.get("actual", ""), new_password=nueva)
            cabeceras = self.router.headers.raw_headers
            ip = limite.ip_real(cabeceras.get("asgi-scope-client", ""), cabeceras)
            with Session(db.engine) as session:
                account.change_password(session, self.token, datos, ip)
        except ValidationError:
            self.mensaje_clave = "Introduce tu contraseña actual y una nueva de al menos 10 caracteres."
            return
        except HTTPException as error:
            self.mensaje_clave = str(error.detail)
            return
        self.token = ""
        self.nombre_cuenta = ""
        self.preparada = False
        return ir_a_entrar("/cuenta")


def campo(nombre: str, etiqueta: str, tipo: str, autocompletar: str, longitud: int, valor="") -> rx.Component:
    return rx.el.label(
        rx.el.span(etiqueta, class_name="g-rotulo"),
        rx.el.input(name=nombre, type=tipo, auto_complete=autocompletar, max_length=longitud,
                    required=True, default_value=valor, class_name="g-input"),
        class_name="g-campo",
    )


def pagina() -> rx.Component:
    return ui.pagina(
        "cuenta",
        ui.cabecera_pagina("Mi cuenta"),
        rx.cond(
            Cuenta.preparada,
            rx.el.div(
                rx.el.section(
                    rx.el.h2("Perfil", class_name="h2"),
                    rx.el.p("Usuario: ", Panel.usuario, class_name="tenue"),
                    rx.form(
                        campo("nombre", "Nombre visible", "text", "name", 80, Cuenta.nombre_cuenta),
                        rx.el.button("Guardar nombre", type="submit", class_name="btn btn-lleno"),
                        on_submit=Cuenta.guardar_nombre, reset_on_submit=False, class_name="g-tarjeta",
                    ),
                    rx.el.p(Cuenta.mensaje_nombre, role="status"),
                    class_name="seccion",
                ),
                rx.el.section(
                    rx.el.h2("Cambiar contraseña", class_name="h2"),
                    rx.el.p("Al cambiarla tendrás que volver a iniciar sesión en tus dispositivos.", class_name="tenue"),
                    rx.form(
                        campo("actual", "Contraseña actual", "password", "current-password", 72),
                        campo("nueva", "Nueva contraseña", "password", "new-password", 72),
                        campo("confirmar", "Repite la nueva contraseña", "password", "new-password", 72),
                        rx.el.button("Cambiar contraseña", type="submit", class_name="btn btn-lleno"),
                        on_submit=Cuenta.guardar_clave, reset_on_submit=True, class_name="g-tarjeta",
                    ),
                    rx.el.p(Cuenta.mensaje_clave, role="alert"),
                    class_name="seccion",
                ),
                style={"max_width": "44rem"},
            ),
            rx.cond(Cuenta.error_nombre, rx.el.p(Cuenta.mensaje_nombre, role="alert"), ui.esq("8rem", radio="14px")),
        ),
        refresco=False,
    )
