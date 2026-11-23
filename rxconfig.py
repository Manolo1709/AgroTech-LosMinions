# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
import reflex as rx

from backend import config as backend_config

config = rx.Config(
    app_name="agrotech",
    # Misma base de datos que usa la API (por defecto sqlite:///agrotech.db).
    db_url=backend_config.DATABASE_URL,
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(appearance="dark", has_background=False, radius="small"),
        ),
    ],
)
