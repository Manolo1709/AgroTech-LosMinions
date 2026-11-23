# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
import os

import reflex as rx

from backend import config as backend_config

config = rx.Config(
    app_name="agrotech",
    # Misma base de datos que usa la API (por defecto sqlite:///agrotech.db).
    db_url=backend_config.DATABASE_URL,
    # URL pública de la app (ver docs/DESPLIEGUE.md). Vacía = localhost.
    api_url=os.environ.get("REFLEX_API_URL") or "http://localhost:3000",
    # Ruta bajo la que cuelga la interfaz (p. ej. /app si la landing ocupa la raíz).
    frontend_path=os.environ.get("AGRO_FRONTEND_PATH", ""),
    show_built_with_reflex=False,
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(appearance="dark", has_background=False, radius="small"),
        ),
    ],
)
