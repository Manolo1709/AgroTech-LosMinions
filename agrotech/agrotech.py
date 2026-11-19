# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Aplicación Reflex.

La API REST de backend/ se monta dentro de Reflex con `api_transformer`,
así `reflex run` sirve a la vez la web (puerto 3000) y la API (puerto 8000).

Esta página es solo una comprobación de que el backend responde: el
frontend de verdad lo construye el equipo de interfaz sobre esta base.
Desde un State se puede usar la lógica del backend directamente:

    with rx.session() as s:
        resumen = services.dashboard(s)
"""

import reflex as rx

from backend import services
from backend.api import create_api


class DashboardState(rx.State):
    rows: list[dict] = []
    open_alerts: int = 0

    @rx.event
    def load(self):
        with rx.session() as session:
            d = services.dashboard(session)
        self.open_alerts = len(d.open_alerts)
        self.rows = [
            {
                "parcel": p.name,
                "sensor": s.id,
                "type": s.type,
                "value": f"{s.last.value} {s.unit}" if s.last else "-",
                "status": s.status,
            }
            for p in d.parcels
            for s in p.sensors
        ]


def index() -> rx.Component:
    return rx.container(
        rx.vstack(
            rx.heading("AgroTech · estado del backend", size="7"),
            rx.text("Alertas abiertas: ", DashboardState.open_alerts),
            rx.button("Actualizar", on_click=DashboardState.load),
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("Parcela"),
                        rx.table.column_header_cell("Sensor"),
                        rx.table.column_header_cell("Tipo"),
                        rx.table.column_header_cell("Último valor"),
                        rx.table.column_header_cell("Estado"),
                    )
                ),
                rx.table.body(
                    rx.foreach(
                        DashboardState.rows,
                        lambda r: rx.table.row(
                            rx.table.cell(r["parcel"]),
                            rx.table.cell(r["sensor"]),
                            rx.table.cell(r["type"]),
                            rx.table.cell(r["value"]),
                            rx.table.cell(r["status"]),
                        ),
                    )
                ),
                width="100%",
            ),
            rx.link("Documentación de la API (Swagger)", href="http://localhost:8000/docs", is_external=True),
            spacing="4",
            padding_y="2em",
        ),
        on_mount=DashboardState.load,
    )


app = rx.App(api_transformer=create_api())
app.add_page(index, title="AgroTech")
