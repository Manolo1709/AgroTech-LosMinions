# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Carpetas personales y grupos de la explotación como formas de llegar a las fincas.

Devuelve, para las parcelas que ve un usuario, los "nodos" por los que se pueden filtrar
(sus carpetas, con subcarpetas, y los grupos compartidos que contienen alguna de esas parcelas)
y, para cada parcela, en qué nodos está. Una parcela dentro de una subcarpeta también cuenta
como dentro de todas las carpetas que la contienen, así filtrar por "Clientes" incluye "Clientes › Juan".

Claves: "c<id>" para carpetas y "g<id>" para grupos.
"""

from typing import TypedDict

from sqlmodel import Session, col, select

from backend.access import PERSONAL_ROLES
from backend.models import FolderParcel, GroupParcel, ParcelGroup, PersonalFolder, User


class Nodo(TypedDict):
    clave: str
    nombre: str
    padre: str  # clave de la carpeta madre, "" si está en la raíz (los grupos siempre van en la raíz)
    tipo: str  # "carpeta" o "grupo"
    ruta: str  # "Clientes › Juan"
    n: int  # fincas que contiene, contando las de sus subcarpetas


class Agrupaciones(TypedDict):
    nodos: list[Nodo]
    en: dict[int, list[str]]  # parcela -> claves de los nodos en los que está
    etiqueta: dict[int, str]  # parcela -> texto corto para la tarjeta ("Clientes › Juan" o el grupo)


def agrupaciones(session: Session, user: User | None, visible: set[int]) -> Agrupaciones:
    en: dict[int, list[str]] = {pid: [] for pid in visible}
    etiqueta: dict[int, str] = {}
    nodos: list[Nodo] = []
    if not visible:
        return {"nodos": [], "en": en, "etiqueta": etiqueta}

    # Carpetas personales (solo las cuentas personales las tienen)
    if user is not None and user.role in PERSONAL_ROLES:
        carpetas = {f.id: f for f in session.exec(select(PersonalFolder).where(PersonalFolder.user_id == user.id))}

        def cadena(fid: int | None) -> list[int]:
            vistas, out = set(), []
            while fid is not None and fid in carpetas and fid not in vistas:
                vistas.add(fid); out.append(fid); fid = carpetas[fid].parent_id
            return out[::-1]  # de la raíz hacia dentro

        colocadas = session.exec(select(FolderParcel).where(
            FolderParcel.user_id == user.id, col(FolderParcel.parcel_id).in_(visible)))
        cuenta: dict[int, int] = {}
        for fp in colocadas:
            ids = cadena(fp.folder_id)
            if not ids:
                continue
            en[fp.parcel_id].extend(f"c{i}" for i in ids)
            etiqueta[fp.parcel_id] = " › ".join(carpetas[i].name for i in ids)
            for i in ids:
                cuenta[i] = cuenta.get(i, 0) + 1
        for f in sorted(carpetas.values(), key=lambda f: f.name.lower()):
            nodos.append({
                "clave": f"c{f.id}", "nombre": f.name,
                "padre": f"c{f.parent_id}" if f.parent_id in carpetas else "",
                "tipo": "carpeta", "ruta": " › ".join(carpetas[i].name for i in cadena(f.id)),
                "n": cuenta.get(f.id, 0),
            })

    # Grupos compartidos que contienen fincas que este usuario ve
    miembros = list(session.exec(select(GroupParcel).where(col(GroupParcel.parcel_id).in_(visible))))
    if miembros:
        grupos = {g.id: g for g in session.exec(select(ParcelGroup).where(
            col(ParcelGroup.id).in_({m.group_id for m in miembros})))}
        cuenta_g: dict[int, int] = {}
        for m in miembros:
            if m.group_id in grupos:
                en[m.parcel_id].append(f"g{m.group_id}")
                cuenta_g[m.group_id] = cuenta_g.get(m.group_id, 0) + 1
                etiqueta.setdefault(m.parcel_id, grupos[m.group_id].name)
        for g in sorted(grupos.values(), key=lambda g: g.name.lower()):
            nodos.append({"clave": f"g{g.id}", "nombre": g.name, "padre": "", "tipo": "grupo",
                          "ruta": g.name, "n": cuenta_g.get(g.id, 0)})

    return {"nodos": nodos, "en": en, "etiqueta": etiqueta}
