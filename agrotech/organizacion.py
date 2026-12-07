"""Organización compartida y carpetas personales."""

from typing import TypedDict

import reflex as rx
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from sqlmodel import Session, select

from agrotech import ui
from agrotech.estado import Panel
from agrotech.gestion import _campo_g, _confirmar, _select_g
from agrotech.rutas import enlace_entrar, ir_a_entrar
from backend import db, notificar, organization as org
from backend.access import PERSONAL_ROLES, Role, Scope, token_user
from backend.api.organization import FolderIn, InviteIn, NameIn
from backend.models import ParcelGroup, PersonalFolder, User

_ROLES = {"lector": "Lector", "revisor": "Revisor", "editor": "Editor", "admin": "Admin"}
_ROLE = TypeAdapter(Role)
_SCOPE = TypeAdapter(Scope)


class Explotacion(TypedDict):
    id: int
    name: str
    role: str


class Grupo(TypedDict):
    id: int
    name: str
    holding_id: int
    role: str
    can_manage_members: bool


class Parcela(TypedDict):
    id: int
    name: str
    holding_id: int
    role: str
    folder_id: int


class Carpeta(TypedDict):
    id: int
    name: str
    parent_id: int
    path: str


class Acceso(TypedDict):
    id: int
    role: str
    username: str
    email: str


class Organizacion(Panel):
    pestana: str = "compartida"
    explotaciones: list[Explotacion] = []
    grupos: list[Grupo] = []
    parcelas_org: list[Parcela] = []
    carpetas: list[Carpeta] = []
    accesos: list[Acceso] = []
    explotacion_id: int = 0
    grupo_id: int = 0
    carpeta_id: int = 0
    ambito: str = ""
    ambito_id: int = 0
    mensaje: str = ""
    error: bool = False
    _miembros: list[int] = []

    @rx.var
    def explotacion(self) -> Explotacion:
        return next((h for h in self.explotaciones if h["id"] == self.explotacion_id),
                    {"id": 0, "name": "", "role": ""})

    @rx.var
    def grupos_explotacion(self) -> list[Grupo]:
        return [g for g in self.grupos if g["holding_id"] == self.explotacion_id]

    @rx.var
    def parcelas_explotacion(self) -> list[Parcela]:
        return [p for p in self.parcelas_org if p["holding_id"] == self.explotacion_id]

    @rx.var
    def grupo(self) -> Grupo:
        return next((g for g in self.grupos_explotacion if g["id"] == self.grupo_id),
                    {"id": 0, "name": "", "holding_id": 0, "role": "", "can_manage_members": False})

    @rx.var
    def parcelas_grupo(self) -> list[Parcela]:
        return [p for p in self.parcelas_explotacion if p["id"] in self._miembros]

    @rx.var
    def parcelas_para_grupo(self) -> list[Parcela]:
        return [p for p in self.parcelas_explotacion if p["id"] not in self._miembros]

    @rx.var
    def nombre_ambito(self) -> str:
        items = {"holding": self.explotaciones, "group": self.grupos, "parcel": self.parcelas_org}
        return next((x["name"] for x in items.get(self.ambito, []) if x["id"] == self.ambito_id), "")

    @rx.var
    def carpeta(self) -> Carpeta:
        return next((f for f in self.carpetas if f["id"] == self.carpeta_id),
                    {"id": 0, "name": "", "parent_id": 0, "path": "Mis carpetas"})

    @rx.var
    def subcarpetas(self) -> list[Carpeta]:
        return [f for f in self.carpetas if f["parent_id"] == self.carpeta_id]

    @rx.var
    def parcelas_carpeta(self) -> list[Parcela]:
        return [p for p in self.parcelas_org if p["folder_id"] == self.carpeta_id]

    @rx.var
    def otros_destinos(self) -> list[Carpeta]:
        return [f for f in self.carpetas if f["id"] != self.carpeta_id]

    def _recargar_org(self):
        self.explotaciones, self.grupos, self.parcelas_org, self.carpetas, self.accesos = [], [], [], [], []
        self._miembros = []
        with Session(db.engine) as session:
            user = token_user(session, self.token)
            if user is None or user.role not in PERSONAL_ROLES:
                return
            view = org.organization_view(session, user)
            self.explotaciones = [{**h, "role": h["role"] or ""} for h in view["holdings"]]
            self.grupos = view["groups"]
            if self.explotacion_id and not self.explotacion["id"]:
                self.explotacion_id = 0
            if self.grupo_id and not self.grupo["id"]:
                self.grupo_id = 0
            self._miembros = [p.parcel_id for p in view["group_parcels"] if p.group_id == self.grupo_id]
            placements = {p.parcel_id: p.folder_id for p in org.folder_placements(session, user)}
            self.parcelas_org = [{**p, "holding_id": p["holding_id"] or 0, "folder_id": placements.get(p["id"], 0)}
                                 for p in view["parcels"]]
            folders = session.exec(select(PersonalFolder).where(PersonalFolder.user_id == user.id)
                                   .order_by(PersonalFolder.name, PersonalFolder.id)).all()
            by_id = {f.id: f for f in folders}
            for folder in folders:
                names = [folder.name]
                parent = by_id.get(folder.parent_id)
                while parent is not None:
                    names.append(parent.name)
                    parent = by_id.get(parent.parent_id)
                self.carpetas.append({"id": folder.id, "name": folder.name, "parent_id": folder.parent_id or 0,
                                      "path": " / ".join(reversed(names))})
            if self.carpeta_id and not self.carpeta["id"]:
                self.carpeta_id = 0
            if self.ambito:
                try:
                    entries = org.access_entries(session, user, self.ambito, self.ambito_id)
                    self.accesos = [{"id": a["id"], "role": a["role"], "username": a["username"] or "",
                                     "email": a["email"] or ""} for a in entries]
                except HTTPException:
                    self.ambito, self.ambito_id = "", 0

    def _guardar(self, operacion, mensaje: str):
        try:
            with Session(db.engine) as session:
                user = token_user(session, self.token)
                if user is None:
                    return ir_a_entrar("/organizacion")
                org.lock_permissions(session, user)
                org.require_personal(user)
                resultado = operacion(session, user)
                session.commit()
        except (HTTPException, ValidationError, ValueError) as e:
            info = e.detail if isinstance(e, HTTPException) else (
                e.errors()[0]["msg"] if isinstance(e, ValidationError) else str(e)
            )
            self.mensaje, self.error = str(info), True
        else:
            self.mensaje, self.error = resultado or mensaje, False
        self._recargar_org()

    @rx.event
    def cargar_org(self):
        self.pestana, self.mensaje = "compartida", ""
        self.explotacion_id, self.grupo_id, self.carpeta_id = 0, 0, 0
        self.ambito, self.ambito_id = "", 0
        self._recargar_org()

    @rx.event
    def refrescar_org(self, _fecha: str):
        self._recargar_org()

    @rx.event
    def abrir_pestana(self, pestana: str):
        self.pestana, self.mensaje = pestana, ""
        self._recargar_org()

    @rx.event
    def abrir_explotacion(self, holding_id: int):
        self.explotacion_id, self.grupo_id = holding_id, 0
        self.ambito, self.ambito_id, self.mensaje = "", 0, ""
        self._recargar_org()

    @rx.event
    def abrir_grupo(self, group_id: int):
        self.grupo_id = group_id
        self.ambito, self.ambito_id, self.mensaje = "", 0, ""
        self._recargar_org()

    @rx.event
    def abrir_accesos(self, scope: str, scope_id: int):
        self.ambito, self.ambito_id, self.mensaje = _SCOPE.validate_python(scope), scope_id, ""
        self._recargar_org()

    @rx.event
    def cerrar_accesos(self):
        self.ambito, self.ambito_id, self.mensaje = "", 0, ""
        self._recargar_org()

    @rx.event
    def guardar_explotacion(self, editar: bool, form: dict):
        def guardar(session, user):
            name = NameIn(name=form.get("nombre", "")).name
            if editar:
                org.require_scope_admin(session, user, "holding", self.explotacion_id).name = name
            else:
                self.explotacion_id = org.new_holding(session, user, name).id
                self.grupo_id = 0

        return self._guardar(guardar, "Explotación guardada")

    @rx.event
    def guardar_grupo(self, editar: bool, form: dict):
        def guardar(session, user):
            name = NameIn(name=form.get("nombre", "")).name
            if editar:
                org.require_scope_admin(session, user, "group", self.grupo_id).name = name
            else:
                org.require_scope_admin(session, user, "holding", self.explotacion_id)
                group = ParcelGroup(name=name, holding_id=self.explotacion_id)
                session.add(group)
                session.flush()
                self.grupo_id = group.id

        return self._guardar(guardar, "Grupo guardado")

    @rx.event
    def borrar_grupo(self):
        return self._guardar(lambda s, u: org.delete_group(s, u, self.grupo_id), "Grupo borrado")

    @rx.event
    def anadir_al_grupo(self, form: dict):
        return self._guardar(
            lambda s, u: org.change_group_parcel(s, u, self.grupo_id, int(form.get("parcela") or 0), True),
            "Parcela añadida al grupo",
        )

    @rx.event
    def quitar_del_grupo(self, parcel_id: int):
        return self._guardar(
            lambda s, u: org.change_group_parcel(s, u, self.grupo_id, parcel_id, False), "Parcela retirada del grupo",
        )

    @rx.event
    def invitar(self, form: dict):
        def guardar(session, user):
            body = InviteIn(email=form.get("email", ""), role=form.get("rol"))
            grant = org.invite(session, user, self.ambito, self.ambito_id, body.email, body.role)
            mensaje = "Acceso concedido" if grant.user_id else "Invitación pendiente de registro"
            session.commit()
            notificar.enviar_invitacion(body.email.strip().lower(), user.id)
            return mensaje

        return self._guardar(guardar, "Invitación guardada")

    @rx.event
    def conceder_por_usuario(self, form: dict):
        def guardar(session, user):
            org.require_scope_admin(session, user, self.ambito, self.ambito_id)
            username = str(form.get("usuario", "")).strip().lower()
            cuenta = session.exec(select(User).where(User.username == username)).first()
            if cuenta is None:
                raise HTTPException(404, "Cuenta no encontrada")
            role = _ROLE.validate_python(form.get("rol"))
            org.save_grant(session, user, self.ambito, self.ambito_id, role, user_id=cuenta.id)

        return self._guardar(guardar, "Acceso concedido")

    @rx.event
    def cambiar_rol(self, form: dict):
        def guardar(session, user):
            org.require_scope_admin(session, user, self.ambito, self.ambito_id)
            grant_id = int(form.get("id") or 0)
            item = org.scoped_entry(session, self.ambito, self.ambito_id, grant_id)
            role = _ROLE.validate_python(form.get("rol"))
            org.save_grant(session, user, self.ambito, self.ambito_id, role, user_id=item.user_id, email=item.email)

        return self._guardar(guardar, "Rol actualizado")

    @rx.event
    def retirar_acceso(self, grant_id: int):
        def guardar(session, user):
            org.require_scope_admin(session, user, self.ambito, self.ambito_id)
            org.remove_grant(session, org.scoped_entry(session, self.ambito, self.ambito_id, grant_id))

        return self._guardar(guardar, "Acceso retirado")

    @rx.event
    def abrir_carpeta(self, folder_id: int):
        self.carpeta_id, self.mensaje = folder_id, ""
        self._recargar_org()

    @rx.event
    def guardar_carpeta(self, editar: bool, form: dict):
        def guardar(session, user):
            parent = int(form.get("destino") or 0) if editar else self.carpeta_id
            body = FolderIn(name=form.get("nombre", ""), parent_id=parent or None)
            folder = org.personal_folder(session, user, self.carpeta_id) if editar else None
            org.save_folder(session, user, body.name, body.parent_id, folder)

        return self._guardar(guardar, "Carpeta guardada")

    @rx.event
    def borrar_carpeta(self):
        def guardar(session, user):
            folder = org.personal_folder(session, user, self.carpeta_id)
            self.carpeta_id = folder.parent_id or 0
            org.delete_folder(session, user, folder)

        return self._guardar(guardar, "Carpeta borrada")

    @rx.event
    def mover_parcela(self, form: dict):
        return self._guardar(
            lambda s, u: org.file_parcel(s, u, int(form.get("id") or 0), int(form.get("destino") or 0) or None),
            "Ubicación personal guardada",
        )


def _boton(texto, accion=None, *, submit=False):
    return rx.el.button(texto, on_click=accion, type="submit" if submit else "button", class_name="btn btn-borde btn-peq")


def _nombre_form(rotulo, boton, accion, valor="", clave=""):
    return rx.form(_campo_g("nombre", rotulo, valor, requerido=True), _boton(boton, submit=True),
                   on_submit=accion, reset_on_submit=False,
                   key=clave, class_name="g-tarjeta")


def _fila_explotacion(h: Explotacion):
    return rx.el.li(rx.el.button(rx.el.span(h["name"], class_name="g-nombre"),
                                 rx.el.span(h["role"], class_name="g-chip"),
                                 on_click=Organizacion.abrir_explotacion(h["id"]), type="button", class_name="g-fila"))


def _fila_grupo(g: Grupo):
    return rx.el.li(rx.el.button(rx.el.span(g["name"], class_name="g-nombre"),
                                 rx.el.span(g["role"], class_name="g-chip"),
                                 on_click=Organizacion.abrir_grupo(g["id"]), type="button", class_name="g-fila"))


def _enlace_parcela(p: Parcela):
    return rx.link(p["name"], href="/parcela/" + p["id"].to_string(), class_name="enlace")


def _fila_parcela(p: Parcela):
    return rx.el.li(_enlace_parcela(p), rx.el.span(p["role"], class_name="g-chip"),
                    rx.cond(p["role"] == "admin", _boton("Accesos", Organizacion.abrir_accesos("parcel", p["id"])),
                            rx.fragment()),
                    class_name="g-rango")


def _seleccion_parcela():
    return rx.el.label(
        rx.el.span("Parcela", class_name="g-rotulo"),
        rx.el.select(
            rx.foreach(Organizacion.parcelas_para_grupo, lambda p: rx.el.option(p["name"], value=p["id"].to_string())),
            name="parcela", class_name="g-input", required=True,
        ), class_name="g-campo",
    )


def _grupo():
    g = Organizacion.grupo
    return rx.el.section(
        _boton("Volver a la explotación", Organizacion.abrir_grupo(0)),
        rx.el.h3(g["name"], class_name="h2"),
        rx.cond(g["role"] == "admin", rx.fragment(
            _nombre_form("Nombre del grupo", "Guardar", Organizacion.guardar_grupo(True),
                         g["name"], g["id"].to_string() + g["name"]),
            _boton("Accesos del grupo", Organizacion.abrir_accesos("group", g["id"])),
        ), rx.fragment()),
        rx.el.ul(rx.foreach(Organizacion.parcelas_grupo, lambda p: rx.el.li(
            _enlace_parcela(p),
            rx.cond(g["can_manage_members"], _boton("Sacar del grupo", Organizacion.quitar_del_grupo(p["id"])),
                    rx.fragment()),
            class_name="g-rango",
        )), class_name="g-lista"),
        rx.cond(g["can_manage_members"], rx.fragment(
            rx.cond(Organizacion.parcelas_para_grupo.length() > 0,
                    rx.form(_seleccion_parcela(), _boton("Añadir al grupo", submit=True),
                            on_submit=Organizacion.anadir_al_grupo, class_name="g-tarjeta"), rx.fragment()),
            _confirmar("Borrar grupo", "¿Borrar este grupo?", "Sus accesos se retirarán.",
                       Organizacion.borrar_grupo),
        ), rx.fragment()),
        class_name="seccion",
    )


def _explotacion():
    h = Organizacion.explotacion
    return rx.fragment(
        _boton("Todas las explotaciones", Organizacion.abrir_explotacion(0)),
        rx.el.h2(h["name"], class_name="h2"),
        rx.cond(Organizacion.grupo_id > 0, _grupo(), rx.fragment(
            rx.cond(h["role"] == "admin", rx.fragment(
                _nombre_form("Nombre de la explotación", "Guardar", Organizacion.guardar_explotacion(True),
                             h["name"], h["id"].to_string() + h["name"]),
                _boton("Accesos de la explotación", Organizacion.abrir_accesos("holding", h["id"])),
            ), rx.fragment()),
            rx.el.section(rx.el.h3("Grupos", class_name="h2"),
                          rx.el.ul(rx.foreach(Organizacion.grupos_explotacion, _fila_grupo), class_name="g-lista"),
                          rx.cond(h["role"] == "admin",
                                  _nombre_form("Nombre del grupo", "Crear grupo", Organizacion.guardar_grupo(False)),
                                  rx.fragment()), class_name="seccion"),
            rx.el.section(rx.el.h3("Parcelas", class_name="h2"),
                          rx.el.ul(rx.foreach(Organizacion.parcelas_explotacion, _fila_parcela), class_name="g-lista"),
                          rx.cond(h["role"] == "admin",
                                  rx.link("Gestionar parcelas y sensores", href="/gestion", class_name="enlace"),
                                  rx.fragment()), class_name="seccion"),
        )),
    )


def _fila_acceso(a: Acceso):
    return rx.el.li(
        rx.form(
            rx.el.input(name="id", type="hidden", value=a["id"].to_string()),
            rx.el.p(rx.cond(a["email"] != "", a["email"] + " · Pendiente", a["username"]), class_name="g-nombre"),
            _select_g("rol", "Rol", _ROLES, a["role"]),
            rx.el.div(_boton("Guardar rol", submit=True), _boton("Retirar acceso", Organizacion.retirar_acceso(a["id"])),
                      class_name="g-rango"),
            on_submit=Organizacion.cambiar_rol, reset_on_submit=False,
            key=a["id"].to_string() + a["role"], class_name="g-tarjeta",
        ),
    )


def _accesos():
    return rx.fragment(
        _boton("Volver", Organizacion.cerrar_accesos),
        rx.el.h2("Accesos de ", Organizacion.nombre_ambito, class_name="h2"),
        rx.el.p("Los roles de distintos ámbitos se acumulan.", class_name="tenue"),
        rx.el.ul(rx.foreach(Organizacion.accesos, _fila_acceso), class_name="g-lista"),
        rx.el.div(
            rx.form(
                _campo_g("email", "Correo de Google", requerido=True, tipo="email"),
                _select_g("rol", "Rol", _ROLES, "lector"),
                _boton("Invitar por correo", submit=True),
                on_submit=Organizacion.invitar, reset_on_submit=False, class_name="g-tarjeta",
            ),
            rx.form(
                _campo_g("usuario", "Nombre de usuario", requerido=True),
                _select_g("rol", "Rol", _ROLES, "lector"),
                _boton("Conceder acceso", submit=True),
                on_submit=Organizacion.conceder_por_usuario, reset_on_submit=False, class_name="g-tarjeta",
            ),
            class_name="g-columnas",
        ),
    )


def _destinos(rotulo: str, valor="0"):
    return rx.el.label(
        rx.el.span(rotulo, class_name="g-rotulo"),
        rx.el.select(
            rx.el.option("Raíz", value="0"),
            rx.foreach(Organizacion.otros_destinos, lambda f: rx.el.option(f["path"], value=f["id"].to_string())),
            name="destino", default_value=valor, class_name="g-input",
        ), class_name="g-campo",
    )


def _carpetas():
    f = Organizacion.carpeta
    return rx.fragment(
        rx.cond(f["id"] > 0, _boton("Subir un nivel", Organizacion.abrir_carpeta(f["parent_id"])), rx.fragment()),
        rx.el.h2(f["path"], class_name="h2"),
        rx.el.ul(rx.foreach(Organizacion.subcarpetas, lambda item: rx.el.li(
            rx.el.button(item["name"], on_click=Organizacion.abrir_carpeta(item["id"]), type="button", class_name="g-fila"),
        )), class_name="g-lista"),
        _nombre_form("Nombre de la carpeta", "Crear carpeta", Organizacion.guardar_carpeta(False)),
        rx.cond(f["id"] > 0, rx.el.details(
            rx.el.summary("Editar carpeta", class_name="g-avanzado"),
            rx.form(
                _campo_g("nombre", "Nombre", f["name"], requerido=True),
                _destinos("Carpeta superior", f["parent_id"].to_string()),
                _boton("Guardar carpeta", submit=True),
                on_submit=Organizacion.guardar_carpeta(True), reset_on_submit=False,
                key=f["path"], class_name="g-tarjeta",
            ),
            _confirmar("Borrar carpeta", "¿Borrar esta carpeta?",
                       "Las subcarpetas subirán un nivel y sus parcelas directas volverán a la raíz.",
                       Organizacion.borrar_carpeta),
        ), rx.fragment()),
        rx.el.section(
            rx.el.h3(rx.cond(f["id"] > 0, "Parcelas en la carpeta", "Parcelas sin carpeta"), class_name="h2"),
            rx.el.ul(rx.foreach(Organizacion.parcelas_carpeta, lambda p: rx.el.li(
                rx.form(
                    rx.el.input(name="id", type="hidden", value=p["id"].to_string()),
                    _enlace_parcela(p), _destinos("Mover a"),
                    _boton("Mover parcela", submit=True),
                    on_submit=Organizacion.mover_parcela,
                    class_name="g-tarjeta",
                ),
            )), class_name="g-lista"),
            class_name="seccion",
        ),
    )


def pagina():
    return ui.pagina("organizacion", rx.cond(Organizacion.cuenta_personal, rx.fragment(
        rx.moment(interval=30000, on_change=Organizacion.refrescar_org, display="none"),
        ui.cabecera_pagina("Organización", "Explotaciones, grupos y carpetas",
                           rx.el.nav(
                               rx.el.button("Explotaciones", type="button", class_name="segmento",
                                            on_click=Organizacion.abrir_pestana("compartida"),
                                            aria_current=rx.cond(Organizacion.pestana == "compartida", "page", None)),
                               rx.el.button("Mis carpetas", type="button", class_name="segmento",
                                            on_click=Organizacion.abrir_pestana("personal"),
                                            aria_current=rx.cond(Organizacion.pestana == "personal", "page", None)),
                               class_name="segmentos", aria_label="Organización",
                           )),
        rx.cond(Organizacion.mensaje != "",
                rx.el.p(Organizacion.mensaje, role="status",
                        class_name=rx.cond(Organizacion.error, "aviso-gestion e-alerta", "aviso-gestion e-ok")),
                rx.fragment()),
        rx.cond(Organizacion.pestana == "personal", _carpetas(), rx.cond(
            Organizacion.ambito != "", _accesos(), rx.cond(
                Organizacion.explotacion_id > 0, _explotacion(), rx.fragment(
                    rx.el.ul(rx.foreach(Organizacion.explotaciones, _fila_explotacion), class_name="g-lista"),
                    _nombre_form("Nombre de la explotación", "Crear explotación",
                                 Organizacion.guardar_explotacion(False)),
                ),
            ),
        )),
    ), enlace_entrar(rx.el.span("Entrar", class_name="btn btn-lleno"), siguiente="/organizacion")))
